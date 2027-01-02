from unittest.mock import Mock

from PIL import Image
import pytest

import ocr
import smart_ocr_clock as clock


@pytest.mark.parametrize('text', [
    '٨:١٤', '٢٠:٢٤', 'الساعة ۲۰:۲۴', 'عداد ٩:٣٩', 'الوقت ٤:35',
    'الساعة +10:15', 'وقت 5:8', 'وقت 4:13 UTC', 'النسخة 4.5.3', 'وقت ٤٪',
    '05:55', 'UTC 00:01', 'اليوم\n4:50', 'درجة 10.77', 'رقم 123456',
])
def test_unrelated_fields_never_construct_templates(monkeypatch, text):
    read = Mock()
    monkeypatch.setattr(clock, '_read', read)
    assert clock.inspect_clock(Image.new('L', (160, 48)), text, lambda: False) == text
    read.assert_not_called()


@pytest.mark.parametrize('proposal,valid', [
    ('٢٤:٠١', False), ('٠٥:٦٠', False), ('٠٠.٠٠', False), ('٤:٤١', True),
    ('۲۲:۰۲', False), ('٢٣:٥٩', True), ('٠٠:٠٠', True), ('11:22', False)
])
def test_only_arabic_times_in_range(proposal, valid):
    assert bool(clock._CLOCK.fullmatch(proposal)) == valid


@pytest.mark.parametrize('second,accept', [
    ({0:'٠٤:٣٣'}, True), ({1:'٠٤:٣٣'}, False), ({0:'٠٥:٥٥'}, False), ({}, False),
])
def test_whole_field_requires_same_face_at_both_thresholds(monkeypatch, second, accept):
    im = Image.new('L', (146, 50), 255)
    im.paste(0, (10, 10, 62, 33))
    read = Mock(side_effect=[{0:'٠٤:٣٣'}, second])
    monkeypatch.setattr(clock, '_read', read)
    text = 'انتظار 05:55'
    assert ocr._review_arabic_line(im, text, lambda: False, rapid=False) == (
        'انتظار ٠٤:٣٣' if accept else text)
    assert [a.args[2] for a in read.call_args_list] == [84,135]


def test_clock_stops_after_cancel_or_unreliable_frame(monkeypatch):
    im = Image.new('L', (146, 50), 255)
    im.paste(0, (10, 10, 62, 33))
    text = 'انتظار 05:55'
    read = Mock(return_value={1:'٠٤:٣٣'})
    monkeypatch.setattr(clock, '_read', read)
    assert clock.inspect_clock(im, text, lambda: read.called) == text
    assert read.call_count == 1
    im = im.convert('RGBA')
    im.putalpha(240)
    assert clock.inspect_clock(im, text, lambda: False) == text
    assert read.call_count == 1
