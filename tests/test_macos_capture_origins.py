"""Screen-local OCR requests on Cocoa, X11 and Windows. All default inputs are generated."""
import os
import sys
from unittest import mock

import pytest
from PyQt5 import QtCore, QtGui, QtWidgets

import api_ocr
import macos_capture
import macos_desktop
import mode_coordinator
import ocr
import platform_support
from test_frozen_capture_session import frame
from test_macos_capture import native


@pytest.fixture
def mac(monkeypatch):
    monkeypatch.setattr(platform_support, 'IS_MAC', True)
    monkeypatch.setattr(platform_support, 'IS_WINDOWS', False)
    monkeypatch.setattr(platform_support, 'IS_LINUX', False)
    monkeypatch.setattr(macos_desktop, 'permission_granted', lambda kind: kind == 'screen')


@pytest.mark.parametrize('origin', [(-160, 40), (1920, -180), (0, -100), (0, 0)])
def test_frozen_mac_crop_and_live_region_submit_pixels_from_the_selected_screen(frame, mac, monkeypatch, origin):
    _app, area, original = frame
    screen = area._active_screen
    geometry = screen.geometry()
    geometry.moveTopLeft(QtCore.QPoint(*origin))
    selected = QtCore.QRect(20, 16, 24, 14)
    global_selection = selected.translated(geometry.topLeft())

    def cocoa_grab(window, x=0, y=0, width=-1, height=-1):
        assert window == 0
        # Qt 5's Cocoa plugin uses a GLOBAL rectangle, even for a QScreen
        # which is not the primary. No dimensions asks for multiple displays.
        if width < 0 or height < 0:
            result = QtGui.QPixmap(320, 200)
            result.fill(QtCore.Qt.red)
            return result
        logical = QtCore.QRect(x, y, width, height)
        if geometry.contains(logical):
            return ocr.crop_frozen_pixmap(original, logical.translated(-geometry.topLeft()))
        result = QtGui.QPixmap(width, height)
        result.fill(QtCore.Qt.red)
        return result

    screen.grabWindow = mock.Mock(side_effect=cocoa_grab)
    ocr.ScreenCaptureOverlay._capture_frozen_background(area, geometry)
    worker = mock.Mock()
    monkeypatch.setattr(api_ocr, 'ApiOCRWorker', worker)
    ocr.ScreenCaptureOverlay.capture_and_copy(area, selected)
    submitted = worker.call_args.args[1]
    assert submitted.size == (36, 21)
    assert submitted.getpixel((18, 10))[:3] == (0, 255, 0)
    live, _, bounds = ocr.ScreenCaptureOverlay._grab_screenshot_region(area, screen, global_selection)
    assert bounds == global_selection
    assert live.toImage().pixelColor(18, 10) == QtGui.QColor('lime')
    full = ocr.grab_screen_pixmap(screen, 0, 0, 160, 100, capture_mode='fullscreen')
    assert full.size() == original.size()
    assert full.toImage().pixelColor(48, 34) == QtGui.QColor('lime')
    assert screen.grabWindow.call_args_list == [
        mock.call(0, *geometry.getRect()), mock.call(0, *global_selection.getRect()),
        mock.call(0, *geometry.getRect())]


@pytest.mark.parametrize('platform', ['windows', 'xcb', 'mac'])
def test_native_empty_region_does_not_retry_on_another_screen(frame, mac, monkeypatch, platform):
    _app, area, _ = frame
    monkeypatch.setattr(platform_support, 'IS_MAC', platform == 'mac')
    monkeypatch.setattr(platform_support, 'IS_WINDOWS', platform == 'windows')
    monkeypatch.setattr(platform_support, 'IS_LINUX', platform == 'xcb')
    monkeypatch.setattr(platform_support, 'is_wayland', lambda: False)
    screen = area._active_screen
    screen.grabWindow = mock.Mock(return_value=QtGui.QPixmap())
    pixels, name, clipped = ocr.ScreenCaptureOverlay._grab_screenshot_region(
        area, screen, QtCore.QRect(-150, 50, 25, 30))
    assert pixels.isNull() and name == '' and clipped == QtCore.QRect(-150, 50, 25, 30)
    expected = (-150, 50) if platform == 'mac' else (10, 10)
    screen.grabWindow.assert_called_once_with(0, *expected, 25, 30)


