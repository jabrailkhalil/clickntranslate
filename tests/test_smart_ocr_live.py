"""Live counter checks use independent readings, without native models."""
from unittest.mock import Mock

import pytest

from smart_ocr_live import confirms_unsigned_counter, needs_sign_check


@pytest.mark.parametrize('text', [
    'Points: 7', 'Points: −7', 'Points: -7−', 'Points: +7-', 'Points: 7-8',
    'Points: 7 −', 'Points: 7+', 'Points: 7.0−', 'Points: 7%−', 'Points: 7/8−',
    'Points: 7 ms−', 'Points: 7−\n', 'x − 7−', '7−', '', 'A: 007− B: 3',
])
def test_no_exception_for_signs_units_or_expressions(text):
    assert not needs_sign_check(text)
    assert not confirms_unsigned_counter(text, text.rstrip('−-'), .99)


@pytest.mark.parametrize('text,detected', [
    ('Total points: 007−', 'Total points: 007'), ('Wins:1-', 'Wins:1'),
])
def test_exact_detector_confirmation(text, detected):
    assert needs_sign_check(text)
    assert confirms_unsigned_counter(text, detected, .94)
    for score in (.939, float('nan'), 1.01):
        assert not confirms_unsigned_counter(text, detected, score)


@pytest.mark.parametrize('candidate', [
    'Total: 7', 'Total: 008', 'Total: 007−', 'Total: −007', 'Total: 007%',
    'Loss: 007', 'Total:007', 'Total: 007\n', '', '007',
])
def test_preserve_digits_signs_label_and_spacing(candidate):
    assert not confirms_unsigned_counter('Total: 007−', candidate, .999)


@pytest.mark.parametrize('candidate,confidence,take', [
    ('Total: 007', .95, True), ('Total: 007', .90, False),
    ('Total: 007−', .999, False), ('Total: 7', .999, False),
    ('Total: −007', .999, False), ('', .999, False),
])
def test_review_only_returns_whole_readings(monkeypatch, candidate, confidence, take):
    import ocr_worker
    direct = dict(label='smart-line', text='Total: 007−', confidence=.98)
    detected = dict(label='smart-line', text=candidate, confidence=confidence)
    monkeypatch.setattr(ocr_worker, '_parse_rapidocr_output', lambda *args, **kwargs: [])
    monkeypatch.setattr(ocr_worker, '_result_for_items', lambda *args: detected)
    engine, image = Mock(), object()
    result = ocr_worker._review_counter(engine, image, direct)
    engine.assert_called_once_with(image)
    assert result is (detected if take else direct)


def test_detector_failure_keeps_initial_mark():
    import ocr_worker
    direct = dict(label='smart-line', text='Wins: 12-', confidence=.97)
    engine = Mock(side_effect=RuntimeError)
    assert ocr_worker._review_counter(engine, None, direct) is direct
    engine.assert_called_once_with(None)
