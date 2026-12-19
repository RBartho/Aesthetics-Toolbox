# Performance

## Time per image

Time to compute every QIP for one 1024x768 colour image on one CPU core,
measured with `python tools/bench.py --repeat 3` (2-vCPU cloud machine,
Python 3.13, versions as in `constraints.txt`). Absolute numbers depend on the
machine; compare runs from the same machine only.

| QIP family | v1.0.3 | now | factor |
|---|---:|---:|---:|
| CNN symmetry (left-right, up-down, both) | 5.57 s | 0.99 s | 5.7 |
| Edge-orientation entropy (1st, 2nd order), edge density | 4.58 s | 0.75 s | 6.1 |
| Fourier slope and sigma (Redies) | 3.13 s | 0.11 s | 28 |
| CNN sparseness, variability, self-similarity | 1.45 s | 0.43 s | 3.4 |
| Mirror symmetry | 1.14 s | 0.002 s | > 500 |
| PHOG (self-similarity, complexity, anisotropy) | 0.43 s | 0.41 s | 1 |
| Fractal dimension 2D and 3D | 0.42 s | 0.010 s | 40 |
| Fourier slope (Mather) | 0.16 s | 0.16 s | 1 |
| Colour statistics and entropies | 0.16 s | 0.16 s | 1 |
| Fourier slope (Spehar) | 0.04 s | 0.04 s | 1 |
| Balance, DCM, homogeneity | 0.03 s | 0.03 s | 1 |
| **Total** | **17.1 s** | **3.1 s** | **5.5** |

In the app the gain is larger than the table suggests, because version 1.0.3
computed the CNN layer separately for Sparseness, Variability and CNN
self-similarity and the Fourier spectrum separately for slope and sigma.

All of this was done without changing results: every optimised function is
compared with the original implementation (`tests/legacy/`) and with the
golden master.

## Several CPU cores

The app processes one image at a time. The command line can process images in
parallel:

```shell
aesthetics-toolbox qips images/ -o results.csv --jobs 0    # all cores
```

Each job needs memory for one image and its intermediate results, so lower
`--jobs` if the machine starts swapping on very large images.

## What makes an image slow

- Most QIPs resize the image to a fixed working size first (CNN: 512x512,
  edge-orientation entropy: about 120,000 pixels, Fourier Redies: 1024 pixels on
  the longer side), so their time hardly depends on the image size.
- The remaining properties work on the image as loaded, or on a crop of it,
  and take longer for larger images.
- Edge-orientation entropy compares the 10,000 strongest edge pixels pairwise.
  Images with large perfectly uniform or perfectly periodic areas produce many
  tied edge strengths, all of which are kept, and can take much longer.

## Where the remaining time goes

The CNN-based properties and edge-orientation entropy account for about 70 %
of the remaining time. The CNN layer could be several times faster with a
direct convolution, but that changes the values in the eighth significant
digit, because the original computes the filter spectra in single precision.
That trade is the maintainers' to make, not a performance patch's.
