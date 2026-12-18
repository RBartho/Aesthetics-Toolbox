"""Tests of the result formatting and of the pipeline that turns images into CSV rows.

Slow tests (they run the full numerical code) carry the ``golden`` marker.
"""

import io
import json
import math
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from AT import CNN_qips, pipeline, registry, results
from AT.pipeline import ImageData, QIPParams
from tests.qip_calls import DATA_DIR, IMAGE_FILES

GOLDEN_DIR = Path(__file__).resolve().parent / "golden"
GUI_ROWS = json.loads((GOLDEN_DIR / "gui_rows_all_qips.json").read_text())
REFERENCE = json.loads((GOLDEN_DIR / "reference.json").read_text())["qips"]

TINY = "tiny_color_97x61.png"
GRAY = "shapes_gray_512x512.png"
FAST_KEYS = [
    "Image size (pixels)",
    "Aspect ratio",
    "means RGB",
    "std Lab",
    "means HSV",
    "Color entropy",
    "RMS contrast",
]


def reference_values(image: str, call_id: str) -> list[float]:
    return REFERENCE[image][call_id]["values"]


def raw(image: str, keys: list[str], params: QIPParams | None = None) -> dict:
    return pipeline.compute_raw(ImageData.open(DATA_DIR / image), keys, params)


# ---- custom_round ------------------------------------------------------------------------------------------------
def legacy_custom_round(num):
    """Verbatim copy of the legacy AT_misc.custom_round."""
    if num < 1:
        scientific_notation = "{:e}".format(num)
        e_val = scientific_notation[-2:]
        return np.round(num, 3 + int(e_val))
    else:
        return np.round(num, 3)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0.0123456, "0.01235"),  # below 1: three digits after the first non-zero digit
        (0.000123456, "0.0001235"),
        (0.5, "0.5"),
        (1.23456, "1.235"),  # 1 and above: three decimals
        (1, "1"),
        (1000, "1000"),
        (0, "0"),
        (0.0, "0.0"),
        (-3.0361, "-3.036"),  # negative numbers are below 1 and use the legacy exponent rule
        (-0.0001234, "-0.0001234"),
        (-1234.5678, "-1234.5678"),  # quirk: the exponent sign is ignored, so large negatives keep 6 decimals
        (float("nan"), "nan"),
        (np.float64(2.5), "2.5"),
        (np.int64(158), "158"),
    ],
)
def test_custom_round_examples(value, expected):
    assert str(results.custom_round(value)) == expected


def test_custom_round_identical_to_legacy_over_many_values():
    rng = np.random.default_rng(0)
    values = [*rng.normal(0, 1, 500), *rng.normal(0, 1000, 500), *10.0 ** rng.uniform(-12, 4, 500), 1e-100, -1e-100]
    for value in values:
        assert str(results.custom_round(value)) == str(legacy_custom_round(value))


# ---- file names and CSV ------------------------------------------------------------------------------------------
def test_sanitize_filename_replaces_commas():
    assert results.sanitize_filename("a,b,c.png") == "a_b_c.png"
    assert results.sanitize_filename("plain.png") == "plain.png"


def test_header_and_rows_to_csv_text():
    header = results.header_row(["A", "B"])
    assert header == ["img_file", "A", "B", "gray_scale", "upscaled", "external_color_profile_found"]
    text = results.rows_to_csv_text(header, [["x.png", "1", "2", "0", "0", "0"]], excel_hint=True)
    lines = text.split("\n")
    assert lines[0] == "sep=,"
    assert lines[1] == ",".join(header)
    assert lines[2] == "x.png,1,2,0,0,0"  # no trailing comma
    assert not results.rows_to_csv_text(header, [], excel_hint=False).startswith("sep=")


def test_results_writer_appends_and_resumes(tmp_path):
    path = tmp_path / "r.csv"
    header = results.header_row(["A"])
    with results.ResultsWriter(path, header) as writer:
        writer.write_row(["a.png", "1", "0", "0", "0"])
    with results.ResultsWriter(path, header, append=True) as writer:
        writer.write_row(["b.png", "2", "0", "0", "0"])
    assert results.read_result_header(path) == header
    assert results.read_processed_names(path) == {"a.png", "b.png"}
    assert path.read_text().count("img_file") == 1


