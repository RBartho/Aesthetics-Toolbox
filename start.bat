@echo off
rem Start the Aesthetics Toolbox on Windows.
rem The first run creates a virtual environment in .venv and installs the
rem dependencies; later runs start the app directly.
setlocal
cd /d "%~dp0"

rem The marker file is written only after a complete installation, so a first
rem start that failed is repeated instead of leaving a broken environment.
if not exist ".venv\.installed" (
    echo First start: creating the environment in .venv ^(this takes a few minutes^) ...
    python -m venv .venv || goto :nopython
    ".venv\Scripts\python.exe" -m pip install --quiet --upgrade pip
    ".venv\Scripts\python.exe" -m pip install --quiet -r requirements.txt || goto :failed
    type nul > ".venv\.installed"
)

".venv\Scripts\python.exe" -m streamlit run aesthetics_toolbox.py %*
goto :eof

:nopython
echo Python was not found. Install Python 3.10 or newer from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
pause
exit /b 1

:failed
echo Installing the dependencies failed. See the messages above.
pause
exit /b 1
