"""Aesthetics Toolbox: quantitative image properties (QIPs) for aesthetics research.

Importing this package is cheap and never imports Streamlit. The graphical
interface lives in :mod:`AT.ui` and the ``pages/`` directory; the numerical
code is in the ``*_qips`` modules; :mod:`AT.pipeline` ties them together.
"""

# Development version towards 1.1.0. Results and output files differ from 1.0.3
# (see CHANGELOG.md), so files written by this code must not claim to be 1.0.3.
__version__ = "1.1.0.dev0"

__all__ = ["__version__"]