def test_incomplete_last_row_is_dropped(tmp_path):
    path = tmp_path / "r.csv"
    path.write_text("sep=,\nimg_file,A\na.png,1\nb.png,2")
    results.drop_incomplete_last_row(path)
    assert path.read_text() == "sep=,\nimg_file,A\na.png,1\n"
    assert results.read_processed_names(path) == {"a.png"}


def test_parameter_rows_only_list_selected_qips():
    params = QIPParams(bin_size=4, phog_bins=8, phog_weights=(1, 2, 3), image_size_kind="diagonal")
    rows = dict(map(tuple, results.parameter_rows(params, ["Slope", "Complexity", "Image size (pixels)"], "9.9.9")))
    assert rows["Aesthetics Toolbox version used:"] == "9.9.9"
    assert rows["Fourier Slope Type:"] == "Redies"
    assert rows["Fourier Slope Redies width of bins:"] == "4"
    assert rows["Parameter for PHOG: Number of bins:"] == "8"
    assert rows["Parameter for PHOG: Weight Level 3:"] == "3"
    assert rows["Type of Image size:"] == "Image diagonal"
    assert "Parameter for Sparseness:" not in rows
    only_version = results.parameter_rows(params, ["Aspect ratio"], "1.0")
    assert only_version == [["Aesthetics Toolbox version used:", "1.0"]]


# ---- registry ----------------------------------------------------------------------------------------------------
def test_registry_header_matches_golden_header():
    header = results.header_row(registry.columns_for(registry.all_keys()))
    assert header == GUI_ROWS["header"]


def test_registry_keys_and_columns_are_unique():
    keys = [spec.key for spec in registry.QIPS]
    columns = [column for spec in registry.QIPS for column in spec.columns]
    assert len(keys) == len(set(keys))
    assert len(columns) == len(set(columns))


def test_registry_hidden_entries_and_aliases():
    hidden = {spec.key for spec in registry.QIPS if not spec.visible}
    assert hidden == {"Slope Redies", "Slope Spehar", "Slope Mather"}
    assert hidden.isdisjoint(registry.all_keys())
    assert registry.canonical_key("Luminance entropy") == "Lightness entropy"
    with pytest.raises(KeyError):
        registry.canonical_key("No such QIP")


def test_registry_ui_layout_is_five_columns():
    assert {spec.ui_column for spec in registry.visible_qips()} == {0, 1, 2, 3, 4}
    assert all(spec.label and spec.help for spec in registry.visible_qips())


# ---- full golden master through the pipeline ---------------------------------------------------------------------
@pytest.mark.golden
@pytest.mark.parametrize("image", IMAGE_FILES)
def test_all_qips_match_gui_golden_rows(image):
    keys = registry.all_keys()
    outcome = pipeline.process_image(DATA_DIR / image, image, keys, QIPParams())
    assert outcome.ok, outcome.error
    assert results.header_row(registry.columns_for(keys)) == GUI_ROWS["header"]
    assert outcome.row == [image, *GUI_ROWS["rows"][image]]


@pytest.mark.parametrize("image", IMAGE_FILES)
def test_subset_matches_golden_columns(image):
    keys = FAST_KEYS
    outcome = pipeline.process_image(DATA_DIR / image, image, keys, QIPParams())
    assert outcome.ok, outcome.error
    columns = registry.columns_for(keys)
    expected = [GUI_ROWS["rows"][image][GUI_ROWS["header"].index(c) - 1] for c in columns]
    # Image size and the other cheap QIPs do not upscale, so the upscaled flag is 0 here
    assert outcome.row[1 : 1 + len(columns)] == expected
    assert outcome.row[1 + len(columns) :][0] == GUI_ROWS["rows"][image][-3]  # gray_scale


def test_selection_order_follows_registry_not_request_order():
    a = raw(TINY, ["means RGB", "Aspect ratio"])
    b = raw(TINY, ["Aspect ratio", "means RGB"])
    assert list(a) == list(b) == ["Aspect ratio", "mean R channel", "mean G channel", "mean B channel (RGB)"]


def test_legacy_luminance_entropy_key_still_works():
    assert raw(TINY, ["Luminance entropy"]) == raw(TINY, ["Lightness entropy"])


