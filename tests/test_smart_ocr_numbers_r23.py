"""Font-independent checks on the pixels supplied to the Arabic OCR guard."""
import pytest
from PIL import Image, ImageDraw, ImageOps

from smart_ocr_indic import _diamond, inspect_field


def angled(*, right=False):
    image = Image.new('L', (90, 36), 255)
    pen = ImageDraw.Draw(image)
    for row in range(16):
        x = round(5*row/15)
        if right:
            for dx in (x, 10-x):
                pen.line((47+dx, 10+row, 48+dx, 10+row), 0)
                pen.line((63+dx, 25-row, 64+dx, 25-row), 0)
        else:
            dx = min(2, row//3)
            pen.line((6+dx, 10+row, 7+dx, 10+row), 0)
            for dx in (x, 10-x):
                pen.line((15+dx, 10+row, 16+dx, 10+row), 0)
    pen.rectangle((10, 11, 34, 24) if right else (38, 11, 66, 24), 0)
    return image


def percentage():
    image = Image.new('L', (110, 36), 255)
    pen = ImageDraw.Draw(image)
    pen.line((6, 25, 16, 10), 0, 2)
    pen.rectangle((6, 10, 8, 12), 0)
    pen.rectangle((14, 23, 16, 25), 0)
    pen.rectangle((21, 10, 28, 25), 0)
    pen.rectangle((33, 10, 40, 25), 0)
    pen.rectangle((56, 10, 88, 25), 0)
    return image


def clock():
    image = Image.new('L', (112, 34), 255)
    pen = ImageDraw.Draw(image)
    for x in (6, 36):
        pen.polygon([(x, 14), (x+3, 17), (x, 20), (x-3, 17)], 0)
    pen.rectangle((13, 10, 20, 23), 0)
    pen.rectangle((25, 12, 27, 15), 0)
    pen.rectangle((25, 20, 27, 23), 0)
    pen.rectangle((46, 10, 49, 23), 0)
    pen.rectangle((66, 9, 92, 25), 0)
    return image


@pytest.mark.parametrize('dark', [True, False])
@pytest.mark.parametrize('mode', ['L', 'RGB', 'RGBA'])
def test_pixels_confirm_the_whole_field_in_logical_order(dark, mode):
    for image, text, expected in [
            (angled(), 'مِثال ۱V', 'مِثال ١٧'),
            (angled(right=True), 'V٨ رَس', '٧٨ رَس'),
            (percentage(), 'قِيمة ٪٣٥', 'قِيمة ٣٥٪'),
            (clock(), 'بعد ٣٠١', 'بعد ٠٣:٠١'),
            (clock(), 'بعد ٠٣٠١', 'بعد ٠٣:٠١')]:
        rgb = (ImageOps.invert(image) if dark else image).convert(mode)
        assert inspect_field(rgb, text) == expected
        assert inspect_field(rgb, expected) == expected


@pytest.mark.parametrize('token', [
    '1V', '۱۷', '١٧', '17', '١ V', '-١V', '١V٪', '١۷', '٢V', '٧V',
    '١Λ', '١v', 'V١', '١V\n', '١V\u200f', 'واحد ٢ ١V',
])
def test_preserve_other_scripts_and_conflicting_anchors(token):
    text = 'مثال ' + token
    assert inspect_field(angled(), text) == text


@pytest.mark.parametrize('token', ['%٣٥', '٣٥٪', '٪۳۵', '٪35', '−٪٣٥', '٪٣.٥', '٣٥', '٣٥ %'])
def test_no_assumption_about_other_percent_fields(token):
    text = 'قيمة ' + token
    assert inspect_field(percentage(), text) == text


def test_missing_percent_components_no_move():
    for box in ((4, 8, 10, 14), (13, 22, 18, 27), (4, 14, 18, 21), (33, 9, 42, 27)):
        image = percentage()
        image.paste(255, box)
        assert inspect_field(image, 'مثال ٪٧٢') == 'مثال ٪٧٢'


def test_latin_v_with_different_cap_height_or_stroke_weight():
    for box in ((16, 9, 26, 10), (6, 10, 10, 26), (14, 10, 17, 26)):
        im = angled()
        im.paste(0, box)
        assert inspect_field(im, 'مثال ١V') == 'مثال ١V'


def test_disagreement_between_binarizations_and_transparency():
    image = angled()
    image.paste(132, (16, 9, 26, 10))
    assert inspect_field(image, 'مثال ۱V') == 'مثال ۱V'
    translucent = percentage().convert('RGBA')
    translucent.putalpha(192)
    assert inspect_field(translucent, 'قيمة ٪٧٢') == 'قيمة ٪٧٢'


def test_never_infer_zero_from_a_clock_like_number():
    for x in (6, 36):
        image = clock()
        image.paste(255, (x-3, 14, x+4, 21))
        assert inspect_field(image, 'بعد ٣٠١') == 'بعد ٣٠١'


def test_round_list_bullet_is_not_an_arabic_zero():
    bullet = Image.new('L', (10, 9), 0)
    for row, width in enumerate((4, 6, 8, 8, 10, 8, 8, 6, 4)):
        left = (10-width)//2
        bullet.paste(255, (left, row, left+width, row+1))
    assert not _diamond(bullet)
