"""Smart OCR live layout checks without screen capture or installed engines."""
from types import SimpleNamespace
from unittest.mock import Mock

from PIL import Image, ImageDraw
import pytest

from game_mode import _smart_live_size
from smart_ocr_live import LiveFields, ReviewBudget, field_reading, live_fields
import smart_ocr_runtime as runtime


@pytest.mark.parametrize('width,height,enabled', [
    (1200, 48, True), (1201, 48, False), (860, 49, False), (801, 48, True),
    (800, 170, True), (800, 171, False), (800, 0, False), (-1, 40, False),
])
def test_dynamic_size_boundary(width, height, enabled):
    assert _smart_live_size(width, height) is enabled


@pytest.mark.parametrize('kind,wrong', [
    ('counter', 'Score: 4'), ('counter', 'Score: -42'), ('counter', 'Score: 420'),
    ('counter', 'Sore: 42'), ('counter', 'Score: 4.2'), ('counter', 'Score: 42-'),
    ('counter', 'Score: 4/2'), ('fraction', 'Score4/'), ('fraction', 'Sore4/2'),
    ('fraction', 'Score4/20'), ('fraction', 'Score4-2'), ('fraction', 'Score42'),
])
def test_cannot_invent_missing_glyphs_or_strip_sign(kind, wrong):
    assert field_reading(LiveFields(kind, 5, 2), [(wrong, .999)]) is None


def test_counter_uses_original_columns_and_two_dots():
    image = Image.new('L', (160, 30))
    pen = ImageDraw.Draw(image)
    for x in (8, 18, 28, 38, 48, 71, 81):
        pen.rectangle((x, 8, x + 5, 19), fill=255)
    for y in (10, 17):
        pen.rectangle((58, y, 59, y + 1), fill=255)
    fields = live_fields(image)
    assert fields == LiveFields('counter', 5, 2)
    assert field_reading(fields, [('Score: 04', .99)]) == 'Score: 04'
    pen.rectangle((58, 10, 59, 18), fill=255)
    assert live_fields(image) is None


def test_fraction_can_restore_only_whitespace():
    image = Image.new('L', (168, 36))
    pen = ImageDraw.Draw(image)
    for x in (10, 20, 30, 40, 50, 105, 127):
        pen.rectangle((x, 9, x + 5, 23), fill=255)
    pen.line((121, 9, 114, 23), fill=255, width=2)
    fields = live_fields(image)
    assert fields == LiveFields('fraction', 5, 2)
    assert field_reading(fields, [('Lives2/8', .99)]) == 'Lives 2/8'
    assert field_reading(fields, [('Lives2/8', .93)]) is None
    pen.rectangle((113, 9, 122, 23), fill=255)
    assert live_fields(image) is None


def track():
    image = Image.new('L', (900, 36), 25)
    pen = ImageDraw.Draw(image)
    for x in (*range(8, 365, 12), *range(816, 890, 12)):
        pen.rectangle((x, 8, x + 6, 27), fill=200)
    pen.rectangle((827, 7, 838, 28), fill=25)
    pen.rectangle((830, 23, 833, 27), fill=200)
    pen.rectangle((385, 15, 456, 18), fill=130)
    pen.rectangle((457, 15, 795, 18), fill=50)
    return image


def test_track_requires_a_visual_bar_and_one_complete_row():
    image = track()
    fields = live_fields(image)
    assert fields.kind == 'track'
    left, right = fields.split
    assert 363 < left < 385 and 795 < right < 816
    assert field_reading(fields, [('setup.v1.zip', .99), ('20%', .99)]) is None
    assert field_reading(fields, [('setup.v1.zip', .99), ('20.0%', .99)]) == 'setup.v1.zip 20.0%'
    pen = ImageDraw.Draw(image)
    pen.rectangle((456, 15, 795, 18), fill=25)
    assert live_fields(image) is None
    image = track()
    ImageDraw.Draw(image).rectangle((830, 0, 842, 3), fill=255)
    assert live_fields(image) is None


