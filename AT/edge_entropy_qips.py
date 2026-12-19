import numpy as np
from scipy.ndimage import convolve
import PIL.Image
import warnings



def create_gabor(size, theta=0, octave=3):
    
    amplitude = 1.0
    phase = np.pi/2.0
    frequency = 0.5**octave # 0.5**(octave+0.5)
    hrsf = 4 # half response spatial frequency bandwith
    sigma = 1/(np.pi*frequency) * np.sqrt(np.log(2)/2) * (2.0**hrsf+1)/(2.0**hrsf-1)
    valsy = np.linspace(-size//2+1, size//2, size)
    valsx = np.linspace(-size//2+1, size//2, size)
    xgr,ygr = np.meshgrid(valsx, valsy);

    omega = 2*np.pi*frequency
    gaussian = np.exp(-(xgr*xgr + ygr*ygr)/(2*sigma*sigma))
    slant = xgr*(omega*np.sin(theta)) + ygr*(omega*np.cos(theta))

    gabor = np.round(gaussian, decimals=4) * amplitude*np.cos(slant + phase);
    # e^(-(x^2+y^2)/(2*1.699^2)) *cos(pi/4*(x*sin(2)+y*cos(2)) + pi/2)

    return np.round(gabor, decimals=4)

def create_filterbank(flt_size=31 , num_filters=24):
    flt_raw = np.zeros([num_filters, flt_size, flt_size])
    BINS_VEC = np.linspace(0, 2*np.pi, num_filters+1)[:-1]
    for i in range(num_filters):
        flt_raw[i,:,:] = create_gabor(flt_size, theta=BINS_VEC[i], octave=3)
        #print(i, flt_size, BINS_VEC[i])
    return flt_raw


def run_filterbank(flt_raw, img, num_filters=24):
    (h, w) = img.shape
    num_filters = flt_raw.shape[0]
    image_flt = np.zeros((num_filters,h,w))

    half = num_filters // 2
    for i in range(num_filters):
        # The Gabor bank is odd-symmetric: filter i is exactly -filter (i-half),
        # so its response is exactly the negated response (same products and
        # sums with flipped sign). "0.0 - x" keeps an exact zero as +0.0, as
        # convolve() would return it.
        if num_filters % 2 == 0 and i >= half and np.array_equal(flt_raw[i], -flt_raw[i-half]):
            np.subtract(0.0, image_flt[i-half,:,:], out=image_flt[i,:,:])
        else:
            image_flt[i,:,:] = convolve(img, flt_raw[i,:,:])

    resp_bin = np.argmax(image_flt, axis=0)
    resp_val = np.max(image_flt, axis=0)
    
    return resp_bin, resp_val


def edge_density(resp_val):
    normalize_fac = float(resp_val.shape[0] * resp_val.shape[1])
    edge_d = np.sum(resp_val)/normalize_fac
    return edge_d


def do_counting(resp_val, resp_bin, CIRC_BINS=48, GABOR_BINS=24, MAX_DIAGONAL = 500):
    """creates histogram (distance, relative orientation in image, relative gradient)"""
    
    h, w = resp_val.shape;
   
    # cutoff minor filter responses
    cutoff = np.sort(resp_val.flatten())[-10000] # get 10000th highest response for cutting of beneath
    resp_val[resp_val<cutoff] = 0
    ey, ex = resp_val.nonzero()

    # lookup tables to speed up calculations
    edge_dims = resp_val.shape
    xx, yy = np.meshgrid(np.linspace(-edge_dims[1],edge_dims[1],2*edge_dims[1]+1), np.linspace(-edge_dims[0],edge_dims[0],2*edge_dims[0]+1))
    dist = np.sqrt(xx**2+yy**2)

    orientations = resp_bin[ey,ex]
    counts = np.zeros([500, CIRC_BINS, GABOR_BINS])

    # The original version looped over every edge pixel cp and called
    #   np.add.at(counts, (distance_rel, direction, orientations_rel), resp_val[ey,ex] * resp_val[ey[cp],ex[cp]])
    # The same additions are performed here, in the same order (so the sums are
    # bit-identical), but the bin indices come from lookup tables:
    # distance and direction depend only on the offset (dy, dx) between the two
    # pixels and on the orientation of pixel cp, so they are tabulated once for
    # every offset of the (2h+1) x (2w+1) grid that `dist` covers, with the same
    # expressions as in the original loop.
    gw = 2*edge_dims[1]+1
    dy = np.repeat(np.arange(-edge_dims[0], edge_dims[0]+1), gw)   # offset grid, row-major like dist
    dx = np.tile(np.arange(-edge_dims[1], edge_dims[1]+1), 2*edge_dims[0]+1)
    distance_tab = np.round(dist.ravel()).astype("uint32")
    distance_tab[distance_tab>=MAX_DIAGONAL] = MAX_DIAGONAL-1
    angle_tab = np.arctan2(dy, dx) / (2.0*np.pi)*CIRC_BINS
    del dy, dx

    # dd = distance*CIRC_BINS + direction (direction for orientation 0)
    dir0 = _direction_bins(angle_tab, np.int64(0), CIRC_BINS, GABOR_BINS)
    n_dd = int(distance_tab.max())*CIRC_BINS + CIRC_BINS
    dd_dtype = np.uint16 if n_dd <= 2**16 else np.uint32   # small table stays in cache
    dd0_tab = (distance_tab*CIRC_BINS + dir0).astype(dd_dtype)
    dd_range = np.arange(n_dd)
    # only offsets whose angle lies near a rounding boundary can behave differently
    # when the orientation shift is added before rounding; they are checked exactly
    near_half = np.flatnonzero(np.abs(np.abs(angle_tab - np.round(angle_tab)) - 0.5) < 1e-6)

    # Per orientation o of pixel cp: a table offset -> dd, and a lookup table
    # dd -> flat index of counts[distance, direction, 0]. Normally the direction
    # for orientation o is (direction for 0 + shift) mod CIRC_BINS with an
    # integer shift (2*o for the default bins), so one shared offset table is
    # enough; otherwise a table for o is built with the original expression.
    o_values, o_slot = np.unique(orientations, return_inverse=True)
    dd_tabs, flat_luts, orel_rows = [], [], []
    for o in o_values:
        shift = o/float(GABOR_BINS)*CIRC_BINS
        if shift == np.round(shift) and np.array_equal(
                _direction_bins(angle_tab[near_half], o, CIRC_BINS, GABOR_BINS),
                np.mod(dir0[near_half] + int(shift), CIRC_BINS)):
            dd_tabs.append(dd0_tab)
            direction = np.mod(dd_range % CIRC_BINS + int(shift), CIRC_BINS)
        else:
            dd_tabs.append((distance_tab*CIRC_BINS + _direction_bins(angle_tab, o, CIRC_BINS, GABOR_BINS)).astype(dd_dtype))
            direction = dd_range % CIRC_BINS
        flat_luts.append(((dd_range // CIRC_BINS * CIRC_BINS + direction) * GABOR_BINS).astype(np.int32))
        # relative orientation of every edge pixel to a pixel with orientation o
        orel_rows.append(np.mod(orientations - o + GABOR_BINS, GABOR_BINS).astype(np.int32))

    # offset of pixel j relative to cp, as index into the offset grid:
    # lin[j] - lin[cp] + centre = lin[j] + start[cp]
    lin = ey*gw + ex
    start = edge_dims[0]*gw + edge_dims[1] - lin
    vals = resp_val[ey,ex]
    counts_flat = counts.reshape(-1)   # view: add.at below writes into counts

    # process the pixels cp in blocks of rows; within a block all pairs (cp, j)
    # are laid out in the original order (cp-major, then j) for one add.at call
    n = ex.size
    rows_per_block = max(1, 2**18 // max(n, 1))
    dd_row = np.empty(n, dtype=dd_dtype)
    idx_buf = np.empty((rows_per_block, n), dtype=np.int32)
    w_buf = np.empty((rows_per_block, n))
    for first in range(0, n, rows_per_block):
        last = min(first+rows_per_block, n)
        for r, cp in enumerate(range(first, last)):
            s = o_slot[cp]
            np.take(dd_tabs[s][start[cp]:], lin, out=dd_row, mode='clip')   # (distance, direction) bin
            np.take(flat_luts[s], dd_row, out=idx_buf[r], mode='clip')     # -> flat index into counts
            idx_buf[r] += orel_rows[s]                                    # + relative orientation
        b = last-first
        np.multiply(vals[None,:], vals[first:last,None], out=w_buf[:b])    # resp_val[j] * resp_val[cp]
        np.add.at(counts_flat, idx_buf[:b].reshape(-1), w_buf[:b].reshape(-1))

    return counts, resp_val


def _direction_bins(angle, orientation, CIRC_BINS, GABOR_BINS):
    """direction bin as in the original do_counting loop; angle = arctan2(dy, dx) / (2*pi) * CIRC_BINS

    The original computed
        direction = np.round(...).astype("uint32");  np.mod(direction + CIRC_BINS, CIRC_BINS)
    The rounded value can be negative, and casting a negative float to an
    unsigned integer is platform dependent: x86 processors wrap around (and the
    uint32 addition wraps back, so the result is the true remainder modulo
    CIRC_BINS, which the published values are based on), ARM processors such as
    Apple Silicon give 0 instead. The remainder is computed here with signed
    integers, which gives the x86 result on every platform.
    """
    direction = np.round(angle + (orientation/float(GABOR_BINS)*CIRC_BINS)).astype(np.int64)
    return np.mod(direction, CIRC_BINS).astype("uint32")


def entropy(a):
    if np.sum(a)!=1.0 and np.sum(a)>0:
        a = a / np.sum(a)
    v = a>0.0
    return -np.sum(a[v] * np.log2(a[v]))


def do_statistics(counts, GABOR_BINS=24):
    # normalize by sum
    counts_sum = np.sum(counts, axis=2) + 0.00001
    normalized_counts = counts / (counts_sum[:,:,np.newaxis])
    d,a,g = normalized_counts.shape
    shannon_nan = np.full(d*a, np.nan)
    # entropy() of every (distance, angle) bin with counts_sum > 1, vectorised
    # with the same arithmetic per bin (rows below are the vectors passed to entropy())
    valid = np.flatnonzero(counts_sum.reshape(-1)>1)  ## ignore bins without pixels
    rows = normalized_counts.reshape(-1, g)[valid]
    row_sum = np.sum(rows, axis=1)
    rescale = (row_sum!=1.0) & (row_sum>0)
    rows[rescale] = rows[rescale] / row_sum[rescale,np.newaxis]
    positive = rows>0.0
    n_positive = np.count_nonzero(positive, axis=1)
    ent = np.zeros(valid.size)
    # entropy() sums only the positive entries; group the bins by their number
    # of positive entries k so that each sum runs over exactly those k values
    for k in np.unique(n_positive):
        sel = n_positive==k
        if k == 0:
            ent[sel] = -np.sum(np.zeros(0))   # entropy() of an all-zero vector: -0.0
            continue
        p = rows[sel][positive[sel]].reshape(-1, k)
        ent[sel] = -np.sum(p * np.log2(p), axis=1)
    shannon_nan[valid] = ent
    return shannon_nan.reshape(d,a)

         
def edge_resize (img_gray_np, max_pixels = 300*400):
    if max_pixels != None:
        img_gray_PIL = PIL.Image.fromarray(img_gray_np)
        s0,s1 = img_gray_PIL.size
        a = np.sqrt(max_pixels / float(s0*s1))
        img_gray_PIL_rez = img_gray_PIL.resize((int(s0*a),int(s1*a)), PIL.Image.LANCZOS)
        img_gray_np = np.asarray(img_gray_PIL_rez, dtype='float')
    return img_gray_np


def do_first_and_second_order_entropy_and_edge_density (img_gray, GABOR_BINS=24):
    '''
    Calculates the 'Edge density, 1st-order and 2nd-order Edge orientation entropy' QIPs 
    
    Input: 8 bit grayscale image in Pillow format
    Output: Edge density, 1st-order and 2nd-order Edge orientation entropy
    
    Usage:
    Import Image from PIL    
    
    img_gray = np.asarray(Image.open( path_to_image_file ).convert('L')) 
    do_first_and_second_order_entropy_and_edge_density (img_gray)
    '''
    
    flt_raw = create_filterbank()
    img = edge_resize (img_gray)
    resp_bin, resp_val = run_filterbank(flt_raw, img)
    
    ### edge density
    edge_d = edge_density(resp_val)
    
    ### do_counting must run before first_order_entropy but after edge density because it modifies resp_val!!! 
    counts, resp_val = do_counting(resp_val, resp_bin)

    ### first order entropy
    first_order_bin = np.zeros(GABOR_BINS)
    for b in range(GABOR_BINS):
        first_order_bin[b] = np.sum(resp_val[resp_bin==b])
    first_order = entropy(first_order_bin)
    ###second order entropy
    shannon_nan = do_statistics(counts)
    ## suppress "mean of empty slice warning"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        second_order = np.nanmean(np.nanmean(shannon_nan, axis=1)[20:240])
    return first_order, second_order, edge_d

