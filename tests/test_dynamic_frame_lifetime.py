"""Screen pixels belong only to the current, visible scene."""
from types import SimpleNamespace

import pytest
from PyQt5 import QtCore, QtGui

from api_providers import VisionLayout
from test_desktop_ux import app
from test_dynamic_session_boundaries import live_overlays


def _image(color):
    pixels = QtGui.QImage(640, 360, QtGui.QImage.Format_RGB32)
    pixels.fill(QtGui.QColor(color))
    return pixels


def _read(overlay, color, value):
    overlay._process_frame(_image(color))
    worker = overlay._active_ocr_worker
    result = VisionLayout([(20, 20, 150, 24, "Open")] if value else [])
    result.translations = [value] if value else []
    worker.result_ready.emit(result)
    worker.finished.emit()
    if value:
        assert overlay._layout_translation_blocks()[0][2] == value
        assert overlay._replacement_palette(QtCore.QRectF(25, 30, 65, 20))[0].name() == color


def test_new_frame_frees_old_palette_pixels_even_without_ocr_or_repaint(live_overlays):
    overlay = live_overlays(fullscreen=True, direct=True)
    _read(overlay, "#243546", "First")
    layout = overlay._layout_translation_blocks()
    overlay._process_frame(_image("#243547"))
    assert not overlay._workers
    assert overlay._palette_image.isNull() and not overlay._palette_cache
    assert overlay._layout_translation_blocks() is layout
    assert overlay._replacement_palette(QtCore.QRectF(25, 30, 65, 20))[0].name() == "#243547"


@pytest.mark.parametrize("event", ["pause", "focus", "display", "close"])
def test_stopped_or_invalidated_scene_drops_the_full_size_pixel_buffers(live_overlays, event):
    overlay = live_overlays(fullscreen=True, direct=True)
    _read(overlay, "#243546", "First")
    if event == "pause":
        overlay._toggle_pause()
    elif event == "focus":
        overlay._clear_inactive_scene()
    elif event == "display":
        area = QtCore.QRect(-850, 60, 850, 590)
        overlay._screen = SimpleNamespace(geometry=lambda: area, availableGeometry=lambda: area,
                                          devicePixelRatio=lambda: 1.25)
        overlay._display_changed()
    else:
        overlay.close()
    assert overlay.screenshot.isNull() and overlay._palette_image.isNull()
    assert not overlay._blocks and not overlay._render_plan and not overlay._palette_cache
    assert not overlay._settle_timer.isActive()
    if event == "pause":
        overlay._toggle_pause()
    if event != "close":
        _read(overlay, "#243546", "Restored")


def test_stable_empty_screen_releases_the_frame_only_after_confirmation(live_overlays):
    overlay = live_overlays(fullscreen=True, direct=True)
    _read(overlay, "#243546", "First")
    _read(overlay, "#adcdef", "")
    assert overlay._blocks and not overlay.screenshot.isNull()
    _read(overlay, "#adcdef", "")
    assert not overlay._blocks and overlay.screenshot.isNull()
    overlay._process_frame(_image("#adcdef"))
    assert not overlay._workers and overlay.screenshot.isNull()
    _read(overlay, "#425364", "Restored")