# ---- parameter variants against the reference values -------------------------------------------------------------
@pytest.mark.golden
@pytest.mark.parametrize("image", [TINY, "portrait_texture_240x520.png"])
def test_fourier_parameters(image):
    params = QIPParams(cycles_min=20, cycles_max=200, bin_size=4)
    values = raw(image, ["Slope", "Sigma"], params)
    expected = reference_values(image, "fourier_redies_b4_20_200")
    default = reference_values(image, "fourier_redies_default")
    assert values["Fourier slope"] == pytest.approx(expected[1], rel=1e-9)
    # Sigma ignores the slope parameters and always uses the Redies defaults (2, 10, 256)
    assert values["Fourier sigma"] == pytest.approx(default[0], rel=1e-9)


@pytest.mark.golden
@pytest.mark.parametrize("image", [TINY, "portrait_texture_240x520.png"])
def test_phog_parameters(image):
    params = QIPParams(phog_levels=2, phog_bins=8, phog_angle=180)
    values = raw(image, ["PHOG-based", "Complexity", "Anisotropy"], params)
    expected = reference_values(image, "phog_levels2_bins8_angle180")
    assert [values["Self-similarity (PHOG)"], values["Complexity"], values["Anisotropy"]] == pytest.approx(
        expected, rel=1e-9
    )


@pytest.mark.golden
def test_phog_resize_and_weights():
    params = QIPParams(phog_resize=100000, phog_weights=(1, 2, 3))
    values = raw(TINY, ["PHOG-based", "Complexity", "Anisotropy"], params)
    expected = reference_values(TINY, "phog_resize_100000_weights_123")
    assert [values["Self-similarity (PHOG)"], values["Complexity"], values["Anisotropy"]] == pytest.approx(
        expected, rel=1e-9
    )


@pytest.mark.golden
def test_cnn_partition_parameters():
    params = QIPParams(sparseness_partitions=10, variability_partitions=7)
    values = raw(TINY, ["Sparseness", "Variability"], params)
    assert values["Sparseness"] == pytest.approx(reference_values(TINY, "cnn_sparseness_p10")[0], rel=1e-9)
    assert values["Variability"] == pytest.approx(reference_values(TINY, "cnn_variability_p7")[0], rel=1e-9)


@pytest.mark.parametrize("kind", ["sum", "num_pixel", "diagonal", "average", "minimum", "maximum"])
def test_image_size_kinds(kind):
    value = raw("gradient_bars_640x360.png", ["Image size (pixels)"], QIPParams(image_size_kind=kind))
    assert value["Image size (pixels)"] == pytest.approx(
        reference_values("gradient_bars_640x360.png", f"image_size_{kind}")[0]
    )


@pytest.mark.golden
def test_hidden_slope_variants_match_reference():
    image = "portrait_texture_240x520.png"
    values = raw(image, ["Slope Redies", "Slope Spehar", "Slope Mather", "Sigma"])
    default = reference_values(image, "fourier_redies_default")
    assert values["Slope Redies"] == pytest.approx(default[1], rel=1e-9)
    assert values["Fourier sigma"] == pytest.approx(default[0], rel=1e-9)
    assert values["Slope Spehar"] == pytest.approx(reference_values(image, "fourier_slope_spehar")[0], rel=1e-9)
    assert values["Slope Mather"] == pytest.approx(reference_values(image, "fourier_slope_mather")[0], rel=1e-9)


@pytest.mark.parametrize("method", ["Spehar", "Mather"])
def test_slope_method_selects_the_calculation(method):
    image = "portrait_texture_240x520.png"
    key = f"Slope {method}"
    assert raw(image, ["Slope"], QIPParams(slope_method=method))["Fourier slope"] == raw(image, [key])[key]


# ---- regression: Fourier bin width and PHOG bins are separate parameters -------------------------------------------
@pytest.mark.golden
def test_fourier_bin_size_is_independent_of_phog_bins():
    """Legacy bug: one variable held both, so Redies slope used the PHOG bin count (16) when a PHOG QIP was selected."""
    params = QIPParams(bin_size=4, phog_bins=8)
    both = raw(TINY, ["Slope", "Complexity"], params)
    alone = raw(TINY, ["Slope"], params)
    assert both["Fourier slope"] == alone["Fourier slope"]
    # the slope really was computed with the Fourier bin width (4), not the PHOG bin count
    gray = ImageData.open(DATA_DIR / TINY).gray
    from AT import fourier_qips

    assert both["Fourier slope"] == fourier_qips.fourier_redies(gray, bin_size=4, cycles_min=10, cycles_max=256)[1]
    assert both["Fourier slope"] != fourier_qips.fourier_redies(gray, bin_size=8, cycles_min=10, cycles_max=256)[1]
    rows = dict(map(tuple, results.parameter_rows(params, ["Slope", "Complexity"], "x")))
    assert rows["Fourier Slope Redies width of bins:"] == "4"
    assert rows["Parameter for PHOG: Number of bins:"] == "8"


