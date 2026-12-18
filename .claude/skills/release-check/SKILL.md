---
name: release-check
description: Pre-release checklist for the Aesthetics Toolbox, covering version, changelog, tests, results, security and the Streamlit Cloud entry points.
disable-model-invocation: true
---

Go through the list and report each item as OK or NOT OK with evidence. Do not
fix anything without asking.

1. `AT/__init__.py` `__version__` matches the top CHANGELOG entry and the
   version in `CITATION.cff`; the README does not mention another version.
2. `python -m pytest -q -n auto` passes. `ruff check .` passes.
3. `git diff <last-tag> -- tests/golden/` is empty, or every change is
   explained in the CHANGELOG under "Changed results".
4. `python tools/bench.py --repeat 3` shows no family more than 15 % slower
   than `docs/performance.md`.
5. `pip-audit -r requirements.txt` reports no known vulnerabilities.
6. `requirements.txt` and the dependencies in `pyproject.toml` agree.
7. `aesthetics_toolbox.py`, every file in `pages/` and `requirements.txt` still
   exist under their names (Streamlit Community Cloud depends on them), and
   `python -m pytest -q tests/test_app_smoke.py` passes.
8. No `.DS_Store`, credentials, result files or large binaries were added
   (`git diff --stat <last-tag>`).