@pytest.mark.parametrize('part,value', [
    ('file.bin', '102%'), ('file.bin-', '56%'), ('file.bin', '12-4%'),
    ('file.bin', '450'), ('file', '34%'), ('file.bin', '4.0%|'),
])
def test_track_never_publishes_invalid_or_partial_values(part, value):
    fields = LiveFields('track')
    assert field_reading(fields, [(part, .99), (value, .99)]) is None
    assert field_reading(fields, [(part, .99)]) is None
    assert field_reading(fields, [(part, .99), ('12%', .91)]) is None


def test_track_cancellation_between_fields(monkeypatch):
    worker = SimpleNamespace(_is_cancelled=Mock(side_effect=[False, True]),
                             result_ready=Mock(), smart_budget=ReviewBudget())
    reader = Mock(return_value=Mock(return_value=('file.bin', .999)))
    monkeypatch.setattr(runtime, '_game_view', lambda part: part)
    monkeypatch.setattr(runtime, '_reader', reader)
    image = track()
    assert runtime._read_fields(worker, image, live_fields(image))
    assert reader.call_count == 1
    worker.result_ready.emit.assert_not_called()


def test_veto_and_backoff_do_not_publish_or_disable_regular_ocr(monkeypatch):
    worker = SimpleNamespace(_is_cancelled=lambda: False, result_ready=Mock(),
                             smart_budget=ReviewBudget())
    monkeypatch.setattr(runtime, '_reader', lambda *args: lambda engine: ('Score: 4', .995))
    for _ in range(2):
        assert not runtime._read_fields(worker, None, LiveFields('counter', 5, 2))
    assert worker.smart_budget.allow()
    assert not worker.smart_budget.status.allow()
    worker.result_ready.emit.assert_not_called()


@pytest.mark.parametrize('group,process,system,expected', [
    ('arabic', 0x0F, 0xFF, 4), ('latin', 0xF0, 0xFF, 4),
    ('korean', 0x09, 0xFF, 2), ('cyrillic', 0x02, 0xFF, 1),
    ('en', 0xFF, 0xFF, None), ('en', 0x0F, 0x0F, None),
    ('latin', 0x03, 0x03, None), ('arabic', 0x03, 0x03, 2),
    ('en', 0x1F, 0xFF, None), ('arabic', 0, 0xFF, None),
])
def test_onnx_inherits_only_tight_windows_masks(group, process, system, expected, monkeypatch):
    import ctypes
    import rapidocr_models as models

    def affinity(handle, proc, total):
        ctypes.cast(proc, ctypes.POINTER(ctypes.c_size_t))[0] = process
        ctypes.cast(total, ctypes.POINTER(ctypes.c_size_t))[0] = system
        return True

    api = SimpleNamespace(GetProcessAffinityMask=affinity)
    monkeypatch.setattr(models, 'sys', SimpleNamespace(platform='win32'))
    monkeypatch.setattr(ctypes, 'windll', SimpleNamespace(kernel32=api), raising=False)
    monkeypatch.setenv('CLICKNTRANSLATE_SMART_OCR', '1')
    monkeypatch.setenv('CLICKNTRANSLATE_ARABIC_PIXEL_CHECK', '1')
    monkeypatch.setenv('CLICKNTRANSLATE_ARABIC_SCREEN_CHECK', '1')
    assert models._thread_budget(group) == expected
    monkeypatch.setenv('CLICKNTRANSLATE_ARABIC_PIXEL_CHECK', '0')
    if process == system:
        assert models._thread_budget(group) is None
    api.GetProcessAffinityMask = Mock(side_effect=OSError)
    assert models._thread_budget(group) is None
    monkeypatch.setattr(models, 'sys', SimpleNamespace(platform='darwin'))
    assert models._thread_budget(group) is None
