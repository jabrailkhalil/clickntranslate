"""A hidden paired result must not capture an unrelated area of the desktop."""
from unittest import mock

import pytest
from PyQt5 import QtCore, QtGui

import ocr
from test_desktop_ux import app
from test_dynamic_nested_capture import paired
from test_dynamic_session_boundaries import live_overlays


@pytest.fixture
def destination(paired, monkeypatch):
    overlay, source = paired
    result = QtGui.QPixmap(source.size())
    result.fill(QtGui.QColor("#378690"))
    capture = mock.Mock(return_value=result)
    monkeypatch.setattr(ocr, "grab_screen_pixmap", capture)
    for read in range(2):
        overlay._process_frame(source.toImage())
        assert overlay._start_ocr.call_count == read + 1
        assert overlay._output_frame == result.toImage()
        overlay._consume_ocr_result("")
    assert overlay.card.isHidden()
    assert capture.call_count == 2
    return overlay, source.toImage(), capture


@pytest.mark.parametrize("interval", [450, 850, 1700, 10000])
def test_hidden_result_skips_only_idle_ticks_and_keeps_periodic_scans(destination, interval):
    overlay, source, capture = destination
    overlay.interval_ms = interval
    assert overlay._output_frame.isNull()
    for _ in range(max(2, round(10000 / interval)) - 1):
        overlay._process_frame(source)
    assert capture.call_count == overlay._start_ocr.call_count == 2
    assert overlay._output_frame.isNull()
    overlay._process_frame(source)
    assert capture.call_count == overlay._start_ocr.call_count == 3
    overlay._consume_ocr_result("Next", "Снова видно")
    assert not overlay.card.isHidden()
    for color in ("#a2435a", "#55a351"):
        capture.return_value.fill(QtGui.QColor(color))
        overlay._process_frame(source)
        assert overlay._output_frame.pixelColor(4, 4).name() == color
    assert capture.call_count == 5


def test_new_source_after_empty_result_reads_the_current_background_immediately(destination):
    overlay, source, capture = destination
    overlay._process_frame(source)
    assert capture.call_count == 2
    source.fill(QtGui.QColor("#efefef"))
    assert overlay._output_frame.isNull()
    overlay._process_frame(source)
    assert capture.call_count == overlay._start_ocr.call_count == 3
    assert overlay._output_frame == capture.return_value.toImage()


def test_output_border_keeps_a_live_background_after_unlocking(destination):
    overlay, source, capture = destination
    overlay.change_style(locked=False)
    overlay._process_frame(source)
    assert capture.call_count == 3
    assert overlay._output_frame == capture.return_value.toImage()
    overlay.change_style(locked=True)
    overlay._process_frame(source)
    assert capture.call_count == 3
    assert overlay._output_frame.isNull()


def test_solid_locked_output_needs_no_destination_capture_until_transparency_returns(destination):
    overlay, source, capture = destination
    overlay.change_style(opacity=100, locked=True)
    source.fill(QtGui.QColor('#dddddd'))
    overlay._process_frame(source)
    overlay._consume_ocr_result('Hello', 'Привет')
    overlay._process_frame(source)
    assert overlay.card.isVisible() and overlay._output_frame.isNull()
    assert capture.call_count == 2 and overlay._start_ocr.call_count == 3
    overlay.change_style(opacity=88)
    overlay._process_frame(source)
    assert capture.call_count == 3 and overlay._output_frame == capture.return_value.toImage()
    assert overlay._start_ocr.call_count == 3


def test_moved_result_while_resuming_retries_on_the_next_tick(destination):
    overlay, source, capture = destination
    def move(*_):
        overlay.set_output_geometry(overlay.output_rect.translated(QtCore.QPoint(24, 10)))
        return capture.return_value
    source.fill(QtGui.QColor("#efefef"))
    capture.side_effect = move
    overlay._process_frame(source)
    assert overlay._output_frame.isNull() and overlay._start_ocr.call_count == 2
    capture.side_effect = None
    overlay._process_frame(source)
    assert capture.call_count == 4 and overlay._start_ocr.call_count == 3
    assert capture.call_args.args[1:] == overlay.output_rect.getRect()
    assert overlay._output_frame == capture.return_value.toImage()
