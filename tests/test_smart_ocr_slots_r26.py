"""The second reading may confirm visible slots, not generate a numeric value."""
from unittest.mock import Mock
from PIL import Image, ImageDraw
import pytest

from smart_ocr_live import review_compact_counter


def display(n, *, colon=False, sign=False, light=False, gap=7):
    image = Image.new("RGB", (114, 24), 'white' if light else 'black')
    draw = ImageDraw.Draw(image)
    for x in (4, 12, 20, 28):
        draw.rectangle((x, 6, x+4, 15), outline=(240, 40, 40))
    start = 33 + gap
    if colon:
        for y in (8, 14):
            draw.rectangle((35, y, 36, y+1), fill='white')
        start += 4
    if sign:
        draw.rectangle((start, 10, start+3, 10), fill='white')
        start += 6
    for i in range(n):
        x = start + i * 7
        draw.rectangle((x, 6, x+4, 15), outline='white')
    return image


@pytest.mark.parametrize('digits,seen', [('11111', '1111'), ('55555', '555555')])
def test_count_repair_needs_two_masks_and_a_complete_second_read(digits, seen):
    image = display(len(digits))
    new = 'Hits ' + digits
    check = Mock(return_value=(new, .99))
    assert review_compact_counter('Hits ' + seen, .81, lambda: image, check) == new
    assert check.call_args.args[0].size == (171, 24)
    check.assert_called_once()


@pytest.mark.parametrize('text,score', [
    ('Hits 1111', .959), ('Hits 1211', .99), ('Hits 11111', .997),
    ('Miss 1111', .999), ('Hits +1111', 1.), ('Hits 1111', float('nan'))])
def test_conflicting_count_vetoes_instead_of_making_up_a_string(text, score):
    assert review_compact_counter('Hits 11111', .63, lambda: display(4),
                                  lambda _: (text, score)) is None


@pytest.mark.parametrize('text', [
    'Hit: 0', 'Hit:-1', 'Hit: 1.00', 'Hits 0002000', 'Hits 0123', 'Hits 111',
    'Hits 0000%', 'Hits -11111', 'وقت ١١١١', '00:33', 'Hp 11111'])
def test_non_candidate_never_accesses_pixels(text):
    fail = Mock(side_effect=AssertionError)
    assert review_compact_counter(text, .81, fail, fail) == text


@pytest.mark.parametrize('n,options', [(4, {'sign': True}), (5, {}), (2, {}), (7, {}),
                                      (4, {'light': True}), (4, {'gap': 2})])
def test_ambiguous_geometry_never_rewrites_the_reading(n, options):
    check = Mock(side_effect=AssertionError)
    assert review_compact_counter('Hits 00000', .8, lambda: display(n, **options), check) == 'Hits 00000'


def test_low_contrast_second_mask_cannot_confirm():
    image = display(4)
    image = image.point(lambda x: min(x, 160))
    assert review_compact_counter('Hits 00000', .8, lambda: image, Mock(side_effect=AssertionError)) == 'Hits 00000'


@pytest.mark.parametrize('read,expected', [('Time: 9', 'Time: 9'), ('Time: 1', 'Time:9'),
                                          ('Time :9', 'Time:9'), ('Time:9', 'Time:9')])
def test_label_spacing_requires_visible_gap_and_same_digits(read, expected):
    candidate = Mock(return_value=(read, .985))
    assert review_compact_counter('Time:9', .99, lambda: display(1, colon=True), candidate) == expected
    candidate.assert_called_once()
