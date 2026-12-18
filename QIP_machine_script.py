"""Calculate QIPs for whole image folders without the web app (for example on a compute cluster).

How to use
----------
1. Set ``results_path``, ``datasets`` and the QIP switches below.
2. Run ``python QIP_machine_script.py``.

All the work is done by the ``AT`` package; this file only holds your settings.
The same calculation is available from the command line, which also offers
parallel processing: ``python -m AT qips --help``.

Results
-------
For every dataset one CSV file is written to ``results_path``, one row per image
(sub-folders are searched too; images in sub-folders are named by their relative
path). The columns are ``img_file``, the selected QIPs in the order of
``python -m AT list-qips`` and the flags ``gray_scale``, ``upscaled`` and
``external_color_profile_found``. Next to each CSV file a second file lists the
parameters and the toolbox version. Rows are written as soon as an image is
finished. If a CSV file already exists, the script continues it and skips the
images that are already listed, provided it was calculated with the same parameters and toolbox version
(otherwise the script stops with a message: use another file name or delete the old result files).
"""

import os

from AT import registry
from AT.cli import BatchAborted, CLIError, collect_images, run_batch
from AT.pipeline import QIPParams

########################################## settings ##################################################

# Folder in which the result files are saved.
results_path = "..."

# Each entry is a pair: (name of the result csv file, folder with the images). You can enter several datasets.
datasets = [
    ("results.csv", "path_to_images"),
]

# Set the wanted QIPs to True, all others to False.
# "Slope Redies", "Slope Spehar" and "Slope Mather" calculate the three Fourier slope variants as separate columns.
# The old key "Luminance entropy" is still accepted for "Lightness entropy".
qip_switches = {
    "Image size (pixels)": True,
    "Aspect ratio": True,
    "RMS contrast": True,
    "Lightness entropy": True,
    "Complexity": True,
    "Edge density": True,
    "Color entropy": True,
    "means RGB": True,
    "means Lab": True,
    "means HSV": True,
    "std RGB": True,
    "std Lab": True,
    "std HSV": True,
    "Mirror symmetry": True,
    "DCM": True,
    "Balance": True,
    "left-right": True,
    "up-down": True,
    "left-right & up-down": True,
    "Slope Redies": True,
    "Slope Spehar": True,
    "Slope Mather": True,
    "Sigma": True,
    "2-dimensional": True,
    "3-dimensional": True,
    "PHOG-based": True,
    "CNN-based": True,
    "Anisotropy": True,
    "Homogeneity": True,
    "1st-order": True,
    "2nd-order": True,
    "Sparseness": True,
    "Variability": True,
}

# Parameters of the QIPs. The defaults are those of the published toolbox; see AT.pipeline.QIPParams for all options,
# for example QIPParams(cycles_max=200, phog_levels=2).
params = QIPParams()

# Number of images that are calculated in parallel.
jobs = 1

####################################### run script ###################################################


def main() -> None:
    keys = [registry.canonical_key(key) for key, wanted in qip_switches.items() if wanted]
    if not keys:
        raise SystemExit("No QIP selected. Set at least one entry of qip_switches to True.")

    for csv_name, image_folder in datasets:
        print("##########################")
        print(csv_name)
        print("##########################")
        try:
            images = collect_images([image_folder], recursive=True)
            os.makedirs(results_path, exist_ok=True)
            failed = run_batch(images, os.path.join(results_path, csv_name), keys, params, jobs=jobs, resume=True)
        except (CLIError, BatchAborted) as error:
            raise SystemExit(f"Error: {error}") from None
        for result in failed:
            print("############  ", result.name, "  an error occured. QIPs for file not calculated!")


if __name__ == "__main__":  # the guard is needed for jobs > 1
    main()
