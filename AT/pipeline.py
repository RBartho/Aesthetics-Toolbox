"""Compute the selected QIPs for one image.

This module is the single place that knows how an image is opened, which
representations are derived from it, and how selected QIPs become CSV cells.
The Streamlit page, the command line and the HPC script all call it, so they
cannot drift apart. It does not import Streamlit.

Typical use::

    from AT.pipeline import ImageData, QIPParams, compute_row

    image = ImageData.open("picture.png")
    cells = compute_row(image, ["Aspect ratio", "means RGB"], QIPParams())

What is not computed twice
--------------------------
:class:`ImageData` caches every representation (RGB, gray, Lab, HSV) and every
shared intermediate result: the CNN convolution response, the pooled maps per
partition count, the three CNN symmetries, the edge-entropy triple, the PHOG
triple and the Fourier (sigma, slope) pair per parameter set.
"""

from __future__ import annotations

import math
import os
import threading
import warnings
from collections.abc import Callable, Hashable, Iterable, Sequence
from dataclasses import dataclass
from functools import cached_property
from typing import IO, Any, Union

import numpy as np
from PIL import Image
from skimage import color

from AT import CNN_qips, color_and_simple_qips, registry
from AT.results import FLAG_COLUMNS, IMAGE_SIZE_LABELS, custom_round, error_row, sanitize_filename
from AT.weights import WeightsIntegrityError, load_alexnet_conv1

__all__ = [
    "DEFAULT_MAX_IMAGE_PIXELS",
    "ImageData",
    "ImageResult",
    "ImageTooLargeError",
    "QIPParams",
    "compute_flags",
    "compute_raw",
    "compute_row",
    "load_image",
    "max_image_pixels",
    "process_image",
]

#: Largest image (width x height) that is opened. Larger images are rejected with
#: :class:`ImageTooLargeError` instead of exhausting memory. Override with the
#: environment variable ``AT_MAX_IMAGE_PIXELS`` (``0`` removes the limit).
#: The legacy code disabled Pillow's decompression-bomb guard altogether (1e14).
DEFAULT_MAX_IMAGE_PIXELS = 200_000_000
MAX_IMAGE_PIXELS_ENV = "AT_MAX_IMAGE_PIXELS"

#: Image formats that are decoded. Pillow chooses the decoder from the file's
#: content, not from its name, and knows more than 40 formats (EPS, which runs
#: Ghostscript, PSD, FITS, WMF, ...). A renamed file would otherwise reach any
#: of those decoders. MPO is the multi-picture JPEG that some cameras write.
ALLOWED_IMAGE_FORMATS = ("JPEG", "MPO", "PNG", "TIFF", "BMP", "WEBP")

#: Upper bounds for user-set parameters; far above any meaningful value, low
#: enough that a typo or a hostile request cannot ask for gigabytes of memory.
MAX_PARTITIONS = 126  # the CNN response map has 126 x 126 positions
MAX_PHOG_BINS = 3600


def _decodable_formats() -> list[str]:
    """The allowed formats this Pillow build can read (Pillow registers its decoders lazily)."""
    Image.init()
    return [name for name in ALLOWED_IMAGE_FORMATS if name in Image.OPEN]


_PILLOW_LIMIT_LOCK = threading.Lock()  # Pillow's pixel limit is a process-wide global

ImageSource = Union[str, "os.PathLike[str]", IO[bytes]]

HIGH_BIT_DEPTH_MODES = frozenset({"I;16", "I;16B", "I;16L", "I;16N", "I", "F"})

SLOPE_METHODS = ("Redies", "Spehar", "Mather")
IMAGE_SIZE_KINDS = tuple(IMAGE_SIZE_LABELS)


class ImageTooLargeError(ValueError):
    """The image has more pixels than the configured limit."""


def max_image_pixels() -> int | None:
    """The active pixel limit: ``AT_MAX_IMAGE_PIXELS`` if set, else the default; ``None`` means unlimited."""
    raw = os.environ.get(MAX_IMAGE_PIXELS_ENV, "").strip()
    if not raw:
        return DEFAULT_MAX_IMAGE_PIXELS
    try:
        value = float(raw)
    except ValueError:
        value = math.nan
    if not math.isfinite(value) or value < 0:
        # a typo must not silently switch the limit off: only an explicit 0 does
        raise ValueError(f"{MAX_IMAGE_PIXELS_ENV} must be a number of pixels (0 = no limit), got {raw!r}")
    return int(value) or None


