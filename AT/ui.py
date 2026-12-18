"""Streamlit helpers shared by all pages: styles, page heading and session callbacks.

This is the only module of the package (besides the pages) that imports Streamlit.
"""

from __future__ import annotations

from pathlib import Path

import streamlit as st
from PIL import Image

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
