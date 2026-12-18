"""The optimised AT/CNN_qips.py must reproduce the original implementation.

tests/legacy/CNN_qips.py is a frozen copy of the original code. Every public
function is compared on random images of different sizes and aspect ratios and
with several pooling sizes, at the same tolerance as the golden-master test.
"""

import platform

import numpy as np
import pytest

from AT import CNN_qips as new
from AT.weights import load_alexnet_conv1
from tests.legacy import CNN_qips as legacy

# Bit-level equivalence with the original implementation is defined on x86-64,
# the platform of the reference values: single-precision FFT rounding of the
# original differs between processor families.
# On other platforms the golden master (tests/test_golden.py) is the comparison.
pytestmark = pytest.mark.skipif(
    platform.machine().lower() not in ("x86_64", "amd64"),
    reason="equivalence with the original code is checked on x86-64 only",
)

RTOL = 1e-9
ATOL = 1e-12  # same pair as tests/test_golden.py; matters only for responses near zero
PATCHES = [1, 7, 8, 10, 12, 13, 20, 22]  # 10, 13, 20: patch borders hit float rounding

# (height, width): small, odd, portrait, landscape, larger than the 512x512 resize target
IMAGE_SHAPES = [(48, 64), (61, 97), (300, 200), (768, 1024)]


def _image(shape, seed):
    rng = np.random.default_rng(seed)
    return rng.integers(0, 256, size=shape + (3,), dtype=np.uint8)


def _close(actual, expected):
    np.testing.assert_allclose(actual, expected, rtol=RTOL, atol=ATOL, equal_nan=True)


@pytest.fixture(scope="module")
def weights():
    return load_alexnet_conv1()


@pytest.fixture(scope="module", params=IMAGE_SHAPES, ids=lambda s: f"{s[1]}x{s[0]}")
def conv_pair(request, weights):
    """(image, legacy conv2d output, new conv2d output) for one random image."""
    img = _image(request.param, seed=sum(request.param))
    return img, legacy.conv2d(img, *weights), new.conv2d(img, *weights)


def test_resize_and_add_ImageNet_mean():
    img = _image((61, 97), seed=1)[:, :, (2, 1, 0)].astype(np.float32)
    _close(new.resize_and_add_ImageNet_mean(img), legacy.resize_and_add_ImageNet_mean(img))


def test_conv2d(conv_pair):
    _, expected, actual = conv_pair
    assert actual.shape == expected.shape == (96, 126, 126)
    assert actual.dtype == expected.dtype
    _close(actual, expected)


@pytest.mark.parametrize("patches", PATCHES)
def test_max_pooling_and_qips(conv_pair, patches):
    _, resp_legacy, resp_new = conv_pair
    # same input: pooling itself must agree
    expected = legacy.max_pooling(resp_legacy, patches=patches)
    on_same_input = new.max_pooling(resp_legacy, patches=patches)
    assert isinstance(on_same_input, tuple) and len(on_same_input) == 2
    for a, e in zip(on_same_input, expected):
        assert a.shape == e.shape == (patches, patches, 96)
        _close(a, e)
    # whole pipeline: new conv2d + new pooling + QIPs
    actual = new.max_pooling(resp_new, patches=patches)
    for a, e in zip(actual, expected):
        _close(a, e)
    for kind in ("sparseness", "variability"):
        _close(new.CNN_Variance(actual[1], kind=kind), legacy.CNN_Variance(expected[1], kind=kind))
    ground_new = new.max_pooling(resp_new, patches=1)[1]
    ground_legacy = legacy.max_pooling(resp_legacy, patches=1)[1]
    _close(new.CNN_selfsimilarity(ground_new, actual[1]), legacy.CNN_selfsimilarity(ground_legacy, expected[1]))


@pytest.mark.parametrize("shape", [(5, 50, 37), (3, 23, 23)])
@pytest.mark.parametrize("patches", [1, 7, 8, 12, 22])
def test_max_pooling_non_square(shape, patches):
    resp = np.random.default_rng(patches).random(shape)
    for a, e in zip(new.max_pooling(resp, patches=patches), legacy.max_pooling(resp, patches=patches)):
        _close(a, e)


def test_get_differences():
    rng = np.random.default_rng(3)
    a, b = rng.random((17, 17, 96)), rng.random((17, 17, 96))
    _close(new.get_differences(a, b), legacy.get_differences(a, b))


def test_CNN_Variance_rejects_unknown_kind():
    with pytest.raises(ValueError):
        new.CNN_Variance(np.ones((2, 2, 3)), kind="other")


@pytest.mark.parametrize("shape", [(48, 64), (520, 240)], ids=["64x48", "240x520"])
def test_CNN_symmetry(weights, shape):
    img = _image(shape, seed=7)
    _close(new.CNN_symmetry(img, *weights), legacy.CNN_symmetry(img, *weights))


@pytest.mark.parametrize(
    "k_shape", [(1, 3, 3, 4), (5, 7, 3, 3), (100, 100, 3, 2)], ids=["direct-sum", "fft", "fft-unfolded"]
)
def test_conv2d_other_kernels(k_shape):
    """Other kernel sizes take the code paths AlexNet does not use: scipy's direct
    summation (1x3 kernel) and an FFT size that is not a multiple of the stride."""
    rng = np.random.default_rng(11)
    kernel = (rng.standard_normal(k_shape) * 0.05).astype(np.float32)
    bias = rng.standard_normal(k_shape[-1]).astype(np.float32)
    img = _image((61, 97), seed=5)
    expected = legacy.conv2d(img, kernel, bias)
    actual = new.conv2d(img, kernel, bias)
    assert actual.shape == expected.shape
    _close(actual, expected)
