"""Closing to the tray and exiting have different translation lifetimes."""
import ctypes
from ctypes import wintypes
import threading
from unittest import mock

import pytest
from PyQt5 import QtCore, QtGui
from PyQt5.QtTest import QTest

import main
from test_desktop_ux import app, window


@pytest.mark.parametrize("background", [True, False])
def test_terminal_close_finishes_even_if_the_profile_is_no_longer_writable(
        window, caplog, background):
    event = QtGui.QCloseEvent()
    event.ignore()
    with (mock.patch("ocr_readiness.SERVICE.shutdown") as shutdown,
          mock.patch("mode_coordinator.stop_active_mode"),
          mock.patch.object(window, "tray_icon", create=True) as tray,
          mock.patch.object(window, "_background_services", background),
          mock.patch.object(window, "has_tray", return_value=False),
          mock.patch.object(window, "save_config", side_effect=PermissionError("read only")) as save):
        window.closeEvent(event)
    assert event.isAccepted()
    assert window.force_quit
    save.assert_called_once()
    assert shutdown.called is tray.hide.called is background
    assert "read only" in caplog.text


@pytest.mark.parametrize("during_startup", [False, True])
def test_native_activation_coalesces_broadcasts_and_waits_for_the_ready_window(
        window, app, monkeypatch, during_startup):
    message = wintypes.MSG()
    message.message = 0xC123
    monkeypatch.setattr(main, "_SHOW_WINDOW_MESSAGE_ID", message.message)
    monkeypatch.setattr(main, "_main_window_ref", None if during_startup else window)
    native = main._SingleInstanceMessageFilter()
    show = mock.Mock()
    monkeypatch.setattr(window, "show_window_from_tray", show)
    with mock.patch.object(main.QApplication, "topLevelWidgets", return_value=[window]):
        # A broadcast is received by all top-level windows, including hidden
        # settings and status widgets. A modal Welcome can already pump Qt.
        for handle in range(1, 6):
            message.hWnd = handle
            assert native.nativeEventFilter(b"windows_generic_MSG", ctypes.addressof(message))[0]
        app.processEvents()
        if during_startup:
            show.assert_not_called()
            main._main_window_ref = window
            native.set_ready()
            app.processEvents()
        show.assert_called_once_with(force_show=True)
        show.reset_mock()
        assert native.nativeEventFilter(b"windows_dispatcher_MSG", ctypes.addressof(message))[0]
        app.processEvents()
        show.assert_called_once_with(force_show=True)


def test_standalone_result_settings_do_not_start_background_services(
        window, app, monkeypatch):
    # A standalone OCR result opens this service-less settings host. Loading
    # the current profile or changing theme must not register another handler.
    load_config = main.DarkThemeApp.load_config

    def enabled_profile(host):
        load_config(host)
        host.config.update(desktop_assistant_enabled=True, selection_quick_translate_enabled=True,
                           radial_menu_enabled=True)

    monkeypatch.setattr(main.DarkThemeApp, "load_config", enabled_profile)
    monkeypatch.setattr(main, "hotkey_dispatcher", main._HotkeyDispatcher())
    monkeypatch.setattr(main, "hotkey_error_dispatcher", main._HotkeyErrorDispatcher())
    main.hotkey_dispatcher.triggered.connect(window._invoke_callback_safely)
    callback = mock.Mock()
    with (mock.patch("desktop_assistant.DesktopAssistant") as assistant,
          mock.patch("selection_quick_translate.SelectionQuickTranslateController") as selection,
          mock.patch("radial_menu.RadialMenuController") as radial):
        host = main.DarkThemeApp(background_services=False)
        try:
            with mock.patch.object(main, "LAYOUT_EDITOR_MODE", False):
                host.apply_theme()
                host._sync_selection_quick_translate()
                host._sync_radial_menu()
            main.hotkey_dispatcher.triggered.emit(callback)
            main.hotkey_error_dispatcher.registration_failed.emit("Ctrl+F1")
            assistant.assert_not_called()
            radial.assert_not_called()
            selection.assert_not_called()
            callback.assert_called_once_with()
            assert not getattr(host, "_pending_hotkey_registration_errors", [])
        finally:
            host.close()
            host.deleteLater()
            app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


