"""Results must not depend on how a processor converts floats to integers."""

import numpy as np

from AT import edge_entropy_qips


def test_direction_bins_use_true_modular_arithmetic():
    # angle + orientation shift is negative for half of all pixel pairs; the
    # original relied on x86 wrap-around of float -> uint32 for those.
    angle = np.array([-24.0, -23.6, -3.2, -0.6, -0.4, 0.0, 0.4, 3.2, 23.4, 24.0])
    bins = edge_entropy_qips._direction_bins(angle, np.int64(0), 48, 24)
    assert bins.tolist() == [24, 24, 45, 47, 0, 0, 0, 3, 23, 24]
    assert bins.dtype == np.uint32
    shifted = edge_entropy_qips._direction_bins(angle, np.int64(5), 48, 24)  # shift of 10 bins
    assert shifted.tolist() == [34, 34, 7, 9, 10, 10, 10, 13, 33, 34]


def test_direction_bins_match_the_x86_formula_of_the_original():
    # x86 semantics of the original, written out with integers:
    # uint32 wrap-around of the cast, then uint32 wrap-around of the addition.
    rng = np.random.default_rng(3)
    angle = rng.uniform(-24, 24, 5000)
    for orientation in (0, 1, 7, 23):
        rounded = np.round(angle + orientation / 24.0 * 48).astype(np.int64)
        wrapped = ((rounded % 2**32) + 48) % 2**32 % 48
        actual = edge_entropy_qips._direction_bins(angle, np.int64(orientation), 48, 24)
        assert np.array_equal(actual, wrapped)
