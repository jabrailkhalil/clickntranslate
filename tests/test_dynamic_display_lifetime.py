"""Use generated frames and the offscreen Qt backend, never the user's desktop."""
from unittest import mock

import pytest
from PyQt5 import QtCore, QtGui, QtWidgets

import game_mode
import dynamic_workspace
import macos_desktop
import ocr
from api_providers import VisionLayout
from test_desktop_ux import app
from test_dynamic_session_boundaries import CaptureWorker, live_overlays, start_ocr


@pytest.mark.parametrize('fullscreen', [False, True])
@pytest.mark.parametrize('interrupt', ['stop', 'pause', 'pause_resume'])
def test_nested_window_events_can_cancel_capture_before_reading_any_pixels(
        app, live_overlays, monkeypatch, fullscreen, interrupt):
    overlay = live_overlays(fullscreen)
    overlay._capture_excluded = False
    if fullscreen:
        overlay.controls._capture_excluded = False
    monkeypatch.setattr(game_mode.platform_support, 'IS_WINDOWS', False)
    monkeypatch.setattr(game_mode.platform_support, 'IS_MAC', False)
    grab = mock.Mock(return_value=QtGui.QPixmap(20, 20))
    monkeypatch.setattr(ocr, 'grab_screen_pixmap', grab)

    def interrupt_capture(*_args):
        if interrupt == 'stop':
            overlay.close()
            app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        else:
            overlay._toggle_pause()
            if interrupt == 'pause_resume':
                overlay._toggle_pause()

    with mock.patch.object(QtWidgets.QApplication, 'processEvents', interrupt_capture):
        type(overlay)._scan_once(overlay)
    grab.assert_not_called()
    assert not overlay._workers and not overlay._capture_busy
    if interrupt != 'stop':
        assert overlay.windowOpacity() == 1
        if fullscreen:
            assert overlay.controls.windowOpacity() == 1


@pytest.mark.parametrize('fullscreen', [False, True])
def test_screen_removal_stops_only_its_source_and_cancels_inflight_ocr(
        app, live_overlays, fullscreen):
    overlay = live_overlays(fullscreen)
    other = live_overlays()
    other._source_screen = object()
    worker = start_ocr(overlay, fullscreen)
    screen = app.primaryScreen()
    try:
        app.screenRemoved.emit(screen)
        assert overlay._closed and not overlay._timer.isActive()
        assert not other._closed
        assert worker.cancel.called or worker.requestInterruption.called
    finally:
        worker.finished.emit()


@pytest.mark.parametrize('mac', [False, True])
def test_location_between_displays_does_not_fall_back_to_primary(
        live_overlays, monkeypatch, mac):
    overlay = live_overlays()
    overlay.region.moveTopLeft(QtCore.QPoint(-10000, 50))
    monkeypatch.setattr(game_mode.platform_support, 'IS_MAC', mac)
    grab = mock.Mock(return_value=QtGui.QPixmap())
    monkeypatch.setattr(ocr, 'grab_screen_pixmap', grab)
    monkeypatch.setattr(game_mode, '_start_macos_capture', grab)
    type(overlay)._scan_once(overlay)
    grab.assert_not_called()
    assert not overlay._workers and not overlay._capture_busy
    overlay.region.moveTopLeft(QtCore.QPoint(25, 30))
    type(overlay)._scan_once(overlay)
    grab.assert_called_once()


def test_late_macos_frame_does_not_dereference_destroyed_screen(live_overlays):
    overlay = live_overlays(fullscreen=True)
    overlay._capture_region = overlay._screen.geometry()
    overlay._screen = mock.Mock()
    overlay._screen.geometry.side_effect = RuntimeError('wrapped C/C++ object of type QScreen has been deleted')
    overlay._on_macos_capture(QtGui.QImage(20, 20, QtGui.QImage.Format_RGB32), '')
    assert overlay._closed


