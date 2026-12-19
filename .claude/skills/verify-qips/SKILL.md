---
name: verify-qips
description: Run the golden-master and equivalence tests that pin the toolbox's numerical results, and explain any deviation. Use after touching anything under AT/ or before a merge.
argument-hint: "[qip-family]"
allowed-tools: Bash(python -m pytest *)
---

Verify that the numerical results are unchanged.

1. If an argument was given, run `python -m pytest -q -k "$ARGUMENTS"`.
   Otherwise run `python -m pytest -q -n auto`.
2. For every failure report the image, the call id from `tests/qip_calls.py`,
   expected and actual value and the relative deviation.
3. Classify each deviation:
   - around 1e-12 to 1e-10: a different order of floating-point operations;
     still a failure, find the reordering.
   - larger: a discrete decision flipped or the algorithm changed.
4. Find the cause in the diff (`git diff main -- AT/`). Fix the code.

Never edit `tests/golden/reference.json` or
`tests/golden/gui_rows_all_qips.json` to get a pass. If the change of results
is intended, stop and say so: regenerating the reference is a maintainer
decision (see `tests/README.md`).
