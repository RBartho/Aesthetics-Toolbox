"""QIP Machine: calculate quantitative image properties for uploaded images.

The checkboxes, the CSV columns and the calculation all come from
:mod:`AT.registry` and :mod:`AT.pipeline`; this page only builds the interface.
"""

import io
import timeit
from zipfile import ZipFile

import streamlit as st

from AT import __version__, pipeline, registry, results, ui

NUM_COLUMNS = 5
LARGE_FILE_BYTES = 6e6
SLOPE_OPTIONS = ["**Redies**", "**Spehar**", "**Mather**"]

ui.build_heading(
    head="QIP Machine", notes="This is an interface to calculate Quantitative Image Properties (QIPs) for images."
)

upload_file = st.file_uploader(
    "Load image files",
    type=["jpg", "jpeg", "png", "tif"],
    accept_multiple_files=True,
    label_visibility="collapsed",
)

has_commas = any("," in file.name for file in upload_file)
has_large_files = any(file.size > LARGE_FILE_BYTES for file in upload_file)
upload_signature = [(file.name, file.size) for file in upload_file]
if st.session_state.get("upload_signature") != upload_signature:  # other files: earlier results no longer apply
    st.session_state.upload_signature = upload_signature
    st.session_state.pop("qip_download", None)


def current_context(keys: list[str], params: pipeline.QIPParams | None) -> tuple:
    """What a stored result belongs to: the uploads, the committed QIP selection and the parameters."""
    return (tuple(upload_signature), tuple(keys), params)


def render_checkboxes(select_all: bool) -> dict[str, bool]:
    """Draw the QIP checkboxes from the registry and return ``{key: checked}``."""
    columns = st.columns(NUM_COLUMNS)
    selection: dict[str, bool] = {}
    last_group: dict[int, str | None] = {}
    last_subheading: dict[int, str | None] = {}
    for spec in registry.visible_qips():
        with columns[spec.ui_column]:
            if last_group.get(spec.ui_column) != spec.group:
                st.markdown('<p class="font2">' + spec.group + "</p>", unsafe_allow_html=True)
                last_group[spec.ui_column] = spec.group
                last_subheading[spec.ui_column] = None
            if spec.subheading and last_subheading.get(spec.ui_column) != spec.subheading:
                st.write("**" + spec.subheading + "**")
                last_subheading[spec.ui_column] = spec.subheading
            selection[spec.key] = st.checkbox(
                spec.label, help=spec.help, value=select_all, key=f"qip:{spec.key}:{select_all}"
            )
    return selection


