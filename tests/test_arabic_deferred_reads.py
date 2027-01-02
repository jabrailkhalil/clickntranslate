"""An unnecessary line request must be skipped without changing the page answer."""
import itertools
from unittest.mock import Mock

import pytest
from PIL import Image, ImageDraw

import arabic_screen as screen


def crop(gap=False):
    image = Image.new("L", (90, 50), 255)
    pen = ImageDraw.Draw(image)
    pen.rectangle((16, 11, 40 if gap else 72, 39), fill=25)
    if gap:
        pen.rectangle((57, 11, 72, 39), fill=25)
    return image


def rows(*words, conf=.93):
    return [dict(label=k, text=v, line_mode=True, confidence=conf, boxes_count=1)
            for k, v in zip(('colour', 'wide', 'pad'), words)]


@pytest.mark.parametrize('page', ['عرض النص', 'CTRL', '123', 'مَلَك', '12:00', 'فصل ٢'])
def test_spaced_line_skips_all_unusable_proposals(page):
    image = crop(True)
    send = Mock()
    fast, recover = screen.plan_rapid(image, image, send, lambda: False)
    assert not fast and recover(page) == page
    send.assert_not_called()


def test_spaced_empty_line_defers_instead_of_losing_proposal():
    image = crop(True)
    send = Mock(return_value=rows(*['عرض النص']*3))
    fast, recover = screen.plan_rapid(image, image, send, lambda: False)
    assert not fast and not send.called
    assert recover('') == 'عرض النص'
    send.assert_called_once()


def test_marked_disagreement_defers_second_pass_until_page_has_failed():
    for normal, calls in (('القائمة', 1), ('', 2)):
        image = crop()
        send = Mock(side_effect=[rows('رَبّ', 'رِبّ', 'رب'), rows(*['رَبّ']*3)])
        fast, recover = screen.plan_rapid(image, image, send, lambda: False)
        assert not fast and send.call_count == 1
        assert recover(normal) == (normal or 'رَبّ')
        assert send.call_count == calls


def test_interrupted_page_does_not_trigger_new_call():
    image = crop(True)
    send = Mock()
    cancelled = False
    _, recover = screen.plan_rapid(image, image, send, lambda: cancelled)
    cancelled = True
    assert recover('') == ''
    send.assert_not_called()


def test_no_missed_rescues_among_short_mixed_fragments():
    for parts in itertools.product(('أ', 'س', 'x', '9', '.', 'قَ', 'جمل', 'نص'), repeat=3):
        for sep in (' ', ''):
            page = sep.join(parts)
            if not screen.can_rescue(page):
                for proposal in ('موافق', 'قَبْلُ', 'عرض النص'):
                    assert screen.recover_rapid(page, proposal) == page