def test_default_params_are_the_legacy_defaults():
    p = QIPParams()
    assert (p.slope_method, p.cycles_min, p.cycles_max, p.bin_size, p.image_size_kind) == ("Redies", 10, 256, 2, "sum")
    assert (p.sparseness_partitions, p.variability_partitions) == (22, 12)
    assert (p.phog_resize, p.phog_bins, p.phog_angle, p.phog_levels, p.phog_weights) == (-1, 16, 360, 3, (1, 1, 1))


@pytest.mark.parametrize(
    "bad",
    [
        {"slope_method": "Other"},
        {"image_size_kind": "area"},
        {"bin_size": 0},
        {"cycles_min": 300},
        {"phog_angle": 90},
        {"phog_levels": 4},
        {"phog_resize": 0},
        {"phog_weights": (1, 1)},
    ],
)
def test_invalid_parameters_are_rejected(bad):
    with pytest.raises(ValueError):
        QIPParams(**bad)


# ---- flags -------------------------------------------------------------------------------------------------------
def test_gray_scale_flag():
    flags = {image: pipeline.compute_flags(ImageData.open(DATA_DIR / image), []) for image in IMAGE_FILES}
    assert flags[GRAY]["gray_scale"] == 1
    assert all(flags[image]["gray_scale"] == 0 for image in IMAGE_FILES if image != GRAY)


@pytest.mark.parametrize(
    ("family", "size", "params", "expected"),
    [
        ("EOE", (400, 300), QIPParams(), False),
        ("EOE", (399, 300), QIPParams(), True),
        ("CNN", (512, 512), QIPParams(), False),
        ("CNN", (511, 900), QIPParams(), True),
        ("CNN", (900, 511), QIPParams(), True),
        ("Fourier", (1024, 100), QIPParams(), False),
        ("Fourier", (1023, 100), QIPParams(), True),
        ("Fourier", (100, 1023), QIPParams(), True),
        ("Fourier", (100, 1024), QIPParams(), False),
        ("PHOG", (10, 10), QIPParams(), False),  # resizing off: nothing is upscaled
        ("PHOG", (10, 10), QIPParams(phog_resize=101), True),
        ("PHOG", (10, 10), QIPParams(phog_resize=100), False),
    ],
)
def test_needs_upscaling(family, size, params, expected):
    assert pipeline.needs_upscaling(size, family, params) is expected


@pytest.mark.parametrize(
    ("keys", "params", "expected"),
    [
        (["Aspect ratio", "means RGB"], QIPParams(), 0),  # no family that upscales
        (["Edge density"], QIPParams(), 1),  # 97 x 61 < 120000 pixels
        (["left-right"], QIPParams(), 1),
        (["Sigma"], QIPParams(), 1),
        (["Slope"], QIPParams(), 1),  # Redies
        (["Slope"], QIPParams(slope_method="Spehar"), 0),
        (["Slope"], QIPParams(slope_method="Mather"), 0),
        (["Complexity"], QIPParams(), 0),  # PHOG without resizing
        (["Complexity"], QIPParams(phog_resize=1_000_000), 1),
    ],
)
def test_upscaled_flag_depends_on_selected_families(keys, params, expected):
    flags = pipeline.compute_flags(ImageData.open(DATA_DIR / TINY), keys, params)
    assert flags["upscaled"] == expected


def test_icc_profile_flag(tmp_path):
    with_profile = tmp_path / "profile.png"
    Image.new("RGB", (20, 20), "red").save(with_profile, icc_profile=b"not a real profile")
    assert pipeline.compute_flags(ImageData.open(with_profile), [])["external_color_profile_found"] == 1
    assert pipeline.compute_flags(ImageData.open(DATA_DIR / TINY), [])["external_color_profile_found"] == 0


