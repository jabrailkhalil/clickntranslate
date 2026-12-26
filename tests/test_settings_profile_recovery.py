"""Exercise settings startup and transfer using only disposable profiles."""
import builtins
import errno
import json
import os
from pathlib import Path
from unittest import mock

import pytest
from PyQt5 import QtCore

import main
import settings_window as settings
import startup_dialogs
from test_desktop_ux import app
from test_ui_operations import wait_until


@pytest.fixture
def temporary_profile(app, tmp_path, monkeypatch):
    previous_direction = app.layoutDirection()
    previous_tooltips = app.property('buttonTooltipsEnabled')
    path = tmp_path / 'data' / 'config.json'
    path.parent.mkdir()
    monkeypatch.setattr(main.portable_paths, 'portable_base_dir', lambda: str(tmp_path))
    main.invalidate_config_cache()
    opened = []

    def launch():
        window = main.DarkThemeApp(background_services=False)
        opened.append(window)
        return window

    yield path, launch
    for window in opened:
        window.force_quit = True
        window.close()
        window.deleteLater()
    app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    app.processEvents()
    app.setLayoutDirection(previous_direction)
    app.setProperty('buttonTooltipsEnabled', previous_tooltips)
    main.invalidate_config_cache()


def write_profile(path, values):
    path.write_text(json.dumps(values, ensure_ascii=False), encoding='utf-8')


@pytest.mark.parametrize('failed_at', ['open', 'read'])
def test_startup_with_temporarily_unreadable_profile_does_not_replace_it(temporary_profile, failed_at, monkeypatch):
    path, launch = temporary_profile
    original = dict(main.fresh_config('de'), theme='Светлая', history=False, ui_scale_percent=130)
    write_profile(path, original)
    before = path.read_bytes()
    original_open = builtins.open
    error = PermissionError(errno.EACCES, 'temporary profile read refusal', str(path))

    def temporarily_denied(file, mode='r', *args, **kwargs):
        if Path(file) != path or 'r' not in mode:
            return original_open(file, mode, *args, **kwargs)
        if failed_at == 'open':
            raise error
        unreadable = mock.MagicMock()
        unreadable.__enter__.return_value.read.side_effect = error
        return unreadable

    failed_startup = None
    with monkeypatch.context() as patch:
        patch.setattr(main, 'open', temporarily_denied, raising=False)
        try:
            launch()
        except OSError as failure:
            failed_startup = failure
    # The disk still contains a complete, valid profile; writing defaults on a
    # read denial irreversibly discards it even if the directory is writable.
    persisted = json.loads(path.read_bytes())
    assert persisted['interface_language'] == 'de'
    assert persisted['theme'] == 'Светлая' and persisted['history'] is False
    assert path.read_bytes() == before
    assert failed_startup is not None
    reopened = launch()
    assert reopened.current_theme == 'Светлая'
    assert reopened.current_interface_language == 'de'
    assert reopened.config['history'] is False
    assert reopened.config['ui_scale_percent'] == 130


@pytest.mark.parametrize('automatic', [False, True])
def test_failed_startup_explains_the_problem_without_leaving_a_window(automatic, monkeypatch):
    monkeypatch.setattr(main, 'DarkThemeApp', mock.Mock(side_effect=main.StartupProfileUnavailable('unreadable')))
    warning = mock.Mock()
    monkeypatch.setattr(startup_dialogs, 'show_settings_read_error', warning)
    monkeypatch.setattr(main, '_started_from_autostart', lambda: automatic)
    assert main._open_startup_main_window() is None
    assert warning.call_count == (0 if automatic else 1)


@pytest.mark.parametrize('raw', [b'{"interface_language":"de",', b'[appearance]\ntheme='],
                         ids=['truncated-json', 'not-an-ini-profile'])
def test_invalid_active_file_recovers_defaults_and_can_start_again(temporary_profile, raw):
    path, launch = temporary_profile
    path.write_bytes(raw)
    window = launch()
    recovered = json.loads(path.read_bytes())
    assert window.current_interface_language == recovered['interface_language'] == main.DEFAULT_CONFIG['interface_language']
    assert window.current_theme == recovered['theme'] == main.DEFAULT_CONFIG['theme']
    window.close()
    assert launch().current_theme == recovered['theme']
    assert not list(path.parent.glob('.cnt-save-*.tmp'))


def test_startup_migrates_legacy_values_and_preserves_a_custom_hotkey(temporary_profile):
    path, launch = temporary_profile
    old = {
        'interface_language': 'de', 'theme': 'Светлая', 'game_capture_mode': 'fullscreen',
        'main_translation_source_language': 'es', 'main_translation_target_language': 'de',
        'toggle_window_hotkey': 'Ctrl+Shift+Y',
    }
    write_profile(path, old)
    window = launch()
    stored = json.loads(path.read_bytes())
    assert stored['game_capture_mode'] == 'region'
    assert stored['selection_translate_source_language'] == 'es'
    assert stored['selection_translate_target_language'] == 'de'
    assert stored['toggle_window_hotkey'] == 'Ctrl+Shift+Y'
    assert stored['interface_language'] == 'de' and window.current_theme == 'Светлая'
    window.close()
    assert launch().config['selection_translate_source_language'] == 'es'


