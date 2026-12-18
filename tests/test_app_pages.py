"""Tests of the Streamlit pages' behaviour that needs uploads (stubbed uploader, see ``test_app_smoke.py``)."""

import io
import zipfile
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

from AT import pipeline, ui  # noqa: E402
from tests.qip_calls import DATA_DIR  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
MACHINE = next((REPO_ROOT / "pages").glob("1_*QIP_Machine.py"))
PREPROCESSING = next((REPO_ROOT / "pages").glob("2_*Image_preprocessing.py"))
TIMEOUT = 120

WRAPPER = """
import io, runpy
import streamlit as st

class Upload(io.BytesIO):
    def __init__(self, path, name):
        data = open(path, "rb").read()
        super().__init__(data)
        self.name = name
        self.size = len(data)

FILES = [Upload(path, name) for path, name in {files!r}]
st.file_uploader = lambda *args, **kwargs: FILES
st.download_button = lambda label, data, **kw: st.session_state.__setitem__(
    "zip_bytes", data.getvalue() if hasattr(data, "getvalue") else data
)
runpy.run_path({page!r}, run_name="__main__")
"""


def make_app(tmp_path, page, files):
    script = tmp_path / "wrapper.py"
    script.write_text(
        WRAPPER.format(files=[(str(path), name) for path, name in files], page=str(page)),
        encoding="utf-8",  # page file names contain emoji; the Windows default encoding cannot write them
    )
    return AppTest.from_file(str(script), default_timeout=TIMEOUT).run()


def button(app, text):
    return next(b for b in app.button if text in b.label)


def texts(elements):
    return [element.value for element in elements]


TINY = (DATA_DIR / "tiny_color_97x61.png", "tiny.png")  # 5,917 pixels
PINK = (DATA_DIR / "pink_color_400x300.png", "pink.png")  # 120,000 pixels


# ---- ui helpers ----------------------------------------------------------------------------------------------------
def test_unique_png_names_are_deterministic():
    assert ui.unique_png_names(["a", "a", "b", "a"]) == ["a.png", "a_1.png", "b.png", "a_2.png"]
    assert ui.unique_png_names(["a", "a_1", "a"]) == ["a.png", "a_1.png", "a_2.png"]  # a generated name is not reused
    assert ui.unique_png_names(["A", "a"]) == ["A.png", "a_1.png"]  # case-insensitive file systems


def test_probe_uploads_rewinds_and_names_the_problems(monkeypatch):
    monkeypatch.setenv(pipeline.MAX_IMAGE_PIXELS_ENV, "6000")

    def upload(path, name):
        stream = io.BytesIO(Path(path).read_bytes())
        stream.name = name
        return stream

    good, big, junk = upload(*TINY), upload(*PINK), upload(__file__, "junk.png")
    usable, problems = ui.probe_uploads([good, big, junk])
    assert usable == [good]
    assert problems == [("pink.png", "too large"), ("junk.png", "cannot be read as an image")]
    assert all(stream.tell() == 0 and not stream.closed for stream in (good, big, junk))


def test_probe_uploads_leaves_high_bit_depth_images_out_of_the_previews(tmp_path):
    path = tmp_path / "deep.png"
    Image.fromarray(np.full((20, 30), 40000, dtype=np.uint16)).save(path)
    stream = io.BytesIO(path.read_bytes())
    stream.name = "deep.png"
    assert ui.probe_uploads([stream]) == ([], [("deep.png", "more than 8 bits per channel, no preview")])


def test_markdown_in_file_names_is_inert():
    message = ui.unreadable_files_message([("[x](http://evil.example)*a*`b`.png", "too large")])
    assert "[x]" not in message and "](" not in message and "*a*" not in message


# ---- page 1 ----------------------------------------------------------------------------------------------------
def test_thumbnails_skip_over_limit_files_with_one_plain_warning(tmp_path, monkeypatch):
    monkeypatch.setenv(pipeline.MAX_IMAGE_PIXELS_ENV, "6000")
    app = make_app(tmp_path, MACHINE, [TINY, PINK])
    assert not app.exception, texts(app.exception)
    warnings = [w.value for w in app.warning if "thumbnails" in w.value]
    assert len(warnings) == 1
    assert "pink.png (too large)" in warnings[0] and "tiny" not in warnings[0] and "<" not in warnings[0]


def test_over_limit_upload_still_gets_an_error_row(tmp_path, monkeypatch):
    monkeypatch.setenv(pipeline.MAX_IMAGE_PIXELS_ENV, "6000")
    app = make_app(tmp_path, MACHINE, [TINY, PINK])
    app.checkbox(key="qip:Aspect ratio:False").check()
    button(app, "Commit selection").click().run()
    button(app, "Run calculation").click().run(timeout=TIMEOUT)
    assert not app.exception, texts(app.exception)
    assert [name for name, _ in app.session_state["qip_download"]["failed"]] == ["pink.png"]


def test_download_is_hidden_when_selection_changes(tmp_path):
    app = make_app(tmp_path, MACHINE, [TINY])
    app.checkbox(key="qip:Aspect ratio:False").check()
    button(app, "Commit selection").click().run()
    button(app, "Run calculation").click().run(timeout=TIMEOUT)
    assert any(b.label == "Download Results" for b in app.get("download_button")) or "qip_download" in app.session_state
    assert any("Calculations finished" in s.value for s in app.success)

    app.checkbox(key="qip:means RGB:False").check()
    button(app, "Commit selection").click().run()
    assert not any("Calculations finished" in s.value for s in app.success)
    assert "qip_download" not in app.session_state