@pytest.mark.parametrize('tray,backend_error', [(False, False), (False, True), (True, False)])
def test_close_only_cancels_main_translation_when_leaving_the_application(
        app, window, monkeypatch, tray, backend_error):
    entered, release = threading.Event(), threading.Event()
    cancelled = []

    def translate(*_args, cancel_callback, **_kwargs):
        entered.set()
        if not release.wait(4):
            raise TimeoutError('Test did not release its synthetic translator')
        cancelled.append(cancel_callback())
        if backend_error:
            raise TimeoutError('Synthetic translation timed out')
        return 'Synthetic translation'

    monkeypatch.setattr(main, '_resolve_translation_provider', lambda _owner, engine, *_: engine)
    monkeypatch.setattr(main.translater, 'translate_text', translate)
    monkeypatch.setattr(main, 'get_cached_config', lambda: dict(
        main.DEFAULT_CONFIG, translator_engine='Google', copy_translated_text=True))
    monkeypatch.setattr(window, 'has_tray', lambda: tray)
    window.text_input.setPlainText('Synthetic input')
    try:
        with (mock.patch('ocr_readiness.SERVICE.shutdown') as shutdown,
              mock.patch('mode_coordinator.stop_active_mode'),
              mock.patch.object(main, 'save_translation_history') as history,
              mock.patch.object(main, 'copy_result_text') as copy,
              mock.patch.object(main.QMessageBox, 'warning') as warning):
            window.translate_button.click()
            assert entered.wait(3)
            # Run the production close path, with only native teardown stubbed.
            with mock.patch.object(window, '_background_services', True):
                window.close_button.click()
            assert not window.isVisible()
            assert window.force_quit is not tray
            release.set()
            for _ in range(150):
                if not window._main_translation_running:
                    break
                QTest.qWait(20)
            assert not window._main_translation_running
            if tray:
                shutdown.assert_not_called()
                window.show()
                assert window.main_result_view.toPlainText() == 'Synthetic translation'
                history.assert_called_once()
                copy.assert_called_once()
            else:
                shutdown.assert_called_once()
                assert window.main_result_view.toPlainText() == ''
                history.assert_not_called()
                copy.assert_not_called()
            warning.assert_not_called()
            assert cancelled == [not tray]
    finally:
        release.set()


@pytest.mark.parametrize("quit_app", [False, True])
def test_terminal_close_retires_deferred_work_but_a_tray_hide_can_be_restored(
        window, app, monkeypatch, quit_app):
    monkeypatch.setattr(main, '_main_window_ref', window)
    monkeypatch.setattr(window, 'has_tray', lambda: True)
    monkeypatch.setattr(window, '_set_macos_dock_visible', mock.Mock())
    monkeypatch.setattr(window, '_maybe_start_first_run_guide', mock.Mock())
    quick = window._selection_quick_translate = mock.Mock()
    window._autostart_sync_pending = True
    revision = window._autostart_revision = 42
    window._update_recheck_timer = QtCore.QTimer(window)
    window._hotkey_registration_error_timer = QtCore.QTimer(window)
    timers = (window._guide_step_timer, window._hotkey_registration_error_timer,
              window._update_recheck_timer, window._status_dismiss)
    for timer in timers:
        timer.start(60000)
    late = mock.Mock()
    QtCore.QTimer.singleShot(0, main._show_running_instance)
    QtCore.QTimer.singleShot(0, lambda: window._invoke_callback_safely(late))
    window.force_quit = quit_app
    with (mock.patch('ocr_readiness.SERVICE.shutdown'),
          mock.patch('mode_coordinator.stop_active_mode')):
        window.close()
        assert not window.isVisible()
        app.processEvents()
    assert window.isVisible() is not quit_app
    assert late.called is not quit_app
    assert quick.dispose.called is quit_app
    assert window._autostart_sync_pending is not quit_app
    assert (window._autostart_revision != revision) is quit_app
    assert all(timer.isActive() is not quit_app for timer in timers)


def test_late_startup_and_worker_signals_cannot_reopen_ui_on_exit(
        window, monkeypatch, tmp_path):
    window.force_quit = True
    with (mock.patch('ocr_readiness.SERVICE.shutdown'),
          mock.patch('mode_coordinator.stop_active_mode')):
        window.close()
    window.config.update(last_seen_startup_news_id='', update_check_on_launch=True, notifications=True)
    window._launch_update_checked = False
    report = tmp_path / 'update-failure.txt'
    report.write_text('Keep for the next launch', encoding='utf-8')
    monkeypatch.setattr(main, 'get_data_file', lambda _name: str(report))
    monkeypatch.setattr(main.sys, 'frozen', True, raising=False)
    monkeypatch.setattr(main.portable_paths, 'is_windows_packaged', lambda: False)
    with (mock.patch.object(main.threading, 'Thread') as worker,
          mock.patch.object(main, 'WelcomeDialog') as news,
          mock.patch.object(window, '_settings_for_update') as settings,
          mock.patch.object(window, '_copy_notice') as notice,
          mock.patch.object(window, '_status_label') as status,
          mock.patch('styled_dialogs.position_popup_near_cursor'),
          mock.patch.object(main, 'show_translation_dialog') as result):
        window._maybe_check_updates_on_launch()
        window._maybe_show_startup_news()
        window._on_launch_update_found('9.9.9')
        window._show_pending_update_failure()
        window._show_copy_notification('en')
        window._show_copy_failure('en')
        window._on_show_status('Late')
        window._show_selection_translation('Late', True, 'en', 'Light')
    worker.assert_not_called()
    news.assert_not_called()
    settings.assert_not_called()
    notice.show_message.assert_not_called()
    status.show_status.assert_not_called()
    result.assert_not_called()
    assert report.is_file()


def test_terminal_close_retires_status_and_copy_notifications(window, app):
    window._on_show_status('Translating…')
    assert window._status_label.isVisible()
    window._show_copy_notification('en', force=True)
    assert window._copy_notice.isVisible()
    with (mock.patch('ocr_readiness.SERVICE.shutdown'),
          mock.patch('mode_coordinator.stop_active_mode')):
        window.force_quit = True
        window.close()
        app.processEvents()
    assert not window._copy_notice.isVisible()
    assert not window._copy_notice._dismiss.isActive()
    assert not window._status_label.isVisible()
