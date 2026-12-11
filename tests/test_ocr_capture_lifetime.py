"""Reentrant events during one-shot area/fullscreen capture, using only fake pixels."""
import datetime
import gc
import sys
import threading
import weakref
from unittest import mock

import pytest
from PyQt5 import QtCore, QtGui, QtTest, QtWidgets, sip

import api_ocr
import mode_coordinator
import ocr
import translater
from test_fullscreen_positioning import application, controlled_overlay


@pytest.fixture
def area(application, monkeypatch):
    assert application.platformName() == 'offscreen'
    config = dict(interface_language='en', theme='Темная', ocr_engine='OpenAI API',
                  translator_engine='Argos', ocr_translate_source_language='en',
                  ocr_translate_target_language='ru')
    monkeypatch.setattr(ocr, 'get_cached_ocr_config', lambda: config)
    monkeypatch.setattr(ocr, '_write_ocr_config_updates', mock.Mock())
    monkeypatch.setattr(ocr, 'notify_current_activity', mock.Mock())
    monkeypatch.setattr(ocr, 'installed_ocr_language_codes', lambda **_kwargs: ['en', 'ru'])
    monkeypatch.setattr(ocr, '_installed_argos_translation_pairs', lambda: {('en', 'ru')})
    monkeypatch.setattr(ocr, '_translation_targets_for_source', lambda *_args: ['ru'])
    monkeypatch.setattr(ocr, '_ACTIVE_OVERLAYS', {})
    monkeypatch.setattr(ocr, '_OVERLAY_POOL', {})
    monkeypatch.setattr(ocr.ScreenCaptureOverlay, '_force_topmost', mock.Mock())
    monkeypatch.setattr(ocr.ScreenCaptureOverlay, '_capture_frozen_background', mock.Mock())
    monkeypatch.setattr(ocr, 'grab_screen_pixmap', mock.Mock(return_value=QtGui.QPixmap()))
    mode_coordinator._reset_for_tests()
    overlay = ocr.ScreenCaptureOverlay('translate', defer_show=True)
    try:
        yield overlay
    finally:
        if not sip.isdeleted(overlay):
            overlay.close()
            overlay.deleteLater()
        application.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        mode_coordinator._reset_for_tests()


def test_capture_ids_cannot_collide_when_restarted_inside_one_clock_tick(monkeypatch):
    stamp = datetime.datetime(2026, 12, 12, 1, 0, 0, 300)
    monkeypatch.setattr(ocr, 'datetime', mock.Mock(now=lambda: stamp))
    assert len({ocr._new_ocr_session_id('translate') for _ in range(500)}) == 500


@pytest.mark.parametrize('action', ['stop', 'restart'])
def test_stop_during_selection_repaint_never_takes_a_new_screenshot(area, monkeypatch, action):
    area.show_overlay()
    acquire = mock.Mock()
    monkeypatch.setattr(area, 'capture_and_copy', acquire)

    def interrupt():
        area.close()
        if action == 'restart':
            area.show_overlay()

    monkeypatch.setattr(area, '_flush_selection_paint_before_capture', interrupt)
    area._accept_capture_region(QtCore.QRect(30, 80, 120, 60))
    acquire.assert_not_called()
    assert not area._ocr_in_progress


def test_stop_inside_desktop_grab_does_not_dispatch_pixels_to_any_api(area, monkeypatch):
    area.show_overlay()
    pixels = QtGui.QPixmap(120, 60)
    pixels.fill(QtCore.Qt.white)

    def interrupt(_screen, rect):
        area.close()
        return pixels, 'fixture', rect

    monkeypatch.setattr(area, '_grab_screenshot_region', interrupt)
    monkeypatch.setattr(api_ocr, 'ApiOCRWorker', mock.Mock())
    area._accept_capture_region(QtCore.QRect(30, 80, 120, 60))
    api_ocr.ApiOCRWorker.assert_not_called()
    assert area._last_ocr_raw_capture is None


