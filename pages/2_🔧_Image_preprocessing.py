"""Image preprocessing: resizing, cropping, padding and colour rotation of uploaded images."""

import io
import math
from pathlib import Path
from zipfile import ZipFile

import streamlit as st

from AT import resize_functions, ui
from AT.pipeline import load_image, max_image_pixels

ui.build_heading(
    head="Resizing, Cropping, Padding, Color rotation",
    notes="Common options for image preprocessing in aesthetic research.",
)

# The radio options and the branches below must use the very same strings.
LONGER_SIDE = "**Resize longer side**"
SHORTER_SIDE = "**Resize shorter side**"
WIDTH = "**Resize image width**"
HEIGHT = "**Resize image height**"
FIT_DISPLAY = "**Resize to fit display**"
NUM_PIXELS = "**Resize to number of pixel**"
FIXED_RESOLUTION = "**Resize to fixed resolution**"
IMAGE_SIZE = "**Resize to image size**"
PADDING = "**Padding to square**"
CROP_SQUARE = "**Center crop to square**"
CROP_POWER_OF_TWO = "**Center crop to power of two**"
COLOR_ROTATION = "**Color rotation in Lab color space**"

upload_file = st.file_uploader(
    "Load image files",
    type=["jpg", "png", "jpeg", "tif"],
    accept_multiple_files=True,
    label_visibility="collapsed",
)

if upload_file:
    st.write("Examples of loaded images:")
    # st.image decodes with plain PIL.Image.open, without our pixel limit: show only what passes the probe
    thumbnails, unshown = ui.probe_uploads(upload_file[:20])
    if thumbnails:
        st.image(thumbnails, width=120)
    if unshown:
        st.warning(ui.unreadable_files_message(unshown), icon="⚠️")

st.divider()

resizing_selectbox = st.session_state.get("resizing_selectbox", None)
if upload_file:
    st.markdown('<p class="font2">Select the type of resizing:</p>', unsafe_allow_html=True)

    resizing_selectbox = st.radio(
        "sacling_selectbox",
        label_visibility="collapsed",
        options=[
            LONGER_SIDE,
            SHORTER_SIDE,
            WIDTH,
            HEIGHT,
            FIT_DISPLAY,
            NUM_PIXELS,
            FIXED_RESOLUTION,
            IMAGE_SIZE,
            PADDING,
            CROP_SQUARE,
            CROP_POWER_OF_TWO,
            COLOR_ROTATION,
        ],
        # use two spaces before "\n" to get a line break
        captions=[
            "Resize longer side  \n while maintaining  \n aspect ratio.",
            "Resize shorter side  \n while maintaining  \n aspect ratio.",
            "Resize width  \n while maintaining  \n aspect ratio.",
            "Resize height  \n while maintaining  \n aspect ratio.",
            "Fit image to resolution  \n on the given display while  \n maintaining aspect ratio.",
            "Resize image to a given number  \n of pixels while maintaining  \n aspect ratio.",
            "Resize image to the given resolution  \n  **not** maintaining the  \n aspect ratio.",
            "Resize image to the given  \n image size (width+height) maintaining the  \n aspect ratio.",
            "Pad image to square using  \n the mean gray values or the  \n mean RGB values, resizing optional.",
            "Center crop image to  \n largest possible square  \n image.",
            "Center crop image to  \n largest square with side  \n length of power of two.",
            "Rotate the color of  \n all images to a specified  \n degree in the Lab color space.",
        ],
        horizontal=True,
    )

    st.session_state.resizing_selectbox = resizing_selectbox


def pixel_input(label: str, value: int, help: str | None = None) -> int:
    """A whole-number input, so that a typo cannot crash the page."""
    return int(st.number_input(label, value=value, step=1, help=help))


params: dict[str, int] = {}
if resizing_selectbox in (CROP_SQUARE, CROP_POWER_OF_TWO):
    st.session_state.params_resizing_submitted = True  # nothing to configure, so no form (it needs a submit button)
