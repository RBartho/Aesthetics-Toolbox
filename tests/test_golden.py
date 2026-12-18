"""Golden-master test: the toolbox must keep producing the published numbers.

Reference values come from the unmodified upstream code. Raw results may
deviate by at most ``REL_TOL`` (room for a different order of floating-point
operations, nothing else).

``AT_GOLDEN_REL_TOL`` relaxes the tolerance, for runs with dependency versions
other than those the reference was made with (see ``constraints.txt``).
"""
import json
import os
from pathlib import Path

import pytest

from tests.qip_calls import IMAGE_FILES, PREPROCESSING_CALLS, QIP_CALLS, to_floats

REL_TOL = float(os.environ.get("AT_GOLDEN_REL_TOL", "1e-9"))
ABS_TOL = 1e-12
PREPROCESSING_REL_TOL = 1e-6

_REFERENCE = json.loads((Path(__file__).resolve().parent / "golden" / "reference.json").read_text())


def _check(section, calls, image, call_id, image_case, rel, abs_):
    expected = _REFERENCE[section][image][call_id]
    fn = calls[call_id]
    if "error" in expected:
        with pytest.raises(Exception):
            fn(image_case(image))
        return
    actual = to_floats(fn(image_case(image)))
    assert actual == pytest.approx(expected["values"], rel=rel, abs=abs_, nan_ok=True)


def test_reference_covers_every_call_and_image():
    assert sorted(_REFERENCE["qips"]) == IMAGE_FILES
    for image in IMAGE_FILES:
        assert sorted(_REFERENCE["qips"][image]) == sorted(QIP_CALLS)
        assert sorted(_REFERENCE["preprocessing"][image]) == sorted(PREPROCESSING_CALLS)


@pytest.mark.golden
@pytest.mark.parametrize("call_id", sorted(QIP_CALLS))
@pytest.mark.parametrize("image", IMAGE_FILES)
def test_qip_matches_reference(image, call_id, image_case):
    _check("qips", QIP_CALLS, image, call_id, image_case, REL_TOL, ABS_TOL)


@pytest.mark.golden
@pytest.mark.parametrize("call_id", sorted(PREPROCESSING_CALLS))
@pytest.mark.parametrize("image", IMAGE_FILES)
def test_preprocessing_matches_reference(image, call_id, image_case):
    _check("preprocessing", PREPROCESSING_CALLS, image, call_id, image_case, PREPROCESSING_REL_TOL, 1e-9)
