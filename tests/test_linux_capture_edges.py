"""Monitor origins, portal lifecycle and failed external capture processes."""
import subprocess
import sys
from types import SimpleNamespace
from unittest import mock

import pytest
from PyQt5 import QtCore, QtGui, QtWidgets

import linux_capture as capture
import platform_support


@pytest.fixture(scope='module')
def app():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.mark.parametrize('origins', [(-320, 0), (0, -200), (-320, -200), (320, 0)])
@pytest.mark.parametrize('density', [1, 2])
def test_portal_crop_uses_virtual_desktop_origin(app, monkeypatch, origins, density):
    geometries = [QtCore.QRect(0, 0, 320, 200), QtCore.QRect(*origins, 320, 200)]
    screens = [SimpleNamespace(geometry=lambda rect=rect: rect) for rect in geometries]
    monkeypatch.setattr(QtWidgets.QApplication, 'screens', lambda: screens)
    bounds = geometries[0].united(geometries[1])
    image = QtGui.QPixmap(bounds.width()*density, bounds.height()*density)
    image.fill(QtGui.QColor('black'))
    painter = QtGui.QPainter(image)
    for rect, color in zip(geometries, ('red', 'blue')):
        relative = rect.translated(-bounds.topLeft())
        painter.fillRect(QtCore.QRect(relative.x()*density, relative.y()*density,
                                     relative.width()*density, relative.height()*density), QtGui.QColor(color))
    painter.end()
    for screen, color in zip(screens, ('red', 'blue')):
        result = capture.crop_to_screen(image, screen)
        assert result.size() == QtCore.QSize(320*density, 200*density)
        assert result.devicePixelRatioF() == density
        assert result.toImage().pixelColor(10, 10) == QtGui.QColor(color)
        assert result.toImage().pixelColor(result.width()-10, result.height()-10) == QtGui.QColor(color)


def test_single_hidpi_portal_screen_keeps_selected_region_coordinates(app, monkeypatch):
    from ocr import crop_frozen_pixmap
    screen = SimpleNamespace(geometry=lambda: QtCore.QRect(0, 0, 320, 200))
    monkeypatch.setattr(QtWidgets.QApplication, 'screens', lambda: [screen])
    image = QtGui.QPixmap(640, 400)
    image.fill(QtGui.QColor('red'))
    painter = QtGui.QPainter(image)
    painter.fillRect(QtCore.QRect(200, 100, 80, 40), QtGui.QColor('green'))
    painter.end()
    screenshot = capture.crop_to_screen(image, screen)
    selected = crop_frozen_pixmap(screenshot, QtCore.QRect(100, 50, 40, 20))
    assert selected.size() == QtCore.QSize(80, 40)
    assert selected.toImage().pixelColor(10, 10) == QtGui.QColor('green')


def test_partial_screenshot_is_removed_when_helper_times_out(tmp_path, monkeypatch):
    path = tmp_path / 'screenshot.png'
    monkeypatch.setattr(capture, '_temp_png_path', lambda: str(path))
    monkeypatch.setattr(capture.shutil, 'which', lambda name: '/bin/grim' if name == 'grim' else None)
    def timeout(*args, **kwargs):
        path.write_bytes(b'partial private screenshot')
        raise subprocess.TimeoutExpired('grim', 15)
    monkeypatch.setattr(capture.subprocess, 'run', timeout)
    with pytest.raises(capture.CaptureError):
        capture.capture_with_helper()
    assert not path.exists()


