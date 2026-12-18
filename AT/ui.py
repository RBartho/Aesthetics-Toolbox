"""Streamlit helpers shared by all pages: styles, page heading and session callbacks.

This is the only module of the package (besides the pages) that imports Streamlit.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

import streamlit as st
from PIL import Image

from AT import pipeline

#: Root of the repository; images and data files are resolved from here, not from the working directory.
REPO_ROOT = Path(__file__).resolve().parent.parent
IMAGE_DIR = REPO_ROOT / "images"

_STYLES = """
    <style>
        .head {
            font-size: 32px !important;
            font-family: 'Cooper Black', sans-serif;
            color: #FF9633;
        }
        .desc {
            font-size: 18px !important;
            font-family: sans-serif;
            color: black;
        }
        .font1 {
            font-size: 20px !important;
            font-family: sans-serif;
            color: black;
        }
        .font2 {
            font-size:18px !important;
            font-family: 'sans-serif';
            color: green;
        }
        .contr {
            font-size: 16px !important;
            font-family: sans-serif;
            color: black;
        }
        .greenL {
            font-size: 20px !important;
            font-family: sans-serif;
            color: green;
        }
        .subhead {
            font-size: 26px !important;
            font-family: 'Cooper Black',sans-serif;
            color: #FF9633;
        }
        .stButton > button {
        color: black;
        background: white;
        width: auto;
        height: auto;
        }
    </style>
"""


def inject_custom_styles() -> None:
    """Apply the same custom CSS on every page (called by :func:`build_heading`)."""
    st.markdown(_STYLES, unsafe_allow_html=True)


def build_heading(head: str, notes: str, DODA: bool = False) -> None:
    """Set up the page (wide layout, styles) and show the logos with a title and a short description.

    ``head`` and ``notes`` are inserted as HTML and must be static strings
    written by the developers, never user input.
    """
    st.set_page_config(layout="wide")
    inject_custom_styles()

    logo_eaj = Image.open(IMAGE_DIR / "LogoDesign EAJ final.png")
    logo_gestalt = Image.open(IMAGE_DIR / "GestatltReVision_Logo_mod.png")

    if DODA:
        logo_doda = Image.open(IMAGE_DIR / "DODA.png")
        col1, _, col2, col3, col4 = st.columns([0.15, 0.02, 0.53, 0.1, 0.2])
        with col2:
            _title_and_notes(head, notes)
        with col1:
            st.image(logo_doda, width="stretch")
        with col3:
            st.image(logo_eaj, width="stretch")
        with col4:
            st.image(logo_gestalt, width="stretch")
    else:
        col1, _, col2, col3 = st.columns([0.10, 0.02, 0.68, 0.2])
        with col2:
            _title_and_notes(head, notes)
        with col1:
            st.image(logo_eaj, width="stretch")
        with col3:
            st.image(logo_gestalt, width="stretch")


def _title_and_notes(head: str, notes: str) -> None:
    st.markdown('<div class="head">' + head + "</div>", unsafe_allow_html=True)
    st.markdown('<div class="desc">' + notes + "</div>", unsafe_allow_html=True)


# ---- session-state callbacks (used as ``on_click`` / ``on_change``) ------------
def click_sub_QIPs() -> None:
    """Remember that the QIP selection is committed."""
    st.session_state.commit_qips = True


def click_sub_params() -> None:
    """Remember that the parameter selection is committed."""
    st.session_state.params_submitted = True


def click_sub_params_resizing() -> None:
    """Remember that the resizing parameters are committed."""
    st.session_state.params_resizing_submitted = True


# ---- uploads -------------------------------------------------------------------
class _Borrowed:
    """A file object lent to Pillow: reading and seeking pass through, ``close`` does nothing.

    ``Image.close()`` closes the file object it was opened from, which would make the upload unusable.
    """

    def __init__(self, stream: Any):
        self._stream = stream

    def read(self, *args: Any) -> bytes:
        return self._stream.read(*args)

    def seek(self, *args: Any) -> int:
        return self._stream.seek(*args)

    def tell(self) -> int:
        return self._stream.tell()

    def close(self) -> None:
        pass


def probe_uploads(files: Iterable[Any]) -> tuple[list[Any], list[tuple[str, str]]]:
    """Check uploaded files with a cheap size probe under the toolbox pixel limit.

    Each file is opened through :func:`AT.pipeline.load_image` (which reads only the
    header), its size and mode are read and it is closed again; the upload is rewound.
    Images with more than 8 bits per channel are listed as problems too: Streamlit
    fails when it makes a preview of them.
    Returns ``(files that can be shown, [(name, reason), ...] for the others)``.
    """
    usable: list[Any] = []
    problems: list[tuple[str, str]] = []
    for file in files:
        try:
            image = pipeline.load_image(_Borrowed(file))
            try:
                deep = image.mode in pipeline.HIGH_BIT_DEPTH_MODES  # also reads the size: that is the probe
            finally:
                image.close()
            if deep:  # Streamlit cannot encode these as a preview and would crash the page
                problems.append((file.name, "more than 8 bits per channel, no preview"))
            else:
                usable.append(file)
        except pipeline.ImageTooLargeError:
            problems.append((file.name, "too large"))
        except Exception:  # noqa: BLE001 - whatever is wrong with the file, it must not crash the page
            problems.append((file.name, "cannot be read as an image"))
        finally:
            file.seek(0)
    return usable, problems


def _plain(text: str) -> str:
    """File name as inert text inside a Streamlit markdown message (no links, emphasis or HTML)."""
    return "".join("\\" + char if char in "\\`*_[]<>()#|~$&:" else char for char in text)


def unreadable_files_message(problems: Sequence[tuple[str, str]]) -> str:
    """Warning text naming the files that are not shown as thumbnails."""
    listing = "; ".join(f"{_plain(name)} ({reason})" for name, reason in problems)
    return (
        f"{len(problems)} image(s) are not shown as thumbnails: {listing}. "
        "They are still part of the calculation; images that cannot be processed get an error row in the CSV file."
    )


def safe_stem(upload_name: str) -> str:
    """File name stem of an upload that is safe as a zip entry name on every system.

    The name comes from the HTTP request, not from the file system: it may
    contain directories in either slash style, a drive letter or control
    characters, which some unzip tools would follow out of the target folder.
    """
    name = upload_name.replace("\\", "/").rsplit("/", 1)[-1]
    stem = name.rsplit(".", 1)[0] if "." in name.strip(".") else name
    stem = "".join("_" if (char in '<>:"|?*' or ord(char) < 32) else char for char in stem).strip(" .")
    return stem or "image"


def unique_png_names(stems: Iterable[str]) -> list[str]:
    """Zip entry names ``<stem>.png`` that are unique (``a.png``, ``a_1.png``, ...) in the order given.

    Names are compared case-insensitively, as unzip tools on Windows and macOS do.
    """
    used: set[str] = set()
    names: list[str] = []
    for stem in stems:
        candidate, number = stem, 0
        while f"{candidate}.png".casefold() in used:
            number += 1
            candidate = f"{stem}_{number}"
        used.add(f"{candidate}.png".casefold())
        names.append(f"{candidate}.png")
    return names
