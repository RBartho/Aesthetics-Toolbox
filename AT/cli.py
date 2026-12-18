"""Command line interface: ``python -m AT`` or ``aesthetics-toolbox``.

Sub-commands
------------
``qips``       calculate QIPs for images and write a CSV file
``list-qips``  show the selectable QIPs, their keys and CSV columns
``app``        start the Streamlit web app (needs the ``app`` extra)

This module does not import Streamlit, pandas or tqdm.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import multiprocessing
import os
import subprocess
import sys
from collections import Counter
from collections.abc import Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path

from AT import __version__, pipeline, registry, results

IMAGE_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp"})
APP_SCRIPT = Path(__file__).resolve().parent.parent / "aesthetics_toolbox.py"
PARAMETER_FILE_SUFFIX = "_parameters_used_and_Toolbox_version.csv"


class CLIError(Exception):
    """A user error that is reported as a one-line message (exit status 2)."""


class BatchAborted(Exception):
    """A batch stopped early (a worker process died). Rows already written are kept; exit status 1."""


# ---- image discovery ---------------------------------------------------------
def collect_images(paths: Sequence[str], recursive: bool = False) -> list[tuple[str, Path]]:
    """Expand files and directories into a sorted list of ``(name, path)``.

    A file argument is used as given. A directory contributes the image files
    (by extension) it contains, including sub-directories with ``recursive``.
    The name is what appears in the ``img_file`` column: the file name for a
    file argument and the path relative to the directory otherwise, so that
    images in different sub-directories stay distinguishable. The list is
    sorted by path, so the output order does not depend on the file system or
    on the number of jobs.
    """
    found: dict[Path, str] = {}
    for argument in paths:
        path = Path(argument)
        if path.is_file():
            found.setdefault(path.resolve(), path.name)
        elif path.is_dir():
            walker = path.rglob("*") if recursive else path.glob("*")
            for candidate in walker:
                if candidate.is_file() and candidate.suffix.lower() in IMAGE_EXTENSIONS:
                    found.setdefault(candidate.resolve(), candidate.relative_to(path).as_posix())
        else:
            raise CLIError(f"No such file or directory: {argument}")

    ordered = sorted(found.items(), key=lambda item: str(item[0]))
    names = [results.sanitize_filename(name) for _, name in ordered]
    duplicates = sorted(name for name, count in Counter(names).items() if count > 1)
    if duplicates:
        raise CLIError(
            "Several images would get the same name in the result file: "
            + ", ".join(duplicates)
            + ". Rename them or process them separately."
        )
    return [(name, path) for name, (path, _) in zip(names, ordered)]


# ---- parsing -----------------------------------------------------------------
def parse_qip_selection(text: str) -> list[str]:
    """Turn ``"all"`` or a comma-separated list of keys into canonical keys (``all`` may be combined with extras)."""
    keys: list[str] = []
    for token in (part.strip() for part in text.split(",")):
        if not token:
            continue
        if token == "all":
            keys.extend(registry.all_keys())
            continue
        try:
            keys.append(registry.canonical_key(token))
        except KeyError as error:
            raise CLIError(error.args[0]) from None
    if not keys:
        raise CLIError("No QIPs selected.")
    return list(dict.fromkeys(keys))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aesthetics-toolbox",
        description="Quantitative image properties (QIPs) for aesthetics research.",
    )
    parser.add_argument("--version", action="version", version=f"aesthetics-toolbox {__version__}")
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    qips = commands.add_parser(
        "qips",
        help="calculate QIPs for images and write a CSV file",
        description="Calculate QIPs for image files and write one CSV row per image. "
        "Rows are written as they are finished, sorted by path.",
    )
    qips.add_argument("paths", nargs="+", metavar="PATH", help="image file or directory (repeatable)")
    qips.add_argument(
        "-o", "--output", default="QIP_results.csv", metavar="CSV", help="result file (default: %(default)s)"
    )
    qips.add_argument("-r", "--recursive", action="store_true", help="also search sub-directories of directory PATHs")
    qips.add_argument(
        "--qips",
        default="all",
        metavar="KEYS",
        help="'all' (the QIPs of the QIP Machine, default) or comma-separated keys; see list-qips",
    )
    qips.add_argument(
        "-j", "--jobs", type=int, default=1, metavar="N", help="parallel processes, 0 = all cores (default: 1)"
    )
    qips.add_argument(
        "--resume",
        action="store_true",
        help="append to an existing result file and skip images already listed in it "
        "(images that failed earlier are skipped too)",
    )
    qips.add_argument("--overwrite", action="store_true", help="replace an existing result file")
    qips.add_argument("--excel-hint", action="store_true", help="start the file with the line 'sep=,' for Excel")

    params = qips.add_argument_group("QIP parameters (defaults are those of the QIP Machine)")
    defaults = pipeline.QIPParams()
    params.add_argument(
        "--slope-method",
        choices=pipeline.SLOPE_METHODS,
        default=defaults.slope_method,
        help="method for the QIP 'Slope' (default: %(default)s)",
    )
    params.add_argument(
        "--cycles-min",
        type=int,
        default=defaults.cycles_min,
        help="Redies slope: minimal cycles/image (default: %(default)s)",
    )
    params.add_argument(
        "--cycles-max",
        type=int,
        default=defaults.cycles_max,
        help="Redies slope: maximal cycles/image (default: %(default)s)",
    )
    params.add_argument(
        "--bin-size", type=int, default=defaults.bin_size, help="Redies slope: width of bins (default: %(default)s)"
    )
    params.add_argument(
        "--image-size-kind",
        choices=pipeline.IMAGE_SIZE_KINDS,
        default=defaults.image_size_kind,
        help="type of 'Image size' (default: %(default)s)",
    )
    params.add_argument(
        "--sparseness-partitions", type=int, default=defaults.sparseness_partitions, help="(default: %(default)s)"
    )
    params.add_argument(
        "--variability-partitions", type=int, default=defaults.variability_partitions, help="(default: %(default)s)"
    )
    params.add_argument(
        "--phog-resize",
        type=int,
        default=defaults.phog_resize,
        help="PHOG: resize to this many pixels, -1 = off (default: %(default)s)",
    )
    params.add_argument(
        "--phog-bins", type=int, default=defaults.phog_bins, help="PHOG: number of bins (default: %(default)s)"
    )
    params.add_argument(
        "--phog-angle",
        type=int,
        default=defaults.phog_angle,
        choices=(180, 360),
        help="PHOG: range of angles (default: %(default)s)",
    )
    params.add_argument(
        "--phog-levels",
        type=int,
        default=defaults.phog_levels,
        choices=(1, 2, 3),
        help="PHOG: number of levels (default: %(default)s)",
    )
    params.add_argument(
        "--phog-weights",
        type=int,
        nargs=3,
        default=list(defaults.phog_weights),
        metavar=("W1", "W2", "W3"),
        help="PHOG: weights of the three levels (default: 1 1 1)",
    )
    qips.set_defaults(handler=_command_qips)

    listing = commands.add_parser("list-qips", help="show the selectable QIPs")
    listing.set_defaults(handler=_command_list_qips)

    app = commands.add_parser("app", help="start the Streamlit web app")
    app.add_argument("streamlit_args", nargs=argparse.REMAINDER, help="further options passed to `streamlit run`")
    app.set_defaults(handler=_command_app)
    return parser


def params_from_args(args: argparse.Namespace) -> pipeline.QIPParams:
    try:
        return pipeline.QIPParams(
            slope_method=args.slope_method,
            cycles_min=args.cycles_min,
            cycles_max=args.cycles_max,
            bin_size=args.bin_size,
            image_size_kind=args.image_size_kind,
            sparseness_partitions=args.sparseness_partitions,
            variability_partitions=args.variability_partitions,
            phog_resize=args.phog_resize,
            phog_bins=args.phog_bins,
            phog_angle=args.phog_angle,
            phog_levels=args.phog_levels,
            phog_weights=tuple(args.phog_weights),
        )
    except ValueError as error:
        raise CLIError(f"Invalid parameter: {error}") from None


# ---- qips --------------------------------------------------------------------
def _process_task(task: tuple[str, str, list[str], pipeline.QIPParams]) -> pipeline.ImageResult:
    """Worker: one image (module level so that it can be pickled for the process pool)."""
    name, path, keys, params = task
    return pipeline.process_image(path, name, keys, params)


def iter_results(
    tasks: list[tuple[str, str, list[str], pipeline.QIPParams]], jobs: int
) -> Iterator[pipeline.ImageResult]:
    """Yield results in task order, calculating in ``jobs`` processes."""
    if jobs <= 1 or len(tasks) <= 1:
        for task in tasks:
            yield _process_task(task)
        return
    context = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(max_workers=min(jobs, len(tasks)), mp_context=context) as pool:
        yield from pool.map(_process_task, tasks, chunksize=1)


def check_resumable_parameters(sidecar: Path, expected: list[list[str]], output: Path) -> None:
    """Refuse to continue ``output`` if its parameter file differs from the rows this run would write."""
    hint = "Use another output file or --overwrite."
    if not sidecar.is_file():
        raise CLIError(
            f"Cannot resume {output}: the parameter file {sidecar.name} is missing, so it is unknown how the "
            f"existing rows were calculated. {hint}"
        )
    with open(sidecar, newline="", encoding="utf-8") as handle:
        found = [row for row in csv.reader(handle)]
    for number in range(max(len(found), len(expected))):
        old = found[number] if number < len(found) else None
        new = expected[number] if number < len(expected) else None
        if old != new:
            describe = lambda row: ",".join(row) if row is not None else "(nothing)"  # noqa: E731
            raise CLIError(
                f"Cannot resume {output}: it was calculated with other parameters or another toolbox version. "
                f"First difference in {sidecar.name}, line {number + 1}: existing '{describe(old)}', "
                f"this run '{describe(new)}'. {hint}"
            )


def run_batch(
    images: Sequence[tuple[str, Path]],
    output: str | os.PathLike[str],
    keys: Sequence[str],
    params: pipeline.QIPParams,
    *,
    jobs: int = 1,
    resume: bool = False,
    overwrite: bool = False,
    excel_hint: bool = False,
) -> list[pipeline.ImageResult]:
    """Calculate ``keys`` for ``images`` (``(name, path)`` pairs) and write the CSV and its parameter file.

    Rows are appended and flushed one by one, in the order of ``images``. With
    ``resume`` an existing result file is continued and images already listed
    in it are skipped. Progress goes to stderr. Returns the failed images.
    Raises :class:`CLIError` if the output file exists and neither ``resume``
    nor ``overwrite`` is set, or if a file to resume has different columns or
    was calculated with other parameters or another toolbox version (judged by
    its parameter file, which is left untouched on resume). Raises
    :class:`BatchAborted` if a worker process dies; finished rows stay in the
    file and the run can be continued with ``resume``.
    """
    output = Path(output)
    keys = list(keys)
    header = results.header_row(registry.columns_for(keys))
    append = False
    if output.exists() and output.stat().st_size > 0:
        if resume:
            if results.read_result_header(output) != header:
                raise CLIError(
                    f"{output} was written with different QIPs or parameters (its columns do not match). "
                    "Use the same QIPs as before, or another output file."
                )
            sidecar = output.with_name(output.stem + PARAMETER_FILE_SUFFIX)
            check_resumable_parameters(sidecar, results.parameter_rows(params, keys, __version__), output)
            results.drop_incomplete_last_row(output)
            done = results.read_processed_names(output)
            images = [(name, path) for name, path in images if name not in done]
            append = True
        elif not overwrite:
            raise CLIError(f"{output} already exists. Use --resume to continue it or --overwrite to replace it.")

    if not append:
        sidecar = output.with_name(output.stem + PARAMETER_FILE_SUFFIX)
        sidecar.write_text(results.parameters_csv_text(params, keys, __version__), encoding="utf-8")

    jobs = jobs if jobs > 0 else (os.cpu_count() or 1)
    tasks = [(name, str(path), keys, params) for name, path in images]
    failed: list[pipeline.ImageResult] = []
    total = len(tasks)
    print(f"Calculating {len(keys)} QIP(s) for {total} image(s) with {jobs} job(s).", file=sys.stderr)

    high_bit_depth: list[str] = []
    finished = 0
    with results.ResultsWriter(output, header, excel_hint=excel_hint, append=append) as writer:
        try:
            for number, outcome in enumerate(iter_results(tasks, jobs), start=1):
                writer.write_row(outcome.row)
                finished = number
                print(
                    f"[{number}/{total}] {outcome.name} {'ok' if outcome.ok else 'FAILED'}", file=sys.stderr, flush=True
                )
                if not outcome.ok:
                    failed.append(outcome)
                    print(f"    {outcome.error}", file=sys.stderr)
                if outcome.has_high_bit_depth:
                    high_bit_depth.append(outcome.name)
                    print(
                        f"    WARNING: {outcome.name} has more than 8 bits per channel (clipped, see below).",
                        file=sys.stderr,
                    )
        except BrokenProcessPool:
            raise BatchAborted(
                f"A worker process died (probably out of memory) after {finished} of {total} image(s) were finished. "
                f"The finished rows are kept in {output}. Continue the run with --resume; "
                "fewer --jobs need less memory."
            ) from None

    if high_bit_depth:
        print(
            f"WARNING: {len(high_bit_depth)} image(s) have more than 8 bits per channel. The toolbox converts them "
            "by clipping, not scaling, so their QIP values are not meaningful. Convert such images to 8 bit first.",
            file=sys.stderr,
        )

    if failed:
        print(f"{len(failed)} of {total} image(s) could not be processed.", file=sys.stderr)
    return failed


def _command_qips(args: argparse.Namespace) -> int:
    keys = parse_qip_selection(args.qips)
    params = params_from_args(args)
    images = collect_images(args.paths, args.recursive)
    if not images:
        raise CLIError("No image files found. Use --recursive to search sub-directories.")
    failed = run_batch(
        images,
        args.output,
        keys,
        params,
        jobs=args.jobs,
        resume=args.resume,
        overwrite=args.overwrite,
        excel_hint=args.excel_hint,
    )
    return 1 if failed else 0


# ---- list-qips ---------------------------------------------------------------
def _command_list_qips(args: argparse.Namespace) -> int:
    rows = [("KEY", "COLUMNS", "GROUP")]
    for spec in registry.QIPS:
        group = spec.group if spec.visible else f"{spec.group} (command line and script only)"
        rows.append((spec.key, "; ".join(spec.columns), group))
    widths = [max(len(row[i]) for row in rows) for i in range(2)]
    for key, columns, group in rows:
        print(f"{key.ljust(widths[0])}  {columns.ljust(widths[1])}  {group}")
    return 0


# ---- app ---------------------------------------------------------------------
def _command_app(args: argparse.Namespace) -> int:
    if importlib.util.find_spec("streamlit") is None:
        print(
            "The web app needs Streamlit, which is not installed.\n"
            "Install it with:  pip install 'aesthetics-toolbox[app]'   (or: pip install streamlit)",
            file=sys.stderr,
        )
        return 1
    if not APP_SCRIPT.exists():
        print(
            f"Cannot find {APP_SCRIPT.name} next to the AT package. The web app is only available in a source "
            "checkout of the repository.",
            file=sys.stderr,
        )
        return 1
    return subprocess.call([sys.executable, "-m", "streamlit", "run", str(APP_SCRIPT), *args.streamlit_args])


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point; returns the process exit status (0 success, 1 failed images, 2 usage error)."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.handler(args)
    except CLIError as error:
        print(f"aesthetics-toolbox: error: {error}", file=sys.stderr)
        return 2
    except BatchAborted as error:
        print(f"aesthetics-toolbox: {error}", file=sys.stderr)
        return 1
    except pipeline.WeightsIntegrityError as error:
        print(f"aesthetics-toolbox: error: {error}", file=sys.stderr)
        return 2
