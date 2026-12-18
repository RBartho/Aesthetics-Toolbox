---
name: add-qip
description: Checklist for adding a new quantitative image property (QIP) to the toolbox, from the numerical function to the documentation page.
argument-hint: "[name of the property]"
disable-model-invocation: true
---

Add the QIP "$ARGUMENTS". Work through every step; ask the user for anything
scientific you do not know (definition, reference, default parameters).

1. **Numerics**: implement the function in the fitting `AT/*_qips.py` module
   (or a new module for a new family). Input: a NumPy array as provided by
   `ImageData` (`rgb`, `gray`, `lab`, `hsv`). Docstring with definition, input,
   output and a usage example.
2. **Registry**: add one entry to `AT/registry.py` (key, CSV column name(s), UI
   group, label, help text, compute function). Append it at the end of its
   group so existing CSV columns keep their order.
3. **Parameters**: if the QIP has parameters, add fields with defaults to
   `QIPParams` and let the page and the CLI expose them.
4. **Shared work**: if it reuses an expensive intermediate, add it as a cached
   property of `ImageData` instead of recomputing it.
5. **Tests**: add the call to `tests/qip_calls.py`. Then ask the user to
   regenerate the references (`python -m tests.golden.generate_reference`);
   this needs their approval and adds values, it must not change existing
   ones. Check with `git diff tests/golden/` that only new keys appeared.
6. **Documentation**: add the property to `pages/3_*QIP_Documentation.py` and
   its sources to `pages/4_*References.py`, in the authors' wording.
7. **CHANGELOG**: entry under "Added".
8. Run `/verify-qips` and `ruff check .`.
