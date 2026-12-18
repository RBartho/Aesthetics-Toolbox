"""Equivalence of the optimised edge-orientation-entropy module with the frozen original.

The legacy pipeline runs once per image; its intermediate results (filter
responses, count histograms, entropy map) are recorded and compared exactly
with the new implementation, the final QIPs with rel 1e-9.
"""

import platform

import numpy as np
import pytest

from AT import edge_entropy_qips as new
from tests.legacy import edge_entropy_qips as legacy

# Bit-level equivalence with the original implementation is defined on x86-64,
# the platform of the reference values: the original casts negative floats to uint32, which is only well defined on x86.
# On other platforms the golden master (tests/test_golden.py) is the comparison.
pytestmark = pytest.mark.skipif(
    platform.machine().lower() not in ("x86_64", "amd64"),
    reason="equivalence with the original code is checked on x86-64 only",
)

REL_TOL = 1e-9


def _one_over_f(h, w, seed):
    rng = np.random.default_rng(seed)
    f = np.hypot(np.fft.fftfreq(h)[:, None], np.fft.fftfreq(w)[None, :])
    f[0, 0] = 1.0
    x = np.real(np.fft.ifft2((rng.standard_normal((h, w)) + 1j * rng.standard_normal((h, w))) / f))
    return ((x - x.min()) / (x.max() - x.min()) * 255).astype(np.uint8)


def _images():
    rng = np.random.default_rng(1234)
    yy, xx = np.mgrid[0:256, 0:256]
    ry, rx = np.mgrid[0:400, 0:300]
    return {
        # smaller than 300x400: edge_resize upsamples
        "noise_150x200": rng.integers(0, 256, (150, 200), dtype=np.uint8),
        "one_over_f_480x640": _one_over_f(480, 640, seed=7),
        # strong regular structure: many equal responses, ties at the cutoff
        "checkerboard_256x256": (((xx // 16) + (yy // 16)) % 2 * 255).astype(np.uint8),
        "rings_400x300": (127 + 120 * np.sin(np.hypot(ry - 200, rx - 150) / 5)).astype(np.uint8),
        # nearly flat, extreme aspect ratio
        "nearly_flat_120x500": (128 + rng.integers(-1, 2, (120, 500))).astype(np.uint8),
    }


IMAGES = _images()


def _run_legacy(img, monkeypatch):
    """Run the legacy main function once and record its intermediate results."""
    rec = {}
    orig_fb, orig_count, orig_stats = legacy.run_filterbank, legacy.do_counting, legacy.do_statistics

    def run_filterbank(flt_raw, img_f, *a, **k):
        rec["flt_raw"], rec["img"] = flt_raw.copy(), img_f.copy()
        rec["resp_bin"], rec["resp_val"] = (x.copy() for x in orig_fb(flt_raw, img_f, *a, **k))
        return rec["resp_bin"].copy(), rec["resp_val"].copy()

    def do_counting(resp_val, resp_bin, *a, **k):
        counts, resp_val_cut = orig_count(resp_val, resp_bin, *a, **k)
        rec["counts"], rec["resp_val_cut"] = counts.copy(), resp_val_cut.copy()
        return counts, resp_val_cut

    def do_statistics(counts, *a, **k):
        rec["shannon_nan"] = orig_stats(counts, *a, **k)
        return rec["shannon_nan"].copy()

    with monkeypatch.context() as m:
        m.setattr(legacy, "run_filterbank", run_filterbank)
        m.setattr(legacy, "do_counting", do_counting)
        m.setattr(legacy, "do_statistics", do_statistics)
        rec["result"] = legacy.do_first_and_second_order_entropy_and_edge_density(img)
    return rec


@pytest.fixture(scope="module")
def legacy_runs():
    mp = pytest.MonkeyPatch()
    try:
        yield {name: _run_legacy(img, mp) for name, img in IMAGES.items()}
    finally:
        mp.undo()


@pytest.mark.parametrize("name", sorted(IMAGES))
def test_final_qips_match_legacy(name, legacy_runs):
    expected = legacy_runs[name]["result"]
    actual = new.do_first_and_second_order_entropy_and_edge_density(IMAGES[name])
    assert len(actual) == 3
    assert [float(x) for x in actual] == pytest.approx([float(x) for x in expected], rel=REL_TOL, nan_ok=True)


@pytest.mark.parametrize("name", sorted(IMAGES))
def test_intermediates_are_identical(name, legacy_runs):
    rec = legacy_runs[name]
    assert np.array_equal(new.create_filterbank(), rec["flt_raw"])
    assert np.array_equal(new.edge_resize(IMAGES[name]), rec["img"])

    resp_bin, resp_val = new.run_filterbank(rec["flt_raw"], rec["img"])
    assert np.array_equal(resp_bin, rec["resp_bin"])
    assert np.array_equal(resp_val, rec["resp_val"])

    resp_val_in = rec["resp_val"].copy()
    counts, resp_val_cut = new.do_counting(resp_val_in, rec["resp_bin"])
    assert resp_val_cut is resp_val_in  # modified in place, as before
    assert np.array_equal(resp_val_cut, rec["resp_val_cut"])
    assert counts.shape == rec["counts"].shape
    assert np.array_equal(counts, rec["counts"])  # bit-identical histogram

    shannon_nan = new.do_statistics(rec["counts"])
    assert np.array_equal(shannon_nan, rec["shannon_nan"], equal_nan=True)


def test_counting_with_non_integer_direction_shift(legacy_runs):
    """CIRC_BINS=36: the orientation shift o/24*36 is not an integer for odd o,
    which exercises the per-orientation table path of do_counting."""
    rec = legacy_runs["rings_400x300"]
    expected, _ = legacy.do_counting(rec["resp_val"].copy(), rec["resp_bin"], CIRC_BINS=36)
    actual, _ = new.do_counting(rec["resp_val"].copy(), rec["resp_bin"], CIRC_BINS=36)
    assert np.array_equal(actual, expected)


def test_run_filterbank_without_symmetric_pairs():
    """A bank without exactly negated filter pairs must still be convolved filter by filter."""
    rng = np.random.default_rng(5)
    img = rng.random((40, 50)) * 255
    flt = np.round(rng.standard_normal((6, 7, 7)), 4)
    for got, want in zip(new.run_filterbank(flt, img), legacy.run_filterbank(flt, img)):
        assert np.array_equal(got, want)


def test_entropy_statistics_edge_cases():
    """do_statistics on hand-made histograms: empty bins, single entries, exact sums of 1."""
    rng = np.random.default_rng(9)
    counts = np.zeros((500, 48, 24))
    counts[:50] = rng.random((50, 48, 24)) * (rng.random((50, 48, 24)) > 0.6)
    counts[50:60, :, 3] = 2.0  # one positive entry per bin
    counts[60:70] = 1.0 / 24  # counts_sum just above 1 → considered
    counts[70:80, :, :2] = 0.5  # counts_sum == 1 + 1e-5
    assert np.array_equal(new.do_statistics(counts), legacy.do_statistics(counts), equal_nan=True)
