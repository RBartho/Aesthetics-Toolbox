"""Importing the package must not pull in Streamlit (it is an optional dependency)."""

import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
MODULES = ["AT", "AT.pipeline", "AT.registry", "AT.results", "AT.cli"]


@pytest.mark.parametrize("module", MODULES)
def test_module_does_not_import_streamlit(module):
    code = f"import sys, {module}; sys.exit(1 if 'streamlit' in sys.modules else 0)"
    done = subprocess.run([sys.executable, "-c", code], cwd=REPO_ROOT, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr or "streamlit was imported"


def test_version_is_single_sourced():
    import AT

    assert AT.__version__ == "1.1.0.dev0"