def load_image(source: ImageSource) -> Image.Image:
    """Open an image from a path or a binary file object, enforcing the pixel limit.

    Pixel data is decoded lazily by Pillow, so the size is checked before any
    large allocation happens. Raises :class:`ImageTooLargeError` with a readable
    message for over-limit images.
    """
    limit = max_image_pixels()
    # Pillow's limit is process-wide. It is changed only while the header is read,
    # under a lock, so that parallel sessions of the app cannot leave it altered.
    with _PILLOW_LIMIT_LOCK:
        previous = Image.MAX_IMAGE_PIXELS
        Image.MAX_IMAGE_PIXELS = limit
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", Image.DecompressionBombWarning)
                image = Image.open(source, formats=_decodable_formats())
        except Image.DecompressionBombError as exc:
            raise ImageTooLargeError(
                f"Image exceeds the limit of {limit:,} pixels. Raise it with the environment variable "
                f"{MAX_IMAGE_PIXELS_ENV} if you really need to process it."
            ) from exc
        finally:
            Image.MAX_IMAGE_PIXELS = previous
    width, height = image.size
    if limit is not None and width * height > limit:
        image.close()
        raise ImageTooLargeError(
            f"Image has {width * height:,} pixels ({width} x {height}), more than the limit of {limit:,}. "
            f"Raise the limit with the environment variable {MAX_IMAGE_PIXELS_ENV} if you really need to process it."
        )
    return image


@dataclass(frozen=True)
class QIPParams:
    """User-adjustable parameters of the QIPs. The defaults are those of the published toolbox."""

    slope_method: str = "Redies"  #: Fourier slope: "Redies", "Spehar" or "Mather"
    cycles_min: int = 10  #: Redies slope: minimal cycles/image
    cycles_max: int = 256  #: Redies slope: maximal cycles/image
    bin_size: int = 2  #: Redies slope: width of the frequency bins
    image_size_kind: str = "sum"  #: sum, num_pixel, diagonal, average, minimum or maximum
    sparseness_partitions: int = 22
    variability_partitions: int = 12
    phog_resize: int = -1  #: PHOG: resize to this many pixels, -1 = no resizing
    phog_bins: int = 16
    phog_angle: int = 360  #: 180 or 360
    phog_levels: int = 3  #: 1, 2 or 3
    phog_weights: tuple[int, int, int] = (1, 1, 1)

    def __post_init__(self) -> None:
        if self.slope_method not in SLOPE_METHODS:
            raise ValueError(f"slope_method must be one of {SLOPE_METHODS}, got {self.slope_method!r}")
        if self.image_size_kind not in IMAGE_SIZE_KINDS:
            raise ValueError(f"image_size_kind must be one of {IMAGE_SIZE_KINDS}, got {self.image_size_kind!r}")
        for name in (
            "cycles_min",
            "cycles_max",
            "bin_size",
            "sparseness_partitions",
            "variability_partitions",
            "phog_bins",
        ):
            if getattr(self, name) < 1:
                raise ValueError(f"{name} must be at least 1, got {getattr(self, name)}")
        for name in ("sparseness_partitions", "variability_partitions"):
            if getattr(self, name) > MAX_PARTITIONS:
                raise ValueError(f"{name} must be at most {MAX_PARTITIONS}, got {getattr(self, name)}")
        if self.phog_bins > MAX_PHOG_BINS:
            raise ValueError(f"phog_bins must be at most {MAX_PHOG_BINS}, got {self.phog_bins}")
        limit = max_image_pixels()
        if limit is not None and self.phog_resize > limit:
            raise ValueError(
                f"phog_resize must not exceed the pixel limit of {limit:,} ({MAX_IMAGE_PIXELS_ENV}), "
                f"got {self.phog_resize:,}"
            )
        if self.cycles_min >= self.cycles_max:
            raise ValueError("cycles_min must be smaller than cycles_max")
        if self.phog_resize != -1 and self.phog_resize < 1:
            raise ValueError("phog_resize must be -1 (no resizing) or a positive number of pixels")
        if self.phog_angle not in (180, 360):
            raise ValueError("phog_angle must be 180 or 360")
        if self.phog_levels not in (1, 2, 3):
            raise ValueError("phog_levels must be 1, 2 or 3")
        if len(self.phog_weights) != 3:
            raise ValueError("phog_weights needs exactly three weights (one per level)")
        object.__setattr__(self, "phog_weights", tuple(self.phog_weights))