def test_fractional_portal_matches_live_and_frozen_crops_on_both_monitors(app, monkeypatch):
    import ocr
    # wlroots delivers a 2816x1152 composite of an 853x480 logical primary
    # and a 1024x768 secondary to its left and above. Width/1877 is not 1.5.
    geometries = [QtCore.QRect(0, 0, 853, 480), QtCore.QRect(-1024, -96, 1024, 768)]
    screens = [SimpleNamespace(geometry=lambda rect=rect: rect) for rect in geometries]
    monkeypatch.setattr(QtWidgets.QApplication, 'screens', lambda: screens)
    monkeypatch.setattr(platform_support, 'IS_MAC', False)
    monkeypatch.setattr(platform_support, 'IS_LINUX', True)
    monkeypatch.setattr(platform_support, 'is_wayland', lambda: True)
    composite = QtGui.QPixmap(2816, 1152)
    composite.fill(QtGui.QColor('navy'))
    painter = QtGui.QPainter(composite)
    for x in range(0, 2816, 7):
        painter.fillRect(x, 0, 2, 1152, QtGui.QColor('yellow'))
    painter.end()
    for screen in screens:
        full = capture.crop_to_screen(composite, screen)
        assert full.devicePixelRatioF() == pytest.approx(1.5, abs=0.00002)
        monkeypatch.setattr(capture, 'grab_screen', mock.Mock(return_value=full))
        for x, y in [(137, 88), (159, 446), (379, 279)]:
            selected = QtCore.QRect(x, y, 15, 11)
            frozen = ocr.crop_frozen_pixmap(full, selected)
            live = ocr.grab_screen_pixmap(screen, *selected.getRect())
            assert live.toImage() == frozen.toImage()
            left = ocr.crop_frozen_pixmap(full, QtCore.QRect(x, y, 1, 11))
            right = ocr.crop_frozen_pixmap(full, QtCore.QRect(x + 1, y, 14, 11))
            assert left.width() + right.width() == frozen.width()
            assert left.toImage() == frozen.copy(0, 0, left.width(), frozen.height()).toImage()
            assert right.toImage() == frozen.copy(left.width(), 0, right.width(), frozen.height()).toImage()


@pytest.mark.parametrize('response', [0, 1, 2, None])
def test_portal_handles_immediate_response_and_closes_timed_out_request(app, tmp_path, monkeypatch, response):
    from PyQt5 import QtDBus
    path = tmp_path / 'shot.png'
    path.write_bytes(b'fixture')
    receiver = {}
    bus = mock.Mock()
    bus.isConnected.return_value = True
    bus.baseService.return_value = ':1.42'
    def connect(service, object_path, interface, signal, slot):
        receiver.update(slot=slot, path=object_path)
        return True
    bus.connect.side_effect = connect
    interface = mock.Mock()
    interface.isValid.return_value = True
    def screenshot(*args):
        if response is not None:
            receiver['slot'](response, {'uri': str(path)})
        return SimpleNamespace(isValid=lambda: True, value=lambda: QtDBus.QDBusObjectPath(receiver['path']))
    interface.call.side_effect = screenshot
    monkeypatch.setattr(QtDBus.QDBusConnection, 'sessionBus', lambda: bus)
    monkeypatch.setattr(QtDBus, 'QDBusInterface', lambda *args: interface)
    monkeypatch.setattr(QtDBus, 'QDBusReply', lambda value: value)
    loop = mock.Mock()
    monkeypatch.setattr(QtCore, 'QEventLoop', lambda: loop)
    if response == 0:
        assert capture.capture_with_portal() == str(path)
    else:
        with pytest.raises(capture.CaptureError):
            capture.capture_with_portal()
    if response is not None:
        loop.exec_.assert_not_called()
    else:
        assert bus.asyncCall.called  # Close the compositor's lingering request.
    bus.disconnect.assert_called()


def test_portal_cancellation_never_runs_a_capture_helper(app, monkeypatch):
    monkeypatch.setattr(platform_support, 'IS_LINUX', True)
    monkeypatch.setattr(capture, 'qt_platform_name', lambda: 'wayland')
    monkeypatch.setattr(capture, 'portal_available', lambda: True)
    monkeypatch.setattr(capture, 'capture_with_portal', mock.Mock(side_effect=capture.CaptureCancelled('cancelled')))
    helper = mock.Mock()
    monkeypatch.setattr(capture, 'capture_with_helper', helper)
    with pytest.raises(capture.CaptureCancelled):
        capture.grab_screen(mock.Mock())
    helper.assert_not_called()


