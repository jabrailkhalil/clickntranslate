"""ScreenCaptureKit/Quartz contracts using fake framework boundaries, not Cocoa QA."""

import os
import sys
import weakref
from contextlib import nullcontext
from types import SimpleNamespace
from unittest import mock

import pytest

import macos_capture as capture
import macos_desktop


@pytest.mark.parametrize('value,error,message', [
    ('image', None, None),
    (None, None, 'empty screen capture'),
    (None, SimpleNamespace(localizedDescription=lambda: 'permission revoked'), 'permission revoked'),
])
def test_completion_handles_success_empty_result_and_native_error(value, error, message):
    start = lambda callback: callback(value, error)
    if message:
        with pytest.raises(RuntimeError, match=message):
            capture._await_completion(start, lambda: False)
    else:
        assert capture._await_completion(start, lambda: False) == value


def test_cancelled_request_never_starts_native_capture():
    start = mock.Mock()
    with pytest.raises(capture.CaptureCancelled):
        capture._await_completion(start, lambda: True)
    start.assert_not_called()


def test_timeout_does_not_block_or_reuse_a_late_result():
    callbacks = []
    with pytest.raises(TimeoutError, match='timed out'):
        capture._await_completion(callbacks.append, lambda: False, timeout=0)
    callbacks[0]('late image', None)
    assert capture._await_completion(lambda done: done('new image', None), lambda: False) == 'new image'


def test_cancelled_callback_never_retains_a_late_native_frame():
    class Frame:
        pass

    callbacks = []
    with pytest.raises(capture.CaptureCancelled):
        capture._await_completion(callbacks.append, lambda: bool(callbacks))
    frame = Frame()
    ref = weakref.ref(frame)
    callbacks[0](frame, None)
    del frame
    assert ref() is None


@pytest.fixture
def native(monkeypatch):
    geometries = {1: (0, 0, 1920, 1080), 2: (-1280, -200, 1280, 800)}
    apps = [SimpleNamespace(processID=lambda: os.getpid()), SimpleNamespace(processID=lambda: 999999)]
    displays = [SimpleNamespace(displayID=lambda number=number: number) for number in geometries]
    content = SimpleNamespace(displays=lambda: displays, applications=lambda: apps)
    def bounds(number):
        x, y, width, height = geometries[number]
        return SimpleNamespace(origin=SimpleNamespace(x=x, y=y), size=SimpleNamespace(width=width, height=height))
    quartz = SimpleNamespace(CGDisplayBounds=bounds, CGRectMake=lambda *args: args)
    filter_object = mock.Mock()
    configuration = mock.Mock()
    factory = mock.Mock(return_value=filter_object)
    shareable = mock.Mock(side_effect=lambda done: done(content, None))
    screenshot = mock.Mock(side_effect=lambda _filter, _config, done: done('image', None))
    framework = SimpleNamespace(
        SCShareableContent=SimpleNamespace(getShareableContentWithCompletionHandler_=shareable),
        SCContentFilter=SimpleNamespace(alloc=lambda: SimpleNamespace(
            initWithDisplay_excludingApplications_exceptingWindows_=factory)),
        SCStreamConfiguration=SimpleNamespace(alloc=lambda: SimpleNamespace(init=lambda: configuration)),
        SCScreenshotManager=SimpleNamespace(captureImageWithFilter_configuration_completionHandler_=screenshot))
    monkeypatch.setitem(sys.modules, 'Quartz', quartz)
    monkeypatch.setitem(sys.modules, 'ScreenCaptureKit', framework)
    return SimpleNamespace(apps=apps, displays=displays, factory=factory,
                           configuration=configuration, shareable=shareable, screenshot=screenshot)


@pytest.mark.parametrize('density', [1, 1.5, 2])
def test_retina_region_on_left_display_excludes_our_entire_application(native, density):
    session = capture.OverlayCapture()
    screen = (-1280, -200, 1280, 800)
    region = (-1200, -100, 300, 150)
    assert session._capture_sck(screen, region, density, lambda: False) == 'image'
    native.factory.assert_called_once_with(native.displays[1], [native.apps[0]], [])
    native.configuration.setSourceRect_.assert_called_once_with((80, 100, 300, 150))
    native.configuration.setWidth_.assert_called_once_with(round(300 * density))
    native.configuration.setHeight_.assert_called_once_with(round(150 * density))
    native.configuration.setShowsCursor_.assert_called_once_with(False)
    native.configuration.setCapturesAudio_.assert_called_once_with(False)
    session._capture_sck(screen, region, density, lambda: False)
    assert native.shareable.call_count == 1
    session._capture_sck((0, 0, 1920, 1080), (10, 10, 200, 100), density, lambda: False)
    assert native.shareable.call_count == 2


@pytest.mark.parametrize('missing', ['application', 'display'])
def test_missing_exclusion_or_display_never_captures(native, missing):
    if missing == 'application':
        native.apps.pop(0)
    else:
        native.displays.clear()
    with pytest.raises(RuntimeError):
        capture.OverlayCapture()._capture_sck((0, 0, 1920, 1080), (10, 10, 100, 50), 1, lambda: False)
    native.screenshot.assert_not_called()


def test_native_filter_initialization_failure_never_launches_an_unfiltered_capture(native):
    native.factory.return_value = None
    with pytest.raises(RuntimeError, match='exclude'):
        capture.OverlayCapture()._capture_sck((0, 0, 1920, 1080), (10, 10, 100, 50), 1, lambda: False)
    native.screenshot.assert_not_called()