elif resizing_selectbox:
    with st.form("Parameter for Resizing"):
        commit_label = "**Commit resize parameter selection**"
        if resizing_selectbox == LONGER_SIDE:
            st.markdown('<p class="font2">Parameters for resizing longer side:</p>', unsafe_allow_html=True)
            params["longer_side"] = pixel_input("To how many pixels should the longer side be resized?:", 1024)
        elif resizing_selectbox == SHORTER_SIDE:
            st.markdown('<p class="font2">Parameters for resizing shorter side:</p>', unsafe_allow_html=True)
            params["shorter_side"] = pixel_input("To how many pixels should the shorter side be resized?:", 1024)
        elif resizing_selectbox == WIDTH:
            st.markdown('<p class="font2">Parameters for resizing image width:</p>', unsafe_allow_html=True)
            params["img_width"] = pixel_input("To how many pixels should the image width be resized?:", 1024)
        elif resizing_selectbox == HEIGHT:
            st.markdown('<p class="font2">Parameters for resizing image height:</p>', unsafe_allow_html=True)
            params["img_height"] = pixel_input("To how many pixels should the image height be resized?:", 1024)
        elif resizing_selectbox == FIT_DISPLAY:
            st.markdown('<p class="font2">Parameters for resizing to fit display:</p>', unsafe_allow_html=True)
            params["disp_width"] = pixel_input("Whats is the width of the display you want to fit?:", 1920)
            params["disp_height"] = pixel_input("Whats is the height of the display you want to fit?:", 1080)
        elif resizing_selectbox == NUM_PIXELS:
            st.markdown('<p class="font2">Parameters for resizing to number of pixels:</p>', unsafe_allow_html=True)
            params["num_pixels"] = pixel_input(
                "To how many pixels should the image be resized?:", 100000, help="Number of pixels = height*width"
            )
        elif resizing_selectbox == FIXED_RESOLUTION:
            st.markdown('<p class="font2">Parameters for resizing to fixed resolution:</p>', unsafe_allow_html=True)
            params["img_width"] = pixel_input("To what width do you want to resize the images?:", 1024)
            params["img_height"] = pixel_input("To what height do you want to resize the images?:", 1024)
        elif resizing_selectbox == IMAGE_SIZE:
            st.markdown('<p class="font2">Parameters for resizing to image size:</p>', unsafe_allow_html=True)
            params["des_img_size"] = pixel_input("To what image size do you want to resize the images?:", 1024)
        elif resizing_selectbox == PADDING:
            st.markdown('<p class="font2">Parameters for padding image to square:</p>', unsafe_allow_html=True)
            params["pad_resize_to"] = pixel_input(
                "Do you want to resize the longer image side before padding (-1 = no resizing, or enter the desired "
                "pixel lenght for the longer side)?:",
                -1,
            )
        elif resizing_selectbox == COLOR_ROTATION:
            st.markdown('<p class="font2">Parameters for color space rotation:</p>', unsafe_allow_html=True)
            params["rotation_degree"] = pixel_input("How many degrees do you want to rotate the images?:", 45)
            commit_label = "**Commit parameter selection**"
        else:
            raise ValueError(f"Unknown resizing option: {resizing_selectbox}")

        st.form_submit_button(commit_label, on_click=ui.click_sub_params_resizing)


def output_pixels(size: tuple[int, int], option: str, p: dict[str, int]) -> int | None:
    """Number of pixels of the image that ``option`` would produce from an image of ``size`` (width, height).

    Calculated from the sizes only, before anything is allocated. ``None`` for options that never enlarge
    the image (cropping, colour rotation) or whose result cannot be predicted (invalid values are left to
    the resizing itself, which reports them).
    """
    width, height = size
    try:
        if option == LONGER_SIDE:
            factor = p["longer_side"] / float(max(width, height))
            new = (int(width * factor), int(height * factor))
        elif option == SHORTER_SIDE:
            factor = p["shorter_side"] / float(min(width, height))
            new = (int(width * factor), int(height * factor))
        elif option == WIDTH:
            factor = p["img_width"] / float(width)
            new = (int(width * factor), int(height * factor))
        elif option == HEIGHT:
            factor = p["img_height"] / float(height)
            new = (int(width * factor), int(height * factor))
        elif option == FIT_DISPLAY:
            if width / height > p["disp_width"] / p["disp_height"]:
                factor = p["disp_width"] / float(width)
            else:
                factor = p["disp_height"] / float(height)
            new = (int(width * factor), int(height * factor))
        elif option == NUM_PIXELS:
            factor = math.sqrt(p["num_pixels"] / (width * height))
            new = (round(width * factor), round(height * factor))
        elif option == FIXED_RESOLUTION:
            new = (p["img_width"], p["img_height"])
        elif option == IMAGE_SIZE:
            factor = p["des_img_size"] / (width + height)
            new = (int(width * factor), int(height * factor))
        elif option == PADDING:
            if p["pad_resize_to"] == -1:
                side = max(width, height)
            else:
                factor = p["pad_resize_to"] / float(max(width, height))
                side = max(int(width * factor), int(height * factor))
            new = (side, side)
        else:
            return None
    except (ZeroDivisionError, ValueError, OverflowError):
        return None
    if min(new) < 1:
        return None
    return new[0] * new[1]