@pytest.mark.parametrize('fullscreen', [False, True])
def test_macos_result_does_not_admit_a_second_capture_until_its_worker_exits(
        live_overlays, monkeypatch, fullscreen):
    overlay = live_overlays(fullscreen)
    overlay._process_frame = mock.Mock()
    monkeypatch.setattr(game_mode.platform_support, 'IS_MAC', True)
    monkeypatch.setattr(game_mode, '_MacOverlayCaptureWorker', CaptureWorker)
    type(overlay)._scan_once(overlay)
    worker = overlay._active_capture_worker
    image = QtGui.QImage(80, 40, QtGui.QImage.Format_RGB32)
    worker.result_ready.emit(image, '')
    overlay._process_frame.assert_called_once_with(image)
    type(overlay)._scan_once(overlay)
    assert overlay._capture_busy and overlay._active_capture_worker is worker
    assert len(overlay._workers) == 1
    worker.finished.emit()
    assert not overlay._capture_busy


@pytest.mark.parametrize('change', ['replaced', 'unplugged', 'density', 'geometry'])
@pytest.mark.parametrize('error', ['', 'old display failure'])
def test_mac_region_drops_a_queued_result_when_the_display_changes(
        app, live_overlays, monkeypatch, change, error):
    overlay = live_overlays()
    overlay._process_frame = mock.Mock()
    monkeypatch.setattr(game_mode, '_MacOverlayCaptureWorker', CaptureWorker)
    screen = app.primaryScreen()
    game_mode._start_macos_capture(overlay, screen, overlay.region)
    worker = overlay._active_capture_worker
    if change == 'density':
        new_density = screen.devicePixelRatio() + 1
        monkeypatch.setattr(QtGui.QScreen, 'devicePixelRatio', lambda self: new_density)
    elif change == 'geometry':
        new_geometry = screen.geometry().translated(1, 0)
        monkeypatch.setattr(QtGui.QScreen, 'geometry', lambda self: new_geometry)
    else:
        replacement = mock.Mock(wraps=screen) if change == 'replaced' else None
        monkeypatch.setattr(QtWidgets.QApplication, 'screenAt', lambda _point: replacement)
    worker.result_ready.emit(QtGui.QImage(80, 40, QtGui.QImage.Format_RGB32), error)
    worker.finished.emit()
    assert not overlay._capture_busy
    overlay._process_frame.assert_not_called()
    assert overlay.status_label.toolTip() != 'old display failure'


def test_mac_never_submits_a_region_crossing_two_displays(live_overlays, monkeypatch):
    overlay = live_overlays()
    overlay.region.moveLeft(-10)
    monkeypatch.setattr(game_mode.platform_support, 'IS_MAC', True)
    grab = mock.Mock()
    monkeypatch.setattr(game_mode, '_start_macos_capture', grab)
    type(overlay)._scan_once(overlay)
    grab.assert_not_called()
    overlay.region.moveLeft(0)
    type(overlay)._scan_once(overlay)
    grab.assert_called_once()


def test_source_switched_before_first_mac_scan_is_respected(live_overlays, monkeypatch):
    overlay = live_overlays()
    overlay.target_window = 17
    overlay.config['game_pause_when_inactive'] = True
    monkeypatch.setattr(game_mode.platform_support, 'IS_MAC', True)
    monkeypatch.setattr(macos_desktop, 'window_application_is_active', lambda _number: False)
    grab = mock.Mock()
    monkeypatch.setattr(game_mode, '_start_macos_capture', grab)
    type(overlay)._scan_once(overlay)
    grab.assert_not_called()
    monkeypatch.setattr(macos_desktop, 'window_application_is_active', lambda _number: True)
    type(overlay)._scan_once(overlay)
    grab.assert_called_once()


