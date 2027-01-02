"""A marked word must be supported as a whole. Nothing here predicts vowels lexically."""
from PIL import Image, ImageDraw
import pytest

from arabic_screen import broken_blocks, mark_views, marked_agreement, recover_rapid


def votes(txt='قَبْلُ', conf=.79):
    return [dict(label=k, text=txt, line_mode=True, confidence=conf, boxes_count=1)
            for k in ('colour', 'wide', 'pad')]


def test_retry_requires_two_separate_predictions_and_an_interior():
    image = Image.new("L", (70, 56), 255)
    ImageDraw.Draw(image).rectangle((9, 8, 58, 46), fill=25)
    q = votes()
    q[0]['text'] = 'قبل'
    before = image.tobytes()
    views = mark_views(image, q)
    assert [k for k, _ in views] == ['colour', 'wide', 'pad']
    assert all(v.mode == 'RGB' for _, v in views) and image.tobytes() == before
    q[1]['text'] = 'قبل'
    assert mark_views(image, q) is None
    assert mark_views(image.resize((240, 56)), votes()) is None
    image.putpixel((0, 0), 0)
    assert mark_views(image, votes()) is None


@pytest.mark.parametrize('bad', ['كَتَُ', 'َكتب', 'كتب', 'Aلْب', 'رَجُل 3', 'بَّّب', 'بًَب', 'هَ'])
def test_invalid_or_unmarked_string_never_recovers(bad):
    assert marked_agreement(votes(bad)) is None


def test_disagreement_does_not_splice_hypotheses():
    q = votes()
    q[1]['text'] = 'قِبَلَ'
    assert marked_agreement(q) == 'قَبْلُ'
    q[0]['text'] = 'قُبُل'
    assert marked_agreement(q) is None
    assert marked_agreement(votes(conf=.72)) is None
    q = votes()
    q[1]['confidence'] = .57
    assert marked_agreement(q) is None


@pytest.mark.parametrize('old', ['AB', 'CTRL', '3', '١٢', '٣ ٥ ٦', 'حفظ', 'سَ لَ م', 'مَلِكًا'])
def test_never_replaces_valid_short_names_or_numbers(old):
    assert not broken_blocks(old)
    assert recover_rapid(old, 'قَبْلُ') == old


def test_fragmented_detection():
    assert recover_rapid('o . و >', 'قَبْلُ') == 'قَبْلُ'
    assert recover_rapid('o . و >', '3..') == 'o . و >'
