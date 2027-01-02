"""R25 bounded live fields. Only in-memory pixels, never a screen or OCR install."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PIL import Image, ImageDraw, ImageOps

from smart_ocr_live import LiveFields, ReviewBudget, live_fields
from smart_ocr_runtime import _read_fields, _track_view
import smart_ocr_runtime as runtime


def panel():
    im = Image.new("RGB", (192, 48), "#070405")
    pen = ImageDraw.Draw(im)
    pen.rectangle((0, 9, 187, 39), outline="white", width=2)
    for x in (24, 37, 50, 63, 76, 110, 125):
        pen.rectangle((x, 17, x + 7, 32), fill="white")
    for y in (20, 29):
        pen.rectangle((97, y, 99, y + 2), fill="white")
    return im


def worker():
    return SimpleNamespace(_is_cancelled=lambda: False, result_ready=Mock(),
                           smart_budget=ReviewBudget())


def test_ocr_receives_verified_inner_rectangle_without_resampling(monkeypatch):
    im = panel()
    fields = live_fields(im)
    assert fields == LiveFields("counter", 5, 2, interior=(12, 11, 180, 38))
    original = im.tobytes()
    job = worker()
    factory = Mock(return_value=Mock(return_value=("Coins: 07", .97)))
    monkeypatch.setattr(runtime, "_reader", factory)
    assert _read_fields(job, im, fields)
    view = factory.call_args.args[1]
    assert view.size == (168, 27)
    assert view.tobytes() == im.crop(fields.interior).tobytes()
    job.result_ready.emit.assert_called_once_with("Coins: 07")
    assert original == im.tobytes()


@pytest.mark.parametrize("stroke", [
    (4, 25, 10, 26), (182, 20, 184, 21), (50, 2, 55, 3), (30, 43, 42, 44),
])
def test_never_trim_detached_marks_in_margins(stroke):
    im = panel()
    ImageDraw.Draw(im).rectangle(stroke, fill="white")
    assert live_fields(im) is None


def test_progress_values_keep_all_pixels_including_faint_minus():
    im = Image.new("RGB", (76, 34), "#102031")
    draw = ImageDraw.Draw(im)
    draw.rectangle((0, 17, 7, 19), fill="#657551")
    draw.rectangle((22, 6, 32, 23), fill="white")
    draw.rectangle((38, 22, 41, 24), fill="white")
    view = _track_view(im)
    assert view.mode == "RGB"
    assert view.size == (80, 38)
    assert view.crop((2, 2, 78, 36)).convert("L").tobytes() == ImageOps.autocontrast(im.convert("L")).tobytes()
    assert view.getpixel((0, 18)) == (0, 0, 0)
    assert view.getpixel((2, 19))[0] > 0


@pytest.mark.parametrize("value,quality", [
    ("4.5%", .96999), ("45%", .99), ("-4.5%", .999), ("4.5", .999),
])
def test_progress_veto_still_requires_full_layout(monkeypatch, value, quality):
    im = Image.new("RGB", (930, 30))
    fields = LiveFields("track", split=(400, 850), decimal=True)
    job = worker()
    factory = Mock(side_effect=[Mock(return_value=("game.7.zip", .998)),
                                Mock(return_value=(value, quality))])
    monkeypatch.setattr(runtime, "_reader", factory)
    assert not _read_fields(job, im, fields)
    assert factory.call_count == 2
    job.result_ready.emit.assert_not_called()


def test_fresh_progress_readings_no_stale_label_or_value(monkeypatch):
    job = worker()
    im = Image.new("RGB", (910, 30))
    fields = LiveFields("track", split=(415, 825), decimal=True)
    reader = Mock(side_effect=[("a1.zip", .998), ("4.5%", .99), ("b1.zip", .98), ("4.6%", .991)])
    monkeypatch.setattr(runtime, "_reader", lambda *args: reader)
    assert _read_fields(job, im, fields)
    im.putpixel((8, 8), (255, 255, 255))
    im.putpixel((865, 14), (255, 255, 255))
    assert _read_fields(job, im, fields)
    assert [call.args[0] for call in job.result_ready.emit.call_args_list] == [
        "a1.zip 4.5%", "b1.zip 4.6%"]


def test_percentage_has_a_stable_line_height_across_small_crop_shifts():
    field = Image.new('L', (76, 30))
    pen = ImageDraw.Draw(field)
    pen.rectangle((7, 6, 55, 23), fill=255)
    pen.rectangle((1, 16, 5, 17), fill=72)
    baseline = _track_view(field, percentage=True)
    for crop in [(0, 0, 76, 29), (0, 1, 76, 30), (1, 0, 76, 30)]:
        variant = _track_view(field.crop(crop), percentage=True)
        assert variant.size == baseline.size
        assert variant.tobytes() == baseline.tobytes()
        assert variant.getpixel((3, 19))[0] == 72


def test_panel_allows_only_corner_ink_immediately_adjacent_to_border():
    im = panel()
    im.putpixel((186, 40), (255, 255, 255))
    assert live_fields(im).interior == (12, 11, 180, 38)
    im.putpixel((186, 41), (255, 255, 255))
    assert live_fields(im) is None
    im = panel()
    im.putpixel((90, 40), (255, 255, 255))
    assert live_fields(im) is None
