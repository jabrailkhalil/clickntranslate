"""Screen pixels belong only to the current, visible scene."""
from types import SimpleNamespace
from unittest import mock

import pytest
from PyQt5 import QtCore, QtGui

from api_providers import VisionLayout
import game_mode
import ocr
from test_desktop_ux import app
from test_dynamic_nested_capture import paired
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


@pytest.mark.parametrize("windows,mac", [(True, False), (False, True), (False, False)])
def test_initial_empty_screen_keeps_pixels_only_for_the_windows_status(
        live_overlays, monkeypatch, windows, mac):
    overlay = live_overlays(fullscreen=True, direct=True)
    monkeypatch.setattr(game_mode.platform_support, "IS_WINDOWS", windows)
    monkeypatch.setattr(game_mode.platform_support, "IS_MAC", mac)
    _read(overlay, "#243546", "")
    _read(overlay, "#243546", "")
    assert overlay.screenshot.isNull() is not windows
    assert not overlay._visible_status_rect().isEmpty()
    overlay._process_frame(_image("#243546"))
    assert not overlay._workers and overlay.screenshot.isNull() is not windows
    _read(overlay, "#acdfea", "Restored")


@pytest.mark.parametrize("previous", [False, True])
def test_hidden_region_drops_its_source_except_while_the_startup_outline_is_visible(
        live_overlays, monkeypatch, previous):
    overlay = live_overlays()
    monkeypatch.setattr(game_mode.platform_support, "IS_WINDOWS", True)
    overlay._start_ocr = mock.Mock()
    if previous:
        overlay._process_frame(_image("#adcee8"))
        overlay._consume_ocr_result("First", "Premier")
    for _ in range(2):
        overlay._process_frame(_image("#243546"))
        overlay._consume_ocr_result("")
    assert overlay.card.isHidden()
    assert overlay._startup_frame_visible is not previous
    assert overlay._source_frame.isNull() is previous
    overlay._process_frame(_image("#243546"))
    assert overlay._source_frame.isNull() is previous
    assert overlay._start_ocr.call_count == 2 + previous
    fresh = _image("#adcee8")
    overlay._process_frame(fresh)
    overlay._consume_ocr_result("Next", "Suite")
    assert not overlay.card.isHidden() and overlay._source_frame == fresh


@pytest.mark.parametrize("windows,mac", [(True, False), (False, True), (False, False)])
def test_source_pixels_retained_only_for_the_windows_in_place_background(
        live_overlays, monkeypatch, windows, mac):
    overlay = live_overlays()
    monkeypatch.setattr(game_mode.platform_support, "IS_WINDOWS", windows)
    monkeypatch.setattr(game_mode.platform_support, "IS_MAC", mac)
    overlay._start_ocr = mock.Mock()
    source = _image("#243546")
    overlay._process_frame(source)
    overlay._start_ocr.assert_called_once_with(source)
    if windows:
        assert overlay._source_frame == source
    else:
        assert overlay._source_frame.isNull()
    overlay.close()
    assert overlay._source_frame.isNull()


@pytest.mark.parametrize("same", [False, True])
@pytest.mark.parametrize("windows,mac", [(True, False), (False, True), (False, False)])
def test_paired_output_retains_just_the_pixels_it_will_paint(paired, monkeypatch, windows, mac, same):
    overlay, source = paired
    monkeypatch.setattr(game_mode.platform_support, "IS_WINDOWS", windows)
    monkeypatch.setattr(game_mode.platform_support, "IS_MAC", mac)
    destination = QtGui.QPixmap(source.size())
    destination.fill(QtGui.QColor("#569724"))
    capture = mock.Mock(return_value=destination)
    monkeypatch.setattr(ocr, "grab_screen_pixmap", capture)
    if same:
        overlay.set_output_geometry(overlay.region)
    overlay._process_frame(source.toImage())
    overlay._start_ocr.assert_called_once_with(source.toImage())
    assert overlay._source_frame.isNull()
    assert capture.call_count == int(windows and not same)
    if windows:
        assert overlay._output_frame == (source if same else destination).toImage()
    else:
        assert overlay._output_frame.isNull()
    overlay.close()
    assert overlay._output_frame.isNull()
