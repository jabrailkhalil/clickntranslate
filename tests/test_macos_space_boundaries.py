"""Cocoa display transitions with injected WindowServer data, no desktop reads."""
import sys
from types import SimpleNamespace
from unittest import mock

import pytest
from PyQt5 import QtCore, QtGui, QtWidgets

import macos_desktop as desktop
import main
from test_desktop_ux import app
from test_macos_dynamic_spaces import cocoa


@pytest.fixture
def displays(cocoa, monkeypatch):
    cocoa.NSApplication.sharedApplication.return_value.currentSystemPresentationOptions.return_value = 0
    front = SimpleNamespace(processIdentifier=lambda: 17)
    cocoa.NSWorkspace.sharedWorkspace.return_value.frontmostApplication.return_value = front
    bounds = [QtCore.QRect(0, 0, 1440, 900), QtCore.QRect(-1200, -180, 1200, 800)]
    screens = [SimpleNamespace(geometry=lambda rect=rect: rect, availableGeometry=lambda rect=rect: rect,
                               deviceDescription=lambda i=i: {'NSScreenNumber': i + 1})
               for i, rect in enumerate(bounds)]
    cocoa.NSScreen = SimpleNamespace(screens=lambda: screens)
    windows = [{'kCGWindowOwnerPID': 17, 'kCGWindowLayer': 0, 'kCGWindowAlpha': 1,
                'kCGWindowBounds': dict(X=-1200, Y=-180, Width=1200, Height=800)}]
    def frame(number):
        x, y, width, height = bounds[number - 1].getRect()
        return SimpleNamespace(origin=SimpleNamespace(x=x, y=y), size=SimpleNamespace(width=width, height=height))

    quartz = SimpleNamespace(kCGWindowListOptionOnScreenOnly=1, kCGWindowListExcludeDesktopElements=16,
                             CGDisplayBounds=frame, CGWindowListCopyWindowInfo=lambda *_: windows)
    monkeypatch.setitem(sys.modules, 'Quartz', quartz)
    return SimpleNamespace(screens=screens, bounds=bounds, windows=windows)


def test_fullscreen_detection_skips_a_screen_in_the_middle_of_unplugging(displays):
    displays.screens.insert(0, SimpleNamespace(deviceDescription=lambda: {}))
    assert desktop._other_application_is_fullscreen()


def test_fullscreen_detection_handles_subpoint_rounding_and_hidden_windows(displays):
    window = displays.windows[0]
    window['kCGWindowBounds']['Width'] -= 0.25
    assert desktop._other_application_is_fullscreen()
    window['kCGWindowBounds']['Width'] += 0.25
    window['kCGWindowAlpha'] = 0
    assert not desktop._other_application_is_fullscreen()


def test_hotkey_panel_uses_the_games_monitor_without_moving_an_ordinary_restore(displays, monkeypatch):
    def at(point):
        return next((s for s in displays.screens if s.geometry().contains(point)), None)
    monkeypatch.setattr(QtGui.QGuiApplication, 'screens', lambda: displays.screens)
    monkeypatch.setattr(QtGui.QGuiApplication, 'screenAt', at)
    monkeypatch.setattr(QtGui.QCursor, 'pos', lambda: QtCore.QPoint(100, 100))
    widget = SimpleNamespace(size=lambda: QtCore.QSize(700, 400))
    original = QtCore.QPoint(50, 80)
    assert desktop.main_window_position(widget, original) == original
    over_game = desktop.main_window_position(widget, original, fullscreen=True)
    assert displays.bounds[1].contains(QtCore.QRect(over_game, widget.size()))
    assert desktop.main_window_position(widget, over_game, fullscreen=True) == over_game
    displays.screens.pop()
    recovered = desktop.main_window_position(widget, over_game)
    assert displays.bounds[0].contains(QtCore.QRect(recovered, widget.size()))


def _dispose_panel(app, owner):
    # A mocked Cocoa failure can keep the window alive in a traceback until
    # GC runs during native creation of the next test's main window.
    owner.close()
    owner.deleteLater()
    app.sendPostedEvents(owner, QtCore.QEvent.DeferredDelete)


