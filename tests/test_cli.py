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


# ---- resume only continues runs with the same parameters ---------------------------------------------------------
SIDECAR = "_parameters_used_and_Toolbox_version.csv"


def test_resume_refuses_other_parameters_and_keeps_files(tmp_path):
    images = copy_images(tmp_path / "images", sorted(IMAGE_FILES)[:2])
    out = tmp_path / "s.csv"
    run_cli("qips", str(images), "-o", str(out), "--qips", "Slope")
    sidecar = tmp_path / ("s" + SIDECAR)
    before = (out.read_bytes(), sidecar.read_bytes())
    copy_images(images, sorted(IMAGE_FILES))
    done = run_cli("qips", str(images), "-o", str(out), "--qips", "Slope", "--bin-size", "8", "--resume", check=False)
    assert done.returncode == 2
    assert "Fourier Slope Redies width of bins:" in done.stderr  # names the first differing line
    assert "--overwrite" in done.stderr and "another output file" in done.stderr
    assert (out.read_bytes(), sidecar.read_bytes()) == before


def test_resume_refuses_other_toolbox_version(tmp_path, monkeypatch):
    images = copy_images(tmp_path / "images", sorted(IMAGE_FILES)[:1])
    out = tmp_path / "s.csv"
    run_cli("qips", str(images), "-o", str(out), "--qips", "Aspect ratio")
    sidecar = tmp_path / ("s" + SIDECAR)
    sidecar.write_text(sidecar.read_text().replace(AT.__version__, "0.0.1"))
    with pytest.raises(cli.CLIError, match="line 1"):
        cli.run_batch(cli.collect_images([str(images)]), out, ["Aspect ratio"], cli.pipeline.QIPParams(), resume=True)


def test_resume_refuses_without_parameter_file(tmp_path):
    images = copy_images(tmp_path / "images", sorted(IMAGE_FILES)[:1])
    out = tmp_path / "s.csv"
    run_cli("qips", str(images), "-o", str(out), "--qips", "Aspect ratio")
    (tmp_path / ("s" + SIDECAR)).unlink()
    done = run_cli("qips", str(images), "-o", str(out), "--qips", "Aspect ratio", "--resume", check=False)
    assert done.returncode == 2
    assert "parameter file" in done.stderr and "missing" in done.stderr


def test_resume_does_not_rewrite_the_parameter_file(tmp_path):
    images = copy_images(tmp_path / "images", sorted(IMAGE_FILES)[:1])
    out = tmp_path / "s.csv"
    run_cli("qips", str(images), "-o", str(out), "--qips", "Aspect ratio")
    sidecar = tmp_path / ("s" + SIDECAR)
    os_stat = sidecar.stat().st_mtime_ns
    copy_images(images, sorted(IMAGE_FILES))
    run_cli("qips", str(images), "-o", str(out), "--qips", "Aspect ratio", "--resume")
    assert sidecar.stat().st_mtime_ns == os_stat


def test_script_reports_resume_conflict_as_message(tmp_path, monkeypatch):
    import importlib.util

    spec = importlib.util.spec_from_file_location("qip_machine_script", REPO_ROOT / "QIP_machine_script.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    images = copy_images(tmp_path / "images", sorted(IMAGE_FILES)[:1])
    monkeypatch.setattr(script, "results_path", str(tmp_path / "res"))
    monkeypatch.setattr(script, "datasets", [("r.csv", str(images))])
    monkeypatch.setattr(script, "qip_switches", {"Slope Redies": True})
    script.main()
    monkeypatch.setattr(script, "params", cli.pipeline.QIPParams(bin_size=8))
    with pytest.raises(SystemExit) as stop:
        script.main()
    assert "Fourier Slope Redies width of bins" in str(stop.value)


# ---- a dying worker ----------------------------------------------------------------------------------------------
CRASH_NAME = "pink_color_400x300.png"


def crashing_task(task):
    """Worker replacement: the process dies hard for one image (module level so that it can be pickled)."""
    import os

    if task[0] == CRASH_NAME:
        os._exit(1)
    return cli.pipeline.process_image(task[1], task[0], task[2], task[3])


def test_worker_crash_keeps_rows_and_explains_how_to_continue(tmp_path, monkeypatch, capsys):
    out = tmp_path / "r.csv"
    argv = ["qips", str(DATA_DIR), "-o", str(out), "--qips", "Aspect ratio", "--jobs", "2"]
    monkeypatch.setattr(cli, "_process_task", crashing_task)
    assert cli.main(argv) == 1
    stderr = capsys.readouterr().err
    assert "Traceback" not in stderr
    assert "--resume" in stderr and "fewer --jobs" in stderr and "finished" in stderr
    lines = out.read_text().splitlines()
    assert lines[0].startswith("img_file")
    assert len(lines) - 1 < len(IMAGE_FILES)  # the crashed image has no row
    assert CRASH_NAME not in {line.split(",")[0] for line in lines}

    monkeypatch.undo()
    assert cli.main([*argv, "--resume"]) == 0
    assert [row[0] for row in csv.reader(out.read_text().splitlines()[1:])] == sorted(IMAGE_FILES)


# ---- duplicate-name check ----------------------------------------------------------------------------------------
def test_many_files_are_collected_and_duplicates_found(tmp_path):
    # The duplicate-name check counts names in one pass; a timing assertion would be flaky on shared runners.
    root = tmp_path / "many"
    root.mkdir()
    for number in range(5000):
        (root / f"{number}.png").touch()
    assert len(cli.collect_images([str(root)])) == 5000
    other = tmp_path / "other"
    other.mkdir()
    (other / "17.png").touch()
    with pytest.raises(cli.CLIError):
        cli.collect_images([str(root), str(other)])


# ---- high bit depth ----------------------------------------------------------------------------------------------
def test_cli_warns_about_high_bit_depth_images(tmp_path):
    import numpy as np
    from PIL import Image

    images = copy_images(tmp_path / "images", ["tiny_color_97x61.png"])
    Image.fromarray(np.full((20, 30), 40000, dtype=np.uint16)).save(images / "deep.png")
    done = run_cli("qips", str(images), "-o", str(tmp_path / "r.csv"), "--qips", "Aspect ratio")
    lines = [line for line in done.stderr.splitlines() if "more than 8 bits" in line]
    assert any("deep.png" in line for line in lines)
    assert not any("tiny_color" in line for line in lines)
    assert "1 image(s) have more than 8 bits per channel" in done.stderr
    assert "Convert such images to 8 bit first" in done.stderr