@pytest.mark.parametrize('response,error_name,expect_helper', [
    (1, None, False),
    (2, None, False),
    (None, 'org.freedesktop.portal.Error.NotAllowed', False),
    (None, 'org.freedesktop.DBus.Error.AccessDenied', False),
    (None, 'org.freedesktop.DBus.Error.ServiceUnknown', True),
])
def test_grab_honors_portal_denial_but_recovers_from_a_missing_service(app, monkeypatch, response, error_name, expect_helper):
    import PyQt5
    bus = mock.Mock()
    bus.baseService.return_value = ':1.42'
    subscription = {}
    def connect(_service, path, _interface, _signal, slot):
        subscription.update(path=path, slot=slot)
        return True
    bus.connect.side_effect = connect
    def screenshot(*_args):
        if error_name:
            error = SimpleNamespace(name=lambda: error_name, message=lambda: 'Synthetic D-Bus error')
            return SimpleNamespace(isValid=lambda: False, error=lambda: error)
        subscription['slot'](response, {})
        return SimpleNamespace(isValid=lambda: True, value=lambda: subscription['path'])
    dbus = SimpleNamespace(
        QDBusConnection=SimpleNamespace(sessionBus=lambda: bus), QDBusReply=lambda value: value,
        QDBusInterface=lambda *_: SimpleNamespace(isValid=lambda: True, call=screenshot))
    monkeypatch.setitem(sys.modules, 'PyQt5.QtDBus', dbus)
    monkeypatch.setattr(PyQt5, 'QtDBus', dbus, raising=False)
    monkeypatch.setattr(platform_support, 'IS_LINUX', True)
    monkeypatch.setattr(capture, 'qt_platform_name', lambda: 'wayland')
    monkeypatch.setattr(capture, 'portal_available', lambda: True)
    helper = mock.Mock(side_effect=capture.CaptureError('fixture helper unavailable'))
    monkeypatch.setattr(capture, 'capture_with_helper', helper)
    with pytest.raises(capture.CaptureError):
        capture.grab_screen(mock.Mock())
    assert helper.call_count == int(expect_helper)
    bus.disconnect.assert_called_once()


def test_cancelled_wayland_background_capture_does_not_open_portal_twice(app, monkeypatch):
    import ocr
    monkeypatch.setattr(platform_support, 'IS_LINUX', True)
    monkeypatch.setattr(platform_support, 'is_wayland', lambda: True)
    grab = mock.Mock(return_value=QtGui.QPixmap())
    monkeypatch.setattr(ocr, 'grab_screen_pixmap', grab)
    overlay = mock.Mock(_active_screen=app.primaryScreen())
    overlay._freeze_required.return_value = True
    ocr.ScreenCaptureOverlay._capture_frozen_background(overlay, QtCore.QRect(0, 0, 320, 200))
    grab.assert_called_once()
    assert overlay._frozen_background is None


@pytest.mark.parametrize('version,expected', [(None, False), (0, False), (1, True), (2, True)])
def test_existing_dbus_object_without_screenshot_interface_is_not_available(monkeypatch, version, expected):
    from PyQt5 import QtDBus
    monkeypatch.setattr(platform_support, 'IS_LINUX', True)
    bus = mock.Mock()
    bus.isConnected.return_value = True
    interface = mock.Mock()
    interface.isValid.return_value = True
    interface.call.return_value = SimpleNamespace(isValid=lambda: version is not None, value=lambda: version)
    monkeypatch.setattr(QtDBus.QDBusConnection, 'sessionBus', lambda: bus)
    monkeypatch.setattr(QtDBus, 'QDBusInterface', lambda *args: interface)
    monkeypatch.setattr(QtDBus, 'QDBusReply', lambda value: value)
    assert capture.portal_available() is expected


def test_working_x11_capture_does_not_start_or_probe_portals(app, monkeypatch):
    monkeypatch.setattr(platform_support, 'IS_LINUX', True)
    monkeypatch.setattr(capture, 'qt_platform_name', lambda: 'xcb')
    portal = mock.Mock(side_effect=AssertionError('Unnecessary portal probe'))
    monkeypatch.setattr(capture, 'portal_available', portal)
    image = QtGui.QPixmap(20, 20)
    image.fill(QtGui.QColor('green'))
    screen = SimpleNamespace(grabWindow=lambda value: image)
    assert capture.grab_screen(screen) is image
    portal.assert_not_called()


