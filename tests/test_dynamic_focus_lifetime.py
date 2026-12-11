"""Focus changes during capture, OCR and translation, with generated frames only."""
import threading
from unittest import mock

import pytest
from PyQt5 import QtCore, QtGui

from api_providers import VisionLayout, VisionResult
import dynamic_workspace
import game_mode
import macos_desktop
from test_desktop_ux import app
from test_dynamic_session_boundaries import CaptureWorker, live_overlays


def _session(monkeypatch, live_overlays, fullscreen):
    overlay = live_overlays(fullscreen, direct=True)
    monkeypatch.setattr(game_mode.platform_support, 'IS_MAC', False)
    image = QtGui.QPixmap(320, 100)
    image.fill(QtGui.QColor('#222222'))
    grab = mock.Mock(return_value=image)
    monkeypatch.setattr(overlay, '_grab_screen' if fullscreen else '_grab_region', grab)
    active = mock.Mock(return_value=True)
    monkeypatch.setattr(overlay, '_target_is_active', active)
    monkeypatch.setattr(game_mode, 'notify_current_activity', mock.Mock())
    tick = type(overlay)._scan_once.__get__(overlay)
    return overlay, tick, active, grab, image


def _result(fullscreen, value):
    if not fullscreen:
        return VisionResult('Caption', value)
    result = VisionLayout([(20, 20, 130, 23, 'Caption')])
    result.translations = [value]
    return result


def _visible(overlay, fullscreen):
    if fullscreen:
        return [item[-1] for item in overlay._blocks]
    return [] if overlay.card.isHidden() else [overlay.translation_label.text()]


@pytest.mark.parametrize('fullscreen', [False, True])
@pytest.mark.parametrize('when', ['during_ocr', 'on_result', 'on_error'])
def test_switching_away_discards_pending_ocr_and_rereads_identical_pixels_on_return(
        live_overlays, monkeypatch, fullscreen, when):
    overlay, tick, active, grab, image = _session(monkeypatch, live_overlays, fullscreen)
    tick()
    initial = overlay._active_ocr_worker
    initial.result_ready.emit(_result(fullscreen, 'First'))
    initial.finished.emit()
    assert _visible(overlay, fullscreen) == ['First']
    image.fill(QtGui.QColor('#eeeeee'))
    tick()
    stale = overlay._active_ocr_worker
    assert stale is not None
    active.return_value = False
    if when == 'during_ocr':
        for _ in range(5):
            tick()
        stale.cancel.assert_called_once()
        assert not _visible(overlay, fullscreen)
        active.return_value = True
        tick()  # a native OCR worker may still be winding down
        assert overlay._active_ocr_worker is stale
        stale.result_ready.emit(_result(fullscreen, 'Late'))
    elif when == 'on_result':
        stale.result_ready.emit(_result(fullscreen, 'Late'))
    elif fullscreen:
        stale.error_message = 'old error'
        stale.result_ready.emit([])
    else:
        stale.failed.emit('old error')
    stale.finished.emit()
    assert not _visible(overlay, fullscreen)
    assert not overlay._last_frame and grab.call_count == 2
    assert (overlay.screenshot if fullscreen else overlay._source_frame).isNull()
    active.return_value = True
    tick()
    current = overlay._active_ocr_worker
    assert current is not None and current is not stale
    current.result_ready.emit(_result(fullscreen, 'Current'))
    current.finished.emit()
    assert _visible(overlay, fullscreen) == ['Current']


@pytest.mark.parametrize('fullscreen', [False, True])
def test_mac_switch_during_capture_cannot_queue_ocr_after_switching_back(
        live_overlays, monkeypatch, fullscreen):
    overlay, tick, active, _, image = _session(monkeypatch, live_overlays, fullscreen)
    monkeypatch.setattr(game_mode.platform_support, 'IS_MAC', True)
    monkeypatch.setattr(game_mode, '_MacOverlayCaptureWorker', CaptureWorker)
    process = mock.Mock()
    monkeypatch.setattr(overlay, '_process_frame', process)
    tick()
    stale = overlay._active_capture_worker
    active.return_value = False
    tick()
    active.return_value = True
    stale.result_ready.emit(image.toImage(), '')
    stale.finished.emit()
    process.assert_not_called()
    tick()
    current = overlay._active_capture_worker
    current.result_ready.emit(image.toImage(), '')
    current.finished.emit()
    process.assert_called_once()