def test_retry_cancelled_while_grabbing_is_not_kept_as_the_next_selection(frame, monkeypatch):
    _app, area, screenshot = frame
    monkeypatch.setattr(platform_support, 'IS_MAC', False)
    monkeypatch.setattr(platform_support, 'IS_LINUX', False)
    area._freeze_screen_on_ocr = True
    area._frozen_background = None

    def retry(_screen, *coordinates, **_kw):
        if coordinates:
            area._ignore_ocr_results = True
            return screenshot
        return QtGui.QPixmap()

    monkeypatch.setattr(ocr, 'grab_screen_pixmap', retry)
    ocr.ScreenCaptureOverlay._capture_frozen_background(area, area.geometry())
    assert area._frozen_background is None


def test_no_screen_while_waking_releases_the_fullscreen_hotkey(frame, monkeypatch):
    monkeypatch.setattr(QtWidgets.QApplication, 'screenAt', lambda _point: None)
    monkeypatch.setattr(QtWidgets.QApplication, 'primaryScreen', lambda: None)
    monkeypatch.setattr(ocr, 'grab_screen_pixmap', mock.Mock())
    monkeypatch.setattr(ocr, '_fullscreen_overlay_ref', None)
    mode_coordinator._reset_for_tests()
    try:
        ocr.run_fullscreen_translate()
        assert mode_coordinator.active_mode() is None
        assert ocr._fullscreen_overlay_ref is None
        ocr.grab_screen_pixmap.assert_not_called()
    finally:
        mode_coordinator._reset_for_tests()


@pytest.mark.parametrize('probe,value', [
    ('CGDisplayIsOnline', 0), ('CGDisplayIsOnline', -1), ('CGDisplayIsOnline', 0xffffffff),
    ('CGDisplayIsActive', -1), ('CGDisplayIsAsleep', 1)])
def test_sleep_or_invalid_display_handle_stops_before_querying_bounds_and_can_resume(native, probe, value):
    session = macos_capture.OverlayCapture()
    args = ((0, 0, 1920, 1080), (10, 10, 100, 50), 2, lambda: False)
    assert session._capture_sck(*args) == 'image'
    quartz = sys.modules['Quartz']
    with mock.patch.object(quartz, probe, lambda _number: value, create=True), \
            mock.patch.object(quartz, 'CGDisplayBounds', side_effect=AssertionError('invalid display')):
        with pytest.raises(RuntimeError, match='display'):
            session._capture_sck(*args)
    assert native.screenshot.call_count == 1
    assert session._capture_sck(*args) == 'image'
    assert native.factory.call_count == 2


@pytest.mark.skipif(sys.platform != 'darwin' or os.environ.get('CNT_QA_MAC_FULLSCREEN') != '1',
                    reason='requires a dedicated Cocoa desktop')
def test_native_cocoa_captures_only_the_generated_color_marker():
    from PyQt5.QtTest import QTest

    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    if app.platformName() != 'cocoa' or not macos_desktop.permission_granted('screen'):
        pytest.skip('requires existing Screen Recording permission on the Cocoa runner')
    for screen in app.screens():
        marker = QtWidgets.QWidget(None, QtCore.Qt.FramelessWindowHint | QtCore.Qt.WindowStaysOnTopHint)
        try:
            area = QtCore.QRect(0, 0, 240, 120)
            area.moveCenter(screen.availableGeometry().center())
            marker.setGeometry(area)
            marker.setStyleSheet('background: #32bc72')
            marker.show()
            marker.raise_()
            assert QTest.qWaitForWindowExposed(marker, 3000)
            QTest.qWait(120)
            centered = area.adjusted(80, 40, -80, -40).translated(-screen.geometry().topLeft())
            shot = ocr.grab_screen_pixmap(screen, *centered.getRect())
            assert not shot.isNull()
            sample = shot.toImage().pixelColor(shot.rect().center())
            assert sample.green() > sample.red() + 55 and sample.green() > sample.blue() + 30
        finally:
            marker.close()
            marker.deleteLater()
