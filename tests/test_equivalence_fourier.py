"""Equivalence of the vectorised Fourier code with the frozen original.

``rotavg`` reproduces the running mean of the original pixel loop in the same
order, so its result must be bit-identical. ``fourier_redies`` is compared
with a relative tolerance of 1e-9.
"""
import hashlib
import warnings

import numpy as np
import pytest

from AT import fourier_qips
from tests.legacy import fourier_qips as legacy_fourier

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


# --- rotavg on raw square arrays (fast: no 1024 px resizing) ----------------

@pytest.mark.parametrize("n", [1, 2, 3, 8, 9, 31, 64, 101, 128])
def test_rotavg_bit_identical(n):
    rng = np.random.default_rng(n)
    array = rng.random((n, n)) ** 4 * 1e9  # heavy-tailed like a power spectrum
    expected = legacy_fourier.rotavg(array)
    actual = fourier_qips.rotavg(array)
    assert actual.shape == expected.shape
    assert np.array_equal(actual, expected)


def test_rotavg_bit_identical_on_power_spectrum():
    img = make_gray((256, 256), "structured", 7).astype(float)
    power = np.abs(np.fft.fftshift(np.fft.fft2(img))) ** 2
    assert np.array_equal(fourier_qips.rotavg(power), legacy_fourier.rotavg(power))


# --- fourier_redies end to end -----------------------------------------------

# Every image is resized to 1024 px before rotavg, which takes the original
# loop about 3 s. The legacy rotavg result depends only on the image, so it is
# computed once per image and reused for all parameter sets.
_legacy_rotavg_cache = {}
_legacy_rotavg = legacy_fourier.rotavg


def _cached_legacy_rotavg(array):
    key = (array.shape, hashlib.sha1(np.ascontiguousarray(array).tobytes()).hexdigest())
    if key not in _legacy_rotavg_cache:
        _legacy_rotavg_cache[key] = _legacy_rotavg(array)
    return _legacy_rotavg_cache[key].copy()


IMAGES = {
    "noise_61x97": ((61, 97), "noise", 1),          # small, landscape, odd sides
    "structured_130x47": ((130, 47), "structured", 2),  # portrait, odd width
    "structured_200x200": ((200, 200), "structured", 3),  # square
    "noise_333x512": ((333, 512), "noise", 4),       # landscape, odd height
}

PARAMS = [
    dict(bin_size=1, cycles_min=10, cycles_max=256),
    dict(bin_size=2, cycles_min=10, cycles_max=256),
    dict(bin_size=4, cycles_min=20, cycles_max=200),
    dict(bin_size=16, cycles_min=5, cycles_max=400),
    dict(bin_size=2, cycles_min=1, cycles_max=1000),  # cycles_max beyond the spectrum
]


@pytest.mark.parametrize("image", sorted(IMAGES))
def test_fourier_redies_matches_legacy(image, monkeypatch):
    shape, kind, seed = IMAGES[image]
    img = make_gray(shape, kind, seed)
    monkeypatch.setattr(legacy_fourier, "rotavg", _cached_legacy_rotavg)
    for params in PARAMS:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            expected = legacy_fourier.fourier_redies(img, **params)
            actual = fourier_qips.fourier_redies(img, **params)
        assert len(actual) == 2
        assert list(actual) == pytest.approx(list(expected), rel=REL_TOL, abs=0, nan_ok=True), params