def render_parameters(selected: set[str]) -> pipeline.QIPParams | None:
    """Draw the parameter widgets of the selected QIPs; return the parameters, or ``None`` if invalid."""
    values: dict = {}
    st.divider()

    if "Slope" in selected:
        st.markdown('<p class="font2">Select Type and Parameters for Fourier Slope:</p>', unsafe_allow_html=True)
        slope_choice = st.radio("slope_selectbox", label_visibility="collapsed", options=SLOPE_OPTIONS, horizontal=True)
        values["slope_method"] = slope_choice.strip("*")
        if values["slope_method"] == "Redies":
            values["cycles_min"] = st.number_input("Enter minimal cycles/img:", value=10, step=1)
            values["cycles_max"] = st.number_input("Enter maximal cycles/img:", value=256, step=1)
            values["bin_size"] = st.number_input("Enter width of bins:", value=2, step=1)

    st.divider()

    if "Image size (pixels)" in selected:
        st.markdown(
            '<p class="font2">Select Type of Image size. Default is the sum of image height and width:</p>',
            unsafe_allow_html=True,
        )
        labels = list(results.IMAGE_SIZE_LABELS.values())
        size_label = st.radio("img_size_selectbox", label_visibility="collapsed", options=labels, horizontal=True)
        values["image_size_kind"] = next(
            kind for kind, label in results.IMAGE_SIZE_LABELS.items() if label == size_label
        )

    st.divider()

    if selected & {"Sparseness", "Variability"}:
        st.markdown('<p class="font2">Parameters for Sparseness and Variability:</p>', unsafe_allow_html=True)
    if "Sparseness" in selected:
        values["sparseness_partitions"] = st.number_input(
            "Enter Configuration for Sparseness Measure. How many image Partitions should be used?", value=22, step=1
        )
    if "Variability" in selected:
        values["variability_partitions"] = st.number_input(
            "Enter Configuration for Variability Measure. How many image Partitions should be used?", value=12, step=1
        )

    st.divider()

    if selected & {"Anisotropy", "Complexity", "PHOG-based"}:
        st.markdown(
            '<p class="font2">Parameters for PHOG Measures (Complexity, Anisotropy or PHOG-based Self-similarity):</p>',
            unsafe_allow_html=True,
        )
        col1, col2 = st.columns(2)
        with col1:
            values["phog_resize"] = st.number_input(
                "Resize images to number of pixels (-1 = no resizing):", value=-1, step=1
            )
            values["phog_bins"] = st.number_input("Number of Bins:", value=16, step=1)
            values["phog_angle"] = st.number_input("Angle:", value=360, step=1)
        with col2:
            values["phog_levels"] = int(st.radio("Number of levels", options=["1", "2", "3"], horizontal=True, index=2))
            col2a, col2b, col2c = st.columns(3)
            with col2a:
                weight1 = st.number_input("Weights for level1:", value=1, step=1)
            with col2b:
                weight2 = st.number_input("Weights for level2:", value=1, step=1)
            with col2c:
                weight3 = st.number_input("Weights for level3:", value=1, step=1)
            values["phog_weights"] = (weight1, weight2, weight3)

    try:
        return pipeline.QIPParams(**values)
    except ValueError as error:
        st.error(f"Invalid parameter: {error}")
        return None