def test_failed_area_worker_start_restores_controls_and_releases_pixels(area, monkeypatch):
    area.show_overlay()
    pixels = QtGui.QPixmap(120, 60)
    pixels.fill(QtCore.Qt.white)
    monkeypatch.setattr(ocr, 'grab_screen_pixmap', mock.Mock(return_value=pixels))
    worker = mock.Mock()
    worker.start.side_effect = RuntimeError('No thread available')
    monkeypatch.setattr(api_ocr, 'ApiOCRWorker', mock.Mock(return_value=worker))
    area._accept_capture_region(QtCore.QRect(30, 80, 120, 60))
    worker.start.assert_called_once()
    assert not area._ocr_in_progress and area._ocr_worker_session_id is None
    assert area._capture_retry_pending and area.repeat_area_button.isEnabled()
    assert not area.capture_toolbar.isHidden()
    assert area._last_ocr_raw_capture is None


@pytest.mark.parametrize('action', ['toggle', 'another_mode'])
def test_switch_while_showing_area_cannot_restore_an_old_active_window(area, monkeypatch, action):
    ocr._OVERLAY_POOL['translate'] = area
    calls = []

    def nested(*_args):
        if calls:
            return
        calls.append(True)
        if action == 'toggle':
            ocr.run_screen_capture('translate')
        else:
            mode_coordinator.request_mode('game', mock.Mock())

    with mock.patch.object(QtWidgets.QApplication, 'processEvents', nested):
        ocr.run_screen_capture('translate')
    assert calls
    assert not area.isVisible()
    assert not ocr._ACTIVE_OVERLAYS.get('translate')
    assert mode_coordinator.active_mode() == (None if action == 'toggle' else 'game')


def test_area_and_fullscreen_close_when_their_screen_disappears(application, area, controlled_overlay):
    area.show_overlay()
    application.screenRemoved.emit(application.primaryScreen())
    assert not area.isVisible() and not controlled_overlay.isVisible()


@pytest.mark.parametrize('change', ['geometry', 'scale'])
def test_frozen_overlays_discard_old_pixels_only_on_actual_display_changes(
        application, area, controlled_overlay, monkeypatch, change):
    area.show_overlay()
    screen = application.primaryScreen()
    # AppKit and Windows can send DPI notifications during wake without an
    # actual change to the geometry or scaling of the captured pixels.
    screen.logicalDotsPerInchChanged.emit(screen.logicalDotsPerInch())
    assert area.isVisible() and controlled_overlay.isVisible()
    if change == 'scale':
        changed = screen.devicePixelRatio() + 1
        monkeypatch.setattr(QtGui.QScreen, 'devicePixelRatio', lambda self: changed)
        screen.physicalDotsPerInchChanged.emit(screen.physicalDotsPerInch())
    else:
        moved = screen.geometry().translated(-screen.geometry().width(), 12)
        monkeypatch.setattr(QtGui.QScreen, 'geometry', lambda self: moved)
        screen.geometryChanged.emit(moved)
    assert not area.isVisible() and not controlled_overlay.isVisible()
    assert controlled_overlay.screenshot.isNull()


@pytest.mark.parametrize('change', ['none', 'moved', 'disconnected'])
def test_area_opening_on_an_unavailable_screen_does_not_leave_an_invisible_mode(
        application, area, monkeypatch, change):
    screen = mock.NonCallableMock(wraps=application.primaryScreen())
    ocr._OVERLAY_POOL['translate'] = area
    if change == 'none':
        monkeypatch.setattr(area, '_get_active_screen', lambda: None)
    else:
        monkeypatch.setattr(area, '_get_active_screen', lambda: screen)
        def reconfigure(_rect):
            if change == 'moved':
                moved = screen.geometry().translated(20, 0)
                monkeypatch.setattr(screen, 'geometry', lambda: moved)
            else:
                monkeypatch.setattr(screen, 'geometry', mock.Mock(side_effect=RuntimeError('display gone')))
        monkeypatch.setattr(area, '_capture_frozen_background', reconfigure)
    ocr.run_screen_capture('translate')
    assert not area.isVisible()
    assert not ocr._ACTIVE_OVERLAYS.get('translate')
    assert mode_coordinator.active_mode() is None


