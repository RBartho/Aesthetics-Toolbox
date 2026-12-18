# Changelog

All notable changes to the Aesthetics Toolbox. Sections named "Changed results"
list everything that can alter a computed value or the output files; if such a
section is missing, the numbers are the same as in the previous version.

## Unreleased (development version 1.1.0.dev0)

Nothing in this release changes a computed image property, with the one
exception listed under "Changed results". This is enforced by a golden-master
test against values from version 1.0.3 (upstream commit `05bc132`, relative
tolerance 1e-9).

The version number is raised because result files differ from those of 1.0.3
in the ways listed below; the parameter file written with every result names
the version.

### Changed results

- **Fourier slope (Redies) in the QIP Machine.** The page stored the Fourier
  "width of bins" and the PHOG "Number of Bins" in the same variable. Whenever
  the Fourier slope (Redies) was selected together with Complexity, Anisotropy
  or PHOG-based self-similarity, which includes "Calculate all QIPs", the
  slope was computed with a bin width of 16 instead of the 2 shown in the
  interface, and the parameter file recorded 16 for both. The two parameters
  are now separate. On the five test images the slope differs by 0.1 % to 3 %
  between the two bin widths. Results from `QIP_machine_script.py` were not
  affected (it always used 2). To reproduce an old QIP Machine result, set the
  width of bins to 16.

- **2nd-order edge-orientation entropy on ARM processors (Apple Silicon).**
  The original code cast negative numbers to unsigned integers when it
  assigned pairs of edges to direction bins. The outcome of that cast depends
  on the processor: x86 processors happen to produce the intended bin, ARM
  processors put all those pairs into bin 0. On Apple Silicon Macs the
  2nd-order entropy therefore differed from the values obtained on Intel/AMD
  machines and on Streamlit Cloud (by 0.05 % to 9 % on the five test images,
  measured by emulating the ARM cast in the original code).
  The bins are now computed the same way on every processor, with the x86
  result. Nothing changes on x86.

### Changed output format

- Data rows of `QIP_results.csv` no longer end with a comma. The header never
  had one, so tools such as pandas shifted the columns by one.
- The parameter file records the slope type as `Redies` instead of
  `**Redies**`.
- File names that contain a double quote or a line break are quoted according
  to the CSV standard.
- `QIP_machine_script.py` writes a different file than before:
  - the columns come in the order of the QIP Machine, not in the order of the
    switches in the script (for example, Color entropy now follows the HSV
    standard deviations);
  - the three flag columns (`gray_scale`, `upscaled`,
    `external_color_profile_found`) are added;
  - `Luminance entropy` is written as `Lightness entropy`;
  - images in sub-folders are named by their relative path instead of the
    bare file name;
  - only files with an image extension (jpg, jpeg, png, tif, tiff, bmp, webp)
    are processed; other files in the folder are ignored instead of producing
    an error line;
  - a result file written by the old script cannot be continued, because its
    columns differ; start a new file.

### Added

- Command-line interface: `aesthetics-toolbox qips`, `list-qips`, `app`
  (also `python -m AT`), with parallel processing (`--jobs`), `--resume` and
  all QIP parameters.
- Python API: `AT.pipeline` (`ImageData`, `QIPParams`, `compute_raw`,
  `process_image`) and `AT.registry`, the single table that describes every
  QIP for the app and the command line.
- Start scripts `start.sh` (Linux, macOS) and `start.bat` (Windows).
- Installable package (`pyproject.toml`); `constraints.txt` with the exact
  versions of the reference environment.
- Test suite: golden master for every QIP and preprocessing function,
  equivalence tests against the original implementation, tests for the
  pipeline, the command line and all app pages.
- Continuous integration, dependency audit, issue and pull-request templates,
  `CITATION.cff`, `CONTRIBUTING.md`, `SECURITY.md`.
- The QIP Machine lists the images that could not be processed and why, and
  keeps the download available after the page reruns.
- Images with more than 8 bits per channel are reported (a warning in the QIP
  Machine, a message on the command line). Pillow converts them by clipping,
  not scaling, so their QIP values were never meaningful; the values
  themselves are unchanged. See `docs/image-formats.md`.

### Performance

About 5.5 times faster per image on one CPU core (17.1 s to 3.1 s for all QIPs
on a 1024x768 image), with identical results; see `docs/performance.md`.

- Mirror symmetry, Fourier slope and sigma (Redies), fractal dimension, edge-
  orientation entropy and the CNN-based properties are vectorised.
- The app no longer recomputes the CNN layer for Sparseness, Variability and
  CNN self-similarity, nor the Fourier spectrum for slope and sigma.
- The command line can use several CPU cores.

### Security

- The CNN weights were a pickled file loaded with `allow_pickle=True`. They
  are now a plain `.npz` archive, loaded without pickle and verified by
  SHA-256. The file `AT/bvlc_alexnet_conv1.npy` is gone; use
  `AT.weights.load_alexnet_conv1()`.
- The protection against decompression bombs was switched off
  (`MAX_IMAGE_PIXELS = 1e14`). Images above 200 million pixels are now
  rejected with a clear message; the limit can be changed with the environment
  variable `AT_MAX_IMAGE_PIXELS` (`0` disables it). The limit also applies to
  the thumbnails of both pages and to the target size on the preprocessing
  page.
- The development container no longer starts Streamlit with CORS and XSRF
  protection disabled.
- Only JPEG, PNG, TIFF, BMP and WebP files are decoded. Pillow chooses the
  decoder from the content of a file, so a renamed file could reach any of
  its more than 40 decoders, including EPS (Ghostscript). Files in other
  formats now get the "could not be processed" row.
- Upper bounds for the PHOG resize target, the number of PHOG bins and the
  number of partitions, so that a parameter cannot request gigabytes of
  memory. A malformed or negative `AT_MAX_IMAGE_PIXELS` is an error instead
  of switching the limit off.
- Zip entries of the preprocessing page no longer take directory parts or
  drive letters from the names of uploaded files.
- The CNN weights are parsed from the same bytes whose checksum was verified;
  setting the pixel limit is safe with several sessions in parallel.

### Fixed

- Image preprocessing: "Resize to image size" and "Color rotation in Lab color
  space" could not be selected successfully because of mismatching option
  names.
- Image preprocessing: output names of `.jpeg` files were cut wrongly.
- QIP Machine: a typo in a parameter field crashed the page; an empty QIP
  selection produced a file with flag columns only.
- Image preprocessing: the two "Center crop" options showed Streamlit's
  "Missing Submit Button" error; images that share a file name stem
  (`a.jpg`, `a.png`) overwrote each other in the zip file.
- Continuing a result file (`--resume`, and the batch script, which always
  continues) is refused if the parameters or the toolbox version differ from
  those the file was started with, so one file can no longer mix values
  computed in different ways.
- Several functions relied on `import PIL` making `PIL.Image` available, which
  only worked if another module had imported it before.
- `raise "text"` statements, bare `except:` clauses, paths split on `/`.
- The version written to the parameter file (was v1.0.2) now matches the
  release.

### Removed

- `AT/AT_misc.py` (split into `AT/ui.py` and `AT/results.py`), `.DS_Store`
  files, `.streamlit/credentials.toml`.
- The batch script no longer needs pandas or tqdm.
