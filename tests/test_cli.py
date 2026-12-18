"""Tests of the command line interface (``python -m AT``), run as a real subprocess."""

import csv
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import AT
from AT import cli, results
from tests.qip_calls import DATA_DIR, IMAGE_FILES

REPO_ROOT = Path(__file__).resolve().parents[1]
FAST = "Image size (pixels),Aspect ratio,means RGB,Color entropy"
FAST_HEADER = [
    "img_file",
    "Image size (pixels)",
    "Aspect ratio",
    "mean R channel",
    "mean G channel",
    "mean B channel (RGB)",
    "Color entropy",
    "gray_scale",
    "upscaled",
    "external_color_profile_found",
]


def run_cli(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    done = subprocess.run(
        [sys.executable, "-m", "AT", *args], cwd=REPO_ROOT, capture_output=True, text=True, timeout=300
    )
    if check:
        assert done.returncode == 0, done.stderr
    return done


def copy_images(target: Path, names: list[str]) -> Path:
    target.mkdir(parents=True, exist_ok=True)
    for name in names:
        shutil.copy(DATA_DIR / name, target / name)
    return target


def test_output_format(tmp_path):
    out = tmp_path / "results.csv"
    done = run_cli("qips", str(DATA_DIR), "-o", str(out), "--qips", FAST)
    lines = out.read_text().split("\n")
    assert lines[0] == ",".join(FAST_HEADER)  # no "sep=," line unless asked for
    assert lines[-1] == ""
    rows = list(csv.reader(lines[1:-1]))
    assert [row[0] for row in rows] == sorted(IMAGE_FILES)
    assert all(len(row) == len(FAST_HEADER) for row in rows)  # no trailing comma
    assert not any(line.endswith(",") for line in lines)
    assert "[5/5]" in done.stderr
    sidecar = tmp_path / "results_parameters_used_and_Toolbox_version.csv"
    assert sidecar.read_text().splitlines()[0] == f"Aesthetics Toolbox version used:,{AT.__version__}"


def test_excel_hint(tmp_path):
    out = tmp_path / "results.csv"
    run_cli("qips", str(DATA_DIR / IMAGE_FILES[0]), "-o", str(out), "--qips", "Aspect ratio", "--excel-hint")
    assert out.read_text().startswith("sep=,\nimg_file,Aspect ratio,")


def test_parallel_output_is_identical_to_serial(tmp_path):
    serial, parallel = tmp_path / "serial.csv", tmp_path / "parallel.csv"
    run_cli("qips", str(DATA_DIR), "-o", str(serial), "--qips", FAST, "--jobs", "1")
    run_cli("qips", str(DATA_DIR), "-o", str(parallel), "--qips", FAST, "--jobs", "2")
    assert serial.read_bytes() == parallel.read_bytes()


def test_resume_skips_finished_images_and_appends(tmp_path):
    images = tmp_path / "images"
    copy_images(images, sorted(IMAGE_FILES)[:2])
    out = tmp_path / "results.csv"
    run_cli("qips", str(images), "-o", str(out), "--qips", FAST, "--excel-hint")
    first = out.read_text()

    copy_images(images, sorted(IMAGE_FILES))  # three more images appear
    done = run_cli("qips", str(images), "-o", str(out), "--qips", FAST, "--resume")
    assert "for 3 image(s)" in done.stderr
    resumed = out.read_text()
    assert resumed.startswith(first)  # existing rows are kept untouched
    assert resumed.count("img_file") == 1

    reference = tmp_path / "all.csv"
    run_cli("qips", str(images), "-o", str(reference), "--qips", FAST, "--excel-hint")
    assert resumed == reference.read_text()


def test_resume_repairs_a_row_cut_off_by_a_crash(tmp_path):
    out = tmp_path / "results.csv"
    run_cli("qips", str(DATA_DIR), "-o", str(out), "--qips", FAST)
    complete = out.read_text()
    out.write_text(complete[: complete.rindex("\n", 0, len(complete) - 1) + 10])  # last row cut in half
    run_cli("qips", str(DATA_DIR), "-o", str(out), "--qips", FAST, "--resume")
    assert out.read_text() == complete


def test_existing_output_needs_resume_or_overwrite(tmp_path):
    out = tmp_path / "results.csv"
    run_cli("qips", str(DATA_DIR), "-o", str(out), "--qips", "Aspect ratio")
    refused = run_cli("qips", str(DATA_DIR), "-o", str(out), "--qips", "Aspect ratio", check=False)
    assert refused.returncode == 2
    assert "--resume" in refused.stderr
    mismatch = run_cli("qips", str(DATA_DIR), "-o", str(out), "--qips", "Balance", "--resume", check=False)
    assert mismatch.returncode == 2
    assert "do not match" in mismatch.stderr
    assert run_cli("qips", str(DATA_DIR), "-o", str(out), "--qips", "Aspect ratio", "--overwrite").returncode == 0


def test_corrupt_image_gives_error_row_and_exit_code_1(tmp_path):
    images = copy_images(tmp_path / "images", ["tiny_color_97x61.png"])
    data = (DATA_DIR / "gradient_bars_640x360.png").read_bytes()
    (images / "broken.png").write_bytes(data[: len(data) // 3])
    out = tmp_path / "results.csv"
    done = run_cli("qips", str(images), "-o", str(out), "--qips", FAST, "--jobs", "2", check=False)
    assert done.returncode == 1
    assert "broken.png FAILED" in done.stderr
    rows = {row[0]: row for row in csv.reader(out.read_text().splitlines()[1:])}
    assert rows["broken.png"] == ["broken.png", results.ERROR_MESSAGE]
    assert len(rows["tiny_color_97x61.png"]) == len(FAST_HEADER)  # the good image is unaffected


def test_directory_search_and_recursive_names(tmp_path):
    root = tmp_path / "root"
    copy_images(root, ["tiny_color_97x61.png"])
    copy_images(root / "sub", ["tiny_color_97x61.png"])
    (root / "notes.txt").write_text("not an image")
    assert [name for name, _ in cli.collect_images([str(root)])] == ["tiny_color_97x61.png"]
    names = [name for name, _ in cli.collect_images([str(root)], recursive=True)]
    assert names == ["sub/tiny_color_97x61.png", "tiny_color_97x61.png"]


def test_same_name_from_two_directories_is_refused(tmp_path):
    a = copy_images(tmp_path / "a", ["tiny_color_97x61.png"])
    b = copy_images(tmp_path / "b", ["tiny_color_97x61.png"])
    with pytest.raises(cli.CLIError, match="same name"):
        cli.collect_images([str(a / "tiny_color_97x61.png"), str(b / "tiny_color_97x61.png")])


def test_unknown_qip_and_missing_path(tmp_path):
    unknown = run_cli("qips", str(DATA_DIR), "-o", str(tmp_path / "x.csv"), "--qips", "Nonsense", check=False)
    assert unknown.returncode == 2 and "Unknown QIP key" in unknown.stderr
    missing = run_cli("qips", str(tmp_path / "nope"), "-o", str(tmp_path / "x.csv"), check=False)
    assert missing.returncode == 2 and "No such file" in missing.stderr


def test_parameters_reach_the_sidecar_file(tmp_path):
    out = tmp_path / "r.csv"
    run_cli(
        "qips", str(DATA_DIR / "tiny_color_97x61.png"), "-o", str(out), "--qips", "Slope,Complexity",
        "--bin-size", "4", "--phog-bins", "8", "--phog-levels", "2",
    )  # fmt: skip
    text = (tmp_path / "r_parameters_used_and_Toolbox_version.csv").read_text()
    assert "Fourier Slope Redies width of bins:,4" in text
    assert "Parameter for PHOG: Number of bins:,8" in text
    assert "Parameter for PHOG: Number of levels:,2" in text


def test_list_qips():
    done = run_cli("list-qips")
    assert "means RGB" in done.stdout
    assert "mean B channel (RGB)" in done.stdout
    assert "Slope Spehar" in done.stdout
    assert "command line and script only" in done.stdout


def test_version():
    done = run_cli("--version")
    assert done.stdout.strip() == f"aesthetics-toolbox {AT.__version__}"


def test_all_expands_to_the_qip_machine_selection():
    assert cli.parse_qip_selection("all") == cli.registry.all_keys()
    assert cli.parse_qip_selection("Luminance entropy, Aspect ratio") == ["Lightness entropy", "Aspect ratio"]
    assert "Slope Mather" in cli.parse_qip_selection("all,Slope Mather")
