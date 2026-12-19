"""Result formatting: rounding, file names, CSV output and the parameter file.

Nothing here imports Streamlit, so the command line, the HPC script and the
web app all write byte-identical result files.

CSV layout
----------
``img_file``, one column per calculated QIP value, then the three flag columns
``gray_scale``, ``upscaled`` and ``external_color_profile_found``. Rows end in
``\\n`` and have **no trailing comma** (the legacy GUI wrote one on data rows,
which made pandas shift the columns).
"""

from __future__ import annotations

import csv
import io
import os
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import IO, TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from AT.pipeline import QIPParams

FILE_COLUMN = "img_file"
FLAG_COLUMNS: tuple[str, str, str] = ("gray_scale", "upscaled", "external_color_profile_found")
ERROR_MESSAGE = "This image could not be processed. Check image properties (image may be truncated)"
EXCEL_HINT = "sep=,"

#: Image-size variants as the QIP Machine shows them, keyed by the ``kind`` argument of ``image_size``.
IMAGE_SIZE_LABELS: dict[str, str] = {
    "sum": "Sum of height and width",
    "num_pixel": "Product of height and width (number of pixels)",
    "diagonal": "Image diagonal",
    "average": "Average of height and width",
    "minimum": "Minimum of height and width",
    "maximum": "Maximum of height and width",
}


def custom_round(num):
    """Round a QIP value the way the published toolbox does.

    Values below 1 keep three digits after the first non-zero digit, because the
    QIPs span very different ranges; all other values keep three decimals.

    This is a verbatim copy of the legacy ``AT_misc.custom_round`` and defines
    what ends up in the CSV files. Its quirks are deliberate: the exponent is
    read from the last two characters of the scientific notation, so for
    negative numbers below 1 the sign of the exponent is ignored, and for
    ``nan`` the value is returned unchanged. Do not "fix" it: published values
    would no longer be reproducible.
    """
    if num < 1:
        # convert to scientific notation
        scientific_notation = f"{num:e}"
        # get the e-value
        e_val = scientific_notation[-2:]
        return np.round(num, 3 + int(e_val))

    else:
        return np.round(num, 3)


def sanitize_filename(name: str) -> str:
    """Return ``name`` as it is written to the ``img_file`` column (commas become underscores)."""
    return name.replace(",", "_")


def header_row(columns: Iterable[str]) -> list[str]:
    """The CSV header for the given QIP column names."""
    return [FILE_COLUMN, *columns, *FLAG_COLUMNS]


def error_row(name: str) -> list[str]:
    """The row written for an image that could not be processed."""
    return [sanitize_filename(name), ERROR_MESSAGE]


def rows_to_csv_text(header: Sequence[str], rows: Iterable[Sequence[str]], excel_hint: bool = False) -> str:
    """Render a complete result file as text (used for the GUI download)."""
    buffer = io.StringIO()
    if excel_hint:
        buffer.write(EXCEL_HINT + "\n")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return buffer.getvalue()


class ResultsWriter:
    """Append result rows to a CSV file, one flushed row at a time.

    Rows are flushed as they are written, so an interrupted run loses nothing
    that was already finished. When ``append`` is true the file must already
    contain a header; nothing but the new rows is written.

    Use as a context manager::

        with ResultsWriter(path, header, excel_hint=True) as out:
            out.write_row(cells)
    """

    def __init__(
        self, path: str | os.PathLike[str], header: Sequence[str], excel_hint: bool = False, append: bool = False
    ):
        self.path = Path(path)
        self._header = list(header)
        self._excel_hint = excel_hint
        self._append = append
        self._file: IO[str] | None = None
        self._writer = None

    def __enter__(self) -> ResultsWriter:
        self._file = open(self.path, "a" if self._append else "w", newline="", encoding="utf-8")
        self._writer = csv.writer(self._file, lineterminator="\n")
        if not self._append:
            if self._excel_hint:
                self._file.write(EXCEL_HINT + "\n")
            self._writer.writerow(self._header)
            self._file.flush()
        return self

    def write_row(self, cells: Sequence[str]) -> None:
        """Write one row and flush it to disk."""
        if self._file is None or self._writer is None:
            raise RuntimeError("ResultsWriter must be used as a context manager")
        self._writer.writerow(cells)
        self._file.flush()

    def __exit__(self, *exc_info) -> None:
        if self._file is not None:
            self._file.close()
            self._file = None


