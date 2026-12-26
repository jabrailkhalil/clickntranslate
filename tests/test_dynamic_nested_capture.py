"""Focus/stop boundaries inside secondary grabs, with synthetic images only."""
from unittest import mock

import pytest
from PyQt5 import QtCore, QtGui, QtWidgets

import dynamic_workspace
import game_mode
import ocr
from test_desktop_ux import app
from test_dynamic_session_boundaries import live_overlays


@pytest.mark.parametrize('fullscreen', [False, True])
@pytest.mark.parametrize('windows', [False, True])
@pytest.mark.parametrize('raised', [False, True])
def test_target_deactivation_during_grab_discards_pixels_before_the_vision_worker(
        live_overlays, monkeypatch, fullscreen, windows, raised):
    overlay = live_overlays(fullscreen, direct=True)
    monkeypatch.setattr(game_mode.platform_support, 'IS_WINDOWS', windows)
    monkeypatch.setattr(game_mode.platform_support, 'IS_MAC', False)
    active = mock.Mock(return_value=True)
    monkeypatch.setattr(overlay, '_target_is_active', active)
    pixels = QtGui.QPixmap(overlay.size())
    pixels.fill(QtGui.QColor('#413153'))

    def switch():
        active.return_value = False
        if raised:
            raise RuntimeError('Previously active window disappeared')
        return pixels

    grab = '_grab_screen' if fullscreen else '_grab_region'
    monkeypatch.setattr(overlay, grab, switch)
    submit = mock.Mock()
    monkeypatch.setattr(overlay, '_start_position_ocr' if fullscreen else '_start_ocr', submit)
    tick = type(overlay)._scan_once.__get__(overlay)
    tick()
    submit.assert_not_called()
    assert overlay._target_suspended
    assert not overlay._workers and not overlay._capture_busy and not overlay._last_frame
    assert (overlay.screenshot if fullscreen else overlay._source_frame).isNull()
    active.return_value = True
    monkeypatch.setattr(overlay, grab, lambda: pixels)
    tick()
    submit.assert_called_once()


@pytest.mark.parametrize('fullscreen', [False, True])
def test_focus_loss_while_waiting_for_a_compositor_skips_reading_pixels(
        live_overlays, monkeypatch, fullscreen):
    overlay = live_overlays(fullscreen)
    monkeypatch.setattr(game_mode.platform_support, 'IS_WINDOWS', False)
    monkeypatch.setattr(game_mode.platform_support, 'IS_MAC', False)
    overlay._capture_excluded = False
    active = mock.Mock(return_value=True)
    grab = mock.Mock(return_value=QtGui.QPixmap(40, 20))
    monkeypatch.setattr(overlay, '_target_is_active', active)
    monkeypatch.setattr(ocr, 'grab_screen_pixmap', grab)
    with mock.patch.object(QtWidgets.QApplication, 'processEvents', lambda *_: setattr(active, 'return_value', False)):
        type(overlay)._scan_once(overlay)
    grab.assert_not_called()
    assert not overlay._workers and not overlay._capture_busy
    assert overlay.windowOpacity() == 1


@pytest.fixture
def paired(app, live_overlays, monkeypatch):
    source = QtCore.QRect(8, 8, 135, 44)
    overlay = dynamic_workspace.PairedTranslationOverlay(
        source, 'en', 'ru', output_region=source.translated(0, 60))
    overlay._timer.stop()
    monkeypatch.setattr(game_mode.platform_support, 'IS_MAC', False)
    monkeypatch.setattr(game_mode.platform_support, 'IS_WINDOWS', True)
    overlay._target_is_active = mock.Mock(return_value=True)
    pixels = QtGui.QPixmap(source.size())
    pixels.fill(QtGui.QColor('#111111'))
    overlay._grab_region = mock.Mock(return_value=pixels)
    overlay._start_ocr = mock.Mock()
    yield overlay, pixels
    if not overlay._closed:
        overlay.close()
    app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