def needs_upscaling(size: tuple[int, int], family: str, params: QIPParams) -> bool:
    """Whether a QIP family has to upscale an image of this ``(width, height)``.

    Port of the legacy ``check_upscaling_img``. Families: ``"EOE"`` (edge QIPs
    resize to 300 x 400 pixels), ``"PHOG"`` (only if resizing is switched on),
    ``"CNN"`` (512 x 512) and ``"Fourier"`` (longer side to 1024 pixels).
    """
    width, height = size
    if family == "EOE":
        return width * height < 120000
    if family == "PHOG":
        return params.phog_resize != -1 and width * height < params.phog_resize
    if family == "CNN":
        return width < 512 or height < 512
    if family == "Fourier":
        return width < 1024 if width >= height else height < 1024
    raise NotImplementedError(f"Unknown upscaling family: {family}")


class ImageData:
    """One opened image plus lazily computed, cached representations and intermediates.

    Everything is computed on first access and kept, so selecting several QIPs
    that share an intermediate (for example the CNN response) never repeats work.
    Use one instance per image and drop it afterwards to free the memory.
    """

    def __init__(self, image: Image.Image):
        self.pil = image
        self._memo: dict[Hashable, Any] = {}

    @classmethod
    def open(cls, source: ImageSource) -> ImageData:
        """Open a file path or binary file object through :func:`load_image`."""
        return cls(load_image(source))

    # ---- representations -------------------------------------------------
    @property
    def size(self) -> tuple[int, int]:
        """``(width, height)`` of the original image."""
        return self.pil.size

    @property
    def has_icc_profile(self) -> bool:
        return bool(self.pil.info.get("icc_profile"))

    @property
    def has_high_bit_depth(self) -> bool:
        """Whether the image has more than 8 bits per channel (modes ``I;16*``, ``I`` and ``F``).

        Pillow's ``convert("L")`` and ``convert("RGB")`` clip such data instead of
        scaling it, so all QIP values of these images are not meaningful. The
        values are left as they are; this property only allows to warn.
        """
        return self.pil.mode in HIGH_BIT_DEPTH_MODES

    @cached_property
    def rgb(self) -> np.ndarray:
        return np.asarray(self.pil.convert("RGB"))

    @cached_property
    def gray(self) -> np.ndarray:
        # Taken from the original image, not from the RGB array: the two differ
        # in the last bit for some modes and the published numbers use this one.
        return np.asarray(self.pil.convert("L"))

    @cached_property
    def lab(self) -> np.ndarray:
        return color.rgb2lab(self.rgb)

    @cached_property
    def hsv(self) -> np.ndarray:
        return color.rgb2hsv(self.rgb)

    # ---- shared intermediates --------------------------------------------
    def cached(self, key: Hashable, compute: Callable[[], Any]) -> Any:
        """Return ``compute()``, running it only the first time for this ``key``."""
        if key not in self._memo:
            self._memo[key] = compute()
        return self._memo[key]

    @cached_property
    def hue_entropy(self) -> float:
        """Shannon entropy of the hue channel ("Color entropy"; also the gray-scale test)."""
        return color_and_simple_qips.shannonentropy_channels(self.hsv[:, :, 0])

    @cached_property
    def conv(self) -> np.ndarray:
        """Response of the first AlexNet convolution layer (shared by four CNN QIPs)."""
        kernel, bias = load_alexnet_conv1()
        return CNN_qips.conv2d(self.rgb, kernel, bias)

    def pooled(self, partitions: int) -> np.ndarray:
        """Normalised max-pooling map of the CNN response for ``partitions`` x ``partitions`` patches."""
        return self.cached(("pooled", partitions), lambda: CNN_qips.max_pooling(self.conv, patches=partitions)[1])

    def cnn_symmetry(self) -> tuple[float, float, float]:
        """CNN symmetry (left-right, up-down, left-right & up-down) from one call."""
        kernel, bias = load_alexnet_conv1()
        return self.cached("cnn_symmetry", lambda: CNN_qips.CNN_symmetry(self.rgb, kernel, bias))

    def edge_entropy(self) -> tuple[float, float, float]:
        """(1st-order EOE, 2nd-order EOE, edge density) from one call."""
        from AT import edge_entropy_qips

        return self.cached(
            "edge_entropy",
            lambda: edge_entropy_qips.do_first_and_second_order_entropy_and_edge_density(self.gray),
        )

    def phog(self, params: QIPParams) -> tuple[float, float, float]:
        """(self-similarity, complexity, anisotropy) from one call, per PHOG parameter set."""
        from AT import PHOG_qips

        key = ("phog", params.phog_bins, params.phog_angle, params.phog_levels, params.phog_resize, params.phog_weights)
        return self.cached(
            key,
            lambda: PHOG_qips.PHOGfromImage(
                self.rgb,
                section=2,
                bins=params.phog_bins,
                angle=params.phog_angle,
                levels=params.phog_levels,
                re=params.phog_resize,
                sesfweight=list(params.phog_weights),
            ),
        )

    def fourier_redies(self, bin_size: int = 2, cycles_min: int = 10, cycles_max: int = 256) -> tuple[float, float]:
        """(sigma, slope) of the Redies method from one call, per parameter set."""
        from AT import fourier_qips

        return self.cached(
            ("fourier_redies", bin_size, cycles_min, cycles_max),
            lambda: fourier_qips.fourier_redies(
                self.gray, bin_size=bin_size, cycles_min=cycles_min, cycles_max=cycles_max
            ),
        )