# ---- shared intermediates are computed once ------------------------------------------------------------------------
def test_cnn_response_is_computed_once(monkeypatch):
    calls = []
    original = CNN_qips.conv2d
    monkeypatch.setattr(CNN_qips, "conv2d", lambda *a, **k: calls.append(1) or original(*a, **k))
    image = ImageData.open(DATA_DIR / TINY)
    pipeline.compute_raw(image, ["Sparseness", "Variability", "CNN-based"], QIPParams())
    assert len(calls) == 1


def test_shared_triples_are_computed_once(monkeypatch):
    from AT import edge_entropy_qips

    calls = []
    original = edge_entropy_qips.do_first_and_second_order_entropy_and_edge_density
    monkeypatch.setattr(
        edge_entropy_qips,
        "do_first_and_second_order_entropy_and_edge_density",
        lambda *a, **k: calls.append(1) or original(*a, **k),
    )
    pipeline.compute_raw(ImageData.open(DATA_DIR / TINY), ["Edge density", "1st-order", "2nd-order"])
    assert len(calls) == 1


def test_gray_comes_from_the_original_image():
    palette = Image.new("P", (8, 8))
    palette.putpalette([200, 10, 10, 10, 200, 10] + [0] * 762)
    image = ImageData(palette)
    assert np.array_equal(image.gray, np.asarray(palette.convert("L")))