@pytest.mark.parametrize('when', ['before', 'during'])
def test_cached_filter_is_rejected_if_its_display_disappears_or_moves(native, when):
    session = capture.OverlayCapture()
    args = ((-1280, -200, 1280, 800), (-1200, -100, 300, 150), 2, lambda: False)
    assert session._capture_sck(*args) == 'image'
    quartz = sys.modules['Quartz']
    if when == 'before':
        quartz.CGDisplayIsActive = lambda number: number != 2
    else:
        def capture_while_repositioning(_filter, _config, done):
            quartz.CGDisplayBounds = lambda _: SimpleNamespace(
                origin=SimpleNamespace(x=100, y=0), size=SimpleNamespace(width=1280, height=800))
            done('stale image', None)
        native.screenshot.side_effect = capture_while_repositioning
    with pytest.raises(RuntimeError, match='display'):
        session._capture_sck(*args)
    assert native.screenshot.call_count == (1 if when == 'before' else 2)
    assert session._filter is None


def test_same_geometry_with_new_backing_scale_rebuilds_the_native_filter(native):
    session = capture.OverlayCapture()
    for scale in (2, 1, 1):
        session._capture_sck((0, 0, 1920, 1080), (10, 10, 100, 50), scale, lambda: False)
    assert native.factory.call_count == 2
    assert native.configuration.setWidth_.call_args == mock.call(100)


@pytest.mark.parametrize('foreign_windows', [[], [2, 3]])
def test_macos13_fallback_excludes_own_windows(monkeypatch, foreign_windows):
    windows = [{'owner': os.getpid(), 'number': 1}]
    windows.extend([{'number': 10}, {'owner': 500, 'number': 0}])
    windows.extend({'owner': -1, 'number': number} for number in foreign_windows)
    create = mock.Mock(return_value='image')
    quartz = SimpleNamespace(CGWindowListCopyWindowInfo=lambda *_: windows,
                             kCGWindowListOptionOnScreenOnly=1, kCGNullWindowID=0,
                             kCGWindowNumber='number', kCGWindowOwnerPID='owner',
                             CGRectMake=lambda *args: args, kCGWindowImageBestResolution=8,
                             CGWindowListCreateImageFromArray=create)
    monkeypatch.setitem(sys.modules, 'Quartz', quartz)
    if foreign_windows:
        assert capture.OverlayCapture._capture_window_list((-50, 20, 400, 300)) == 'image'
        create.assert_called_once_with((-50, 20, 400, 300), foreign_windows, 8)
    else:
        with pytest.raises(RuntimeError, match='No windows'):
            capture.OverlayCapture._capture_window_list((0, 0, 100, 100))
        create.assert_not_called()


def test_macos13_cancel_during_enumeration_never_reads_pixels(monkeypatch):
    windows = mock.Mock(return_value=[{'owner': 99, 'number': 4}])
    create = mock.Mock()
    quartz = SimpleNamespace(CGWindowListCopyWindowInfo=windows,
                             kCGWindowListOptionOnScreenOnly=1, kCGNullWindowID=0,
                             kCGWindowNumber='number', kCGWindowOwnerPID='owner',
                             CGRectMake=lambda *args: args, kCGWindowImageBestResolution=8,
                             CGWindowListCreateImageFromArray=create)
    monkeypatch.setitem(sys.modules, 'Quartz', quartz)
    with pytest.raises(capture.CaptureCancelled):
        capture.OverlayCapture._capture_window_list((0, 0, 100, 100), lambda: windows.called)
    create.assert_not_called()


@pytest.mark.parametrize('version', ['13.6', '14.4', '26.5.1'])
@pytest.mark.parametrize('cancel_during_encode', [True, False])
def test_public_capture_delivers_only_a_live_png_at_the_expected_scale(
        native, monkeypatch, version, cancel_during_encode):
    from PyQt5 import QtCore, QtGui

    pixels = QtGui.QImage(64, 32, QtGui.QImage.Format_RGB32)
    pixels.fill(QtGui.QColor('#432157'))
    buffer = QtCore.QBuffer()
    assert buffer.open(QtCore.QIODevice.WriteOnly) and pixels.save(buffer, 'PNG')
    encoded = mock.Mock(return_value=buffer.data())
    bitmap = SimpleNamespace(representationUsingType_properties_=encoded)
    cocoa = SimpleNamespace(NSBitmapImageFileTypePNG=1, NSBitmapImageRep=SimpleNamespace(
        alloc=lambda: SimpleNamespace(initWithCGImage_=lambda _image: bitmap)))
    monkeypatch.setitem(sys.modules, 'AppKit', cocoa)
    monkeypatch.setitem(sys.modules, 'objc', SimpleNamespace(autorelease_pool=nullcontext))
    monkeypatch.setattr(capture.platform, 'mac_ver', lambda: (version,))
    monkeypatch.setattr(macos_desktop, 'permission_granted', lambda kind: kind == 'screen')
    session = capture.OverlayCapture()
    fallback = mock.Mock(return_value='image')
    monkeypatch.setattr(session, '_capture_window_list', fallback)
    args = ((0, 0, 1920, 1080), (10, 10, 32, 16), 2)
    if cancel_during_encode:
        with pytest.raises(capture.CaptureCancelled):
            session.capture(*args, cancelled=lambda: encoded.called)
    else:
        image = session.capture(*args)
        assert image.size() == pixels.size() and image.devicePixelRatio() == 2
        assert image.pixelColor(31, 16) == QtGui.QColor('#432157')
    assert fallback.called == (version == '13.6')
    assert native.screenshot.called == (version != '13.6')
