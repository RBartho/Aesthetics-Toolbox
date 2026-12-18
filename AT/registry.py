"""The one table of all QIPs.

Each :class:`QIPSpec` describes a selectable QIP: the key used to select it, the
CSV column(s) it produces, where and how the QIP Machine shows it, and the
function that pulls its value(s) out of an :class:`~AT.pipeline.ImageData`.

The order of :data:`QIPS` is the order of the QIP Machine's checkboxes and of
the CSV columns. The web interface, the command line and the HPC script are all
driven by this table, so adding a QIP means adding one entry here.

Entries with ``visible=False`` are not shown as checkboxes. They exist for the
batch tools: the legacy HPC script offered all three Fourier slope methods as
separate columns at once.

This module imports no Streamlit and, at runtime, not even the pipeline: the
``compute`` functions only call methods of the image object they are given.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from AT import balance_qips, color_and_simple_qips, fractal_dimension_qips

if TYPE_CHECKING:
    from AT.pipeline import ImageData, QIPParams

ComputeFn = Callable[["ImageData", "QIPParams"], tuple]
UpscaleFn = Callable[["QIPParams"], "str | None"]


def _never(params: QIPParams) -> None:
    return None


def _family(name: str) -> UpscaleFn:
    def family(params: QIPParams) -> str:
        return name

    return family


def _fourier_if_redies(params: QIPParams) -> str | None:
    return "Fourier" if params.slope_method == "Redies" else None


@dataclass(frozen=True)
class QIPSpec:
    """Definition of one selectable QIP."""

    key: str  #: selection key (stable; used by the CLI, the script and the web interface)
    columns: tuple[str, ...]  #: CSV column name(s), one per value returned by ``compute``
    compute: ComputeFn  #: ``compute(image, params)`` returns one raw value per column
    label: str = ""  #: checkbox label
    help: str = ""  #: checkbox help text
    ui_column: int = 0  #: which of the five checkbox columns shows it
    group: str = ""  #: heading in the checkbox column
    subheading: str | None = None  #: bold sub-heading below the group heading
    upscale_family: UpscaleFn = _never  #: which upscaling check applies ("EOE", "PHOG", "CNN", "Fourier" or None)
    visible: bool = True  #: shown in the QIP Machine and included in "all QIPs"


def _spec(key: str, columns: str | tuple[str, ...], compute: ComputeFn, **kwargs: Any) -> QIPSpec:
    if isinstance(columns, str):
        columns = (columns,)
    return QIPSpec(key=key, columns=columns, compute=compute, **kwargs)


# ---- compute functions -------------------------------------------------------
def _image_size(img, p):
    return (color_and_simple_qips.image_size(img.rgb, kind=p.image_size_kind),)


def _aspect_ratio(img, p):
    return (color_and_simple_qips.aspect_ratio(img.rgb),)


def _rms_contrast(img, p):
    return (color_and_simple_qips.std_channels(img.lab)[0],)


def _lightness_entropy(img, p):
    return (color_and_simple_qips.shannonentropy_channels(img.lab[:, :, 0]),)


def _complexity(img, p):
    return (img.phog(p)[1],)


def _edge_density(img, p):
    return (img.edge_entropy()[2],)


def _means(representation: str) -> ComputeFn:
    def compute(img, p):
        return tuple(color_and_simple_qips.mean_channels(getattr(img, representation)))

    return compute


def _stds(representation: str) -> ComputeFn:
    def compute(img, p):
        return tuple(color_and_simple_qips.std_channels(getattr(img, representation)))

    return compute


def _means_hsv(img, p):
    # circular statistic for the hue channel, plain statistics for S and V
    circ_mean, _ = color_and_simple_qips.circ_stats(img.hsv)
    plain = color_and_simple_qips.mean_channels(img.hsv)
    return (circ_mean, plain[1], plain[2])


def _std_hsv(img, p):
    _, circ_std = color_and_simple_qips.circ_stats(img.hsv)
    plain = color_and_simple_qips.std_channels(img.hsv)
    return (circ_std, plain[1], plain[2])


def _color_entropy(img, p):
    return (img.hue_entropy,)


def _mirror_symmetry(img, p):
    return (balance_qips.Mirror_symmetry(img.gray),)


def _balance(img, p):
    return (balance_qips.Balance(img.gray),)


def _dcm(img, p):
    return tuple(balance_qips.DCM(img.gray))


def _cnn_symmetry(index: int) -> ComputeFn:
    def compute(img, p):
        return (img.cnn_symmetry()[index],)

    return compute


def _slope(img, p):
    return (_slope_by_method(img, p, p.slope_method),)


def _slope_by_method(img, p, method: str):
    from AT import fourier_qips

    if method == "Redies":
        return img.fourier_redies(p.bin_size, p.cycles_min, p.cycles_max)[1]
    if method == "Spehar":
        return img.cached("slope_spehar", lambda: fourier_qips.fourier_slope_branka_Spehar_Isherwood(img.gray))
    if method == "Mather":
        return img.cached("slope_mather", lambda: fourier_qips.fourier_slope_mather(img.rgb))
    raise ValueError(f"Unknown Fourier slope method: {method}")


def _slope_variant(method: str) -> ComputeFn:
    def compute(img, p):
        return (_slope_by_method(img, p, method),)

    return compute


def _sigma(img, p):
    # Sigma always uses the Redies defaults, whatever the slope parameters are.
    return (img.fourier_redies(2, 10, 256)[0],)


def _fractal_2d(img, p):
    return (fractal_dimension_qips.fractal_dimension_2d(img.gray),)


def _fractal_3d(img, p):
    return (fractal_dimension_qips.fractal_dimension_3d(img.gray),)


def _phog_self_similarity(img, p):
    return (img.phog(p)[0],)


def _cnn_self_similarity(img, p):
    from AT import CNN_qips

    return (CNN_qips.CNN_selfsimilarity(img.pooled(1), img.pooled(8)),)


def _homogeneity(img, p):
    return (balance_qips.Homogeneity(img.gray),)


def _anisotropy(img, p):
    return (img.phog(p)[2],)


def _eoe(index: int) -> ComputeFn:
    def compute(img, p):
        return (img.edge_entropy()[index],)

    return compute


def _cnn_variance(kind: str, attribute: str) -> ComputeFn:
    def compute(img, p):
        from AT import CNN_qips

        return (CNN_qips.CNN_Variance(img.pooled(getattr(p, attribute)), kind=kind),)

    return compute


_G_DIMENSIONS = "Image dimensions"
_G_LIGHTNESS = "Lightness & Complexity & Contrast"
_G_COLOR = "Color"
_G_SYMMETRY = "Symmetry & Balance"
_G_SCALE = "Scale invariance & Self-similarity"
_G_FEATURE = "Feature distribution & Entropy"

#: All QIPs in the order of the QIP Machine's checkboxes and the CSV columns.
QIPS: tuple[QIPSpec, ...] = (
    # --- column 0 ---
    _spec(
        "Image size (pixels)",
        "Image size (pixels)",
        _image_size,
        label="Image size",
        help="Image size = width + height",
        ui_column=0,
        group=_G_DIMENSIONS,
    ),
    _spec(
        "Aspect ratio",
        "Aspect ratio",
        _aspect_ratio,
        label="Aspect ratio",
        help="Aspect ratio = width / height",
        ui_column=0,
        group=_G_DIMENSIONS,
    ),
    _spec(
        "RMS contrast",
        "RMS contrast",
        _rms_contrast,
        label="RMS contrast",
        help="RMS contrast = standard deviation of the Lightness channel (Lab)",
        ui_column=0,
        group=_G_LIGHTNESS,
    ),
    _spec(
        "Lightness entropy",
        "Lightness entropy",
        _lightness_entropy,
        label="Lightness entropy",
        help="Lightness entropy = Shannon entropy of the Lightness channel (Lab)",
        ui_column=0,
        group=_G_LIGHTNESS,
    ),
    _spec(
        "Complexity",
        "Complexity",
        _complexity,
        label="Complexity",
        help="Complexity = mean of gradient strengths across the image (HOG method)",
        ui_column=0,
        group=_G_LIGHTNESS,
        upscale_family=_family("PHOG"),
    ),
    _spec(
        "Edge density",
        "Edge density",
        _edge_density,
        label="Edge density",
        help="Edge density = density of edges in the image (Gabor filters)",
        ui_column=0,
        group=_G_LIGHTNESS,
        upscale_family=_family("EOE"),
    ),
    # --- column 1 ---
    _spec(
        "means RGB",
        ("mean R channel", "mean G channel", "mean B channel (RGB)"),
        _means("rgb"),
        label="RGB",
        help="Arithmetic mean for each color channel (RGB)",
        ui_column=1,
        group=_G_COLOR,
        subheading="Channel mean",
    ),
    _spec(
        "means Lab",
        ("mean L channel", "mean a channel", "mean b channel (Lab)"),
        _means("lab"),
        label="Lab",
        help="Arithmetic mean for each channel (Lab)",
        ui_column=1,
        group=_G_COLOR,
        subheading="Channel mean",
    ),
    _spec(
        "means HSV",
        ("mean H channel", "mean S channel", "mean V channel"),
        _means_hsv,
        label="HSV",
        help="Arithmetic mean for S and V channel. Circular mean for H channel.",
        ui_column=1,
        group=_G_COLOR,
        subheading="Channel mean",
    ),
    _spec(
        "std RGB",
        ("std R channel", "std G channel", "std B channel"),
        _stds("rgb"),
        label="RGB",
        help="Standard deviation for each color channel (RGB)",
        ui_column=1,
        group=_G_COLOR,
        subheading="Channel standard deviation",
    ),
    _spec(
        "std Lab",
        ("std L channel", "std a channel", "std b channel (Lab)"),
        _stds("lab"),
        label="Lab",
        help="Standard deviation for each channel (Lab)",
        ui_column=1,
        group=_G_COLOR,
        subheading="Channel standard deviation",
    ),
    _spec(
        "std HSV",
        ("std H channel", "std S channel", "std V channel"),
        _std_hsv,
        label="HSV",
        help="Standard deviation for S and V channel. Circular standard deviation for H channel",
        ui_column=1,
        group=_G_COLOR,
        subheading="Channel standard deviation",
    ),
    _spec(
        "Color entropy",
        "Color entropy",
        _color_entropy,
        label="Color entropy",
        help="Color entropy = Shannon entropy of the Hue channel (HSV)",
        ui_column=1,
        group=_G_COLOR,
        subheading="Channel entropy",
    ),
    # --- column 2 ---
    _spec(
        "Mirror symmetry",
        "Mirror symmetry",
        _mirror_symmetry,
        label="Mirror symmetry",
        help="Left-right symmetry along the vertical image axis",
        ui_column=2,
        group=_G_SYMMETRY,
        subheading="Pixel-based",
    ),
    _spec(
        "Balance",
        "Balance",
        _balance,
        label="Balance",
        help="Average symmetry of the vertical, horizontal and diagonal image axes",
        ui_column=2,
        group=_G_SYMMETRY,
        subheading="Pixel-based",
    ),
    _spec(
        "DCM",
        ("DCM distance", "DCM x position", "DCM y position"),
        _dcm,
        label="DCM",
        help="DCM = **D**eviation of the **C**enter of **M**ass from the image center",
        ui_column=2,
        group=_G_SYMMETRY,
        subheading="Pixel-based",
    ),
    _spec(
        "left-right",
        "CNN symmetry left-right",
        _cnn_symmetry(0),
        label="left-right",
        help="Left-right (vertical) symmetry of CNN layer feature maps",
        ui_column=2,
        group=_G_SYMMETRY,
        subheading="CNN feature-based symmetry",
        upscale_family=_family("CNN"),
    ),
    _spec(
        "up-down",
        "CNN symmetry up-down",
        _cnn_symmetry(1),
        label="up-down",
        help="Up-down (horizontal) symmetry of CNN layer feature maps.",
        ui_column=2,
        group=_G_SYMMETRY,
        subheading="CNN feature-based symmetry",
        upscale_family=_family("CNN"),
    ),
    _spec(
        "left-right & up-down",
        "CNN symmetry left-right & up-down",
        _cnn_symmetry(2),
        label="left-right & up-down",
        help="CNN symmetry between the original image and a left-right & up-down flipped image based on "
        "CNN-layer feature maps.",
        ui_column=2,
        group=_G_SYMMETRY,
        subheading="CNN feature-based symmetry",
        upscale_family=_family("CNN"),
    ),
    # --- column 3 ---
    _spec(
        "Slope",
        "Fourier slope",
        _slope,
        label="Slope",
        help="Slope of straight line fitted to log-log plot of Fourier power vs. spatial frequency",
        ui_column=3,
        group=_G_SCALE,
        subheading="Fourier spectrum",
        upscale_family=_fourier_if_redies,
    ),
    _spec(
        "Slope Redies",
        "Slope Redies",
        _slope_variant("Redies"),
        ui_column=3,
        group=_G_SCALE,
        upscale_family=_family("Fourier"),
        visible=False,
    ),
    _spec("Slope Spehar", "Slope Spehar", _slope_variant("Spehar"), ui_column=3, group=_G_SCALE, visible=False),
    _spec("Slope Mather", "Slope Mather", _slope_variant("Mather"), ui_column=3, group=_G_SCALE, visible=False),
    _spec(
        "Sigma",
        "Fourier sigma",
        _sigma,
        label="Sigma",
        help="Deviation of Fourier spectral power curve from a straight line in log-log plot",
        ui_column=3,
        group=_G_SCALE,
        subheading="Fourier spectrum",
        upscale_family=_family("Fourier"),
    ),
    _spec(
        "2-dimensional",
        "2D Fractal dimension",
        _fractal_2d,
        label="2-dimensional",
        help="2d fractal dimension: two spatial axes for binarized image",
        ui_column=3,
        group=_G_SCALE,
        subheading="Fractal dimension",
    ),
    _spec(
        "3-dimensional",
        "3D Fractal dimension",
        _fractal_3d,
        label="3-dimensional",
        help="3d fractal dimension: two spatial axes and a pixel intensity axis",
        ui_column=3,
        group=_G_SCALE,
        subheading="Fractal dimension",
    ),
    _spec(
        "PHOG-based",
        "Self-similarity (PHOG)",
        _phog_self_similarity,
        label="PHOG-based",
        help="Self-similarity based on pyramid of histograms of oriented gradients (PHOG)",
        ui_column=3,
        group=_G_SCALE,
        subheading="Self-similarity",
        upscale_family=_family("PHOG"),
    ),
    _spec(
        "CNN-based",
        "Self-similarity (CNN)",
        _cnn_self_similarity,
        label="CNN-based",
        help="Self-similarity based on low-level features of a convolutional neural network (CNN)",
        ui_column=3,
        group=_G_SCALE,
        subheading="Self-similarity",
        upscale_family=_family("CNN"),
    ),
    # --- column 4 ---
    _spec(
        "Homogeneity",
        "Homogeneity",
        _homogeneity,
        label="Homogeneity",
        help="Relative Shannon entropy of black pixel frequency in binary image",
        ui_column=4,
        group=_G_FEATURE,
    ),
    _spec(
        "Anisotropy",
        "Anisotropy",
        _anisotropy,
        label="Anisotropy",
        help="Variance in the gradient strength across orientations (HOG method)",
        ui_column=4,
        group=_G_FEATURE,
        upscale_family=_family("PHOG"),
    ),
    _spec(
        "1st-order",
        "1st-order EOE",
        _eoe(0),
        label="1st-order EOE",
        help="1st-order Shannon entropy of the histogram of edge orientations across an image",
        ui_column=4,
        group=_G_FEATURE,
        subheading="Edge-orientation entropy (EOE)",
        upscale_family=_family("EOE"),
    ),
    _spec(
        "2nd-order",
        "2nd-order EOE",
        _eoe(1),
        label="2nd-order EOE",
        help="2nd-order Shannon entropy based on pairwise statistics of edge orientations across an image",
        ui_column=4,
        group=_G_FEATURE,
        subheading="Edge-orientation entropy (EOE)",
        upscale_family=_family("EOE"),
    ),
    _spec(
        "Sparseness",
        "Sparseness",
        _cnn_variance("sparseness", "sparseness_partitions"),
        label="Sparseness",
        help="Total variance (Pa[n]) over all low-level CNN filter entries of all n \u2715 n subregions of an image",
        ui_column=4,
        group=_G_FEATURE,
        subheading="CNN feature variance",
        upscale_family=_family("CNN"),
    ),
    _spec(
        "Variability",
        "Variability",
        _cnn_variance("variability", "variability_partitions"),
        label="Variability",
        help="Median over the variance of entries for each CNN filter for all n \u2715 n subregions of an image "
        "(Pf[n])",
        ui_column=4,
        group=_G_FEATURE,
        subheading="CNN feature variance",
        upscale_family=_family("CNN"),
    ),
)

#: Keys of older scripts that map to a current key.
KEY_ALIASES: dict[str, str] = {"Luminance entropy": "Lightness entropy"}

_BY_KEY: dict[str, QIPSpec] = {spec.key: spec for spec in QIPS}


def canonical_key(key: str) -> str:
    """Resolve a legacy alias (such as ``"Luminance entropy"``) and validate the key."""
    key = KEY_ALIASES.get(key, key)
    if key not in _BY_KEY:
        raise KeyError(f"Unknown QIP key: {key!r}. Run `python -m AT list-qips` to see the valid keys.")
    return key


def get(key: str) -> QIPSpec:
    """The registry entry for a selection key (aliases accepted)."""
    return _BY_KEY[canonical_key(key)]


def visible_qips() -> tuple[QIPSpec, ...]:
    """The QIPs of the QIP Machine, in checkbox order."""
    return tuple(spec for spec in QIPS if spec.visible)


def all_keys() -> list[str]:
    """Keys selected by "Calculate all QIPs" (the visible QIPs)."""
    return [spec.key for spec in visible_qips()]


def columns_for(keys: list[str] | tuple[str, ...]) -> list[str]:
    """CSV column names (without ``img_file`` and the flags) for a selection, in registry order."""
    wanted = {canonical_key(k) for k in keys}
    return [column for spec in QIPS if spec.key in wanted for column in spec.columns]
