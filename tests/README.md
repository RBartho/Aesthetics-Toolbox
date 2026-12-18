# Tests

## Golden master

The Aesthetics Toolbox is a published research instrument. Its numbers must not
change by accident, so `test_golden.py` compares every quantitative image
property (QIP) against reference values.

| File | Purpose |
|---|---|
| `data/*.png` | Five small, deterministic, licence-free test images (made by `golden/make_images.py`) |
| `qip_calls.py` | Catalogue of pinned calls: every QIP with the QIP Machine's defaults, plus parameter variants and the preprocessing functions |
| `golden/reference.json` | Reference values, produced from the unmodified upstream code (RBartho/Aesthetics-Toolbox, commit `05bc132`) |
| `test_golden.py` | Compares current results with the reference (relative tolerance `1e-9`) |

Run it from the repository root:

```shell
python -m pytest -m golden -n auto      # whole golden master
python -m pytest -k "fourier"           # one family while working on it
```

### Rules

1. A failing golden test means the results changed. Fix the code, not the reference.
2. `reference.json` is regenerated only for an intended, documented change of
   results that the maintainers have agreed to
   (`python -m tests.golden.generate_reference`). Such a change needs a
   CHANGELOG entry, because it affects comparability with published values.
3. The reference belongs to the dependency versions recorded in its
   `_environment` block (pinned in `constraints.txt`). Other versions of
   scikit-image, SciPy or Pillow may legitimately differ in late decimals.

### What the reference does not cover

- **Other platforms.** The values were produced on Linux x86-64. CI runs the
  golden master on Windows and macOS (Apple Silicon) with a tolerance of 1e-6,
  for information. State of December 2026: Windows reproduces all 253 values;
  Apple Silicon reproduces 250, the other three differ by at most 0.2 %
  (PHOG with the resize option on the two synthetic images with flat areas,
  edge-orientation entropy on the shapes image by 0.02 %). The comparisons with the frozen original
  (`test_equivalence_cnn.py`, `test_equivalence_eoe.py`) run on x86-64 only:
  the original edge-orientation code gives different values on ARM (it casts
  negative floats to unsigned integers; fixed in `AT/edge_entropy_qips.py`,
  see `test_platform_independence.py`), and its single-precision FFTs round
  differently on different processor families (about 1e-7).
- **SciPy internals.** The original CNN code used `scipy.signal.correlate`,
  which works with FFTs and keeps the filter spectrum in single precision.
  That rounding is visible in the eighth digit of the CNN-based QIPs, so the
  fast implementation reproduces it deliberately (`AT/CNN_qips.py`,
  `_conv_relu`). `tests/test_equivalence_cnn.py` compares against the original
  code and will show if a future SciPy release changes this behaviour.
- **Pillow versions.** Several properties resize the image with Pillow
  (edge-orientation entropy, Fourier slope and sigma after Redies, the
  preprocessing functions). Pillow 13.0.0 resizes some images slightly
  differently from 12.3.0: on `portrait_texture_240x520.png` the preprocessing
  results differ in the fifth digit and the edge-orientation entropies by
  about 1 % (1st order 1.4924 to 1.4884, 2nd order 0.9489 to 0.9381), because
  that property selects edges by rank. Values computed with different Pillow
  versions are therefore not exactly comparable; report the Pillow version
  with published values. Moving the reference to a new Pillow version is a
  "changed results" decision.
- **Images with more than 8 bits per channel, constant images.** See
  `docs/image-formats.md`.

## Pipeline, command line and app tests

| File | Purpose |
|---|---|
| `test_pipeline.py` | Rounding, CSV output, flags, parameter variants against `reference.json`, the Fourier/PHOG bin regression, error rows and the pixel limit. The full "all QIPs" rows are compared with `golden/gui_rows_all_qips.json` |
| `test_cli.py` | `python -m AT` as a subprocess: output format, `--jobs`, `--resume`, `list-qips`, `--version`, exit codes |
| `test_app_smoke.py` | Every Streamlit page runs (`streamlit.testing.v1.AppTest`); the QIP Machine runs end to end with uploaded images |
| `test_import_hygiene.py` | Importing the `AT` modules does not import Streamlit |

```shell
python -m pytest -q -n 2                # everything
python -m pytest -q -m "not golden"     # fast tests only
```
