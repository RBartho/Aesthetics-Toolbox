"""The catalogue of QIP calls that the golden-master test pins down.

Every entry maps a stable id to a function of an :class:`ImageCase`. The calls
mirror how the QIP Machine invokes the numerical code (same inputs, same
default parameters) and add a few non-default parameter variants.

The reference generator and the test both import this table, so a value in
``tests/golden/reference.json`` and the value compared against it are always
produced by the same call.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import numpy as np
from PIL import Image
from skimage import color

from AT import (
    CNN_qips,
    PHOG_qips,
    balance_qips,
    color_and_simple_qips,
    edge_entropy_qips,
    fourier_qips,
    fractal_dimension_qips,
    resize_functions,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = Path(__file__).resolve().parent / "data"
IMAGE_FILES = sorted(p.name for p in DATA_DIR.glob("*.png"))


def load_alexnet_conv1():
    """Return ``(kernel, bias)`` of the first AlexNet layer used by the CNN QIPs."""
    return np.load(
        open(REPO_ROOT / "AT" / "bvlc_alexnet_conv1.npy", "rb"),
        encoding="latin1",
        allow_pickle=True,
    )


@dataclass(frozen=True)
class ImageCase:
    """One test image in every representation the QIP Machine derives from it."""

    name: str

    @cached_property
    def pil(self):
        return Image.open(DATA_DIR / self.name)

    @cached_property
    def rgb(self):
        return np.asarray(self.pil.convert("RGB"))

    @cached_property
    def gray(self):
        return np.asarray(Image.open(DATA_DIR / self.name).convert("L"))

    @cached_property
    def lab(self):
        return color.rgb2lab(self.rgb)

    @cached_property
    def hsv(self):
        return color.rgb2hsv(self.rgb)

    @cached_property
    def weights(self):
        return load_alexnet_conv1()

    @cached_property
    def conv(self):
        kernel, bias = self.weights
        return CNN_qips.conv2d(self.rgb, kernel, bias)

    def pooled(self, patches):
        return CNN_qips.max_pooling(self.conv, patches=patches)[1]


def _summary(pil_img):
    """Shape and first two moments of a preprocessing result."""
    arr = np.asarray(pil_img)
    return [float(v) for v in arr.shape] + [float(arr.mean()), float(arr.std())]


QIP_CALLS = {
    # --- colour and simple properties -------------------------------------
    "mean_rgb": lambda c: color_and_simple_qips.mean_channels(c.rgb),
    "mean_lab": lambda c: color_and_simple_qips.mean_channels(c.lab),
    "mean_hsv": lambda c: color_and_simple_qips.mean_channels(c.hsv),
    "std_rgb": lambda c: color_and_simple_qips.std_channels(c.rgb),
    "std_lab": lambda c: color_and_simple_qips.std_channels(c.lab),
    "std_hsv": lambda c: color_and_simple_qips.std_channels(c.hsv),
    "circ_stats_hsv": lambda c: color_and_simple_qips.circ_stats(c.hsv),
    "color_entropy": lambda c: color_and_simple_qips.shannonentropy_channels(c.hsv[:, :, 0]),
    "lightness_entropy": lambda c: color_and_simple_qips.shannonentropy_channels(c.lab[:, :, 0]),
    "aspect_ratio": lambda c: color_and_simple_qips.aspect_ratio(c.rgb),
    "image_size_sum": lambda c: color_and_simple_qips.image_size(c.rgb, kind="sum"),
    "image_size_num_pixel": lambda c: color_and_simple_qips.image_size(c.rgb, kind="num_pixel"),
    "image_size_diagonal": lambda c: color_and_simple_qips.image_size(c.rgb, kind="diagonal"),
    "image_size_average": lambda c: color_and_simple_qips.image_size(c.rgb, kind="average"),
    "image_size_minimum": lambda c: color_and_simple_qips.image_size(c.rgb, kind="minimum"),
    "image_size_maximum": lambda c: color_and_simple_qips.image_size(c.rgb, kind="maximum"),
    # --- edge-orientation entropy and edge density ------------------------
    "eoe_first_second_edge_density": lambda c: (
        edge_entropy_qips.do_first_and_second_order_entropy_and_edge_density(c.gray)
    ),
    # --- CNN-based properties ---------------------------------------------
    "cnn_symmetry": lambda c: CNN_qips.CNN_symmetry(c.rgb, *c.weights),
    "cnn_sparseness_p22": lambda c: CNN_qips.CNN_Variance(c.pooled(22), kind="sparseness"),
    "cnn_variability_p12": lambda c: CNN_qips.CNN_Variance(c.pooled(12), kind="variability"),
    "cnn_sparseness_p10": lambda c: CNN_qips.CNN_Variance(c.pooled(10), kind="sparseness"),
    "cnn_variability_p7": lambda c: CNN_qips.CNN_Variance(c.pooled(7), kind="variability"),
    "cnn_selfsimilarity": lambda c: CNN_qips.CNN_selfsimilarity(c.pooled(1), c.pooled(8)),
    # --- Fourier spectrum -------------------------------------------------
    "fourier_redies_default": lambda c: fourier_qips.fourier_redies(
        c.gray, bin_size=2, cycles_min=10, cycles_max=256
    ),
    "fourier_redies_b4_20_200": lambda c: fourier_qips.fourier_redies(
        c.gray, bin_size=4, cycles_min=20, cycles_max=200
    ),
    "fourier_slope_spehar": lambda c: fourier_qips.fourier_slope_branka_Spehar_Isherwood(c.gray),
    "fourier_slope_mather": lambda c: fourier_qips.fourier_slope_mather(c.rgb),
    # --- symmetry and balance ---------------------------------------------
    "balance": lambda c: balance_qips.Balance(c.gray),
    "dcm": lambda c: balance_qips.DCM(c.gray),
    "mirror_symmetry": lambda c: balance_qips.Mirror_symmetry(c.gray),
    "homogeneity": lambda c: balance_qips.Homogeneity(c.gray),
    # --- fractal dimension ------------------------------------------------
    "fractal_2d": lambda c: fractal_dimension_qips.fractal_dimension_2d(c.gray),
    "fractal_3d": lambda c: fractal_dimension_qips.fractal_dimension_3d(c.gray),
    # --- PHOG: self-similarity, complexity, anisotropy --------------------
    "phog_default": lambda c: PHOG_qips.PHOGfromImage(
        c.rgb, section=2, bins=16, angle=360, levels=3, re=-1, sesfweight=[1, 1, 1]
    ),
    "phog_levels2_bins8_angle180": lambda c: PHOG_qips.PHOGfromImage(
        c.rgb, section=2, bins=8, angle=180, levels=2, re=-1, sesfweight=[1, 1, 1]
    ),
    "phog_resize_100000_weights_123": lambda c: PHOG_qips.PHOGfromImage(
        c.rgb, section=2, bins=16, angle=360, levels=3, re=100000, sesfweight=[1, 2, 3]
    ),
}

# Image preprocessing (page "Image preprocessing"). Results are images, so the
# reference stores shape, mean and standard deviation.
PREPROCESSING_CALLS = {
    "resize_longer_side_300": lambda c: _summary(
        resize_functions.resize_using_longer_side_kepp_aspect_ratio(c.pil.convert("RGB"), 300)
    ),
    "resize_shorter_side_200": lambda c: _summary(
        resize_functions.resize_using_shorter_side_kepp_aspect_ratio(c.pil.convert("RGB"), 200)
    ),
    "resize_width_256": lambda c: _summary(
        resize_functions.resize_width_keep_aspect_ratio(c.pil.convert("RGB"), width=256)
    ),
    "resize_height_256": lambda c: _summary(
        resize_functions.resize_height_keep_aspect_ratio(c.pil.convert("RGB"), height=256)
    ),
    "resize_to_resolution_320x200": lambda c: _summary(
        resize_functions.resize_to_resolution(c.pil.convert("RGB"), width=320, height=200)
    ),
    "resize_to_num_pixels_50000": lambda c: _summary(
        resize_functions.resize_to_number_of_pixels_keep_aspect_ratio(c.pil.convert("RGB"), num_pixels=50000)
    ),
    "resize_to_fit_display_800x600": lambda c: _summary(
        resize_functions.resize_to_fit_display(c.pil.convert("RGB"), disp_width=800, disp_height=600)
    ),
    "center_crop": lambda c: _summary(resize_functions.center_crop(c.pil.convert("RGB"))),
    "center_crop_power_of_two": lambda c: _summary(
        resize_functions.center_crop_to_square_power_of_two(c.pil.convert("RGB"))
    ),
    "resize_to_image_size_500": lambda c: _summary(
        resize_functions.resize_to_image_size(c.pil.convert("RGB"), des_img_size=500)
    ),
    "pad_and_resize_square_256": lambda c: _summary(
        resize_functions.padding_and_resizing_to_square_X_pixel(c.pil.convert("RGB"), resize_to=256)
    ),
    "rotate_lab_90": lambda c: _summary(
        resize_functions.rotate_image_in_LAB_colorspace(c.pil.convert("RGB"), 90)
    ),
}


def to_floats(value):
    """Flatten a QIP result (scalar, tuple, array) to a list of Python floats."""
    return [float(v) for v in np.ravel(np.asarray(value, dtype=float))]
