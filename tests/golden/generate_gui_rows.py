"""Regenerate ``tests/golden/gui_rows_all_qips.json``.

The file holds the CSV the QIP Machine writes when "Calculate all QIPs" is
ticked and every parameter is left at its default: the header and, per test
image, the row of cells exactly as they appear in ``QIP_results.csv`` (values
after the toolbox's own rounding, followed by the three flag columns).

It was produced with the legacy rounding and flag logic of upstream commit
05bc132, which this script keeps as a frozen copy. Same rule as for
``reference.json``: never regenerate to make a test pass.

One deliberate difference to the legacy GUI: "Fourier slope" uses the bin
width shown in the interface (2). The legacy page reused one variable for the
Fourier bin width and the PHOG bin count, so with both selected the slope was
computed with a bin width of 16.

Run from the repository root:  python -m tests.golden.generate_gui_rows
"""
import json
import warnings
from pathlib import Path

import numpy as np

from tests.qip_calls import IMAGE_FILES, QIP_CALLS, ImageCase

OUT = Path(__file__).resolve().parent / "gui_rows_all_qips.json"

# (column name, call id, index into the call's result) in legacy GUI order
COLUMNS = [
    ("Image size (pixels)", "image_size_sum", None),
    ("Aspect ratio", "aspect_ratio", None),
    ("RMS contrast", "std_lab", 0),
    ("Lightness entropy", "lightness_entropy", None),
    ("Complexity", "phog_default", 1),
    ("Edge density", "eoe_first_second_edge_density", 2),
    ("mean R channel", "mean_rgb", 0),
    ("mean G channel", "mean_rgb", 1),
    ("mean B channel (RGB)", "mean_rgb", 2),
    ("mean L channel", "mean_lab", 0),
    ("mean a channel", "mean_lab", 1),
    ("mean b channel (Lab)", "mean_lab", 2),
    ("mean H channel", "circ_stats_hsv", 0),
    ("mean S channel", "mean_hsv", 1),
    ("mean V channel", "mean_hsv", 2),
    ("std R channel", "std_rgb", 0),
    ("std G channel", "std_rgb", 1),
    ("std B channel", "std_rgb", 2),
    ("std L channel", "std_lab", 0),
    ("std a channel", "std_lab", 1),
    ("std b channel (Lab)", "std_lab", 2),
    ("std H channel", "circ_stats_hsv", 1),
    ("std S channel", "std_hsv", 1),
    ("std V channel", "std_hsv", 2),
    ("Color entropy", "color_entropy", None),
    ("Mirror symmetry", "mirror_symmetry", None),
    ("Balance", "balance", None),
    ("DCM distance", "dcm", 0),
    ("DCM x position", "dcm", 1),
    ("DCM y position", "dcm", 2),
    ("CNN symmetry left-right", "cnn_symmetry", 0),
    ("CNN symmetry up-down", "cnn_symmetry", 1),
    ("CNN symmetry left-right & up-down", "cnn_symmetry", 2),
    ("Fourier slope", "fourier_redies_default", 1),
    ("Fourier sigma", "fourier_redies_default", 0),
    ("2D Fractal dimension", "fractal_2d", None),
    ("3D Fractal dimension", "fractal_3d", None),
    ("Self-similarity (PHOG)", "phog_default", 0),
    ("Self-similarity (CNN)", "cnn_selfsimilarity", None),
    ("Homogeneity", "homogeneity", None),
    ("Anisotropy", "phog_default", 2),
    ("1st-order EOE", "eoe_first_second_edge_density", 0),
    ("2nd-order EOE", "eoe_first_second_edge_density", 1),
    ("Sparseness", "cnn_sparseness_p22", None),
    ("Variability", "cnn_variability_p12", None),
]
FLAG_COLUMNS = ["gray_scale", "upscaled", "external_color_profile_found"]


def legacy_custom_round(num):
    """Frozen copy of AT_misc.custom_round (upstream 05bc132)."""
    if num < 1:
        scientific_notation = "{:e}".format(num)
        e_val = scientific_notation[-2:]
        return np.round(num, 3 + int(e_val))
    else:
        return np.round(num, 3)


def legacy_upscaled_all_qips(pil_img):
    """Frozen copy of the upscaling checks with every QIP selected and PHOG resizing off."""
    w, h = pil_img.size
    cnn = (w < 512) or (h < 512)
    eoe = w * h < 120000
    fourier = (w < 1024) if w >= h else (h < 1024)
    return cnn or eoe or fourier


def main():
    warnings.simplefilter("ignore")
    out = {"header": ["img_file"] + [c[0] for c in COLUMNS] + FLAG_COLUMNS, "rows": {}}
    for name in IMAGE_FILES:
        case = ImageCase(name)
        cache = {}
        cells = []
        for _, call_id, index in COLUMNS:
            if call_id not in cache:
                cache[call_id] = QIP_CALLS[call_id](case)
            value = cache[call_id] if index is None else cache[call_id][index]
            cells.append(str(legacy_custom_round(value)))
        cells.append("1" if cache["color_entropy"] < 0.01 else "0")
        cells.append("1" if legacy_upscaled_all_qips(case.pil) else "0")
        cells.append("1" if case.pil.info.get("icc_profile") else "0")
        out["rows"][name] = cells
    OUT.write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
