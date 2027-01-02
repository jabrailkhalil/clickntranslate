"""English status line guard. No real OCR, network, widgets or screen captures."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PIL import Image, ImageDraw, ImageOps

from smart_ocr_live import (ReviewBudget, compact_status_strip, status_reading,
                            status_strip, try_status_strip)


def band():
    image = Image.new('RGB', (200, 24), 'white')
    pen = ImageDraw.Draw(image)
    for start in (8, 118):
        for x in range(start, start + 72, 6):
            pen.rectangle((x, 6, x + 2, 17), fill='black')
    return image


def test_status_strip_ignores_polarity_and_checks_row_continuity():
    image = band()
    assert status_strip(image)
    assert status_strip(ImageOps.invert(image))
    for y in [0, 9, 21]:
        multiple = image.copy()
        pen = ImageDraw.Draw(multiple)
        if y == 9:
            pen.rectangle((0, 9, 199, 11), fill='white')
        else:
            for x in range(5, 194, 7):
                pen.rectangle((x, y, x + 2, y + 2), fill='black')
        assert not status_strip(multiple)


@pytest.mark.parametrize('size', [(801, 64), (120, 10), (200, 171), (80, 48), (500, 20)])
def test_size_and_blank_filters(size):
    assert not status_strip(band().resize(size))
    assert not status_strip(Image.new('RGB', (200, 24), 'white'))


def test_blank_columns_only_and_no_changes_to_detector_image():
    before = band()
    original = before.tobytes()
    # Separate the two groups without altering either.
    wide = Image.new('RGB', (300, 24), 'white')
    wide.paste(before.crop((0, 0, 100, 24)))
    wide.paste(before.crop((100, 0, 200, 24)), (200, 0))
    result = compact_status_strip(wide)
    assert result.width < wide.width and result.height == wide.height
    assert result.crop((0, 0, 80, 24)).tobytes() == wide.crop((0, 0, 80, 24)).tobytes()
    assert result.crop((result.width - 80, 0, result.width, 24)).tobytes() == wide.crop((220, 0, 300, 24)).tobytes()
    assert wide.size == (300, 24) and before.tobytes() == original
    # Faint marks inside a gap can be a decimal point or punctuation.
    pen = ImageDraw.Draw(wide)
    for x in range(90, 220, 18):
        pen.point((x, 12), fill=(240, 240, 240))
    assert compact_status_strip(wide) is wide


@pytest.mark.parametrize('text', [
    'Duration 2.4s', 'Rate: 42.78 Mbps Volume: 50 MB', 'Local - 13:15:07 UTC',
    'Progress 100%', 'Errors: 003', 'Usage 2.5 of 4 slots 63%', 'Change −12.5%',
])
def test_valid_status_requires_confidence(text):
    assert status_reading(text, .94)
    for score in (.93999, 1.01, float('nan'), -1):
        assert not status_reading(text, score)


@pytest.mark.parametrize('text', [
    '', 'Pass', 'No value', 'Elapsed2s', '15/20', 'Temp 4 / 5', 'Duration 1 04',
    'Head 4...', 'Health 20−', 'Power: 1/2', 'Rate 10 : 30', 'Time 12: 55:03',
    'Sum 1|', 'Time 12:79:80', 'Step: 1257200', 'Label: 02-03', 'Test 3\nNext',
    'Count: 123 :', 'Status 45\t%', 'Long ' + 'x' * 78 + ' 4', 'Seq 2 Rate:',
])
def test_incomplete_or_ambiguous_values_defer(text):
    assert not status_reading(text, .99999)


def worker():
    return SimpleNamespace(_is_cancelled=Mock(return_value=False), smart_budget=Mock(), result_ready=Mock())


@pytest.mark.parametrize('text,accepted', [('Total 003', True), ('Total 3. 4', False)])
def test_result_is_one_whole_reading(text, accepted):
    reader = Mock(return_value=(text, .99))
    w = worker()
    assert try_status_strip(w, reader) is accepted
    reader.assert_called_once_with('rapid')
    w.smart_budget.status.record.assert_called_once_with(not accepted)
    w.smart_budget.record.assert_not_called()
    if accepted:
        w.result_ready.emit.assert_called_once_with(text)
    else:
        w.result_ready.emit.assert_not_called()


@pytest.mark.parametrize('cancelled_first', [True, False])
def test_cancellation_does_not_publish_or_charge_budget(cancelled_first):
    reader = Mock(return_value=('Rate 3.2 GB', .99))
    w = worker()
    w._is_cancelled.side_effect = [cancelled_first, True]
    assert try_status_strip(w, reader)
    assert reader.call_count == int(not cancelled_first)
    w.smart_budget.record.assert_not_called()
    w.smart_budget.status.record.assert_not_called()
    w.result_ready.emit.assert_not_called()


def test_budget_backoff_is_bounded_and_reset_after_success():
    b = ReviewBudget()
    for steps in (4, 8, 16, 16):
        for _ in range(2):
            assert b.allow()
            b.record(True)
        assert not any(b.allow() for _ in range(steps))
    assert b.allow()
    b.record(False)
    b.record(True)
    b.record(True)
    assert not any(b.allow() for _ in range(4))
    assert b.allow()


def test_rejected_status_does_not_skip_the_next_ordinary_line(monkeypatch):
    import sys
    import smart_ocr_runtime as runtime
    import screen_reader
    original = band()
    w = worker()
    w.language_code = 'en'
    w.pil_variants = [('game', original.convert('L'))]
    w.smart_budget = ReviewBudget()
    monkeypatch.setitem(sys.modules, 'game_mode', SimpleNamespace(_qimage_to_pil_rgb=lambda x: x))
    monkeypatch.setattr(screen_reader, 'analyze', lambda _: None)
    for _ in range(2):
        assert w.smart_budget.allow()
        assert runtime._prepare(w, original, True)
        assert not try_status_strip(w, Mock(return_value=('archive.bin 20%', .99)))
    assert w.smart_budget.allow()
    assert runtime._prepare(w, original, True) is None
    monkeypatch.setattr(screen_reader, 'analyze', lambda _: True)
    for _ in range(4):
        assert w.smart_budget.allow()
        assert runtime._prepare(w, original, True)
        assert not w.smart_status_strip


def test_extra_path_is_live_english_only_and_preserves_input(monkeypatch):
    import sys
    import smart_ocr_runtime as runtime
    import screen_reader
    original = band()
    game = original.convert('L')
    monkeypatch.setitem(sys.modules, 'game_mode', SimpleNamespace(_qimage_to_pil_rgb=lambda x: x))
    monkeypatch.setattr(screen_reader, 'analyze', lambda _: None)
    w = SimpleNamespace(language_code='ru', pil_variants=[('game', game)])
    assert runtime._prepare(w, original, True) is None
    w.language_code = 'en'
    assert runtime._prepare(w, original, False) is None
    assert runtime._prepare(w, original, True)[1] == original.height
    assert w.smart_status_strip
    assert w.pil_variants == [('game', game)]
    monkeypatch.setattr(screen_reader, 'analyze', lambda _: True)
    assert runtime._prepare(w, original, True)[1] == original.height
    assert not w.smart_status_strip