def format_remaining(start: float, completed: int, total: int) -> tuple[str, str]:
    """Remaining time as (hours, minutes) text; unknown ("...") until three images are done."""
    if completed < 3:
        return "...", "..."
    minutes = int(round(((timeit.default_timer() - start) / completed) * (total - completed) / 60))
    return str(minutes // 60), str(minutes % 60)


def run_calculation(files, keys: list[str], params: pipeline.QIPParams, zip_name: str, context: tuple) -> None:
    """Process all uploaded files with a progress display and store the zip for download."""
    header = results.header_row(registry.columns_for(keys))
    placeholder = st.empty()
    placeholder_qip = st.empty()
    placeholder_remaining_time = st.empty()
    progress_bar = st.progress(0)
    outcomes: list[pipeline.ImageResult] = []
    expected_h, expected_m = "...", "..."
    num_images = len(files)

    with st.spinner("Operation in progress. Please wait and don't refresh your browser."):
        start = timeit.default_timer()
        for n, file in enumerate(files):
            file_name = results.sanitize_filename(file.name)
            placeholder.text(
                "Number of completed images: " + str(n) + "     Number of remaining images: " + str(num_images - n)
            )
            placeholder_remaining_time.text("Remaining time: " + expected_h + " hours and  " + expected_m + " minutes.")

            def show_qip(spec: registry.QIPSpec, file_name: str = file_name) -> None:
                shown = spec.columns[0] if len(spec.columns) == 1 else spec.key
                placeholder_qip.text("Calculating image: " + file_name + "   Calculating QIP:  " + shown)

            outcomes.append(pipeline.process_image(file, file.name, keys, params, show_qip))
            expected_h, expected_m = format_remaining(start, n + 1, num_images)
            progress_bar.progress(int((n + 1) / num_images * 100))
        placeholder.text("")

    csv_text = results.rows_to_csv_text(header, [outcome.row for outcome in outcomes], excel_hint=True)
    params_text = results.parameters_csv_text(params, keys, __version__)
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as zip_file:
        zip_file.writestr("QIP_results.csv", csv_text)
        zip_file.writestr("QIP_parameters_used_and_Toolbox_version.csv", params_text)
    st.session_state.qip_download = {
        "zip": buffer.getvalue(),
        "name": zip_name,
        "failed": [(outcome.name, outcome.error) for outcome in outcomes if not outcome.ok],
        "color_profile": any(outcome.has_icc_profile for outcome in outcomes),
        "high_bit_depth": [outcome.name for outcome in outcomes if outcome.has_high_bit_depth],
        "context": context,
    }


def show_download(context: tuple) -> None:
    """Show the outcome of the last calculation, if it belongs to the current uploads, selection and parameters."""
    download = st.session_state.get("qip_download")
    if not download:
        return
    if download.get("context") != context:  # selection or parameters changed since: the stored zip would mislead
        st.session_state.pop("qip_download", None)
        return
    if download["color_profile"]:
        st.warning(
            "Some images have specific color profiles (e.g. Photoshop RGB or similar). Make sure that all your "
            "images have the same color profile as this may affect the QIP results.",
            icon="⚠️",
        )
    if download["high_bit_depth"]:
        st.warning(
            f"{len(download['high_bit_depth'])} image(s) have more than 8 bits per channel. The toolbox converts "
            "them by clipping, not scaling, so their QIP values are not meaningful. "
            "Convert such images to 8 bit first.",
            icon="⚠️",
        )
        with st.expander("Show images with more than 8 bits per channel"):
            st.text("\n".join(download["high_bit_depth"]))
    if download["failed"]:
        st.warning(
            f"{len(download['failed'])} image(s) could not be processed. "
            "Their rows in the CSV file contain an error message.",
            icon="⚠️",
        )
        with st.expander("Show images that could not be processed"):
            st.text("\n".join(f"{name}: {reason}" for name, reason in download["failed"]))
    st.success(
        "Calculations finished. A zip file with the calculated QIPs and used parameters is ready for download.",
        icon="✅",
    )
    st.download_button("Download Results", file_name=download["name"], data=download["zip"])


if upload_file:
    st.write("Examples of loaded images:")
    # st.image decodes with plain PIL.Image.open, without our pixel limit: show only what passes the probe
    thumbnails, unshown = ui.probe_uploads(upload_file[:20])
    if thumbnails:
        st.image(thumbnails, width=120)
    if unshown:
        st.warning(ui.unreadable_files_message(unshown), icon="⚠️")

    if has_large_files:
        st.warning(
            "Some loaded images are quite large (more than 6 MB). Consider reducing their size, as for most QIPs the "
            "calculation time increases (exponentially) with the image resolution.",
            icon="⚠️",
        )
    if has_commas:
        st.warning(
            "Commas found in image filenames. This is not recommended as commas are the delimiters in the result.csv "
            "file. Commas will be replaced with underscores in the image names in the CSV file.",
            icon="⚠️",
        )

    zip_file_name = st.text_input(
        "Type filename for download:",
        value="results.zip",
        help="File should have .zip extension to be recognized by standard software.",
        label_visibility="visible",
    )

    st.divider()
    select_all = st.checkbox("Calculate all QIPs")

    with st.form("QIP Selection"):
        st.markdown('<p class="subhead">Choose QIPs to calculate:</p>', unsafe_allow_html=True)
        selection = render_checkboxes(select_all)
        st.form_submit_button("**Commit selection**", on_click=ui.click_sub_QIPs, width="stretch")

    selected_keys = [key for key, checked in selection.items() if checked]
    params = None

    if st.session_state.get("commit_qips"):
        needs_parameters = set(selected_keys) & {
            "Sparseness",
            "Variability",
            "Anisotropy",
            "Complexity",
            "PHOG-based",
            "Slope",
            "Image size (pixels)",
        }
        if needs_parameters:
            params = render_parameters(set(selected_keys))
            if st.button("**Commit parameter selection**"):
                st.session_state.params_submitted = True
        else:
            params = pipeline.QIPParams()
            ui.click_sub_params()

    if st.session_state.get("params_submitted") and params is not None:
        st.divider()
        if st.button("**Run calculation**"):
            if selected_keys:
                run_calculation(
                    upload_file,
                    selected_keys,
                    params,
                    zip_file_name.strip() or "results.zip",
                    current_context(selected_keys, params),
                )
            else:
                st.write("Select QIP(s) to compute first.")

    show_download(current_context(selected_keys, params))