def select_specs(keys: Iterable[str]) -> list[registry.QIPSpec]:
    """Registry entries for the given selection keys, in registry order (duplicates ignored)."""
    wanted = {registry.canonical_key(k) for k in keys}
    return [spec for spec in registry.QIPS if spec.key in wanted]


def compute_raw(
    image: ImageData,
    keys: Iterable[str],
    params: QIPParams | None = None,
    on_qip: Callable[[registry.QIPSpec], None] | None = None,
) -> dict[str, Any]:
    """Compute the selected QIPs and return the raw (unrounded) value of every column.

    The result maps column name to value, in registry order, which is also the
    CSV column order. ``on_qip`` is called with each registry entry just before
    it is computed (used for progress display).
    """
    params = params or QIPParams()
    values: dict[str, Any] = {}
    for spec in select_specs(keys):
        if on_qip is not None:
            on_qip(spec)
        for column, value in zip(spec.columns, spec.compute(image, params), strict=True):
            values[column] = value
    return values


def compute_flags(image: ImageData, keys: Iterable[str], params: QIPParams | None = None) -> dict[str, int]:
    """The three flag columns: ``gray_scale``, ``upscaled`` and ``external_color_profile_found``.

    ``gray_scale`` is 1 if the hue entropy is below 0.01. ``upscaled`` is 1 if
    any selected QIP family had to upscale this image. The last flag is 1 if the
    image carries an ICC colour profile.
    """
    params = params or QIPParams()
    families = {spec.upscale_family(params) for spec in select_specs(keys)} - {None}
    upscaled = any(needs_upscaling(image.size, family, params) for family in families)
    flags = (image.hue_entropy < 0.01, upscaled, image.has_icc_profile)
    return {name: int(flag) for name, flag in zip(FLAG_COLUMNS, flags, strict=True)}


def compute_row(
    image: ImageData,
    keys: Iterable[str],
    params: QIPParams | None = None,
    on_qip: Callable[[registry.QIPSpec], None] | None = None,
) -> list[str]:
    """CSV cells for one image: rounded QIP values followed by the three flags (no file name)."""
    keys = list(keys)
    raw = compute_raw(image, keys, params, on_qip)
    cells = [str(custom_round(value)) for value in raw.values()]
    cells += [str(flag) for flag in compute_flags(image, keys, params).values()]
    return cells


@dataclass
class ImageResult:
    """Outcome for one image: the full CSV row and, on failure, the reason."""

    name: str  #: name as written to the CSV (commas replaced)
    row: list[str]
    error: str | None = None  #: ``None`` on success, otherwise a readable reason
    has_icc_profile: bool = False
    has_high_bit_depth: bool = False  #: more than 8 bits per channel; values are from clipped data

    @property
    def ok(self) -> bool:
        return self.error is None


def process_image(
    source: ImageSource,
    name: str,
    keys: Sequence[str],
    params: QIPParams | None = None,
    on_qip: Callable[[registry.QIPSpec], None] | None = None,
) -> ImageResult:
    """Open ``source`` and compute one full CSV row, never raising for a bad image.

    An image that cannot be processed yields the row ``<file>,This image could
    not be processed...`` and an ``error`` description. Problems that are not
    the image's fault (a damaged CNN weights file) are raised.
    """
    safe_name = sanitize_filename(name)
    try:
        image = ImageData.open(source)
        cells = compute_row(image, keys, params, on_qip)
        return ImageResult(safe_name, [safe_name, *cells], None, image.has_icc_profile, image.has_high_bit_depth)
    except WeightsIntegrityError:
        raise
    except Exception as exc:  # noqa: BLE001 - any failure of one image must not stop a batch
        return ImageResult(safe_name, error_row(name), f"{type(exc).__name__}: {exc}")