def resize_one(img_pil, option: str, p: dict[str, int]):
    """Apply the selected resizing, cropping or rotation to one image."""
    if option == LONGER_SIDE:
        return resize_functions.resize_using_longer_side_kepp_aspect_ratio(img_pil, p["longer_side"])
    if option == SHORTER_SIDE:
        return resize_functions.resize_using_shorter_side_kepp_aspect_ratio(img_pil, p["shorter_side"])
    if option == WIDTH:
        return resize_functions.resize_width_keep_aspect_ratio(img_pil, p["img_width"])
    if option == HEIGHT:
        return resize_functions.resize_height_keep_aspect_ratio(img_pil, p["img_height"])
    if option == FIT_DISPLAY:
        return resize_functions.resize_to_fit_display(img_pil, p["disp_width"], p["disp_height"])
    if option == NUM_PIXELS:
        return resize_functions.resize_to_number_of_pixels_keep_aspect_ratio(img_pil, p["num_pixels"])
    if option == FIXED_RESOLUTION:
        return resize_functions.resize_to_resolution(img_pil, p["img_width"], p["img_height"])
    if option == IMAGE_SIZE:
        return resize_functions.resize_to_image_size(img_pil, des_img_size=p["des_img_size"])
    if option == CROP_SQUARE:
        return resize_functions.center_crop(img_pil)
    if option == CROP_POWER_OF_TWO:
        return resize_functions.center_crop_to_square_power_of_two(img_pil)
    if option == PADDING:
        return resize_functions.padding_and_resizing_to_square_X_pixel(img_pil, resize_to=p["pad_resize_to"])
    if option == COLOR_ROTATION:
        return resize_functions.rotate_image_in_LAB_colorspace(img_pil, degree=p["rotation_degree"])
    raise ValueError(f"Unknown resizing option: {option}")


if st.session_state.get("params_resizing_submitted", None):
    run = st.button("**Start resizing, cropping or color rotation**")

    placeholder = st.empty()
    zip_bytes = None
    if run:
        if upload_file:
            my_bar = st.progress(0)
            failed: list[str] = []
            with st.spinner("Operation in progress. Please wait and don't refresh your browser."):
                name_images_pairs = []
                for n, file in enumerate(upload_file):
                    placeholder.text("Resizing image:   " + file.name)
                    try:
                        img_pil = load_image(file).convert("RGB")
                        limit = max_image_pixels()
                        target = output_pixels(img_pil.size, resizing_selectbox, params)
                        if limit is not None and target is not None and target > limit:
                            raise ValueError(
                                f"the result would have {target:,} pixels, more than the limit of {limit:,} "
                                "(environment variable AT_MAX_IMAGE_PIXELS); choose a smaller target size"
                            )
                        img_resized = resize_one(img_pil, resizing_selectbox, params)
                        name_images_pairs.append([Path(file.name).stem, img_resized])
                    except Exception as error:  # noqa: BLE001 - report the file, keep going
                        failed.append(f"{file.name}: {error}")
                    my_bar.progress(int((n + 1) / len(upload_file) * 100))

            images = resize_functions.file_process_in_memory(name_images_pairs)
            entry_names = ui.unique_png_names(image_name for image_name, _ in images)
            zip_file_bytes_io = io.BytesIO()
            with ZipFile(zip_file_bytes_io, "w") as zip_file:
                for entry_name, (_, bytes_stream) in zip(entry_names, images):
                    zip_file.writestr(entry_name, bytes_stream.getvalue())
            zip_bytes = zip_file_bytes_io

            if failed:
                st.warning("Some images could not be processed:", icon="⚠️")
                st.text("\n".join(failed))
        else:
            st.write("No image files found. Load images first.")

    if run and upload_file:
        st.download_button("Download resized images", zip_bytes, file_name="resized_or_cropped_images.zip")
        st.success("Resizing finished.", icon="✅")
