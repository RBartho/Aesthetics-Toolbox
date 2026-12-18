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
   `_environment` block. Other versions of scikit-image, SciPy or Pillow may
   legitimately differ in late decimals.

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