@pytest.mark.parametrize('failure', ['truncated-json', 'ini', 'read-denied'])
def test_real_async_import_rejects_bad_file_and_roundtrips_a_saved_profile(
        app, temporary_profile, tmp_path, monkeypatch, failure):
    path, launch = temporary_profile
    starting = {'interface_language': 'de', 'theme': 'Светлая', 'history': False, 'ui_scale_percent': 125}
    changed = {'interface_language': 'en', 'theme': 'Темная', 'history': True, 'ui_scale_percent': 100}
    write_profile(path, dict(main.fresh_config('de'), **starting))
    window = launch()
    window.show()
    window.show_settings()
    saved = tmp_path / 'export.json'
    incoming = tmp_path / ('import.ini' if failure == 'ini' else 'import.json')
    valid_export = settings.settings_export_payload(changed)
    if failure == 'truncated-json':
        incoming.write_bytes(b'{"format":"clickntranslate-settings","settings":{"theme":')
    elif failure == 'ini':
        incoming.write_bytes(b'[appearance]\ntheme=')
    else:
        write_profile(incoming, valid_export)
    picked = [incoming]
    monkeypatch.setattr(settings.QtWidgets.QFileDialog, 'getSaveFileName', lambda *_: (str(saved), ''))
    monkeypatch.setattr(settings.QtWidgets.QFileDialog, 'getOpenFileName', lambda *_: (str(picked[0]), ''))
    information, warning = mock.Mock(), mock.Mock()
    monkeypatch.setattr(settings.QMessageBox, 'information', information)
    monkeypatch.setattr(settings.QMessageBox, 'warning', warning)

    def assert_profile(active, expected):
        stored = json.loads(path.read_bytes())
        assert {k: stored[k] for k in expected} == expected
        assert {k: active.config[k] for k in expected} == expected

    def wait_for_notice(notice, count):
        wait_until(app, lambda: notice.call_count == count and not window._ui_operation.active, timeout=8000)
        assert window.ui_root.updatesEnabled()

    window.settings_window.export_settings_btn.click()
    wait_for_notice(information, 1)
    exported = json.loads(saved.read_bytes())['settings']
    assert {k: exported[k] for k in starting} == starting
    original_bytes = path.read_bytes()
    original_open = Path.open

    def refuse_incoming(file, *args, **kwargs):
        if file == incoming:
            raise PermissionError(errno.EACCES, 'temporary export read refusal')
        return original_open(file, *args, **kwargs)

    with monkeypatch.context() as patch:
        if failure == 'read-denied':
            patch.setattr(Path, 'open', refuse_incoming)
        window.settings_window.import_settings_btn.click()
        wait_for_notice(warning, 1)
    assert path.read_bytes() == original_bytes
    assert information.call_count == 1
    assert_profile(window, starting)

    if failure == 'ini':
        incoming = tmp_path / 'valid-import.json'
        picked[0] = incoming
    write_profile(incoming, valid_export)
    window.settings_window.import_settings_btn.click()
    wait_for_notice(information, 2)
    assert_profile(window, changed)
    picked[0] = saved
    window.settings_window.import_settings_btn.click()
    wait_for_notice(information, 3)
    assert warning.call_count == 1
    assert_profile(window, starting)
    window.close()
    assert_profile(launch(), starting)


@pytest.mark.skipif(os.name != 'posix', reason='requires POSIX file permission modes')
def test_os_read_denial_leaves_the_settings_file_intact(temporary_profile):
    path, launch = temporary_profile
    write_profile(path, dict(main.fresh_config('en'), history=False, theme='Светлая'))
    saved = path.read_bytes()
    path.chmod(0)
    try:
        try:
            path.read_bytes()
        except PermissionError:
            pass
        else:
            pytest.skip('the test host does not enforce this file permission')
        with pytest.raises(main.StartupProfileUnavailable):
            launch()
    finally:
        path.chmod(0o600)
    assert path.read_bytes() == saved
    assert launch().current_theme == 'Светлая'


@pytest.mark.parametrize('lang', tuple(startup_dialogs.SETTINGS_READ_ERROR))
def test_startup_settings_warning_displays_localized_text_and_action(app, monkeypatch, lang):
    shown = []

    def show_without_waiting(box):
        box.show()
        app.processEvents()
        assert box.message_label.isVisible()
        shown.append(box.message_label.text())
        assert box.message_label.height() >= box.message_label.heightForWidth(box.message_label.width())
        assert getattr(box, '_dialog_language_code') == lang
        dismiss = box.button(box.Ok)
        assert dismiss.isVisible() and dismiss.isEnabled()
        dismiss.click()
        assert not box.isVisible()
        return 0

    monkeypatch.setattr(startup_dialogs.StyledMessageBox, 'exec_', show_without_waiting)
    startup_dialogs.show_settings_read_error(lang)
    assert shown == [startup_dialogs.SETTINGS_READ_ERROR[lang]]
