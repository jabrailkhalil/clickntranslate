"""Safety properties of the opt-in source-only area reader. No live screenshots."""

from types import SimpleNamespace
import pytest
from PIL import Image, ImageDraw

import ocr
from ocr_line_windows import consistent_case
from ocr_line_geometry import quiet_cut
from ocr_line_symbols import repeating_shapes
from ocr_line_vowels import verify, skeleton
from ocr_line_panel import inner_panel
from ocr_line_joined import joined, components


@pytest.fixture
def area(monkeypatch):
    monkeypatch.setattr(ocr, "_BAND_READER", True)
    return SimpleNamespace(band_image=Image.new("RGB", (104, 43), (30, 30, 30)), join_paragraphs=True)


@pytest.mark.parametrize(
    "mode,fill,diff",
    [
        ("L", 67, 68),
        ("RGB", (127, 127, 127), (127, 127, 128)),
        ("RGB", (90, 20, 0), (0, 66, 0)),
        ("RGBA", (0, 0, 0, 255), (0, 0, 0, 254)),
    ],
)
def test_uniform_does_not_skip_even_one_different_pixel(area, mode, fill, diff):
    area.band_image = im = Image.new(mode, (270, 80), fill)
    assert ocr._uniform_band(area)
    im.putpixel((269, 79), diff)
    assert not ocr._uniform_band(area)


def test_uniform_never_applies_to_disabled_modes(area, monkeypatch):
    area.join_paragraphs = False
    assert not ocr._uniform_band(area)
    area.join_paragraphs = True
    monkeypatch.setattr(ocr, "_BAND_READER", False)
    assert not ocr._uniform_band(area)


@pytest.mark.parametrize("mode,fill", [("P", 9), ("RGBA", (1, 2, 3, 200)), ("RGBA", (0, 0, 0, 0))])
def test_unresolved_pixels_ignored(area, mode, fill):
    area.band_image = Image.new(mode, (44, 22), fill)
    assert not ocr._uniform_band(area)


@pytest.mark.parametrize("engine", ["rapidocr", "tesseract"])
@pytest.mark.parametrize("cancel", [False, True])
def test_empty_result_does_not_start_engine(area, monkeypatch, engine, cancel):
    def forbidden(*args, **kwargs):
        pytest.fail("No recognition on a truly blank selection")

    monkeypatch.setattr(ocr, "_try_band", forbidden)
    monkeypatch.setattr(ocr, "_recognize_tesseract_variants_with_cmd", forbidden)
    monkeypatch.setattr(ocr, "_recognize_rapidocr_variants", forbidden)
    w = (
        ocr.RapidOCRWorker([], "primary", 12)
        if engine == "rapidocr"
        else ocr.TesseractOCRWorker([], "en", "test", "primary", 12)
    )
    w.join_paragraphs = True
    w.band_image = area.band_image
    values = []
    w.result_ready.connect(values.append)
    if cancel:
        w.cancel()
    w.run()
    assert values == ([] if cancel else [""])
    assert w.band_image is None
    assert not w.failure_reason


@pytest.mark.parametrize(
    "text,ok",
    [
        ("Уровень Б", False),
        ("LOG IN", True),
        ("Открыть файл", True),
        ("FILE or EDIT", False),
        ("File", True),
        ("UP next", False),
        ("X", False),
        ("", False),
    ],
)
def test_ambiguous_case_uses_ordinary_windows_ocr(text, ok):
    assert consistent_case(text) is ok


def test_repeated_shapes_defer_to_detector():
    im = Image.new("RGB", (230, 46), "#101010")
    pen = ImageDraw.Draw(im)
    for n in range(5):
        x = 10 + 43 * n
        pen.ellipse((x, 9, x + 27, 36), outline="white", width=2, fill="white" if n < 2 else None)
    data = im.tobytes()
    assert repeating_shapes(im)
    assert im.tobytes() == data
    pen.rectangle((45, 0, 61, 45), fill="white")
    assert not repeating_shapes(im)


def test_cut_moves_only_to_blank_seam():
    im = Image.new("L", (90, 30), 0)
    ImageDraw.Draw(im).line((31, 15, 34, 15), fill=140)
    cut = quiet_cut(im, 11, 19)
    assert 11 < cut < 19 and im.crop((0, cut - 1, 90, cut + 1)).getextrema() == (0, 0)
    assert quiet_cut(Image.new("L", im.size, 20), 11, 19) == 15