@pytest.mark.parametrize('fullscreen', [False, True])
def test_translation_arriving_while_inactive_is_not_deferred_into_the_next_scene(
        live_overlays, monkeypatch, fullscreen):
    overlay, tick, active, _, _ = _session(monkeypatch, live_overlays, fullscreen)
    tick()
    stale = overlay._active_ocr_worker
    overlay._translation_busy = True
    cancelled = overlay._translation_cancel = threading.Event()
    revision = overlay._revision
    active.return_value = False
    if fullscreen:
        overlay._apply_translation(revision, [(1, 2, 60, 25, 'Old', 'Stale')], '')
    else:
        overlay._apply_translation(revision, 'Old', 'Stale', '')
    assert cancelled.is_set() and not overlay._translation_busy
    assert overlay._deferred_translation is None
    active.return_value = True
    stale.finished.emit()
    assert not _visible(overlay, fullscreen)
    tick()
    assert overlay._ocr_busy and overlay._active_ocr_worker is not stale


def test_paired_output_drops_both_pixel_buffers_after_focus_loss(app, live_overlays, monkeypatch):
    region = QtCore.QRect(10, 10, 240, 80)
    overlay = dynamic_workspace.PairedTranslationOverlay(
        region, 'en', 'ru', output_region=region.translated(0, 100))
    try:
        overlay._timer.stop()
        overlay._source_frame = QtGui.QImage(240, 80, QtGui.QImage.Format_RGB32)
        overlay._output_frame = QtGui.QImage(240, 80, QtGui.QImage.Format_RGB32)
        overlay.card.show()
        monkeypatch.setattr(overlay, '_target_is_active', lambda: False)
        monkeypatch.setattr(overlay, '_grab_region', mock.Mock())
        overlay._scan_once()
        overlay._grab_region.assert_not_called()
        assert overlay.card.isHidden()
        assert overlay._source_frame.isNull() and overlay._output_frame.isNull()
    finally:
        overlay.close()
        app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


@pytest.mark.parametrize('fullscreen', [False, True])
def test_temporarily_unavailable_macos_window_info_skips_the_grab_then_recovers(
        live_overlays, monkeypatch, fullscreen):
    overlay = live_overlays(fullscreen)
    overlay.config['game_pause_when_inactive'] = True
    overlay.target_window = 43
    monkeypatch.setattr(game_mode.platform_support, 'IS_MAC', True)
    monkeypatch.setattr(macos_desktop, 'window_application_is_active',
                        mock.Mock(side_effect=[RuntimeError('window is closing'), True]))
    grab = mock.Mock()
    monkeypatch.setattr(game_mode, '_start_macos_capture', grab)
    tick = type(overlay)._scan_once.__get__(overlay)
    tick()
    grab.assert_not_called()
    tick()
    grab.assert_called_once()


@pytest.mark.parametrize('minimized', [False, True])
def test_first_windows_tick_never_captures_an_unrelated_window_when_auto_pause_is_on(
        live_overlays, monkeypatch, minimized):
    overlay = live_overlays()
    overlay.target_window = 43
    overlay.config['game_pause_when_inactive'] = True
    monkeypatch.setattr(game_mode.platform_support, 'IS_WINDOWS', True)
    monkeypatch.setattr(game_mode.platform_support, 'IS_MAC', False)
    monkeypatch.setattr(game_mode, '_window_is_minimized', lambda _: minimized)
    monkeypatch.setattr(game_mode, '_foreground_window', lambda: 43 if minimized else 87)
    grab = mock.Mock(return_value=QtGui.QPixmap())
    monkeypatch.setattr(overlay, '_grab_region', grab)
    tick = type(overlay)._scan_once.__get__(overlay)
    tick()
    grab.assert_not_called()
    overlay.config['game_pause_when_inactive'] = False
    tick()
    grab.assert_called_once()
