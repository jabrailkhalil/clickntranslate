"""Independent synthetic signs for the optional isolated-mark verifier."""
import random

import pytest
from PIL import Image, ImageOps

from smart_ocr_detached import inspect_detached
from smart_ocr_vowels import inspect_vowels


def _stamp(im, x, y, rows, value=255):
    for j, line in enumerate(rows):
        for i, bit in enumerate(line):
            if bit == "#":
                im.putpixel((x+i, y+j), value)


_W = ("##..##..##", "##..##..##", "##..##..##", "##########", ".###..###.")
_LOOP = ("....###.", "...#####", "..##..##", "..##..##", ".#######", "#######.")


def _line(kind="shadda", value=255):
    # Abstract connected forms. The baseline, inter-group gaps, separate
    # foreground sign and its attachment are controlled independently.
    im = Image.new("L", (210, 68))
    for x, right in ((160, 190), (93, 141), (21, 86)):
        im.paste(255, (x, 38, right, 42))
        im.paste(255, (right-4, 21, right, 40))
        im.paste(255, (x, 35, x+4, 50))
    if kind == "shadda":
        _stamp(im, 177, 12, _W, value)
    elif kind == "loop":
        _stamp(im, 181, 10, _LOOP, value)
    elif kind == "kasra":
        im.paste(0, (160, 42, 190, 51))
        _stamp(im, 175, 45, (".####", "##...", "##...", ".####"), value)
        _stamp(im, 175, 51, ("....###", "..####.", "###...."), value)
    return im


@pytest.mark.parametrize(("shape", "text", "corrected"), [
    ("shadda", "لا بأس", "لّا بأس"),
    ("loop", "كم بأس", "كُم بأس"),
    ("kasra", "لإ بأس", "لإِ بأس"),
    ("shadda", "لا بَأْس", "لّا بَأْس"),
    ("shadda", "لا بَّأس", "لّا بَّأس"),
    ("shadda", "لا بَّأس", "لّا بَّأس"),
])
@pytest.mark.parametrize("invert", [False, True])
def test_one_attached_sign_and_existing_order(shape, text, corrected, invert):
    im = _line(shape)
    if invert:
        im = ImageOps.invert(im)
    assert inspect_detached(im, text) == corrected
    assert inspect_detached(im, corrected) == corrected
    assert inspect_detached(im.convert("RGBA"), text) == corrected


@pytest.mark.parametrize("before", [
    "لا بأس 8", "لا ٠أس", "لا ب۳أس", "لا. بأس", "لا\nبأس", "لا  بأس",
    "لا بZس", "لَا بأس", "لَّا بأس", "لا بََأس", "لا بََّأس", None, "",
])
def test_digit_mixed_and_ambiguous_never_change(before):
    assert inspect_detached(_line(), before) == before


def test_reject_uncertain_masks_crop_and_alpha():
    text = "لا بأس"
    im = _line()
    transparent = im.convert("RGBA")
    transparent.putalpha(254)
    for candidate in (transparent, im.crop((0, 0, 192, 68)), _line(value=105),
                      _line("loop"), _line("absent"), Image.new("L", im.size, 35)):
        assert inspect_detached(candidate, text) == text
    assert inspect_detached(im, text, lambda: True) == text
    stop = iter([False, False, True])
    assert inspect_detached(im, text, lambda: next(stop)) == text


def test_no_accidental_shadda_from_three_disconnected_dots_or_uniform_noise():
    text = "لا بأس"
    rng = random.Random(731)
    im = _line("absent")
    _stamp(im, 177, 12, ("##..##..##", "##..##..##", "..........", "##########"))
    assert inspect_detached(im, text) == text
    for _ in range(60):
        noisy = _line("absent")
        for _ in range(20):
            noisy.putpixel((rng.randrange(175, 189), rng.randrange(9, 18)), 255)
        assert inspect_detached(noisy, text) == text


def test_fallback_is_reachable_in_gui_runtime():
    from PyQt5.QtCore import QCoreApplication
    from PyQt5.QtGui import QGuiApplication
    from PyQt5.QtWidgets import QApplication
    app = QCoreApplication.instance() or QApplication(["qa", "-platform", "offscreen"])
    if not isinstance(app, QGuiApplication):
        pytest.skip("GUI runtime is unavailable")
    assert inspect_vowels(_line(), "لا بأس") == "لّا بأس"
