"""Time every QIP family on one image.  Usage: python tools/bench.py [image] [--repeat N]

Without an image argument a 1024x768 colour 1/f-noise image is synthesised,
which is what the timings in the documentation refer to.
"""
import argparse
import sys
import time
import warnings
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.qip_calls import QIP_CALLS, ImageCase  # noqa: E402

FAMILIES = {
    "colour and simple": ["mean_rgb", "mean_lab", "mean_hsv", "std_rgb", "std_lab", "std_hsv",
                          "circ_stats_hsv", "color_entropy", "lightness_entropy"],
    "edge-orientation entropy, edge density": ["eoe_first_second_edge_density"],
    "CNN symmetry": ["cnn_symmetry"],
    "CNN sparseness, variability, self-similarity": ["cnn_sparseness_p22", "cnn_variability_p12",
                                                     "cnn_selfsimilarity"],
    "Fourier slope and sigma (Redies)": ["fourier_redies_default"],
    "Fourier slope (Spehar)": ["fourier_slope_spehar"],
    "Fourier slope (Mather)": ["fourier_slope_mather"],
    "balance, DCM, homogeneity": ["balance", "dcm", "homogeneity"],
    "mirror symmetry": ["mirror_symmetry"],
    "fractal dimension 2D and 3D": ["fractal_2d", "fractal_3d"],
    "PHOG (self-similarity, complexity, anisotropy)": ["phog_default"],
}


class ArrayCase(ImageCase):
    """ImageCase backed by an in-memory image instead of a file in tests/data."""

    def __init__(self, pil_image):
        object.__setattr__(self, "name", "<benchmark>")
        self.__dict__["pil"] = pil_image
        self.__dict__["rgb"] = np.asarray(pil_image.convert("RGB"))
        self.__dict__["gray"] = np.asarray(pil_image.convert("L"))


def synthetic(height=768, width=1024, seed=0):
    rng = np.random.default_rng(seed)
    fy = np.fft.fftfreq(height)[:, None]
    fx = np.fft.fftfreq(width)[None, :]
    f = np.sqrt(fx**2 + fy**2)
    f[0, 0] = 1.0
    chans = []
    for _ in range(3):
        spec = (rng.standard_normal((height, width)) + 1j * rng.standard_normal((height, width))) / f
        x = np.real(np.fft.ifft2(spec))
        chans.append((x - x.min()) / (x.max() - x.min()))
    return Image.fromarray((np.stack(chans, -1) * 255).astype(np.uint8))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", nargs="?", help="image file (default: synthetic 1024x768)")
    parser.add_argument("--repeat", type=int, default=1, help="take the best of N runs")
    args = parser.parse_args()
    warnings.simplefilter("ignore")

    pil = Image.open(args.image) if args.image else synthetic()
    total = 0.0
    for family, call_ids in FAMILIES.items():
        best = float("inf")
        for _ in range(args.repeat):
            case = ArrayCase(pil)  # fresh case: no cached intermediates
            _ = case.lab, case.hsv  # colour conversion is not part of any family
            start = time.perf_counter()
            for call_id in call_ids:
                QIP_CALLS[call_id](case)
            best = min(best, time.perf_counter() - start)
        total += best
        print(f"{best:8.3f} s  {family}")
    print(f"{total:8.3f} s  total for one {pil.size[0]}x{pil.size[1]} image")


if __name__ == "__main__":
    main()
