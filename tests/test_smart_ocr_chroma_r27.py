"""Ruled counters must retain their entire physical and recognized field."""
from itertools import permutations

from PIL import Image, ImageDraw, ImageOps
import pytest

from smart_ocr_chroma import chroma_counter, chroma_reading


def panel(hue=(0, 235, 220), digits=5, width=106, *, bar=True, edge='left'):
    image = Image.new('RGB', (width, 25), (10, 15, 20))
    draw = ImageDraw.Draw(image)
    # Neutral clutter behind the glyphs. No strings or fonts supplied to the filter.
    draw.polygon(((22, 6), (81, 11), (68, 23), (49, 19)), fill=(124, 120, 122))
    if bar:
        x = 0 if edge == 'left' else width - 18
        draw.rectangle((x, 0, x+17, 2), fill=hue)
    for x in (4, 12, 20, 28):
        draw.rectangle((x, 9, x+5, 20), outline=hue)
    for y in (10, 18):
        draw.rectangle((36, y, 37, y+1), fill=hue)
    for i in range(digits):
        x = 46 + i * 8
        draw.rectangle((x, 9, x+5, 20), outline=hue)
    return image


@pytest.mark.parametrize('hue', list(permutations((0, 255, 215))) +
                         list(permutations((230, 15, 55))))
@pytest.mark.parametrize('edge', ['left', 'right'])
def test_colour_direction_depends_on_the_rule_not_a_named_colour(hue, edge):
    result = chroma_counter(panel(hue, edge=edge))
    assert result is not None
    assert (result.letters, result.digits) == (4, 5)
    assert result.image.mode == 'RGB'
    assert result.image.getbbox() == (4, 4, 84, 16)
    assert chroma_reading(result, 'Time: 00009', .98) == 'Time: 00009'


@pytest.mark.parametrize('factor', (1, 2))
@pytest.mark.parametrize('digits', (3, 5, 7, 9))
def test_counter_works_at_different_scales_and_digit_counts(factor, digits):
    image = panel(digits=digits, width=122).point(lambda v: v // 2)
    big = image.resize((factor*image.width, factor*image.height), Image.Resampling.NEAREST)
    result = chroma_counter(ImageOps.flip(big))
    assert result is not None
    assert result.digits == digits
    expected = 'Mana: ' + '0'*digits
    assert chroma_reading(result, expected, 1.) == expected


@pytest.mark.parametrize('value', (
    'Time: 0000', 'Time: 000000', 'Time: -00000', 'Time: +00000', 'Time: 00000%',
    'Time: 12.345', 'Time: 00000 10', 'Time: 00000\nTime: 00000',
    'Time:00000', 'TIME: ٠٠٠٠٠', 'Tim: 00000', 'Time 00000', 'Time: 00000\n', '',
))
def test_no_number_editing_or_partial_label(value):
    assert chroma_reading(chroma_counter(panel()), value, .999) is None


@pytest.mark.parametrize('score', (0., .96, float('nan'), float('inf'), 1.01))
def test_weak_or_invalid_second_stage_cannot_authorize_text(score):
    assert chroma_reading(chroma_counter(panel()), 'Time: 23111', score) is None


@pytest.mark.parametrize('color', ((0, 235, 220), (255, 0, 0), (245, 245, 245), (0, 128, 120)))
def test_minus_after_colon_is_not_discarded(color):
    image = panel()
    ImageDraw.Draw(image).rectangle((40, 14, 43, 15), fill=color)
    assert chroma_counter(image) is None


@pytest.mark.parametrize('color', ((0, 235, 220), (255, 0, 0), (255, 255, 255)))
def test_trailing_units_and_second_field_are_not_discarded(color):
    image = panel()
    draw = ImageDraw.Draw(image)
    draw.line((86, 20, 91, 9), fill=color, width=2)
    draw.rectangle((86, 9, 87, 10), fill=color)
    draw.rectangle((90, 19, 91, 20), fill=color)
    assert chroma_counter(image) is None
    image = panel()
    ImageDraw.Draw(image).rectangle((96, 9, 101, 20), outline=color)
    assert chroma_counter(image) is None


@pytest.mark.parametrize('case', ['gray', 'transparent', 'incomplete', 'short', 'no-rule',
                                 'no-dots', 'touching', 'two-fields', 'extra-row', 'weak'])
def test_ambiguous_layout_delegates_to_normal_ocr(case):
    image = panel(bar=case != 'no-rule')
    draw = ImageDraw.Draw(image)
    if case == 'gray':
        image = image.convert('L').convert('RGB')
    if case == 'transparent':
        image = image.convert('RGBA')
    if case == 'incomplete':
        draw.point((9, 1), fill='black')
    if case == 'short':
        image = panel(digits=2)
    if case == 'no-dots':
        draw.rectangle((36, 10, 37, 19), fill=(0, 235, 220))
    if case == 'touching':
        image = image.crop((0, 0, 84, image.height))
    if case == 'two-fields':
        draw.rectangle((88, 10, 89, 11), fill=(0, 235, 220))
        draw.rectangle((88, 18, 89, 19), fill=(0, 235, 220))
        draw.rectangle((96, 9, 101, 20), outline=(0, 235, 220))
    if case == 'extra-row':
        draw.rectangle((45, 5, 62, 6), fill=(0, 235, 220))
    if case == 'weak':
        image = panel((40, 70, 80))
    assert chroma_counter(image) is None


def test_low_contrast_label_on_a_brighter_rival_field_is_ambiguous():
    assert chroma_counter(panel((40, 120, 115))) is None