def test_joined_rejects_subtitle_and_background():
    im = Image.new("L", (260, 60), 20)
    assert not joined(im)
    p = ImageDraw.Draw(im)
    for i in range(10):
        p.rectangle((20 + i * 20, 7, 32 + i * 20, 26), fill=240)
        p.rectangle((30 + i * 20, 30, 36 + i * 20, 42), fill=240)
    assert not joined(im)


def test_components_merge_touching_strokes_and_preserve_counts():
    im = Image.new("L", (17, 7), 0)
    p = ImageDraw.Draw(im)
    p.rectangle((2, 0, 5, 4), fill=255)
    p.rectangle((10, 1, 13, 4), fill=255)
    p.line((6, 5, 9, 5), fill=255)
    p.point((16, 6), fill=255)
    assert sorted(components(im)) == [[2, 0, 14, 6, 40], [16, 6, 17, 7, 1]]


def test_overlay_alternative_preserves_background_and_does_not_edit_input():
    im = Image.new("RGB", (325, 76), (52, 54, 76))
    p = ImageDraw.Draw(im)
    for i in range(16):
        p.rectangle((37 + i * 16, 24, 44 + i * 16, 47), fill="white")
        p.rectangle((39 + i * 16, 26, 42 + i * 16, 45), fill=(52, 54, 76))
    p.line((0, 2, 324, 2), fill="white")
    before = im.tobytes()
    alt = inner_panel(im)
    assert alt is not None and 24 <= alt.height < im.height
    assert alt.histogram()[255] == 16 * (8 * 24 - 4 * 20)
    assert im.tobytes() == before


def test_arabic_verification_leaves_base_letters_and_respects_cancellation():
    im = Image.new("L", (155, 42), 120)
    value = "قرأ مَلَكٌ هنا"
    assert skeleton(value) == "قرأ ملك هنا"
    assert verify(im, value, cancel=lambda: True) == value
    assert verify(im, value) == value
    assert verify(im, "A 12 شيء") == "A 12 شيء"


def test_one_retry_only_for_suspicious_panel(monkeypatch):
    import ocr_line_mode
    import ocr_line_panel

    calls = []

    def read(label, image):
        calls.append(label)
        return dict(
            text="Level 15" if label == "rgbfit" else "Level 5",
            confidence=0.6 if label == "rgbfit" else 0.93,
        )

    monkeypatch.setattr(ocr_line_panel, "inner_panel", lambda im: im.crop((15, 5, 160, 40)))
    im = Image.new("L", (210, 65), 255)
    assert ocr_line_mode.choose(im, "en", read)["text"] == "Level 15"
    assert calls == ["rgbfit", "panel"]
    calls.clear()
    ocr_line_mode.choose(im, "ar", read)
    assert calls == ["rgbfit", "wide"]


@pytest.mark.parametrize(
    "enabled,mode,debug,join,expected",
    [
        (True, "translate", False, True, True),
        (True, "translate", False, False, False),
        (True, "translate", False, 1, False),
        (True, "copy", False, True, False),
        (False, "translate", False, True, False),
        (True, "translate", True, True, False),
    ],
)
def test_capture_respects_join_setting(monkeypatch, enabled, mode, debug, join, expected):
    monkeypatch.setattr(ocr, "_BAND_READER", enabled)
    monkeypatch.setattr(ocr, "get_cached_ocr_config", lambda: dict(ocr_join_paragraphs=join))
    assert ocr._band_capture(mode, debug) is expected


def test_repeated_touch_of_same_component_counts_each_pixel_once():
    im = Image.new("L", (32, 7), 0)
    p = ImageDraw.Draw(im)
    p.rectangle((1, 1, 4, 4), fill=255)
    p.rectangle((9, 1, 22, 4), fill=255)
    p.rectangle((12, 2, 18, 4), fill=0)
    p.line((1, 5, 21, 5), fill=255)
    assert components(im) == [[1, 1, 23, 6, im.histogram()[255]]]


def test_batch_requires_compatible_segmentation(monkeypatch):
    import component_runtime
    import ocr_line_tesseract as tess

    modes = iter((7, 13))
    monkeypatch.setattr(tess, "prepare", lambda im, code: (im, next(modes)))
    monkeypatch.setattr(
        component_runtime,
        "recognize_tesseract_batch",
        lambda *a, **k: pytest.fail("incompatible page modes"),
    )
    im = Image.new("RGB", (250, 100))
    assert (
        tess.east_asian_rows(
            im, "ko", "test", "dir", "kor", lambda: False, [(0, 0, 250, 42), (0, 42, 250, 100)]
        )
        is None
    )
    assert tess.east_asian_rows(im, "ko", "test", "dir", "kor", lambda: False, []) is None
