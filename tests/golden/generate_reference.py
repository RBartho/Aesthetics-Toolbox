"""Regenerate ``tests/golden/reference.json``.

The reference pins the numerical output of the toolbox. It was produced from
the unmodified upstream code (RBartho/Aesthetics-Toolbox, commit 05bc132).

Regenerate it ONLY when a change of results is intended and has been agreed
with the maintainers, never to make a failing test pass. See tests/README.md.

Run from the repository root:  python -m tests.golden.generate_reference
"""
import json
import platform
import sys
import warnings
from importlib.metadata import version
from pathlib import Path

from tests.qip_calls import IMAGE_FILES, PREPROCESSING_CALLS, QIP_CALLS, ImageCase, to_floats

OUT = Path(__file__).resolve().parent / "reference.json"


def run(calls, case):
    results = {}
    for call_id, fn in calls.items():
        try:
            results[call_id] = {"values": to_floats(fn(case))}
        except Exception as exc:  # the reference also records which calls fail
            results[call_id] = {"error": type(exc).__name__}
    return results


def main():
    warnings.simplefilter("ignore")
    reference = {
        "_environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            **{pkg: version(pkg) for pkg in ("numpy", "scipy", "scikit-image", "statsmodels", "Pillow")},
        },
        "qips": {},
        "preprocessing": {},
    }
    for name in IMAGE_FILES:
        print(name, file=sys.stderr)
        case = ImageCase(name)
        reference["qips"][name] = run(QIP_CALLS, case)
        reference["preprocessing"][name] = run(PREPROCESSING_CALLS, case)
    OUT.write_text(json.dumps(reference, indent=1, sort_keys=True) + "\n")
    print(f"wrote {OUT}", file=sys.stderr)


if __name__ == "__main__":
    main()
