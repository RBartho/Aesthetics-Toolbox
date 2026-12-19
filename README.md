# Aesthetics Toolbox

[![Paper](https://img.shields.io/badge/DOI-10.3758%2Fs13428--025--02632--3-blue)](https://doi.org/10.3758/s13428-025-02632-3)
[![Try it online](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://aesthetics-toolbox.streamlit.app/)
[![CI](https://github.com/RBartho/Aesthetics-Toolbox/actions/workflows/ci.yml/badge.svg)](https://github.com/RBartho/Aesthetics-Toolbox/actions/workflows/ci.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

The Aesthetics Toolbox computes commonly studied **quantitative image properties (QIPs)** for aesthetics research and offers common methods for image preprocessing. It runs as a web app in your browser, as a command-line tool for large image sets, and as a Python package.

![Screenshot of the Aesthetics Toolbox](images/toolbox_screenshot.png)

## Contents

- [What it computes](#what-it-computes)
- [Three ways to use it](#three-ways-to-use-it)
- [Notes on using the app](#notes-on-using-the-app)
- [Command line and batch processing](#command-line-and-batch-processing)
- [DODA: Database of Datasets for Aesthetics](#doda-database-of-datasets-for-aesthetics)
- [Reproducible results](#reproducible-results)
- [Privacy and security](#privacy-and-security)
- [Citing](#citing)
- [Contributing](#contributing)
- [Contributors](#contributors)

## What it computes

| Group | Image properties |
|---|---|
| Image dimensions | Image size, aspect ratio |
| Lightness, complexity, contrast | RMS contrast, lightness entropy, complexity, edge density |
| Color | Channel means and standard deviations in RGB, Lab and HSV; color entropy |
| Symmetry and balance | Mirror symmetry, balance, DCM (deviation of the center of mass); CNN-feature symmetry left-right, up-down, and both |
| Scale invariance and self-similarity | Fourier slope (Redies, Spehar or Mather variant) and Fourier sigma; 2D and 3D fractal dimension; self-similarity (PHOG-based and CNN-based) |
| Feature distribution and entropy | Homogeneity, anisotropy, 1st- and 2nd-order edge-orientation entropy, sparseness, variability |

Every property is documented, with its references, on the "QIP Documentation" page of the app. A detailed description of the toolbox and the implemented image properties is available in the paper: https://doi.org/10.3758/s13428-025-02632-3.

The app also contains an **image preprocessing** page (resizing, cropping, padding and more) and **DODA**, a searchable database of image datasets for aesthetics research.

## Three ways to use it

### 1. Online, without installation

Test the toolbox on the Streamlit Community Cloud: https://aesthetics-toolbox.streamlit.app/

The cloud version has limited resources, and your images are uploaded to the server. Please note the [privacy and security information](#privacy-and-security).

### 2. On your computer, as an app

Download this repository (green "Code" button, then "Download ZIP") and unpack it. You need Python 3.10 or newer.

**Linux and macOS:** open a terminal in the unpacked folder and run

```shell
./start.sh
```

**Windows:** double-click `start.bat`.

The first start creates a private Python environment in the folder `.venv` and installs the required packages, which takes a few minutes. After that the toolbox opens in your browser. The browser is only the interface: nothing is uploaded to the Internet.

Prefer to set things up by hand, or use Anaconda? See the step-by-step instructions:
[Linux and macOS](docs/InstallationInstructions_Linux_MacOS.md) · [Windows](docs/InstallationInstructions_Windows.md)

### 3. On the command line

For large image sets, servers and HPC clusters:

```shell
pip install -e ".[app]"
aesthetics-toolbox qips path/to/images -o results.csv --jobs 4
```

See [Command line and batch processing](#command-line-and-batch-processing).

## Notes on using the app

1. To restart the toolbox, refresh your browser. All loaded data will be removed and all active calculations will stop.
2. To close the toolbox, close the browser tab and the terminal (or the Anaconda prompt).
3. While computations are running, do not interact with the toolbox (do not select QIPs, use the sidebar, or upload or delete images). This would refresh the toolbox and all calculated data would be lost.
4. The number of images you can load into the app at one time is limited by the amount of RAM on your computer (or the server). Large images also need more processing time than small ones. For many or large images, use the command line.
5. Results are downloaded as a zip file with two CSV files: the QIP values and the parameters and toolbox version that were used.
6. Use 8-bit images without transparency. What happens to other files (16-bit, CMYK, transparent, with colour profiles) is described in [docs/image-formats.md](docs/image-formats.md).

## Command line and batch processing

```shell
aesthetics-toolbox qips IMAGES... -o results.csv     # all QIPs, default parameters
aesthetics-toolbox qips images/ -r --jobs 0          # include sub-folders, use all CPU cores
aesthetics-toolbox qips images/ --qips "Slope,Sigma,2-dimensional" --slope-method Spehar
aesthetics-toolbox qips images/ -o results.csv --resume   # continue an interrupted run
aesthetics-toolbox list-qips                         # names of all selectable QIPs
aesthetics-toolbox app                               # start the web app (from a copy of this repository)
```

- Rows are written as soon as an image is finished, in a fixed order (sorted by path), so an interrupted run loses nothing and `--resume` picks up where it stopped.
- `--jobs N` computes N images in parallel; `--jobs 0` uses all cores. The values do not depend on the number of jobs.
- Next to the result file, the toolbox writes a second CSV with the parameters and the toolbox version that were used.
- All options: `aesthetics-toolbox qips --help`. Without installing the package, `python -m AT` works the same way from the repository folder.

The file `QIP_machine_script.py` is an alternative for users who prefer to edit settings in a script: set the result folder, the image folders and the wanted QIPs at the top of the file and run it with `python QIP_machine_script.py`.

From Python:

```python
from AT.pipeline import ImageData, QIPParams, compute_raw

image = ImageData.open("painting.jpg")
values = compute_raw(image, ["Slope", "Sigma", "Balance"], QIPParams())
# {"Balance": ..., "Fourier slope": ..., "Fourier sigma": ...}
```

## DODA: Database of Datasets for Aesthetics

DODA is an extensive curated database of image datasets used in empirical and computational aesthetics research. Each entry summarizes key properties of a dataset so that researchers can quickly search, compare, and select suitable datasets. A preprint describing DODA is available here: https://arxiv.org/abs/2608.00089. All features of DODA can be used in the cloud version. If you would like your dataset to be added to DODA, or if we have missed a relevant dataset, please let us know at aestheticstoolbox@gmail.com or open a "Dataset for DODA" issue.

**Precomputed quantitative image properties for DODA.** For most of the datasets listed in DODA, we have already computed all quantitative image properties available in the Aesthetics Toolbox. The data is available [here](https://drive.google.com/drive/folders/19Njr1qyLT70827IY7AE24QmH7EO06VWh?usp=sharing).

## Reproducible results

The toolbox is a measuring instrument, so its numbers must stay comparable across versions.

- Every image property is pinned by a **golden-master test**: reference values from the original implementation on a fixed set of test images, compared with a relative tolerance of 1e-9 (`tests/README.md`).
- Optimised code is additionally compared against a frozen copy of the original implementation on further images.
- Changes that alter a result on purpose are listed in the [changelog](CHANGELOG.md) under "Changed results".
- `constraints.txt` records the exact package versions the reference values were produced with. Other versions of scikit-image and SciPy can differ in late decimals. Other versions of Pillow can differ more for the properties that resize the image: about 1 % for edge-orientation entropy on one of the test images between Pillow 12.3 and 13.0 (`tests/README.md`). Note the Pillow version when you publish values.

Timings and the effect of image size are described in [docs/performance.md](docs/performance.md). Detailed information about the data provided in the supplemental material can be found [here](docs/Supplemental_material.md).

## Privacy and security

If you use the local installation, all calculations and data transfers of the toolbox take place on your local computer. The browser is used only as an interface. No data is uploaded to the Internet. The opposite is true for the Streamlit Community Cloud version.

How to report a vulnerability, and which safeguards the code contains, is described in [SECURITY.md](SECURITY.md).

## Citing

If you use the Aesthetics Toolbox in your work, please cite the published paper:

> Redies, C., Bartho, R., Koßmann, L., Spehar, B., Hübner, R., Wagemans, J., & Hayn-Leichsenring, G. U. (2025). A toolbox for calculating quantitative image properties in aesthetics research. *Behavior Research Methods, 57*, 117. https://doi.org/10.3758/s13428-025-02632-3

The preprint describing DODA is available here: https://arxiv.org/abs/2608.00089. GitHub's "Cite this repository" button uses the data in [CITATION.cff](CITATION.cff).

## Contributing

Bug reports, suggestions and pull requests are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md). The architecture is outlined in [docs/architecture.md](docs/architecture.md). Questions, suggestions, bugs: aestheticstoolbox@gmail.com.

## Contributors

Ralf Bartho: Toolbox concept, code development, maintenance, bugfixes, DODA <br />
Christoph Redies: Toolbox concept, supervision of the project, documentation of image properties, DODA <br />
Gregor Hayn-Leichsenring: Toolbox concept <br />
Lisa Kossmann, Johan Wagemans: Concept and maintenance DODA <br />
Branka Spehar: Provided code to compute image properties <br />
Ronald Hübner: Provided code to compute image properties <br />
George Mather: Provided code to compute image properties <br />

## License

[MIT](LICENSE). The folder `original_code/` contains the original scripts of the contributing research groups, which the Python implementation is based on.