@pytest.mark.parametrize('action', ['toggle', 'another_mode', 'moved', 'unplugged'])
def test_superseded_fullscreen_request_cannot_replace_the_new_owner_or_show_stale_frames(
        application, area, monkeypatch, action):
    source = mock.Mock(wraps=application.primaryScreen())
    monkeypatch.setattr(QtWidgets.QApplication, 'screenAt', lambda _point: source)

    def interrupt(screen, *_args, **_kwargs):
        if action == 'toggle':
            ocr.run_fullscreen_translate()
        elif action == 'another_mode':
            mode_coordinator.request_mode('game', mock.Mock())
        elif action == 'moved':
            moved = screen.geometry().translated(50, 0)
            monkeypatch.setattr(screen, 'geometry', lambda: moved)
        else:
            monkeypatch.setattr(screen, 'geometry', mock.Mock(side_effect=RuntimeError('removed')))
        return QtGui.QPixmap(80, 60)

    monkeypatch.setattr(ocr, 'grab_screen_pixmap', interrupt)
    monkeypatch.setattr(ocr, '_fullscreen_overlay_ref', None)
    monkeypatch.setattr(ocr, 'DropDownCombo', mock.Mock(side_effect=AssertionError('stale controls')))
    ocr.run_fullscreen_translate()
    assert ocr._fullscreen_overlay_ref is None
    ocr.DropDownCombo.assert_not_called()
    assert mode_coordinator.active_mode() == ('game' if action == 'another_mode' else None)


@pytest.mark.parametrize('mode', ['fullscreen', 'translate'])
def test_mode_switch_before_initial_capture_never_starts_an_obsolete_owner(area, monkeypatch, mode):
    def on_change():
        if mode_coordinator.active_mode() in ('fullscreen', 'capture:translate'):
            mode_coordinator.request_mode('game', mock.Mock())

    unsubscribe = mode_coordinator.subscribe(on_change)
    monkeypatch.setattr(ocr, 'get_or_show_overlay', mock.Mock())
    monkeypatch.setattr(ocr, 'FullScreenTranslateOverlay', mock.Mock())
    monkeypatch.setattr(ocr, '_fullscreen_overlay_ref', None)
    try:
        if mode == 'fullscreen':
            ocr.run_fullscreen_translate()
        else:
            ocr.run_screen_capture('translate')
        ocr.FullScreenTranslateOverlay.assert_not_called()
        ocr.get_or_show_overlay.assert_not_called()
        assert mode_coordinator.active_mode() == 'game'
    finally:
        unsubscribe()


def test_closed_native_surface_during_open_does_not_consume_the_next_hotkey(area, monkeypatch):
    ocr._OVERLAY_POOL['translate'] = area
    monkeypatch.setattr(ocr, 'style_capture_controls', mock.Mock(side_effect=RuntimeError('surface was replaced')))
    ocr.run_screen_capture('translate')
    assert mode_coordinator.active_mode() is None
    assert not ocr._ACTIVE_OVERLAYS.get('translate')
    assert not area.isVisible()


@pytest.mark.parametrize('change', ['idle', 'active', 'pending', 'toggled_off'])
def test_closed_area_can_only_prepare_another_widget_during_the_same_idle_period(
        area, monkeypatch, change):
    monkeypatch.setattr(ocr, 'prepare_overlay', mock.Mock())
    callbacks = []
    with mock.patch.object(QtCore.QTimer, 'singleShot', lambda ms, cb: callbacks.append(cb) if ms == 100 else None):
        area.close()
    assert len(callbacks) == 1
    if change == 'pending':
        mode_coordinator.defer_mode_request('fullscreen')
    if change in ('active', 'toggled_off'):
        mode_coordinator.request_mode('fullscreen', mock.Mock())
    if change == 'toggled_off':
        # A portal may still be unwinding its nested event loop after the second hotkey.
        assert not mode_coordinator.request_mode('fullscreen', mock.Mock())
    callbacks[0]()
    if change == 'idle':
        ocr.prepare_overlay.assert_called_once_with('translate')
    else:
        ocr.prepare_overlay.assert_not_called()


