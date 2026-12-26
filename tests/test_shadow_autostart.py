"""Launch a real main window with a disposable login profile and no OS hooks."""
import json
from unittest import mock

import pytest
from PyQt5 import QtCore, QtWidgets
from PyQt5.QtTest import QTest

import main
from test_desktop_ux import app


class _ShownWindows(QtCore.QObject):
    def __init__(self):
        super().__init__()
        self.seen = []

    def eventFilter(self, obj, event):
        if event.type() == QtCore.QEvent.Show and isinstance(obj, (main.DarkThemeApp, main.WelcomeDialog)):
            self.seen.append(type(obj).__name__)
            if isinstance(obj, main.WelcomeDialog):
                # A regression in the modal constructor must fail, not hang CI.
                QtCore.QTimer.singleShot(0, obj.reject)
        return False


@pytest.fixture
def login(app, tmp_path, monkeypatch):
    directory = tmp_path / "data"
    directory.mkdir()
    path = directory / "config.json"
    previous = app.layoutDirection(), app.property("buttonTooltipsEnabled")
    monkeypatch.setattr(main.portable_paths, "portable_base_dir", lambda: str(tmp_path))
    monkeypatch.setattr(main, "LAYOUT_EDITOR_MODE", False)
    monkeypatch.setattr(main, "HotkeyListenerThread", mock.Mock())
    for method in ("create_tray_icon", "sync_autostart_state", "_start_deferred_autostart_sync",
                   "_sync_desktop_assistant", "_sync_selection_quick_translate", "_sync_radial_menu",
                   "_maybe_check_updates_on_launch"):
        monkeypatch.setattr(main.DarkThemeApp, method, mock.Mock(return_value=True))
    shown = _ShownWindows()
    app.installEventFilter(shown)
    windows = []

    def launch(*args, shadow=True, welcome=False, seen=main.STARTUP_NEWS_ID, tray=True):
        monkeypatch.setattr(main.sys, "argv", ["main.py", *args])
        profile = dict(main.fresh_config("en"), autostart=True, start_minimized=shadow,
                       show_update_info=welcome, last_seen_startup_news_id=seen,
                       first_run_guide_pending=False, first_run_guide_completed=True)
        path.write_text(json.dumps(profile), encoding="utf-8")
        main.invalidate_config_cache()
        window = main._open_startup_main_window()
        windows.append(window)
        window.tray_icon = mock.Mock()
        window.tray_available = tray
        if main._should_start_in_shadow_mode(window.start_minimized, "--show-after-update" in args):
            window.minimize_to_tray()
        else:
            window.show()
        return window, shown.seen

    yield launch
    app.removeEventFilter(shown)
    for window in windows:
        window.force_quit = True
        window._background_services = False
        window.close()
        window.deleteLater()
    app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    app.processEvents()
    app.setLayoutDirection(previous[0])
    app.setProperty("buttonTooltipsEnabled", previous[1])
    main.invalidate_config_cache()


@pytest.mark.parametrize("welcome,seen", [(True, ""), (False, ""), (False, main.STARTUP_NEWS_ID)])
def test_shadow_login_never_flashes_welcome_or_home(login, welcome, seen):
    window, shown = login("--autostart", welcome=welcome, seen=seen)
    QTest.qWait(450)
    assert shown == []
    assert not window.isVisible() and not window._guide_active
    assert window.config["show_update_info"] is welcome
    assert window.config["last_seen_startup_news_id"] == seen
    window.show_window_from_tray(force_show=True)
    QTest.qWait(50)
    assert window.isVisible() and not window.isMinimized()


@pytest.mark.parametrize("args,shadow", [((), True), (("--autostart",), False)])
def test_interactive_start_or_opt_out_still_opens_normally(login, args, shadow):
    window, shown = login(*args, shadow=shadow, welcome=True)
    QTest.qWait(30)
    assert shown == ["WelcomeDialog", "DarkThemeApp"]
    assert window.isVisible()


def test_shadow_start_keeps_hotkey_conflicts_until_user_opens_home(login, monkeypatch):
    window, shown = login("--autostart")
    error = mock.Mock()
    monkeypatch.setattr(window, "_show_hotkey_error_dialog", error)
    window._on_hotkey_registration_failed("Ctrl+Alt+F22")
    QTest.qWait(200)
    assert shown == []
    error.assert_not_called()
    window.show_window_from_tray(force_show=True)
    QTest.qWait(300)
    error.assert_called_once()
    assert "Ctrl+Alt+F22" in error.call_args.args[1]


@pytest.mark.skipif(not main.platform_support.IS_WINDOWS, reason="Late Windows shell")
def test_shadow_login_while_explorer_is_starting_stays_off_taskbar(login, monkeypatch):
    shell = mock.Mock(return_value=False)
    monkeypatch.setattr(QtWidgets.QSystemTrayIcon, "isSystemTrayAvailable", shell)
    window, shown = login("--autostart", tray=False)
    QTest.qWait(50)
    assert shown == [] and window.isHidden()
    shell.return_value = True
    assert window.has_tray()
    window.toggle_window_visibility()
    assert window.isVisible() and not window.isMinimized()
    window.toggle_window_visibility()
    assert window.isHidden()
