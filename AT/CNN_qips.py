import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from scipy import fft as sp_fft
from scipy.signal import choose_conv_method
from skimage.transform import resize

################################ helper functions #####################################


def resize_and_add_ImageNet_mean(img):
    ### resize img to desired dimension
    img = resize(img, [512,512], order=1) ### Not the same "resize" function as the old Caffe code, which leads to different results depending on the extent of the resizing. 
    ### normalize with image_net mean
    img = img  - np.array([104.00698793 , 116.66876762 , 122.67891434])
    ### add new additional axis and return
    return img


def conv2d(input_img, kernel, bias):
    
    input_img = input_img[:,:,(2,1,0)].astype(np.float32)  ## Caffe Net used different channel orders
    
    input_img = resize_and_add_ImageNet_mean(input_img )

    ### output order: filters, dim1_filters, dim2_filters (96,126,126)
    return _conv_relu(input_img[np.newaxis], kernel, bias)[0]


def _conv_relu(input_imgs, kernel, bias):
    """First AlexNet layer (stride 4, bias, ReLU) for a stack of preprocessed images.

    input_imgs: (n, height, width, channels), already resized and mean-subtracted.
    Returns (n, out_channels, out_height, out_width) in float64.

    The original code summed, for every filter j and channel i,
        scipy.signal.correlate(img[:, :, i], kernel[:, :, i, j], mode='valid')[::4, ::4]
    For the AlexNet sizes scipy computes this with FFTs: the image spectrum in float64,
    the kernel spectrum in float32 (the kernel's dtype). The float32 rounding of the
    kernel spectrum changes the responses by about 1e-7 (relative), which is visible
    in the QIPs at about 1e-8. To keep the published numbers, the same FFTs (same size,
    same precision) are used here, only organised so that less work is done.
    """
    n_imgs, in_height, in_width, in_channels = input_imgs.shape

    # Get kernel dimensions
    k_height, k_width, in_channels, out_channels = kernel.shape

    # Calculate output dimensions
    stride = 4
    out_height = int(np.ceil(float(in_height - k_height + 1) / float(stride)))
    out_width = int(np.ceil(float(in_width - k_width + 1) / float(stride)))

    # scipy picks FFT or direct summation from the array sizes; follow the same choice.
    method = choose_conv_method(input_imgs[0, :, :, 0], kernel[:, :, 0, 0], mode='valid')
    if method == 'direct':
        # Direct summation, only at the kept output positions:
        # windows[n, y, x, i, dy, dx] = input_imgs[n, 4*y + dy, 4*x + dx, i]  (a view, no copy)
        windows = sliding_window_view(input_imgs, (k_height, k_width), axis=(1, 2))[:, ::stride, ::stride]
        # output_data[n, y, x, j] = sum over i, dy, dx of windows[n, y, x, i, dy, dx] * kernel[dy, dx, i, j]
        output_data = np.tensordot(windows, np.transpose(kernel, (2, 0, 1, 3)), axes=3)
        output_data = np.ascontiguousarray(np.moveaxis(output_data, -1, 1), dtype=np.float64)
    else:
        output_data = np.empty((n_imgs, out_channels, out_height, out_width))
        _fft_correlate_strided(input_imgs, kernel, stride, output_data)

    # Add bias to the output
    output_data += bias[:, np.newaxis, np.newaxis]

    ## relu activation function
    output_data[output_data < 0] = 0

    return output_data


