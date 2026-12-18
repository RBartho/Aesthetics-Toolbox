"""Equivalence of the vectorised mirror symmetry with the frozen original.

Only the order of the floating-point summation differs from the original
loops, so results agree to a relative tolerance of 1e-9.
"""
import warnings

import numpy as np
import pytest

from AT import balance_qips
from tests.legacy import balance_qips as legacy_balance

REL_TOL = 1e-9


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
    ((4, 4), "noise", 1),            # smallest square with a defined result
    ((5, 7), "structured", 2),       # tiny, odd sides
    ((61, 97), "noise", 3),          # landscape, odd sides
    ((130, 47), "structured", 4),    # portrait
    ((128, 128), "structured", 5),   # even square: diagonal terms
    ((151, 151), "noise", 6),        # odd square: diagonal terms
    ((240, 320), "structured", 7),   # landscape, even sides
]


@pytest.mark.parametrize("shape,kind,seed", IMAGES)
def test_mirror_symmetry_matches_legacy(shape, kind, seed):
    img = make_gray(shape, kind, seed)
    expected = legacy_balance.Mirror_symmetry(img)
    actual = balance_qips.Mirror_symmetry(img)
    assert actual == pytest.approx(expected, rel=REL_TOL, abs=0)


@pytest.mark.parametrize("shape,kind,seed", IMAGES)
def test_diagonal_sum_matches_loop(shape, kind, seed):
    # The diagonal helper against a literal copy of the original double loop,
    # also on non-binary input (the products then are not just 0 or 1).
    side = min(shape)
    img = make_gray((side, side), kind, seed)
    for BW in (img <= img.mean(), img.astype(float) / 255):
        sym = 0
        n = 1
        for i in range(1, side):
            for j in range(n):
                sym += (BW[i, j] * BW[j, i]) * (1 + (j + 1) / n)
            n += 1
        assert balance_qips._diagonal_symmetry_sum(BW) == pytest.approx(sym, rel=REL_TOL, abs=0)


@pytest.mark.parametrize("shape", [(1, 5), (2, 5), (3, 8), (6, 2), (7, 3)])
def test_mirror_symmetry_degenerate_sizes_still_raise(shape):
    # The original divides by zero for images with fewer than 4 rows or columns.
    img = make_gray(shape, "noise", 0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with pytest.raises(ZeroDivisionError):
            legacy_balance.Mirror_symmetry(img)
        with pytest.raises(ZeroDivisionError):
            balance_qips.Mirror_symmetry(img)
