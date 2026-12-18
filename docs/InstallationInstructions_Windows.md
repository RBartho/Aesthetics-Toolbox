# Installation instructions for Windows

[Back to the README](../README.md)

First download the toolbox: on the GitHub page click the green "Code" button, choose "Download ZIP" and unpack the file. All commands below are run inside the unpacked folder, the one that contains `aesthetics_toolbox.py`.

There are three ways to install. Pick one.

## Option A: start script (simplest)

Requires Python 3.10 or newer (https://www.python.org/downloads/).

In the unpacked folder, double-click `start.bat`. The first start installs everything into a private folder `.venv` and takes a few minutes; later starts are fast.

## Option B: Anaconda or Miniconda

1. If you do not already have Anaconda or Miniconda, download and install it with the default options: https://www.anaconda.com/download

2. Open an **Anaconda Prompt** (click Start, type "Anaconda Prompt", press Enter).

3. Change to the unpacked folder with the `cd` command, for example:

```shell
cd Downloads/Aesthetics-Toolbox-main
```

4. Create a Python environment with the name "aesthetics_toolbox":

```shell
conda create --name aesthetics_toolbox python=3.13 pip -y
```

5. Activate the new environment:

```shell
conda activate aesthetics_toolbox
```

6. Install the required Python packages into it:

```shell
python -m pip install -r requirements.txt
```

7. Start the toolbox:

```shell
python -m streamlit run aesthetics_toolbox.py
```

To start the toolbox again later, repeat steps 2, 3, 5 and 7.

## Option C: plain Python (venv and pip)

Open a Command Prompt (click Start, type "cmd", press Enter) in the unpacked folder and run, one line at a time:

```shell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python -m streamlit run aesthetics_toolbox.py
```

To also get the `aesthetics-toolbox` command-line tool, replace the third line with `python -m pip install ".[app]"`.

## What you should see

Your default browser opens the toolbox on your local machine:

![Screenshot of the Aesthetics Toolbox](../images/toolbox_screenshot.png)

The browser is used as an interface only. No data is uploaded to the Internet.

## If something goes wrong

- **"python" or "conda" is not recognized:** the program is not installed or not on the PATH. With Anaconda, use the Anaconda Prompt instead of the normal command prompt.
- **The browser does not open:** copy the "Local URL" printed in the terminal (usually http://localhost:8501) into your browser.
- **An image cannot be processed:** the result file names the image. Typical causes are truncated files and formats other than JPG, PNG and TIF.
- Anything else: please open an issue on GitHub and include the complete error message.