def _fft_correlate_strided(input_imgs, kernel, stride, output_data):
    """FFT part of _conv_relu: output_data[n, j, y, x] = sum over channels i of
    correlate(input_imgs[n, :, :, i], kernel[:, :, i, j], 'valid')[stride*y, stride*x],
    computed with the same FFT size and precision as scipy.signal.fftconvolve.

    Compared with one scipy call per (image, channel, filter) this
      - transforms every image channel and every kernel only once,
      - adds the channel products in the frequency domain (one inverse FFT per filter),
      - evaluates the inverse FFT only at the kept rows and columns.
    """
    n_imgs, in_height, in_width, in_channels = input_imgs.shape
    k_height, k_width, _, out_channels = kernel.shape
    _, _, out_height, out_width = output_data.shape

    # FFT size exactly as in scipy.signal.fftconvolve (full correlation length, next fast size)
    fft_h = sp_fft.next_fast_len(in_height + k_height - 1, True)
    fft_w = sp_fft.next_fast_len(in_width + k_width - 1, True)
    # the 'valid' part starts at row k_height-1 / column k_width-1 of the full correlation
    row0, col0 = k_height - 1, k_width - 1

    # img_spec[n, i] = 2D real FFT of channel i, zero-padded to (fft_h, fft_w)  (complex128)
    img_spec = sp_fft.rfftn(np.moveaxis(input_imgs, -1, 1), (fft_h, fft_w), axes=(-2, -1))

    # Inverse FFT along the rows, evaluated only at rows row0 + stride*m:
    # multiplying row frequency f by exp(2*pi*i*f*row0/fft_h) shifts the result up by row0;
    # keeping every stride-th row then aliases the frequencies f, f+M, f+2M, ... (M = fft_h/stride),
    # so their sum is all that is needed, followed by a short inverse FFT of length M
    # (and a factor 1/stride, exact because stride is a power of two).
    n_fold = stride if fft_h % stride == 0 else 1
    fold_len = fft_h // n_fold
    f = np.arange(fft_h)
    img_spec *= (np.exp(2j * np.pi * ((f * row0) % fft_h) / fft_h) / n_fold)[:, np.newaxis]
    # Work with the row (y) frequency as the last axis (faster FFTs along it):
    # img_spec[n, i, c, r, g] = spectrum at x frequency c and y frequency g + r*fold_len
    img_spec = np.ascontiguousarray(np.swapaxes(img_spec, -1, -2))
    img_spec = img_spec.reshape(img_spec.shape[:-1] + (n_fold, fold_len))

    # Kernel spectra exactly as scipy computes them: correlate() reverses the kernel and
    # rfftn() keeps its float32 precision, transforming along x (last axis) first, then along y.
    # Doing the two steps separately gives bit-identical values, and the x step only has to
    # transform the k_height kernel rows instead of all fft_h padded rows.
    # k_x[j, i, c, dy] = x-FFT of row dy of the reversed kernel[:, :, i, j]
    k_rev = np.transpose(kernel[::-1, ::-1], (3, 2, 0, 1))
    k_x = np.swapaxes(sp_fft.rfft(k_rev, n=fft_w, axis=-1), -1, -2)

    for j in range(out_channels):
        # k_spec[i, c, r, g]: full float32 spectrum of filter j, channel i
        k_spec = sp_fft.fft(np.ascontiguousarray(k_x[j]), n=fft_h, axis=-1)
        k_spec = k_spec.reshape(k_spec.shape[:-1] + (n_fold, fold_len))

        # spec[n, c, g] = sum over channels i and aliases r of image spectrum * kernel spectrum
        # (the complex64 kernel spectrum is promoted to complex128, as in scipy)
        spec = np.einsum('nicrg,icrg->ncg', img_spec, k_spec)

        # inverse FFT along rows (keep the wanted rows), then along columns (keep every stride-th column)
        rows = sp_fft.ifft(spec, axis=-1)[:, :, ::stride // n_fold][:, :, :out_height]
        resp = sp_fft.irfft(rows, n=fft_w, axis=-2)[:, col0::stride][:, :out_width]
        output_data[:, j] = np.swapaxes(resp, -1, -2)


def max_pooling (resp, patches ):
    (i_filters, ih, iw) = resp.shape
    patch_h = ih/float(patches)
    patch_w = iw/float(patches)

    # Patch borders exactly as in the original loop: [int(h*patch_h), int(h*patch_h + patch_h))
    rows = [(int(h*patch_h), int(h*patch_h + patch_h)) for h in range(patches)]
    cols = [(int(w*patch_w), int(w*patch_w + patch_w)) for w in range(patches)]

    # The maximum over a rectangle is the maximum over its columns of the maximum over
    # its rows: first reduce every row band, then every column band of those results.
    # row_max[h, b, x] = max of resp[b, rows[h], x]
    row_max = np.stack([resp[:, r0:r1, :].max(axis=1) for (r0, r1) in rows])
    # max_pool_map[h, w, b] = max of resp[b, rows[h], cols[w]]
    max_pool_map = np.stack([row_max[:, :, c0:c1].max(axis=2) for (c0, c1) in cols], axis=1)
    max_pool_map = max_pool_map.astype(np.float64)

    max_pool_map_sum = np.sum(max_pool_map, axis=2)
    normalized_max_pool_map = max_pool_map / max_pool_map_sum[:,:,np.newaxis]

    return max_pool_map, normalized_max_pool_map


def get_differences(max_pooling_map_orig, max_pooling_map_flip):
    assert(max_pooling_map_orig.shape == max_pooling_map_flip.shape)
    sum_abs = np.sum(np.abs(max_pooling_map_orig - max_pooling_map_flip))
    sum_max = np.sum(np.maximum(max_pooling_map_orig, max_pooling_map_flip))
    return 1.0 - sum_abs / sum_max


###################### Variances ####################################################


def CNN_Variance(normalized_max_pool_map, kind):
    '''
    Calculates the 'variability' or 'sparseness' QIP 
    
    Input: Takes the CNN-features of the first layer of an AlexNet as input
    Output: CNN_Variance, Sparseness or Variability
    
    Usage:
    Import Image from PIL    
    
    img_rgb = np.asarray(Image.open( path_to_image_file ).convert('RGB')) 
    
    patches = 12 # default is 12 for variability and 22 for sparseness 
    kind = 'variability' or 'sparseness'
    
    from AT.weights import load_alexnet_conv1
    kernel, bias = load_alexnet_conv1()
    resp_scipy = CNN_qips.conv2d(img_rgb, kernel, bias)
    _, normalized_max_pooling_map_Variability = CNN_qips.max_pooling (resp_scipy, patches=patches )
    variability = CNN_qips.CNN_Variance (normalized_max_pooling_map_Variability , kind=kind )
    '''
    
    result = 0
    if kind == 'sparseness':
        result =  np.var( normalized_max_pool_map)
    elif kind == 'variability':
        result =  np.median(np.var(normalized_max_pool_map , axis=(0,1)))
    else:
        raise ValueError("Wrong input for kind of CNN_Variance. Use sparseness or variability")
    return result



################### Self-Similarity ################################

def CNN_selfsimilarity(histogram_ground, histogram_level):
    '''
    Calculates the 'CNN-based Self-similarity' QIP 
    
    Input: Takes the CNN-features of the first layer of an AlexNet as input
    Output: CNN-based Self-similarity
    
    Usage:
    Import Image from PIL    
    
    img_rgb = np.asarray(Image.open( path_to_image_file ).convert('RGB')) 
    
    from AT.weights import load_alexnet_conv1
    kernel, bias = load_alexnet_conv1()
    resp_scipy = CNN_qips.conv2d(img_rgb, kernel, bias)
    _, normalized_max_pooling_map_8 = CNN_qips.max_pooling (resp_scipy, patches=8 )
    _, normalized_max_pooling_map_1 = CNN_qips.max_pooling (resp_scipy, patches=1 )
    cnn_self_sym = CNN_qips.CNN_selfsimilarity (normalized_max_pooling_map_1 , normalized_max_pooling_map_8 )
    '''
    
    ph, pw, n = histogram_level.shape
    hiks = []
    for ih in range(ph):
        for iw in range(pw):
            hiks.append( np.sum(np.minimum( histogram_ground, histogram_level[ih,iw])) )
    sesim = np.median(hiks)
    return sesim


################### CNN Symmetry ################################


def CNN_symmetry(input_img, kernel, bias):
    '''
    Calculates the 'CNN-feature-based Symmetry' QIP 
    
    Input: Takes the CNN-features of the first layer of an AlexNet as input
    Output: CNN-based Symmetry, left-rigth Symmetry, up-down Symmetry and left-right-up-down Symmetry
    
    Usage:
    Import Image from PIL    
    
    img_rgb = np.asarray(Image.open( path_to_image_file ).convert('RGB')) 
    
    from AT.weights import load_alexnet_conv1
    kernel, bias = load_alexnet_conv1()
    sym_lr,sym_ud,sym_lrud = CNN_qips.CNN_symmetry(img_rgb, kernel, bias)
    '''
    
    ### Resize and normalise once. Flipping commutes with the resize and the mean
    ### subtraction (bit-identical in the tests), so the flipped variants are flips
    ### of the preprocessed image.
    ### All four images go through the first layer together (kernel spectra computed once).
    img = resize_and_add_ImageNet_mean(input_img[:,:,(2,1,0)].astype(np.float32))
    imgs = np.stack([img, np.fliplr(img), np.flipud(img), np.fliplr(np.flipud(img))])
    resps = _conv_relu(imgs, kernel, bias)  ### (n, filters, dim1, dim2), as conv2d returns

    ### get max pooling map for orig. image
    resp_orig = resps[0]
    max_pooling_map_orig, _ = max_pooling (resp_orig, patches=17)
    
    ### get max pooling map for left-right fliped image
    resp_lr = resps[1]
    max_pooling_map_lr, _ = max_pooling (resp_lr, patches=17)
    sym_lr = get_differences(max_pooling_map_orig, max_pooling_map_lr)
    
    ### get max pooling map for up-down fliped image
    resp_ud = resps[2]
    max_pooling_map_ud, _ = max_pooling (resp_ud, patches=17)
    sym_ud = get_differences(max_pooling_map_orig, max_pooling_map_ud)

    ### get max pooling map for up-down and left-right fliped image
    resp_lrud = resps[3]
    max_pooling_map_lrud, _ = max_pooling (resp_lrud, patches=17)
    sym_lrud = get_differences(max_pooling_map_orig, max_pooling_map_lrud)
    
    return sym_lr, sym_ud, sym_lrud
