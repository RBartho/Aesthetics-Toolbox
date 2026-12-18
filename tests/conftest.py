import json
import warnings
from functools import lru_cache
from pathlib import Path

import pytest

from tests.qip_calls import ImageCase

GOLDEN = Path(__file__).resolve().parent / "golden" / "reference.json"


@pytest.fixture(scope="session")
def reference():
    return json.loads(GOLDEN.read_text())


@lru_cache(maxsize=None)
def _case(name):
    return ImageCase(name)


@pytest.fixture
def image_case():
    """Factory returning the (session-cached) :class:`ImageCase` for a file name."""
    return _case


@pytest.fixture(autouse=True)
def _isolated_pages_manager(monkeypatch):
    """Streamlit's AppTest caches "does the script have a pages directory" process-wide.

    A test that runs a wrapper script from a temporary directory would otherwise
    change what a later test of the real app sees (st.page_link then fails).
    """
    try:
        from streamlit.runtime.pages_manager import PagesManager
    except ImportError:  # the core tests run without streamlit
        return
    monkeypatch.setattr(PagesManager, "uses_pages_directory", None)


@pytest.fixture(autouse=True)
def _quiet_numerics():
    # The numerical code emits harmless RuntimeWarnings (log of zero etc.).
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        yield
