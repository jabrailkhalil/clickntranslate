"""Independent, in-memory Arabic line renders. No OCR engines or screenshots."""
import os
from pathlib import Path

from PIL import Image
from PyQt5.QtCore import QCoreApplication, QPointF, Qt
from PyQt5.QtGui import QFont, QFontDatabase, QGuiApplication, QImage, QPainter, QTextLayout, QTextOption
from PyQt5.QtWidgets import QApplication
import pytest

import smart_ocr_vowels as vowels


@pytest.fixture(scope="module")
def typeface():
    app = QCoreApplication.instance() or QApplication(["qa", "-platform", "offscreen"])
    if not isinstance(app, QGuiApplication):
        pytest.skip("Only QCoreApplication is running")
    extra = -1
    if "Tahoma" not in QFontDatabase().families():
        path = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "tahoma.ttf"
        if path.is_file():
            extra = QFontDatabase.addApplicationFont(str(path))
    try:
        if "Tahoma" not in QFontDatabase().families():
            pytest.skip("Tahoma is unavailable")
        yield "Tahoma"
    finally:
        if extra >= 0:
            QFontDatabase.removeApplicationFont(extra)


def _line(family, text, *, native=False, dark=False):
    """Use a right-aligned layout on an independent colour surface."""
    font = QFont(family)
    font.setPixelSize(34)
    font.setHintingPreference(QFont.PreferDefaultHinting if native else QFont.PreferNoHinting)
    option = QTextOption(Qt.AlignRight)
    option.setTextDirection(Qt.RightToLeft)
    option.setWrapMode(QTextOption.NoWrap)
    layout = QTextLayout(text, font)
    layout.setTextOption(option)
    layout.beginLayout()
    line = layout.createLine()
    line.setLineWidth(600)
    layout.endLayout()
    canvas = QImage(640, 120, QImage.Format_ARGB32_Premultiplied)
    canvas.fill(Qt.transparent)
    painter = QPainter(canvas)
    try:
        painter.setPen(Qt.white)
        layout.draw(painter, QPointF(20, 25))
    finally:
        painter.end()
    ptr = canvas.constBits()
    ptr.setsize(canvas.byteCount())
    alpha = Image.frombytes("RGBA", (640, 120), bytes(ptr), "raw", "BGRA").getchannel("A")
    left, top, right, bottom = alpha.getbbox()
    alpha = alpha.crop((left - 9, top - 9, right + 9, bottom + 9))
    bg, fg = ("#141921", "#e2f0f8") if dark else ("#f4f6fb", "#212323")
    image = Image.new("RGB", alpha.size, bg)
    image.paste(fg, (0, 0, *alpha.size), alpha)
    return image


@pytest.mark.parametrize("target", ["هذا عَلم", "هذا عِلم", "هذا عَلَم"])
@pytest.mark.parametrize("dark", [True, False])
def test_same_letters_different_marks_depend_on_pixels(typeface, target, dark):
    image = _line(typeface, target, dark=dark)
    data = image.tobytes()
    for before in ("هذا علم", "هذا عِلم", "هذا عَلم", target):
        assert vowels.inspect_vowels(image, before) == target
    assert data == image.tobytes()


@pytest.mark.parametrize("before, target", [
    ("كتب", "كَتَبَ"), ("رسم الخط", "رُسِم الخط"), ("أين جدي؟", "أين جَدّي؟"),
])
def test_restores_only_supported_marks(typeface, before, target):
    image = _line(typeface, target)
    assert vowels.inspect_vowels(image, before) == target
    assert vowels.raster.skeleton(target) == before


@pytest.mark.parametrize("interface_hinting", [
    pytest.param(QFont.PreferDefaultHinting, id="default"),
    pytest.param(QFont.PreferVerticalHinting, id="vertical"),
])
def test_native_hinting(typeface, interface_hinting):
    # The source raster is independent of the application's UI font. The
    # Windows interface enables vertical hinting before the OCR worker starts.
    image = _line(typeface, "رُسِم الخط", native=True)
    app = QGuiApplication.instance()
    previous = QFont(app.font())
    interface = QFont(previous)
    interface.setHintingPreference(interface_hinting)
    try:
        app.setFont(interface)
        assert app.font().hintingPreference() == interface_hinting
        assert vowels.inspect_vowels(image, "رسم الخط") == "رُسِم الخط"
    finally:
        app.setFont(previous)
    assert app.font() == previous


@pytest.mark.parametrize("before", [
    "هذا عِلم ٣", "هذا علم ۴", "هذا علم 12", "هذا علم.", "دَرس جديد", "هذا عِلم", "هذا علم",
])
def test_no_erasure_punctuation_edits_or_new_letters(typeface, before):
    assert vowels.inspect_vowels(_line(typeface, "هذا علم"), before) == before


@pytest.mark.parametrize("text", [
    "١٢", "هذا ٧", "هذا 7", "١٣:٠٠", "هذا ۸", "هذا ۷٪", "۱V", "هذا ٣٫٥",
    "هذا علم\nآخر", "هذه A", "سََلام", "ِكلام", "آية۞", "هذا  علم", "لا", "A", "", None,
])
def test_ineligible_text_skips_pixel_work(monkeypatch, text):
    monkeypatch.setattr(vowels.raster, "_ink", lambda _: pytest.fail("unexpected raster work"))
    assert vowels.inspect_vowels(Image.new("L", (160, 45)), text) == text


def test_no_gui_runtime_skips_font_lookup(monkeypatch):
    monkeypatch.setattr(vowels.QGuiApplication, "instance", lambda: None)
    monkeypatch.setattr(vowels.raster, "_ink", lambda _: pytest.fail("unexpected raster work"))
    assert vowels.inspect_vowels(Image.new("L", (160, 45)), "هذا علم") == "هذا علم"


def test_rejects_occlusion_transparency_and_background_shapes(typeface):
    before = "هذا علم"
    valid = _line(typeface, "هذا عَلم")
    transparent = valid.convert("RGBA")
    transparent.putalpha(185)
    noise = valid.copy()
    noise.putpixel((5, 5), (0, 0, 0))
    clipped = valid.crop((9, 0, *valid.size))
    for image in (transparent, noise, clipped, Image.new("L", valid.size), None):
        assert vowels.inspect_vowels(image, before) == before


def test_visually_tied_rivals_keep_reading(typeface):
    image = _line(typeface, "هذا عَلم")
    target = vowels.raster._ink(image)
    # Model a font in which every rival produces exactly the same glyph.
    original = "هذا علم"
    assert vowels._verify(target, original, "هذا عَلم", QFont(typeface),
                          lambda *_: target, QPointF(), None) == original


def test_rivals_include_neighbouring_attachments_only_inside_word():
    text = "قد كَتب"
    rivals = set(vowels._rivals(text, vowels._positions(text), 2))
    assert "قد كتَب" in rivals
    assert "قدَ كتب" not in rivals and "قد َكتب" not in rivals
    text = "قد كتَب"
    rivals = set(vowels._rivals(text, vowels._positions(text), 3))
    assert {"قد كَتب", "قد كتبَ", "قد كتب", "قد كتِب"} <= rivals


def test_cancel_is_observed_during_review(typeface):
    image = _line(typeface, "هذا عَلم")
    count = 0

    def stop():
        nonlocal count
        count += 1
        return count >= 7

    assert vowels.inspect_vowels(image, "هذا علم", cancel=stop) == "هذا علم"
    assert count >= 7