@pytest.mark.parametrize('portal_result', ['restricted-frame', 'backend-unavailable'])
def test_capture_helper_never_expands_a_successful_portal_frame(app, monkeypatch, tmp_path, portal_result):
    """The monitor below a desktop gap is outside the frame the portal supplied."""
    geometries = [QtCore.QRect(-120, 0, 240, 160), QtCore.QRect(-60, 220, 160, 120)]
    screens = [SimpleNamespace(geometry=lambda rect=rect: rect) for rect in geometries]
    monkeypatch.setattr(QtWidgets.QApplication, 'screens', lambda: screens)
    monkeypatch.setattr(platform_support, 'IS_LINUX', True)
    monkeypatch.setattr(capture, 'qt_platform_name', lambda: 'wayland')
    monkeypatch.setattr(capture, 'portal_available', lambda: True)

    if portal_result == 'restricted-frame':
        frame = QtGui.QPixmap(360, 240)  # 1.5x, only the upper screen
        frame.fill(QtGui.QColor('red'))
        portal_path = tmp_path / 'restricted.png'
        assert frame.save(str(portal_path))
        monkeypatch.setattr(capture, 'capture_with_portal', mock.Mock(return_value=str(portal_path)))
        helper = mock.Mock()
        monkeypatch.setattr(capture, 'capture_with_helper', helper)
        with pytest.raises(capture.CaptureError, match='does not include the requested screen'):
            capture.grab_screen(screens[1], capture_mode='capture:translate')
        helper.assert_not_called()
        assert not portal_path.exists()
    else:
        monkeypatch.setattr(capture, 'capture_with_portal',
                            mock.Mock(side_effect=capture.CaptureError('portal backend unavailable')))
        full_desktop = QtGui.QPixmap(360, 510)  # 1.5x, both screens and a gap
        full_desktop.fill(QtGui.QColor('black'))
        painter = QtGui.QPainter(full_desktop)
        painter.fillRect(0, 0, 360, 240, QtGui.QColor('red'))
        painter.fillRect(90, 330, 240, 180, QtGui.QColor('lime'))
        painter.fillRect(105, 345, 3, 5, QtGui.QColor('blue'))
        painter.end()
        helper_path = tmp_path / 'whole-desktop.png'
        assert full_desktop.save(str(helper_path))
        helper = mock.Mock(return_value=str(helper_path))
        monkeypatch.setattr(capture, 'capture_with_helper', helper)
        actual = capture.grab_screen(screens[1], capture_mode='capture:translate')
        helper.assert_called_once_with()
        assert actual.size() == QtCore.QSize(240, 180)
        assert actual.devicePixelRatioF() == pytest.approx(1.5)
        pixels = actual.toImage()
        assert pixels.pixelColor(0, 0) == QtGui.QColor('lime')
        assert pixels.pixelColor(15, 15) == QtGui.QColor('blue')
        assert pixels.pixelColor(239, 179) == QtGui.QColor('lime')
        assert not helper_path.exists()


@pytest.mark.parametrize('disconnected', ['requested', 'another', 'removed-from-list'])
def test_a_portal_frame_is_discarded_when_a_screen_is_gone_before_cropping(app, monkeypatch, tmp_path, disconnected):
    frame = QtGui.QPixmap(480, 160)
    frame.fill(QtGui.QColor('red'))
    painter = QtGui.QPainter(frame)
    painter.fillRect(240, 0, 240, 160, QtGui.QColor('blue'))
    painter.end()
    path = tmp_path / 'previous-layout.png'
    assert frame.save(str(path))
    target = SimpleNamespace(geometry=lambda: QtCore.QRect(-240, 0, 240, 160))
    other = SimpleNamespace(geometry=lambda: QtCore.QRect(0, 0, 240, 160))
    portal = mock.Mock()
    monitors = [target, other]
    def deliver(**_kwargs):
        # Revocation of the QScreen wrapper can happen while the portal
        # request is waiting for its reply.
        if disconnected == 'removed-from-list':
            monitors.remove(target)  # The wrapper still exists, but is no longer live.
        else:
            screen = target if disconnected == 'requested' else other
            screen.geometry = mock.Mock(side_effect=RuntimeError('synthetic deleted QScreen'))
        return str(path)
    portal.side_effect = deliver
    helper = mock.Mock()
    monkeypatch.setattr(platform_support, 'IS_LINUX', True)
    monkeypatch.setattr(capture, 'qt_platform_name', lambda: 'wayland')
    monkeypatch.setattr(capture, 'portal_available', lambda: True)
    monkeypatch.setattr(capture, 'capture_with_portal', portal)
    monkeypatch.setattr(capture, 'capture_with_helper', helper)
    monkeypatch.setattr(QtWidgets.QApplication, 'screens', lambda: monitors)
    with pytest.raises(capture.CaptureError, match='does not include the requested screen'):
        capture.grab_screen(target, capture_mode='fullscreen')
    portal.assert_called_once_with(capture_mode='fullscreen')
    helper.assert_not_called()
    assert not path.exists()
