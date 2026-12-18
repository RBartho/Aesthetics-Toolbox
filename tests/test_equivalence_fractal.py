"""Equivalence of the vectorised box counting with the frozen original.

Box counts are integers and are computed exactly, and the final fit gets the
same inputs as before, so the results must be bit-identical.
"""
import warnings

import numpy as np
import PIL.Image  # noqa: F401  (the legacy module uses PIL.Image without importing it)
import pytest

from AT import fractal_dimension_qips
from tests.legacy import fractal_dimension_qips as legacy_fractal


def make_gray(shape, kind, seed):
    """Seeded test image: 'noise' (uniform uint8) or 'structured' (gradient, waves, a disc)."""
    rng = np.random.default_rng(seed)
    if kind == "noise":
        return rng.integers(0, 256, shape, dtype=np.uint8)
    y, x = np.mgrid[0:shape[0], 0:shape[1]]
    img = 60 + 0.3 * x + 0.2 * y + 40 * np.sin(x / 3.7) * np.cos(y / 5.3)
    disc = (x - shape[1] / 3) ** 2 + (y - shape[0] / 2) ** 2 < (min(shape) / 4) ** 2
    img[disc] = 230
    img += rng.normal(0, 5, shape)
    return np.clip(img, 0, 255).astype(np.uint8)


IMAGES = [
    ((9, 13), "noise", 1),           # too small for the 2D fit: must fail the same way
    ((61, 97), "structured", 2),     # small landscape, odd sides
    ((97, 61), "noise", 3),          # small portrait, odd sides
    ((128, 128), "structured", 4),   # power-of-two square
    ((130, 47), "structured", 5),    # narrow portrait
    ((301, 300), "noise", 6),        # odd height
    ((480, 640), "structured", 7),   # landscape
    ((600, 1024), "noise", 8),
]


def _outcome(fn, img):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return fn(img)
        except Exception as exc:  # compare failures by type
            return type(exc)


@pytest.mark.parametrize("name", ["fractal_dimension_2d", "fractal_dimension_3d"])
@pytest.mark.parametrize("shape,kind,seed", IMAGES)
def test_fractal_dimension_bit_identical(name, shape, kind, seed):
    img = make_gray(shape, kind, seed)
    expected = _outcome(getattr(legacy_fractal, name), img)
    actual = _outcome(getattr(fractal_dimension_qips, name), img)
    assert repr(actual) == repr(expected)  # exact float (or same exception type)


@pytest.mark.parametrize("side", [1, 2, 3, 4, 5, 8, 16])
def test_fractal_dimension_3d_tiny_images(side):
    # Few or no boxes fit: the count (and possible failure) must not change.
    img = make_gray((side, side + 1), "noise", side)
    assert repr(_outcome(fractal_dimension_qips.fractal_dimension_3d, img)) == repr(
        _outcome(legacy_fractal.fractal_dimension_3d, img)
    )
