# Aesthetics Toolbox

Research software: computes quantitative image properties (QIPs) of images for
empirical aesthetics. Streamlit app, command-line interface and a Python
package (`AT`). Published in *Behavior Research Methods*
(https://doi.org/10.3758/s13428-025-02632-3); people compare its output with
published values.

## The one rule

**Numerical results must not change by accident.** Every QIP is pinned by a
golden-master test against values from the original code. If a golden test
fails, the code is wrong, not the reference. Changing a result on purpose is a
decision for the maintainers and needs a CHANGELOG entry.

Claude Code's edit tools are denied on `tests/golden/*.json`, `tests/data/` and
`tests/legacy/` (see `.claude/settings.json`). That is deliberate; do not work
around it with shell commands.

## Commands

```shell
pip install -e ".[app,dev]"              # set up (add -c constraints.txt for the reference environment)
python -m pytest -q -n auto              # everything (about one minute)
python -m pytest -q -m "not golden"      # fast tests only
python -m pytest -q -k fourier           # one QIP family
ruff check . && ruff format --check .    # lint and format
python tools/bench.py --repeat 3         # timing per QIP family
python -m AT list-qips                   # registry overview
python -m AT qips tests/data -o /tmp/out.csv --jobs 2
streamlit run aesthetics_toolbox.py      # the app
```

## Layout

| Path | Role |
|---|---|
| `AT/*_qips.py`, `AT/resize_functions.py` | Numerical code, one module per QIP family. Written by the scientific authors. Not auto-formatted; keep diffs minimal. |
| `AT/registry.py` | The ordered table of all QIPs (key, CSV columns, UI group, help text, compute function). GUI and CLI are generated from it. |
| `AT/pipeline.py` | `ImageData` (cached image representations and shared intermediates), `QIPParams`, per-image computation, flags, pixel limit. |
| `AT/results.py` | Rounding (`custom_round`), CSV and parameter-file writing. |
| `AT/weights.py` | AlexNet conv1 weights, loaded without pickle, SHA-256 verified. |
| `AT/cli.py` | `aesthetics-toolbox` / `python -m AT`. |
| `AT/ui.py` | Streamlit helpers. The only `AT` module that may import streamlit. |
| `aesthetics_toolbox.py`, `pages/` | Streamlit entry point and pages. File names are part of the deployed URLs on Streamlit Community Cloud: do not rename. |
| `QIP_machine_script.py` | Edit-and-run batch script for HPC users; thin wrapper around the pipeline. |
| `tests/` | See `tests/README.md`. `tests/legacy/` is a frozen copy of the original numerics used as an oracle. |
| `tools/bench.py` | Benchmark. |
| `original_code/`, `supplemental_material/` | Third-party originals and paper supplements. Do not modify. |

## Conventions

- Python >= 3.10. Runtime dependencies: numpy, Pillow, scikit-image, scipy,
  statsmodels. Streamlit is optional (`[app]` extra). Do not add dependencies
  without asking.
- Importing `AT` (anything except `AT.ui`) must not import streamlit.
- Public function names and signatures in the numerical modules are stable API.
- Speeding up numerical code: profile first, keep the arithmetic the same, add
  an equivalence test against `tests/legacy/` on extra inputs, then run the
  golden master. Beware of discrete decisions (argmax, thresholds, binning)
  downstream of floating-point values.
- User-facing scientific wording, QIP documentation, references and the
  contributor list belong to the authors. Fix typos, do not rewrite.
- `requirements.txt` is what Streamlit Community Cloud installs; keep it in
  sync with `pyproject.toml`.
- Never set `PIL.Image.MAX_IMAGE_PIXELS` directly; the limit lives in
  `AT/pipeline.py` (`AT_MAX_IMAGE_PIXELS`).
- No `allow_pickle=True`, no bare `except:`, no `unsafe_allow_html` with
  anything that is not a static string (escape file names with `html.escape`).
- Commits: imperative English subject with a type prefix (`fix:`, `perf:`,
  `test:`, `docs:`, `chore:`, `security:`, `feat:`). Work on a branch, never on
  `main`.

## Model routing

Subagents in `.claude/agents/` encode who does what:

| Agent | Model | Use for |
|---|---|---|
| `qip-numerics` | Opus | Any change inside the numerical modules |
| `app-engineer` | Sonnet | Registry, pipeline, CLI, Streamlit pages, tests, CI, packaging |
| `docs-writer` | Haiku | Documentation, templates, typo sweeps |
| `reviewer` | Opus | Independent read-only review before a merge |

Skills: `/verify-qips`, `/bench`, `/add-qip`, `/release-check`.