@pytest.mark.parametrize('fullscreen', [False, True])
def test_pause_before_delayed_handoff_does_not_pull_focus_back(
        live_overlays, monkeypatch, fullscreen):
    overlay = live_overlays(fullscreen)
    calls = []
    handoff = mock.Mock()
    monkeypatch.setattr(game_mode.platform_support, 'IS_MAC', True)
    monkeypatch.setattr(game_mode, '_game_overlay_refs', [] if fullscreen else [overlay])
    monkeypatch.setattr(game_mode, '_game_fullscreen_ref', overlay if fullscreen else None)
    monkeypatch.setattr(QtCore.QTimer, 'singleShot', lambda ms, callback: calls.append(callback))
    monkeypatch.setattr(macos_desktop, 'return_focus_to_window_application', handoff)
    game_mode._schedule_game_focus_handoff(17, (overlay,))
    overlay._toggle_pause()
    calls.pop(0)()
    handoff.assert_not_called()


@pytest.mark.parametrize('windows', [False, True])
def test_paired_regions_do_not_reuse_primary_as_missing_source_or_output(
        app, live_overlays, monkeypatch, windows):
    source = QtCore.QRect(10, 10, 240, 80)
    output = QtCore.QRect(-10000, 50, 200, 70)
    monkeypatch.setattr(game_mode.platform_support, 'IS_WINDOWS', windows)
    grab = mock.Mock(return_value=QtGui.QPixmap(20, 20))
    monkeypatch.setattr(ocr, 'grab_screen_pixmap', grab)
    overlay = dynamic_workspace.PairedTranslationOverlay(source, 'en', 'ru', output_region=output)
    try:
        if windows:
            overlay.output_rect = output
            monkeypatch.setattr(overlay, '_start_ocr', mock.Mock())
            overlay._output_frame = QtGui.QImage(20, 20, QtGui.QImage.Format_RGB32)
            image = QtGui.QImage(20, 20, QtGui.QImage.Format_RGB32)
            image.fill(QtCore.Qt.black)
            overlay._process_frame(image)
            assert overlay._output_frame.isNull()
        else:
            overlay.region = output
            assert overlay._grab_region().isNull()
        grab.assert_not_called()
    finally:
        overlay.close()
        app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


@pytest.mark.parametrize('ratio', [1., 1.25, 1.5, 2.])
def test_resized_left_monitor_invalidates_old_ocr_and_maps_new_pixels(
        live_overlays, ratio):
    overlay = live_overlays(fullscreen=True, direct=True)
    old = start_ocr(overlay, True)
    geometry = QtCore.QRect(-1200, -180, 1200, 680)
    overlay._screen = mock.Mock()
    overlay._screen.geometry.return_value = overlay._screen.availableGeometry.return_value = geometry
    overlay._screen.devicePixelRatio.return_value = ratio
    overlay._last_frame = (55,) * (192 * 108)
    overlay._blocks = [(10, 10, 100, 30, 'Old', 'OLD')]
    overlay._display_changed()
    old_result = VisionLayout([(10, 10, 100, 30, 'Old')])
    old_result.translations = ['OLD']
    old.result_ready.emit(old_result)
    old.finished.emit()
    assert overlay.geometry() == geometry and geometry.contains(overlay.controls.geometry())
    assert not overlay._blocks and not overlay._last_frame and not overlay._ocr_busy
    image = QtGui.QImage(int(geometry.width()*ratio), int(geometry.height()*ratio), QtGui.QImage.Format_RGB32)
    image.setDevicePixelRatio(ratio)
    image.fill(QtGui.QColor('#303030'))
    overlay._process_frame(image)
    assert overlay._ocr_scale_x == overlay._ocr_scale_y == ratio
    worker = overlay._active_ocr_worker
    glyphs = (1040, 580, 120, 32)
    line = (*[round(value * ratio) for value in glyphs], 'New caption')
    current = VisionLayout([line])
    current.translations = ['NEW']
    worker.result_ready.emit(current)
    worker.finished.emit()
    assert overlay._blocks == [(*line, 'NEW')]
    assert overlay._layout_translation_blocks()[0][0] == QtCore.QRectF(*glyphs)