@pytest.mark.parametrize('drag', [False, True])
def test_restoring_panel_preserves_only_intentional_moves(app, monkeypatch, drag):
    assert app.platformName() == 'offscreen'
    owner = QtWidgets.QWidget(None, QtCore.Qt.Window | QtCore.Qt.FramelessWindowHint)
    owner.resize(320, 200)
    owner._mac_fullscreen_panel = None
    desktop_position = QtCore.QPoint(25, 30)
    temporary = QtCore.QPoint(210, 170)
    user_choice = QtCore.QPoint(96, 90)
    monkeypatch.setattr(desktop, 'prepare_dynamic_window', lambda _: mock.Mock())
    monkeypatch.setattr(desktop, 'main_window_position',
                        lambda _widget, pos, fullscreen=False: temporary if fullscreen else pos)
    try:
        desktop.show_main_panel_over_fullscreen(owner, desktop_position)
        assert owner.pos() == temporary
        if drag:
            owner.move(user_choice)
        owner.hide()
        main.DarkThemeApp._restore_hidden_mac_panel(owner)
        assert owner._mac_fullscreen_panel is None
        assert owner._window_restore_position == owner.pos() == (user_choice if drag else desktop_position)
    finally:
        _dispose_panel(app, owner)


def test_restore_minimized_waiting_for_new_surface_uses_qt_instead_of_a_null_nswindow(monkeypatch):
    window = mock.Mock()
    window.isMinimized.return_value = True
    window.windowState.return_value = QtCore.Qt.WindowMinimized
    monkeypatch.setattr(desktop, '_native_window', lambda _: None)
    desktop.restore_minimized_window(window)
    window.setWindowState.assert_called_once_with(QtCore.Qt.WindowNoState)


@pytest.mark.parametrize("miniaturized", [True, False])
def test_restore_after_panel_swap_uses_the_state_of_the_current_nswindow(monkeypatch, miniaturized):
    native = mock.Mock()
    native.isMiniaturized.return_value = miniaturized
    window = mock.Mock()
    window.isMinimized.return_value = True
    window.windowState.return_value = QtCore.Qt.WindowMinimized | QtCore.Qt.WindowActive
    monkeypatch.setattr(desktop, '_native_window', lambda _: native)
    desktop.restore_minimized_window(window)
    if miniaturized:
        native.deminiaturize_.assert_called_once_with(None)
        window.setWindowState.assert_not_called()
    else:
        native.deminiaturize_.assert_not_called()
        window.setWindowState.assert_called_once_with(QtCore.Qt.WindowActive)


def test_app_deactivation_after_window_replacement_does_not_restore_stale_state_twice():
    native = mock.Mock()
    native.setLevel_.side_effect = RuntimeError('previous NSWindow has closed')
    owner = SimpleNamespace(_mac_summoned_window=(native, 3, 5))
    main.DarkThemeApp._restore_mac_space_if_inactive(owner)
    main.DarkThemeApp._restore_mac_space_if_inactive(owner)
    assert owner._mac_summoned_window is None
    native.setLevel_.assert_called_once_with(5)


def test_failed_fullscreen_conversion_restores_a_usable_main_window(monkeypatch, app, cocoa):
    assert app.platformName() == 'offscreen'
    owner = QtWidgets.QMainWindow()
    editor = QtWidgets.QLineEdit('Unsent message', owner)
    owner.setCentralWidget(editor)
    owner._window_restore_position = QtCore.QPoint(24, 50)
    owner._mac_fullscreen_panel = owner._mac_summoned_window = None
    owner._set_macos_dock_visible = owner._maybe_start_first_run_guide = mock.Mock()
    owner._restore_mac_space_if_inactive = mock.Mock()
    flags = owner.windowFlags()
    monkeypatch.setattr(main.platform_support, 'IS_MAC', True)
    monkeypatch.setattr(main, 'sys', SimpleNamespace(platform='darwin'))
    monkeypatch.setattr(main.QApplication, 'platformName', lambda *_: 'cocoa')
    monkeypatch.setattr(main.QTimer, 'singleShot', lambda *_: None)
    monkeypatch.setattr(desktop, '_native_window', lambda _: None)
    monkeypatch.setattr(desktop, 'prepare_dynamic_window', mock.Mock(side_effect=RuntimeError('surface lost')))
    try:
        main.DarkThemeApp.show_window_from_tray(owner, force_show=True)
        assert owner.isVisible() and not owner.isMinimized()
        assert owner.windowFlags() == flags and owner._mac_fullscreen_panel is None
        assert not owner.testAttribute(QtCore.Qt.WA_ShowWithoutActivating)
        assert owner.centralWidget() is editor and editor.text() == 'Unsent message'
    finally:
        _dispose_panel(app, owner)