def _is_excel_hint(row: list[str]) -> bool:
    """Whether a parsed row is the ``sep=,`` line (the csv module splits it at the comma)."""
    return row == ["sep=", ""]


def read_result_header(path: str | os.PathLike[str]) -> list[str]:
    """Return the header row of a result file, skipping the optional ``sep=,`` line."""
    with open(path, newline="", encoding="utf-8") as handle:
        for row in csv.reader(handle):
            if _is_excel_hint(row):
                continue
            return row
    return []


def read_processed_names(path: str | os.PathLike[str]) -> set[str]:
    """Return the ``img_file`` values already present in a result file (for ``--resume``)."""
    names: set[str] = set()
    with open(path, newline="", encoding="utf-8") as handle:
        rows = csv.reader(handle)
        for row in rows:
            if _is_excel_hint(row):
                continue
            break  # the header
        for row in rows:
            if row:
                names.add(row[0])
    return names


def parameter_rows(params: QIPParams, selected_keys: Iterable[str], version: str) -> list[list[str]]:
    """Rows of the "parameters used and toolbox version" file.

    Only the parameters of QIPs that were actually selected are listed.
    """
    keys = set(selected_keys)
    rows: list[list[str]] = [["Aesthetics Toolbox version used:", version]]

    if "Slope" in keys:
        rows.append(["Fourier Slope Type:", params.slope_method])
    if ("Slope" in keys and params.slope_method == "Redies") or "Slope Redies" in keys:
        rows.append(["Fourier Slope Redies min cycles:", str(params.cycles_min)])
        rows.append(["Fourier Slope Redies max cycles:", str(params.cycles_max)])
        rows.append(["Fourier Slope Redies width of bins:", str(params.bin_size)])
    if "Sparseness" in keys:
        rows.append(["Parameter for Sparseness:", str(params.sparseness_partitions)])
    if "Variability" in keys:
        rows.append(["Parameter for Variability:", str(params.variability_partitions)])
    if keys & {"PHOG-based", "Complexity", "Anisotropy"}:
        w1, w2, w3 = params.phog_weights
        rows.append(["Parameter for PHOG: Resize images to number of pixels:", str(params.phog_resize)])
        rows.append(["Parameter for PHOG: Number of bins:", str(params.phog_bins)])
        rows.append(["Parameter for PHOG: Range of angles:", str(params.phog_angle)])
        rows.append(["Parameter for PHOG: Number of levels:", str(params.phog_levels)])
        rows.append(["Parameter for PHOG: Weight Level 1:", str(w1)])
        rows.append(["Parameter for PHOG: Weight Level 2:", str(w2)])
        rows.append(["Parameter for PHOG: Weight Level 3:", str(w3)])
    if "Image size (pixels)" in keys:
        rows.append(["Type of Image size:", IMAGE_SIZE_LABELS[params.image_size_kind]])
    return rows


def parameters_csv_text(params: QIPParams, selected_keys: Iterable[str], version: str) -> str:
    """The parameter file as text."""
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator="\n").writerows(parameter_rows(params, selected_keys, version))
    return buffer.getvalue()


def drop_incomplete_last_row(path: str | os.PathLike[str]) -> None:
    """Cut off a final line without a line break (left behind if a run was killed while writing).

    Called before appending to an existing result file, so that the new rows
    start on a fresh line and the unfinished image is calculated again.
    """
    with open(path, "rb+") as handle:
        data = handle.read()
        if not data or data.endswith(b"\n"):
            return
        handle.truncate(data.rfind(b"\n") + 1)