@pytest.mark.parametrize('interrupt', ['stop', 'focus', 'pause', 'pause_resume', 'moved'])
def test_destination_grab_is_cancelled_with_the_original_request(app, paired, monkeypatch, interrupt):
    overlay, pixels = paired

    def interrupt_grab(*args):
        if interrupt == 'stop':
            overlay.close()
        elif interrupt == 'focus':
            overlay._target_is_active.return_value = False
        elif interrupt == 'moved':
            overlay.output_rect.translate(0, 8)
        else:
            overlay._toggle_pause()
            if interrupt == 'pause_resume':
                overlay._toggle_pause()
        return pixels

    read = mock.Mock(side_effect=interrupt_grab)
    monkeypatch.setattr(ocr, 'grab_screen_pixmap', read)
    overlay._scan_once()
    read.assert_called_once()
    overlay._start_ocr.assert_not_called()
    assert not overlay._capture_busy
    assert overlay._source_frame.isNull() and overlay._output_frame.isNull()
    if interrupt == 'stop':
        return
    overlay._target_is_active.return_value = True
    if overlay.paused:
        overlay._toggle_pause()
    read.side_effect = None
    read.return_value = pixels
    overlay._scan_once()
    overlay._start_ocr.assert_called_once()
    assert overlay._output_frame == pixels.toImage()


def test_timer_cannot_nest_a_second_source_capture_in_the_destination_grab(paired, monkeypatch):
    overlay, pixels = paired
    nested = []

    def reentrant(*_args):
        nested.append(overlay._capture_busy)
        if len(nested) == 1:
            overlay._scan_once()
        return pixels

    monkeypatch.setattr(ocr, 'grab_screen_pixmap', reentrant)
    overlay._scan_once()
    assert nested == [True]
    overlay._grab_region.assert_called_once()
    overlay._start_ocr.assert_called_once()
    assert not overlay._capture_busy


@pytest.mark.parametrize("move", ["toolbar", "native", "hidden", "bound"])
def test_moving_a_paused_output_never_transplants_the_old_background(app, paired, monkeypatch, move):
    overlay, source = paired
    before = QtGui.QPixmap(source.size())
    before.fill(QtGui.QColor("#ee1044"))
    after = QtGui.QPixmap(source.size())
    after.fill(QtGui.QColor("#0dd8c2"))
    monkeypatch.setattr(ocr, "grab_screen_pixmap", mock.Mock(side_effect=[before, after]))
    if move == "bound":
        overlay.set_output_geometry(overlay.region)
    overlay._process_frame(before.toImage())
    overlay._consume_ocr_result("Open", "Открыть")
    overlay._toggle_pause()
    overlay.set_output_geometry(overlay.output_rect)
    assert overlay._output_frame == before.toImage()
    destination = overlay.output_rect.translated(45, 28)
    if move == "native":
        overlay.move(destination.topLeft())
    elif move == "bound":
        overlay.target_window = 1
        overlay._bound_window_rect = QtCore.QRect(0, 0, 220, 180)
        overlay._bound_offset = overlay.region.topLeft()
        monkeypatch.setattr(game_mode, "_window_rect", lambda *_: QtCore.QRect(45, 28, 220, 180))
        overlay._update_bound_region()
    else:
        if move == "hidden":
            overlay.hide()
        overlay.set_output_geometry(destination)
        overlay.show()
    app.processEvents()
    assert overlay.output_rect == destination
    assert overlay._output_frame.isNull()
    assert overlay.translation_label.text() == "Открыть"
    overlay._toggle_pause()
    overlay._process_frame(after.toImage())
    assert overlay._output_frame == after.toImage()


def test_paired_x11_unmap_wait_rechecks_target_before_reading_any_pixels(paired, monkeypatch):
    overlay, pixels = paired
    monkeypatch.setattr(game_mode.platform_support, 'IS_WINDOWS', False)
    overlay._grab_region = type(overlay)._grab_region.__get__(overlay)
    overlay.set_output_geometry(overlay.region)
    read = mock.Mock(return_value=pixels)
    monkeypatch.setattr(ocr, 'grab_screen_pixmap', read)
    monkeypatch.setattr(dynamic_workspace.QTest, 'qWait',
                        lambda _ms: setattr(overlay._target_is_active, 'return_value', False))
    with mock.patch.object(QtWidgets.QApplication, 'processEvents', lambda *_: None):
        overlay._scan_once()
    read.assert_not_called()
    overlay._start_ocr.assert_not_called()
    assert overlay.isVisible() and not overlay._capture_busy
