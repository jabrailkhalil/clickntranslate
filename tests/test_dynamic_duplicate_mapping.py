"""Reordered labels keep distinct translations and never share an old box."""

from unittest import mock

import pytest
from PyQt5 import QtCore, QtGui

from api_providers import VisionLayout
from live_translation import LiveTextState
from test_desktop_ux import app
from test_dynamic_session_boundaries import live_overlays, start_ocr


def _table(count):
    return [(20 + i % 8 * 80, 20 + i // 8 * 40, 58, 24, "Open") for i in range(count)]


@pytest.mark.parametrize("count", (1, 31, 32, 33, 512))
def test_repeated_rows_keep_current_order_under_jitter_and_scroll(count):
    state = LiveTextState()
    before = _table(count)
    state.observe(before, 0)
    values = [f"Meaning {i}" for i in range(count)]
    shifted = [(x + 2, y - 1.75, w - 2, h + 1, text) for x, y, w, h, text in reversed(before)]
    state.observe(shifted, 1, translations=values)
    assert state.blocks() == [(*box, value) for box, value in zip(reversed(before), values)]
    other = [(x, y + 5000, w, h, text) for x, y, w, h, text in shifted]
    state.observe(other, 2, translations=values)
    assert state.blocks() == [(*box, value) for box, value in zip(other, values)]
    assert not state.pending(3)


def test_intersecting_duplicates_consume_each_matching_box_once_in_original_order():
    first = (3.5, 3.5, 102, 22, "Open")
    second = (1, 1, 99, 25, "Open")
    too_tall = (2, 2, 99, 28, "Open")
    negative = (-1.5, -1.5, 42, 18, "Open")
    state = LiveTextState()
    state.observe(_table(80) + [too_tall, first, second, negative], 0)
    same = (2, 2, 100, 24, "Open")
    values = ["verb", "adjective", "new", "at edge"]
    state.observe([same, same, same, (0, 0, 42, 18, "Open")], 1, translations=values)
    assert state.blocks() == [(*box, value) for box, value in zip((first, second, same, negative), values)]


@pytest.mark.parametrize("ratio", (1.0, 1.25, 2.0))
def test_new_display_cannot_inherit_jitter_anchors_or_direct_values(live_overlays, ratio):
    overlay = live_overlays(fullscreen=True, direct=True)
    before = _table(48)
    overlay._live.observe(before, 0, translations=["previous"] * len(before))
    overlay._blocks = overlay._live.blocks()
    stale = start_ocr(overlay, True)
    geometry = QtCore.QRect(-800, -60, 800, 480)
    overlay._screen = mock.Mock()
    overlay._screen.geometry.return_value = overlay._screen.availableGeometry.return_value = geometry
    overlay._screen.devicePixelRatio.return_value = ratio
    overlay._display_changed()
    old = VisionLayout(before)
    old.translations = ["stale"] * len(before)
    stale.result_ready.emit(old)
    stale.finished.emit()
    assert not overlay._live.lines and not overlay._blocks
    image = QtGui.QImage(geometry.size() * ratio, QtGui.QImage.Format_RGB32)
    image.setDevicePixelRatio(ratio)
    image.fill(QtCore.Qt.black)
    overlay._process_frame(image)
    worker = overlay._active_ocr_worker
    current = VisionLayout([(x + 1, y + 1, w, h, text) for x, y, w, h, text in reversed(before)])
    current.translations = [f"new {i}" for i in range(len(current))]
    worker.result_ready.emit(current)
    worker.finished.emit()
    assert overlay._blocks == [(*box, value) for box, value in zip(current, current.translations)]
    painted = overlay._layout_translation_blocks()
    assert [item[2] for item in painted] == current.translations
    assert [item[0] for item in painted] == [
        QtCore.QRectF(*(value / ratio for value in box[:4])) for box in current]
