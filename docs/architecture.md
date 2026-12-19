# Architecture

```
                       ┌────────────────────┐
   Streamlit pages ───▶│   AT.registry      │◀─── AT.cli (aesthetics-toolbox)
   (pages/, AT.ui)     │  table of all QIPs │     QIP_machine_script.py
                       └─────────┬──────────┘
                                 ▼
                       ┌────────────────────┐      ┌──────────────┐
                       │   AT.pipeline      │─────▶│  AT.results  │
                       │ ImageData, params, │      │ rounding, CSV│
                       │ flags, pixel limit │      └──────────────┘
                       └─────────┬──────────┘
                                 ▼
      AT/*_qips.py  (numerical code, one module per QIP family)   AT.weights
```

## Modules

| Module | Responsibility |
|---|---|
| `AT/color_and_simple_qips.py`, `balance_qips.py`, `fourier_qips.py`, `fractal_dimension_qips.py`, `edge_entropy_qips.py`, `PHOG_qips.py`, `CNN_qips.py` | The image properties. Plain functions on NumPy arrays; names and signatures are stable. |
| `AT/resize_functions.py` | Image preprocessing (resize, crop, pad, colour rotation). |
| `AT/weights.py` | AlexNet conv1 weights: pickle-free, checksum-verified, cached. |
| `AT/registry.py` | One ordered table with an entry per QIP: selection key, CSV column(s), group and label for the app, help text, the function that computes it, and which resize rule applies. The order of the table is the order of the CSV columns. |
| `AT/pipeline.py` | `ImageData` opens an image once and caches every representation (RGB, grey, Lab, HSV) and every expensive intermediate (CNN layer, pooled maps, Fourier spectrum, PHOG, edge statistics), so each is computed at most once per image. `QIPParams` holds the user-settable parameters with the published defaults. `process_image` turns one image into one CSV row and never raises for a bad image. |
| `AT/results.py` | `custom_round` (the rounding that defines the CSV values), CSV writing, the parameter file, helpers for resuming. |
| `AT/cli.py` | Command line: image discovery, process pool, resume, exit codes. |
| `AT/ui.py` | Streamlit helpers; the only module that imports streamlit. |

## Design rules

1. **One description of each QIP.** The app's checkboxes, the command line's
   `--qips` option, the CSV header and the computation are all generated from
   `AT/registry.py`. Adding a QIP means one function and one registry entry.
2. **Numerics are separate from everything else.** The numerical modules know
   nothing about files, CSV or Streamlit. They can be read, tested and cited on
   their own.
3. **Results are pinned.** `tests/test_golden.py` and
   `tests/test_pipeline.py` fix the values and the CSV output;
   `tests/test_equivalence_*.py` compare optimised code with the original.
4. **The core runs without Streamlit.** Servers and clusters only need NumPy,
   SciPy, scikit-image, statsmodels and Pillow.

## Legacy behaviour that is kept on purpose

- `custom_round` reads the exponent from the last two characters of the
  scientific notation. Odd, but it defines the published CSV values.
- "Fourier sigma" always uses the default Redies parameters (bin width 2,
  10 to 256 cycles per image), whatever is set for the slope.
- The grey image is converted from the original file mode, not from the RGB
  array.
- RMS contrast is the standard deviation of the L channel in Lab.
- Histogram bin 127 is counted twice in Balance and Homogeneity.
