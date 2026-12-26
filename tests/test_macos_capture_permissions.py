"""Revoke access between live frames. Only synthetic workers on offscreen Qt."""
from types import SimpleNamespace
import sys
from unittest import mock

import pytest
from PyQt5 import QtCore, QtWidgets, sip

import game_mode
import macos_capture
import macos_desktop
import macos_permissions
import mode_coordinator
from test_desktop_ux import app
from test_dynamic_session_boundaries import live_overlays


@pytest.fixture
def revoked(monkeypatch, app):
    assert app.platformName() == 'offscreen'
    mode_coordinator._reset_for_tests()
    assert mode_coordinator.request_mode('game', game_mode.stop_game_mode)
    monkeypatch.setattr(game_mode, '_game_overlay_refs', [])
    monkeypatch.setattr(game_mode, '_game_fullscreen_ref', None)
    monkeypatch.setattr(game_mode, '_game_selector_ref', None)
    monkeypatch.setattr(macos_desktop, 'permission_granted', mock.Mock(return_value=False))
    monkeypatch.setattr(macos_desktop, 'request_permission', mock.Mock())
    monkeypatch.setattr(macos_permissions, 'show_screen_access_lost', mock.Mock(), raising=False)
    monkeypatch.setattr(macos_capture.OverlayCapture, '_capture_sck', mock.Mock())
    monkeypatch.setattr(macos_capture.OverlayCapture, '_capture_window_list', mock.Mock())
    monkeypatch.setitem(sys.modules, 'objc', SimpleNamespace())
    monkeypatch.setitem(sys.modules, 'AppKit', SimpleNamespace(
        NSBitmapImageRep=mock.Mock(), NSBitmapImageFileTypePNG=mock.Mock()))
    yield macos_permissions.show_screen_access_lost
    mode_coordinator._reset_for_tests()
    macos_capture.OverlayCapture._capture_sck.assert_not_called()
    macos_capture.OverlayCapture._capture_window_list.assert_not_called()
    macos_desktop.request_permission.assert_not_called()


def _start_capture(app, overlay):
    overlay._process_frame = mock.Mock()
    screen = app.primaryScreen()
    region = getattr(overlay, 'region', None) or screen.geometry()
    game_mode._start_macos_capture(overlay, screen, region)
    worker = overlay._active_capture_worker
    assert worker.wait(3000)


@pytest.mark.parametrize('mode', ['area', 'multiple_areas', 'fullscreen'])
def test_revoking_screen_access_stops_the_session_once_and_does_not_prompt(
        app, live_overlays, revoked, mode):
    overlay = live_overlays(mode == 'fullscreen')
    active = [overlay]
    if mode == 'fullscreen':
        game_mode._game_fullscreen_ref = overlay
    else:
        if mode == 'multiple_areas':
            active.append(live_overlays())
        game_mode._game_overlay_refs = list(active)
    for current in active:
        _start_capture(app, current)
    app.processEvents()
    assert mode_coordinator.active_mode() is None
    assert not game_mode._game_overlay_refs and game_mode._game_fullscreen_ref is None
    assert all(current._closed for current in active)
    for current in active:
        current._process_frame.assert_not_called()
        if not sip.isdeleted(current):
            type(current)._scan_once(current)
            assert not current._timer.isActive()
    assert macos_desktop.permission_granted.call_count == len(active)
    revoked.assert_called_once_with(overlay.language)


@pytest.mark.parametrize('action', ['stop', 'restart', 'pause'])
def test_permission_failure_queued_before_owner_change_cannot_stop_a_new_session(
        app, live_overlays, revoked, action):
    previous = live_overlays()
    game_mode._game_overlay_refs = [previous]
    _start_capture(app, previous)
    if action == 'pause':
        previous._toggle_pause()
    else:
        game_mode.stop_game_mode()
        if action == 'restart':
            assert mode_coordinator.request_mode('game', game_mode.stop_game_mode)
            replacement = live_overlays()
            game_mode._game_overlay_refs = [replacement]
    app.processEvents()
    revoked.assert_not_called()
    if action == 'restart':
        assert not replacement._closed and mode_coordinator.active_mode() == 'game'
    elif action == 'pause':
        assert previous.paused and not previous._closed


@pytest.mark.parametrize('lang', list(macos_permissions.TEXT))
def test_access_lost_notice_is_localized_and_non_activating(app, monkeypatch, lang):
    from macos_text import TEXT
    assert app.platformName() == 'offscreen'
    monkeypatch.setattr(macos_desktop, 'request_permission', mock.Mock())
    macos_permissions.show_screen_access_lost(lang)
    popup = app._macos_screen_notice
    try:
        assert popup.isVisible() and popup.text() == TEXT[lang]['screen_stopped']
        assert popup.testAttribute(QtCore.Qt.WA_ShowWithoutActivating)
        assert popup.windowFlags() & QtCore.Qt.WindowDoesNotAcceptFocus
        assert popup.testAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
        assert popup.focusPolicy() == QtCore.Qt.NoFocus
        assert any(screen.availableGeometry().contains(popup.geometry()) for screen in app.screens())
        assert not any(isinstance(widget, QtWidgets.QMessageBox) and widget.isVisible()
                       for widget in app.topLevelWidgets())
        macos_desktop.request_permission.assert_not_called()
    finally:
        popup.close()
        popup.deleteLater()
        app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
