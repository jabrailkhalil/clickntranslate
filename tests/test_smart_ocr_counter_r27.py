"""Live numeric agreement and sparse disagreement under two contrast thresholds."""
from unittest.mock import Mock

import pytest
from PIL import Image, ImageDraw

import ocr_worker
import screen_reader
from smart_ocr_live import repeated_count_disagrees, review_compact_counter


def display(outliers=(2,), count=7, stroke=255, sign=False, color=(240, 40, 190)):
    im = Image.new("RGB", (132, 30))
    draw = ImageDraw.Draw(im)
    for x in (4, 12, 20, 28):
        draw.rectangle((x, 6, x+4, 15), outline=color)
    if sign:
        draw.rectangle((39, 10, 43, 10), fill='white')
    for i in range(count):
        x = 46 + i*8
        if i in outliers:
            draw.rectangle((x, 6, x+5, 15), fill=(stroke,)*3)
        else:
            draw.rectangle((x, 6, x+5, 15), outline='white')
    return im


@pytest.mark.parametrize('digits,seen,color', [
    ('3363333', '33333', (210, 0, 0)),
    ('5565555', '555555', (0, 230, 0)),
    ('7787777', '7777777', (0, 0, 255)),
])
def test_one_missing_shape_requires_two_complete_confirmations(digits, seen, color):
    image = display(color=color)
    candidate = 'Hits ' + digits
    read = Mock(side_effect=[(candidate, .97), (candidate, .98)])
    assert review_compact_counter('Hits ' + seen, .999, lambda: image, read) == candidate
    assert [a.args[0].size for a in read.call_args_list] == [(198, 30), (132, 30)]
    assert read.call_args_list[1].args[0].getpixel((0, 0)) == (255,)*3


@pytest.mark.parametrize('candidate,confidence', [
    ('Hits 3363333', .9699), ('Hits 3363333', float('nan')), ('Hits 3363333', 1.01),
    ('Hits -3363333', .999), ('Hits 33-3333', .999), ('Hits 33*3333', .999),
    ('Hits 3333333', .999), ('Hits 3336333', .999), ('Hits 3366333', .999),
    ('Hits 33633333', .999), ('Hits 33٦3333', .999), ('hits 3363333', .999),
    ('Hits +3363333', .999), ('Hits 3363333%', .999), ('Hits 3363333\n', .999)
])
def test_new_digit_cannot_change_other_slots_or_label(candidate, confidence):
    read = Mock(return_value=(candidate, confidence))
    assert review_compact_counter('Hits 33333', .99, display, read) is None
    read.assert_called_once()


@pytest.mark.parametrize('check,confidence', [
    ('Hits 3363333', .9699), ('Hits 3363333', float('nan')),
    ('Hits 3383333', .999), ('Hits +3363333', .999), ('', .0),
])
def test_no_guessing_from_shape_alone_or_one_retry(check, confidence):
    read = Mock(side_effect=[('Hits 3363333', .99), (check, confidence)])
    assert review_compact_counter('Hits 33333', .999, display, read) is None
    assert read.call_count == 2


@pytest.mark.parametrize('options', [
    {'outliers': (0,)}, {'outliers': (6,)}, {'outliers': (1, 4)},
    {'count': 9}, {'sign': True}, {'stroke': 150}, {'color': (70, 90, 50)}
])
def test_ambiguous_evidence_does_not_trigger_transcription(options):
    read = Mock(side_effect=AssertionError)
    assert review_compact_counter('Hits 33333', .99, lambda: display(**options), read) == 'Hits 33333'
    read.assert_not_called()


@pytest.mark.parametrize('candidate', [
    'Turns 5555', 'Hits 5555555', 'Hits 5555-', 'Hits 5554', 'Hits 4444',
    'Hits 5555%', 'Hits:5555', 'Hits 5555\n', 'Hits 55555'
])
def test_mismatched_label_or_digit_never_defers_to_slot_count(candidate):
    assert not repeated_count_disagrees('Hits 55555', candidate)


def _review(monkeypatch, text, retry, confidence, initial=.82):
    engine = Mock()
    first = dict(label='smart-line', text=text, confidence=initial)
    result = dict(text=retry, confidence=confidence)
    line = Mock(return_value=['ctc'])
    monkeypatch.setattr(screen_reader, 'read_without_detection', line)
    monkeypatch.setattr(ocr_worker, '_parse_rapidocr_output', lambda *args, **kwargs: ['detected'])
    monkeypatch.setattr(ocr_worker, '_result_for_items',
                        lambda _, items, *args: result if items == ['ctc'] else dict(text='', confidence=0.))
    output = ocr_worker._review_counter(engine, display(), first)
    return first, result, line, engine, output


@pytest.mark.parametrize('word', ['Time: 34', 'SCORE 00050'])
def test_exact_spacing_digit_and_label_agreement_skips_detector(monkeypatch, word):
    first, result, line, engine, output = _review(monkeypatch, word, word, .946)
    line.assert_called_once()
    engine.assert_not_called()
    assert output is result and output['text'] == first['text']


def test_repeated_length_conflict_preserves_first_read_for_pixel_check(monkeypatch):
    first, result, line, engine, output = _review(monkeypatch, 'Hits 22222', 'Hits 2222', .99)
    line.assert_called_once()
    engine.assert_not_called()
    assert output is first


@pytest.mark.parametrize('candidate,score', [
    ('Hits 015', .99), ('Hits 0160', .99), ('HIT 016', .99), ('Hits: 016', .99),
    ('Hits 016', .93999), ('Hits 016', float('nan')), ('Hits 016', 1.01)
])
def test_disagreement_or_weak_confirmation_still_uses_detector(monkeypatch, candidate, score):
    first, result, line, engine, output = _review(monkeypatch, 'Hits 016', candidate, score)
    line.assert_called_once()
    engine.assert_called_once()
    assert output is first


@pytest.mark.parametrize('text', ['Time: 34-', 'Time: 34−', 'Time: +34', 'Time: -34', 'Rate 34%', 'Cost 3.4'])
def test_no_shortcut_for_signs_or_units(monkeypatch, text):
    first, result, line, engine, output = _review(monkeypatch, text, text, .99)
    line.assert_not_called()
    engine.assert_called_once()
    assert output is first