@pytest.mark.parametrize('state', ['detached', 'deleted_screen', 'deleted_app', 'closing'])
def test_widget_preparation_timer_survives_native_display_teardown(
        application, area, monkeypatch, state):
    callbacks = []
    with mock.patch.object(QtCore.QTimer, 'singleShot', lambda ms, cb: callbacks.append(cb) if ms == 100 else None):
        area.close()
    assert len(callbacks) == 1
    hook, create = mock.Mock(), mock.Mock()
    monkeypatch.setattr(sys, 'excepthook', hook)
    monkeypatch.setattr(ocr, 'ScreenCaptureOverlay', create)
    if state == 'detached':
        monkeypatch.setattr(QtWidgets.QApplication, 'primaryScreen', lambda: None)
    elif state == 'deleted_screen':
        screen = mock.Mock()
        screen.geometry.side_effect = RuntimeError('QScreen deleted')
        monkeypatch.setattr(QtWidgets.QApplication, 'primaryScreen', lambda: screen)
    elif state == 'deleted_app':
        monkeypatch.setattr(ocr, '_is_gui_thread', mock.Mock(side_effect=RuntimeError('QApplication deleted')))
    else:
        monkeypatch.setattr(QtCore.QCoreApplication, 'closingDown', lambda: True)
    timer = QtCore.QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(callbacks[0])
    timer.start(0)
    application.processEvents()
    assert not timer.isActive()
    hook.assert_not_called()
    create.assert_not_called()


@pytest.mark.parametrize('path', ['prepare', 'hotkey'])
def test_deleted_cached_surface_is_replaced_on_the_first_attempt(
        application, area, monkeypatch, path):
    ocr._OVERLAY_POOL['translate'] = area
    sip.delete(area)
    replacement = mock.Mock()
    replacement.thread.return_value = application.thread()
    monkeypatch.setattr(ocr, 'ScreenCaptureOverlay', mock.Mock(return_value=replacement))
    if path == 'prepare':
        assert ocr.prepare_overlay('translate')
        assert ocr._OVERLAY_POOL['translate'] is replacement
    ocr.run_screen_capture('translate')
    replacement.show_overlay.assert_called_once_with()
    assert ocr._ACTIVE_OVERLAYS['translate'] is replacement


def test_delayed_fullscreen_start_is_cancelled_even_before_qt_deletes_the_window(
        controlled_overlay, monkeypatch):
    overlay = controlled_overlay
    monkeypatch.setattr(overlay, '_start_ocr', mock.Mock())
    overlay.close()
    overlay._restart_translation_from_controls()
    overlay._start_ocr.assert_not_called()
    ocr._write_ocr_config_updates.assert_not_called()


def test_closed_fullscreen_overlay_drops_large_frames_and_releases_finished_worker(
        application, controlled_overlay, monkeypatch):
    overlay = controlled_overlay
    finished = threading.Event()

    class Worker(QtCore.QThread):
        result_ready = QtCore.pyqtSignal(object)
        def run(self):
            finished.wait(2)

    monkeypatch.setattr(ocr, 'create_position_ocr_worker', lambda *args: Worker())
    overlay._restart_translation_from_controls()
    ref = weakref.ref(overlay.ocr_worker)
    try:
        overlay.close()
        application.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        assert sip.isdeleted(overlay)
        assert ref() is not None
        assert overlay.screenshot.isNull()
    finally:
        finished.set()
        if ref() is not None:
            assert ref().wait(3000)
        application.processEvents()
        application.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    gc.collect()
    assert ref() is None


def test_changing_engine_midway_cannot_redirect_an_offline_capture_to_the_network(
        controlled_overlay, monkeypatch):
    overlay = controlled_overlay
    config = {'interface_language': 'en', 'translator_engine': 'Argos'}
    monkeypatch.setattr(ocr, 'get_cached_ocr_config', lambda: config)

    class Worker(QtCore.QObject):
        result_ready = QtCore.pyqtSignal(object)
        finished = QtCore.pyqtSignal()
        start = mock.Mock()

    monkeypatch.setattr(ocr, 'create_position_ocr_worker', lambda *_args: Worker())
    monkeypatch.setattr(translater, 'translate_text', mock.Mock(return_value='OK'))
    overlay._restart_translation_from_controls()
    config['translator_engine'] = 'Google'
    with mock.patch.object(threading.Thread, 'start', lambda thread: thread.run()):
        overlay.ocr_worker.result_ready.emit([(0, 0, 32, 12, 'Fixture')])
    overlay.ocr_worker.finished.emit()
    assert translater.translate_text.call_args.kwargs['engine'] == 'Argos'