# ---- errors ------------------------------------------------------------------------------------------------------
def test_truncated_image_yields_the_error_row(tmp_path):
    data = (DATA_DIR / "gradient_bars_640x360.png").read_bytes()
    broken = tmp_path / "broken,name.png"
    broken.write_bytes(data[: len(data) // 3])
    outcome = pipeline.process_image(broken, broken.name, FAST_KEYS, QIPParams())
    assert not outcome.ok
    assert outcome.error
    assert outcome.row == ["broken_name.png", results.ERROR_MESSAGE]
    assert results.rows_to_csv_text(["h"], [outcome.row]).endswith(
        "broken_name.png,This image could not be processed. Check image properties (image may be truncated)\n"
    )


def test_not_an_image_yields_the_error_row(tmp_path):
    junk = tmp_path / "junk.png"
    junk.write_bytes(b"this is not an image")
    assert pipeline.process_image(junk, "junk.png", FAST_KEYS).row == ["junk.png", results.ERROR_MESSAGE]


# ---- pixel limit -------------------------------------------------------------------------------------------------
def test_default_pixel_limit_is_200_million(monkeypatch):
    monkeypatch.delenv(pipeline.MAX_IMAGE_PIXELS_ENV, raising=False)
    assert pipeline.DEFAULT_MAX_IMAGE_PIXELS == 200_000_000
    assert pipeline.max_image_pixels() == 200_000_000


@pytest.mark.parametrize("env", ["6000", "100", "0"])
def test_load_image_restores_the_global_pillow_limit(monkeypatch, env):
    monkeypatch.setenv(pipeline.MAX_IMAGE_PIXELS_ENV, env)
    sentinel = 123_456_789
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", sentinel)
    try:
        pipeline.load_image(io.BytesIO((DATA_DIR / TINY).read_bytes())).close()
    except pipeline.ImageTooLargeError:
        pass  # "100" is far over the limit: Pillow raises, the limit must be restored all the same
    assert Image.MAX_IMAGE_PIXELS == sentinel


# ---- high bit depth ----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("mode", ["I;16", "I", "F"])
def test_high_bit_depth_modes_are_flagged(mode):
    assert ImageData(Image.new(mode, (4, 4))).has_high_bit_depth


@pytest.mark.parametrize("mode", ["L", "RGB", "RGBA", "P", "1"])
def test_8_bit_modes_are_not_flagged(mode):
    assert not ImageData(Image.new(mode, (4, 4))).has_high_bit_depth


def test_high_bit_depth_reaches_the_result_without_changing_values(tmp_path):
    path = tmp_path / "deep.png"
    Image.fromarray(np.full((20, 30), 40000, dtype=np.uint16)).save(path)
    outcome = pipeline.process_image(path, "deep.png", ["Aspect ratio", "means RGB"])
    assert outcome.ok and outcome.has_high_bit_depth
    assert outcome.row[2:5] == ["255.0", "255.0", "255.0"]  # clipped, exactly as before
    assert not pipeline.process_image(DATA_DIR / TINY, TINY, ["Aspect ratio"]).has_high_bit_depth


def test_pixel_limit_from_environment(monkeypatch):
    monkeypatch.setenv(pipeline.MAX_IMAGE_PIXELS_ENV, "1000")
    assert pipeline.max_image_pixels() == 1000
    monkeypatch.setenv(pipeline.MAX_IMAGE_PIXELS_ENV, "0")
    assert pipeline.max_image_pixels() is None
    monkeypatch.setenv(pipeline.MAX_IMAGE_PIXELS_ENV, "lots")
    with pytest.raises(ValueError, match=pipeline.MAX_IMAGE_PIXELS_ENV):
        pipeline.max_image_pixels()


def test_over_limit_image_gives_clear_error(monkeypatch):
    monkeypatch.setenv(pipeline.MAX_IMAGE_PIXELS_ENV, "4000")  # the tiny test image has 5917 pixels
    with pytest.raises(pipeline.ImageTooLargeError, match="more than the limit of 4,000"):
        pipeline.load_image(DATA_DIR / TINY)
    outcome = pipeline.process_image(DATA_DIR / TINY, TINY, FAST_KEYS)
    assert outcome.row == [TINY, results.ERROR_MESSAGE]
    assert "pixels" in outcome.error and pipeline.MAX_IMAGE_PIXELS_ENV in outcome.error


def test_far_over_limit_image_is_rejected_by_pillow_guard(monkeypatch):
    monkeypatch.setenv(pipeline.MAX_IMAGE_PIXELS_ENV, "100")  # 5917 > 2 * 100: Pillow itself raises
    buffer = io.BytesIO((DATA_DIR / TINY).read_bytes())
    with pytest.raises(pipeline.ImageTooLargeError):
        pipeline.load_image(buffer)


def test_image_within_limit_loads(monkeypatch):
    monkeypatch.setenv(pipeline.MAX_IMAGE_PIXELS_ENV, "6000")
    assert pipeline.load_image(DATA_DIR / TINY).size == (97, 61)


def test_nan_is_kept_by_custom_round():
    assert math.isnan(float(results.custom_round(float("nan"))))


# ---- hardening ------------------------------------------------------------


@pytest.mark.parametrize("fmt", ["GIF", "PPM", "ICO", "TGA", "EPS", "SGI"])
def test_only_expected_image_formats_are_decoded_whatever_the_file_is_called(tmp_path, fmt):
    disguised = tmp_path / "picture.png"
    Image.new("RGB", (32, 32), "red").save(disguised, format=fmt)
    with pytest.raises(Image.UnidentifiedImageError):
        pipeline.load_image(disguised)
    assert pipeline.process_image(disguised, "picture.png", ["Aspect ratio"], pipeline.QIPParams()).error


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "TIFF", "BMP", "WEBP", "MPO"])
def test_expected_image_formats_still_open(tmp_path, fmt):
    path = tmp_path / "picture.bin"
    Image.new("RGB", (32, 32), "red").save(path, format=fmt)
    assert pipeline.load_image(path).size == (32, 32)


def test_parallel_loads_leave_the_global_pillow_limit_alone():
    import io
    import threading

    buffer = io.BytesIO()
    Image.new("RGB", (8, 8)).save(buffer, "PNG")
    before = Image.MAX_IMAGE_PIXELS

    def work():
        for _ in range(300):
            pipeline.load_image(io.BytesIO(buffer.getvalue())).close()

    threads = [threading.Thread(target=work) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert Image.MAX_IMAGE_PIXELS == before


@pytest.mark.parametrize("raw", ["inf", "1e999", "nan", "-5", "abc"])
def test_malformed_pixel_limit_is_an_error_not_unlimited(monkeypatch, raw):
    monkeypatch.setenv(pipeline.MAX_IMAGE_PIXELS_ENV, raw)
    with pytest.raises(ValueError):
        pipeline.max_image_pixels()


@pytest.mark.parametrize(
    "kwargs",
    [{"phog_resize": 10**12}, {"phog_bins": 10**9}, {"sparseness_partitions": 127}, {"variability_partitions": 10**9}],
)
def test_parameters_that_would_exhaust_memory_are_rejected(kwargs):
    with pytest.raises(ValueError):
        pipeline.QIPParams(**kwargs)
