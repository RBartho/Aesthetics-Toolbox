"""Weights of the first convolutional layer of AlexNet (BVLC reference model).

The CNN-based QIPs (CNN symmetry, CNN self-similarity, Sparseness, Variability)
filter the image with these 96 kernels.

The weights ship as a plain ``.npz`` archive of two float32 arrays. They are
loaded with ``allow_pickle=False`` and verified against a SHA-256 digest, so a
tampered or corrupted file is rejected instead of being executed or silently
changing results.
"""

from __future__ import annotations

import hashlib
import io
from functools import lru_cache
from pathlib import Path

import numpy as np

WEIGHTS_FILE = Path(__file__).resolve().parent / "alexnet_conv1.npz"
WEIGHTS_SHA256 = "5e74eada9a5f6e0183aab4eeace0b14c596ee00d474720d96385e1e231b27c72"


class WeightsIntegrityError(RuntimeError):
    """The weights file is missing, altered or malformed."""


@lru_cache(maxsize=1)
def load_alexnet_conv1() -> tuple[np.ndarray, np.ndarray]:
    """Return ``(kernel, bias)`` with shapes ``(11, 11, 3, 96)`` and ``(96,)``.

    The arrays are cached and marked read-only; copy them before modifying.
    """
    try:
        raw = WEIGHTS_FILE.read_bytes()
    except OSError as exc:
        raise WeightsIntegrityError(f"Cannot read CNN weights: {WEIGHTS_FILE}") from exc

    digest = hashlib.sha256(raw).hexdigest()
    if digest != WEIGHTS_SHA256:
        raise WeightsIntegrityError(
            f"CNN weights file {WEIGHTS_FILE} has an unexpected checksum "
            f"({digest}); expected {WEIGHTS_SHA256}. Restore the file from the repository."
        )

    # parse the bytes that were just verified, not the file a second time
    with np.load(io.BytesIO(raw), allow_pickle=False) as archive:
        kernel = archive["kernel"]
        bias = archive["bias"]

    if kernel.shape != (11, 11, 3, 96) or bias.shape != (96,):
        raise WeightsIntegrityError(f"CNN weights have unexpected shapes {kernel.shape} and {bias.shape}.")
    kernel.setflags(write=False)
    bias.setflags(write=False)
    return kernel, bias
