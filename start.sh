#!/usr/bin/env sh
# Start the Aesthetics Toolbox on Linux or macOS.
# The first run creates a virtual environment in .venv and installs the
# dependencies; later runs start the app directly.
set -eu

cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
if ! command -v "$PYTHON" >/dev/null 2>&1; then
    echo "Python 3 was not found. Install Python 3.10 or newer, or set PYTHON=/path/to/python." >&2
    exit 1
fi

# The marker file is written only after a complete installation, so a first
# start that was interrupted or failed is repeated instead of leaving a broken
# environment behind.
if [ ! -f .venv/.installed ]; then
    echo "First start: creating the environment in .venv (this takes a few minutes) ..."
    "$PYTHON" -m venv .venv
    .venv/bin/python -m pip install --quiet --upgrade pip
    .venv/bin/python -m pip install --quiet -r requirements.txt
    : > .venv/.installed
fi

exec .venv/bin/python -m streamlit run aesthetics_toolbox.py "$@"
