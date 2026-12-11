"""Verify that sleeping displays do not trigger repeated ScreenCaptureKit discovery."""
from contextlib import nullcontext
from types import SimpleNamespace
import sys
from unittest import mock

from PyQt5 import QtCore, QtGui
import pytest

import game_mode
import macos_capture
import macos_desktop
from test_desktop_ux import app
from test_dynamic_session_boundaries import live_overlays, CaptureWorker
from test_macos_capture import native


@pytest.mark.parametrize('fullscreen', [False, True])
@pytest.mark.parametrize('wake', ['same', 'replacement'])
def test_sleep_stops_discovery_and_worker_creation_but_wake_resumes_immediately(
        app, native, live_overlays, monkeypatch, fullscreen, wake):
    overlay = live_overlays(fullscreen)
    overlay._process_frame = mock.Mock()
    display = app.primaryScreen().geometry()
    state = {'sleep': False, 'active': 1}
    quartz = sys.modules['Quartz']
    quartz.CGDisplayBounds = lambda _: SimpleNamespace(
        origin=SimpleNamespace(x=display.x(), y=display.y()),
        size=SimpleNamespace(width=display.width(), height=display.height()))
    quartz.CGDisplayIsAsleep = lambda number: int(state['sleep'] and number == 1)
    quartz.CGDisplayIsOnline = lambda number: int(number == state['active'])
    granted = mock.Mock(return_value=True)
    monkeypatch.setattr(macos_desktop, 'permission_granted', granted)
    monkeypatch.setattr(game_mode.platform_support, 'IS_MAC', True)
    monkeypatch.setattr(macos_capture.platform, 'mac_ver', lambda: ('26.5.1',))
    monkeypatch.setitem(sys.modules, 'objc', SimpleNamespace(autorelease_pool=nullcontext))
    sample = QtGui.QImage(64, 32, QtGui.QImage.Format_RGB32)
    sample.fill(QtGui.QColor('#ee8529'))
    buffer = QtCore.QBuffer()
    assert buffer.open(QtCore.QIODevice.WriteOnly) and sample.save(buffer, 'PNG')
    bitmap = SimpleNamespace(representationUsingType_properties_=lambda *_: buffer.data())
    monkeypatch.setitem(sys.modules, 'AppKit', SimpleNamespace(
        NSBitmapImageFileTypePNG=1, NSBitmapImageRep=SimpleNamespace(
            alloc=lambda: SimpleNamespace(initWithCGImage_=lambda _image: bitmap))))

    def scan():
        type(overlay)._scan_once(overlay)
        worker = overlay._active_capture_worker
        if worker is not None:
            assert worker.wait(3000)
            app.processEvents()
        assert not overlay._workers and not overlay._capture_busy and not overlay._closed

    scan()
    assert overlay._process_frame.call_count == 1
    state['sleep'] = True
    scan()
    probes = granted.call_count
    for _ in range(12):
        scan()
    assert native.shareable.call_count == 1 and native.screenshot.call_count == 1
    assert granted.call_count == probes
    if wake == 'same':
        state['sleep'] = False
    else:
        # A detached display can keep a stale sleep flag. Do not ignore a
        # newly connected, awake panel occupying those desktop coordinates.
        state['active'] = 2
    scan()
    assert native.factory.call_count == 2 and native.screenshot.call_count == 2
    assert overlay._process_frame.call_count == 2
    assert overlay._native_capture._display_id == state['active']


def test_same_geometry_replacement_never_reuses_previous_filter(
        app, live_overlays, monkeypatch):
    overlay = live_overlays()
    monkeypatch.setattr(game_mode, '_MacOverlayCaptureWorker', CaptureWorker)
    screen = app.primaryScreen()
    game_mode._start_macos_capture(overlay, screen, overlay.region)
    previous = overlay._native_capture
    overlay._active_capture_worker.finished.emit()
    game_mode._start_macos_capture(overlay, mock.Mock(wraps=screen), overlay.region)
    assert overlay._native_capture is not previous
