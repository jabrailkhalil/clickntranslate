"""Synthetic geometric controls with no OCR service, GUI or downloaded assets."""
from PIL import Image, ImageDraw, ImageOps
import pytest

from smart_ocr_tanwin import inspect_tanwin


def _bars(image, x, *, value=255, rising=False):
    for i in range(14):
        shift = i // 4 if rising else 0
        for line in (62, 70):
            image.paste(value, (x+i, line-shift, x+i+1, line+4-shift))


def _line(*, value=255, rising=False):
    # Abstract a baseline, two separate word forms and a detached sign.
    # No screenshot glyphs or installed fonts are involved.
    image = Image.new("L", (350, 91))
    for a, b in ((30, 196), (220, 315)):
        image.paste(255, (a, 49, b, 56))
        image.paste(255, (a+2, 27, a+10, 52))
        image.paste(255, (b-6, 14, b, 52))
    _bars(image, 230, value=value, rising=rising)
    return image


@pytest.mark.parametrize("extra", ["", "\u064d\u0650", "\u0650\u064d"])
@pytest.mark.parametrize("rising", [True, False])
@pytest.mark.parametrize("invert", [True, False])
def test_the_same_two_visible_bars_verify_insertion_or_duplicate_removal(extra, rising, invert):
    im = _line(rising=rising)
    if invert:
        im = ImageOps.invert(im)
    before = "يمين" + extra + " الشمس"
    expected = "يمينٍ الشمس"
    assert inspect_tanwin(im, before) == expected
    assert inspect_tanwin(im.convert("RGB"), before) == expected
    assert inspect_tanwin(im.convert("RGBA"), expected) == expected


@pytest.mark.parametrize("text", [
    "يمينِ الشمس", "يمينٌ الشمس", "يمينّ الشمس", "يمينٍّ الشمس", "يمينٌُ الشمس",
    "يمين، الشمس", "يمين الشمس؟", "يمين الشمس.", "يمين! الشمس", "يمين A",
    "يمين xالشمس", "يمين الشمس 1", "يمين ٥الشمس", "يمين الش۶مس", "يمين  الشمس",
    "يمين\nالشمس", "يمين\u200f الشمس", "يمينـ الشمس", "", None,
])
def test_preserve_nonmatching_marks_mixed_scripts_and_layout(text):
    assert inspect_tanwin(_line(), text) == text


def test_ambiguous_second_mark_blocks_both_edits():
    im = _line()
    _bars(im, 45)
    text = "يمين الشمس"
    assert inspect_tanwin(im, text) == text


def test_no_automatic_cleanup_without_pixel_confirmation():
    text = "يمينٍِ الشمس"
    faded = _line(value=128)
    missing = _line(value=0)
    missing.paste(255, (230, 62, 244, 66))
    alpha = _line().convert("RGBA")
    alpha.putalpha(254)
    clipped = _line().crop((0, 0, 346, 74))
    for im in [None, alpha, clipped, missing, faded, Image.new("L", (350, 91), 100)]:
        assert inspect_tanwin(im, text) == text


def test_cancel_before_or_between_masks():
    text = "يمين الشمس"
    assert inspect_tanwin(_line(), text, lambda: True) == text
    state = iter([False, False, True])
    assert inspect_tanwin(_line(), text, lambda: next(state)) == text


def _curl(mark=True):
    im = Image.new("L", (360, 110))
    draw = ImageDraw.Draw(im)
    for a, b in [(24, 184), (220, 330)]:
        draw.rectangle((a, 59, b, 69), fill=255)
        draw.rectangle((a, 49, a+8, 89), fill=255)
        draw.rectangle((b-9, 44, b, 68), fill=255)
    for x in (228, 240):
        draw.ellipse((x, 30, x+9, 40), fill=255)
    draw.ellipse((237, 10, 248, 22), outline=255, width=4)
    draw.line([(246, 20), (229, 25)], fill=255, width=6)
    if mark:
        draw.line([(228, 13), (235, 20), (234, 23)], fill=255, width=3)
    return im


@pytest.mark.parametrize("suffix", ["", "\u064c\u064f", "\u064f\u064c"])
def test_upper_loop_and_second_arm_are_both_required(suffix):
    before = "طريق" + suffix + " طويل"
    assert inspect_tanwin(_curl(), before) == "طريقٌ طويل"
    assert inspect_tanwin(_curl(mark=False), before) == before
    # Without the intervening letter dots this is too ambiguous.
    stripped = _curl()
    stripped.paste(0, (220, 30, 260, 42))
    assert inspect_tanwin(stripped, before) == before
