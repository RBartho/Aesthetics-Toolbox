"""Smoke tests of the Streamlit pages with ``streamlit.testing.v1.AppTest`` (skipped without Streamlit)."""

import io
import zipfile
from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from AT import registry, results  # noqa: E402
from tests.qip_calls import DATA_DIR  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
PAGES = sorted((REPO_ROOT / "pages").glob("*.py"))
MACHINE = next(path for path in PAGES if "QIP_Machine" in path.name)
TIMEOUT = 120


def test_there_are_five_pages():
    assert len(PAGES) == 5


@pytest.mark.parametrize("script", [REPO_ROOT / "aesthetics_toolbox.py", *PAGES], ids=lambda path: path.name)
def test_script_runs_without_exception(script):
    app = AppTest.from_file(str(script), default_timeout=TIMEOUT).run()
    assert not app.exception, [e.value for e in app.exception]


def test_scripts_do_not_depend_on_the_working_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    app = AppTest.from_file(str(REPO_ROOT / "aesthetics_toolbox.py"), default_timeout=TIMEOUT).run()
    assert not app.exception


# The QIP Machine needs uploaded files, which AppTest cannot provide. This wrapper replaces the uploader of the
# page with two ready-made files (one with a comma in its name) and runs the real page script.
MACHINE_WITH_UPLOADS = f"""
import io, runpy
import streamlit as st

class Upload(io.BytesIO):
    def __init__(self, path, name):
        data = open(path, "rb").read()
        super().__init__(data)
        self.name = name
        self.size = len(data)

DATA = {str(DATA_DIR)!r}
FILES = [
    Upload(DATA + "/tiny_color_97x61.png", "tiny,color.png"),
    Upload(DATA + "/pink_color_400x300.png", "pink.png"),
]
st.file_uploader = lambda *args, **kwargs: FILES
runpy.run_path({str(MACHINE)!r}, run_name="__main__")
"""


@pytest.fixture
def machine(tmp_path):
    """The QIP Machine with two uploaded images."""
    wrapper = tmp_path / "machine.py"
    wrapper.write_text(MACHINE_WITH_UPLOADS, encoding="utf-8")
    return AppTest.from_file(str(wrapper), default_timeout=TIMEOUT).run()


def button(app: AppTest, text: str):
    return next(b for b in app.button if text in b.label)


def test_qip_machine_end_to_end(machine):
    app = machine
    assert not app.exception, [e.value for e in app.exception]

    # one checkbox per visible QIP plus "Calculate all QIPs"; the comma in a file name is announced
    assert len(app.checkbox) == len(registry.visible_qips()) + 1
    assert app.checkbox[0].label == "Calculate all QIPs"
    assert any("Commas found" in w.value for w in app.warning)

    keys = ["Image size (pixels)", "Aspect ratio", "means RGB"]
    for key in keys:
        app.checkbox(key=f"qip:{key}:False").check()
    button(app, "Commit selection").click().run()
    assert not app.exception, [e.value for e in app.exception]
    assert any("Select Type of Image size" in m.value for m in app.markdown)  # asked for, as before

    button(app, "Commit parameter selection").click().run()
    button(app, "Run calculation").click().run(timeout=TIMEOUT)
    assert not app.exception, [e.value for e in app.exception]

    download = app.session_state["qip_download"]
    assert download["failed"] == []
    with zipfile.ZipFile(io.BytesIO(download["zip"])) as archive:
        assert sorted(archive.namelist()) == ["QIP_parameters_used_and_Toolbox_version.csv", "QIP_results.csv"]
        lines = archive.read("QIP_results.csv").decode().splitlines()
    assert lines[0] == "sep=,"
    assert lines[1] == ",".join(results.header_row(registry.columns_for(keys)))
    assert [line.split(",")[0] for line in lines[2:]] == ["tiny_color.png", "pink.png"]
    assert all(len(line.split(",")) == len(lines[1].split(",")) for line in lines[2:])


def test_qip_machine_all_qips_checkbox_selects_everything(machine):
    machine.checkbox[0].check().run()
    assert all(c.value for c in machine.checkbox)