@pytest.mark.parametrize('debug', [False, True])
def test_real_area_worker_respects_captured_provider_and_only_retains_opted_in_diagnostics(
        application, area, monkeypatch, debug):
    settings = ocr.get_cached_ocr_config()
    settings.update(ocr_engine='RapidOCR', debug_ocr_artifacts=debug)
    monkeypatch.setattr(ocr, '_save_pixmap_debug', mock.Mock())
    monkeypatch.setattr(ocr, '_save_pil_debug', mock.Mock())
    monkeypatch.setattr(area, '_flush_selection_paint_before_capture', mock.Mock())
    frame = QtGui.QPixmap(240, 120)
    frame.fill(QtGui.QColor('#16171b'))
    monkeypatch.setattr(ocr, 'grab_screen_pixmap', mock.Mock(return_value=frame))
    monkeypatch.setattr(translater, 'translate_text', mock.Mock(return_value='Translation'))
    delivered = []

    def present(*_args, **kwargs):
        delivered.append((QtCore.QThread.currentThread(), kwargs['engine']))
        area.close()
        return True

    gate = threading.Event()

    class Worker(QtCore.QThread):
        result_ready = QtCore.pyqtSignal(str)
        status_update = QtCore.pyqtSignal(str)
        def run(self):
            gate.wait(2)
            self.result_ready.emit('Generated text')

    monkeypatch.setattr(ocr, 'RapidOCRWorker', lambda *_args, **_kwargs: Worker())
    monkeypatch.setattr(area, '_present_area_translation', present)
    area.show_overlay()
    area._accept_capture_region(QtCore.QRect(40, 100, 240, 120))
    try:
        assert area._ocr_in_progress
        assert bool(area._last_ocr_raw_capture) == bool(area._last_ocr_pil_variants) == debug
        assert ocr._save_pixmap_debug.called == ocr._save_pil_debug.called == debug
        settings['translator_engine'] = 'Google'
    finally:
        gate.set()
    for _ in range(150):
        if delivered:
            break
        QtTest.QTest.qWait(10)
    assert delivered == [(application.thread(), 'Argos')]
    assert translater.translate_text.call_args.kwargs['engine'] == 'Argos'
    assert area._last_ocr_raw_capture is None and not area._last_ocr_pil_variants
    assert area.ocr_worker is None


def test_fullscreen_pixels_and_sampled_background_stay_together_when_dpr_metadata_is_missing(
        controlled_overlay):
    overlay = controlled_overlay
    overlay.resize(360, 240)
    frame = QtGui.QPixmap(720, 360)
    frame.fill(QtGui.QColor('#152335'))
    painter = QtGui.QPainter(frame)
    painter.fillRect(QtCore.QRect(414, 186, 270, 114), QtGui.QColor('#e5ffe5'))
    painter.end()
    overlay.screenshot = frame
    overlay._ocr_scale_x, overlay._ocr_scale_y = 2., 1.5
    rect = QtCore.QRectF(232, 150, 88, 24)
    color, foreground = overlay._replacement_palette(rect)
    assert color == QtGui.QColor('#e5ffe5') and foreground.red() < 60
    overlay.translated_blocks = [(rect, 'Source', 'OK')]
    output = QtGui.QImage(overlay.size(), QtGui.QImage.Format_ARGB32_Premultiplied)
    overlay.render(output, flags=QtWidgets.QWidget.DrawWindowBackground)
    assert output.pixelColor(226, 190) == color


def test_fullscreen_replacement_fully_covers_original_ink_and_releases_palette_at_close(
        controlled_overlay):
    overlay = controlled_overlay
    overlay.resize(480, 360)
    frame = QtGui.QPixmap(overlay.size())
    frame.fill(QtCore.Qt.white)
    painter = QtGui.QPainter(frame)
    painter.fillRect(QtCore.QRect(305, 192, 18, 12), QtCore.Qt.black)
    painter.end()
    overlay.screenshot = frame
    overlay.translated_blocks = [(QtCore.QRectF(80, 180, 260, 38), 'Long source', 'Hi')]
    rendered = QtGui.QImage(overlay.size(), QtGui.QImage.Format_ARGB32_Premultiplied)
    overlay.render(rendered, flags=QtWidgets.QWidget.DrawWindowBackground)
    assert rendered.pixelColor(315, 198) == QtGui.QColor('white')
    overlay.close()
    assert overlay._palette_image.isNull()