def test_download_is_hidden_when_parameters_change(tmp_path):
    app = make_app(tmp_path, MACHINE, [TINY])
    app.checkbox(key="qip:Sparseness:False").check()
    button(app, "Commit selection").click().run()
    button(app, "Commit parameter selection").click().run()
    button(app, "Run calculation").click().run(timeout=TIMEOUT)
    assert any("Calculations finished" in s.value for s in app.success)

    app.number_input[0].set_value(10).run()
    assert not any("Calculations finished" in s.value for s in app.success)
    assert "qip_download" not in app.session_state


def test_high_bit_depth_warning_after_calculation(tmp_path):
    deep = tmp_path / "deep.png"
    Image.fromarray(np.full((20, 30), 40000, dtype=np.uint16)).save(deep)
    app = make_app(tmp_path, MACHINE, [TINY, (deep, "deep.png")])
    app.checkbox(key="qip:Aspect ratio:False").check()
    button(app, "Commit selection").click().run()
    assert not any("clipping" in w.value for w in app.warning)  # only after the calculation
    button(app, "Run calculation").click().run(timeout=TIMEOUT)
    assert not app.exception, texts(app.exception)
    warning = next(w.value for w in app.warning if "clipping" in w.value)
    assert warning.startswith("1 image(s) have more than 8 bits per channel.")
    assert "clipping, not scaling" in warning and "Convert such images to 8 bit first." in warning
    assert app.session_state["qip_download"]["high_bit_depth"] == ["deep.png"]


# ---- page 2 ----------------------------------------------------------------------------------------------------
def choose(app, option, values=None):
    app.radio[0].set_value(option).run()
    for widget, value in zip(app.number_input, values or []):
        widget.set_value(value)
    if values is not None:
        button(app, "Commit").click().run()


def test_preprocessing_thumbnails_skip_over_limit_files(tmp_path, monkeypatch):
    monkeypatch.setenv(pipeline.MAX_IMAGE_PIXELS_ENV, "6000")
    app = make_app(tmp_path, PREPROCESSING, [TINY, PINK])
    assert not app.exception, texts(app.exception)
    warnings = [w.value for w in app.warning if "thumbnails" in w.value]
    assert len(warnings) == 1 and "pink.png (too large)" in warnings[0]


@pytest.mark.parametrize("option", ["**Center crop to square**", "**Center crop to power of two**"])
def test_options_without_parameters_open_no_form(tmp_path, option):
    app = make_app(tmp_path, PREPROCESSING, [TINY])
    app.radio[0].set_value(option).run()
    assert not app.exception, texts(app.exception)
    assert len(app.get("form")) == 0  # a form without a submit button shows "Missing Submit Button"
    assert any("Start resizing" in b.label for b in app.button)  # and the next step is reachable


def test_option_with_parameters_keeps_its_form(tmp_path):
    app = make_app(tmp_path, PREPROCESSING, [TINY])
    app.radio[0].set_value("**Resize longer side**").run()
    assert len(app.get("form")) == 1
    assert any("Commit resize parameter selection" in b.label for b in app.button)


@pytest.mark.parametrize(
    ("option", "value"),
    [("**Resize to number of pixel**", 10**11), ("**Resize longer side**", 10**6), ("**Resize image width**", 10**6)],
)
def test_oversized_target_is_reported_per_file_not_allocated(tmp_path, option, value):
    app = make_app(tmp_path, PREPROCESSING, [TINY, PINK])
    choose(app, option, [value])
    button(app, "Start resizing").click().run(timeout=TIMEOUT)
    assert not app.exception, texts(app.exception)
    report = "\n".join(texts(app.text))
    assert "tiny.png: the result would have" in report and "pink.png: the result would have" in report
    assert f"more than the limit of {pipeline.max_image_pixels():,}" in report


def test_target_within_limit_still_works(tmp_path):
    app = make_app(tmp_path, PREPROCESSING, [TINY])
    choose(app, "**Resize longer side**", [200])
    button(app, "Start resizing").click().run(timeout=TIMEOUT)
    assert not app.exception, texts(app.exception)
    with zipfile.ZipFile(io.BytesIO(app.session_state["zip_bytes"])) as archive:
        assert Image.open(io.BytesIO(archive.read("tiny.png"))).size == (199, 125)


def test_same_stem_does_not_overwrite_zip_entries(tmp_path):
    jpg = tmp_path / "a.jpg"
    Image.open(DATA_DIR / "tiny_color_97x61.png").convert("RGB").save(jpg)
    app = make_app(tmp_path, PREPROCESSING, [(jpg, "a.jpg"), (DATA_DIR / "pink_color_400x300.png", "a.png")])
    choose(app, "**Resize longer side**", [50])
    button(app, "Start resizing").click().run(timeout=TIMEOUT)
    assert not app.exception, texts(app.exception)
    with zipfile.ZipFile(io.BytesIO(app.session_state["zip_bytes"])) as archive:
        assert archive.namelist() == ["a.png", "a_1.png"]
        assert Image.open(io.BytesIO(archive.read("a.png"))).size == (49, 31)  # from a.jpg
        assert Image.open(io.BytesIO(archive.read("a_1.png"))).size == (50, 37)  # from a.png


@pytest.mark.parametrize(
    ("upload_name", "stem"),
    [
        ("photo.jpg", "photo"),
        ("..\\..\\Startup\\evil.jpg", "evil"),
        ("../../evil.jpg", "evil"),
        ("C:\\x\\y.tiff", "y"),
        ("a:b?.png", "a_b_"),
        ("...", "image"),
        ("no_extension", "no_extension"),
        ("archive.tar.png", "archive.tar"),
    ],
)
def test_zip_entry_names_cannot_leave_the_target_folder(upload_name, stem):
    assert ui.safe_stem(upload_name) == stem
