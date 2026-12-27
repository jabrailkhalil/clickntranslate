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


@pytest.mark.parametrize("revision", [1, main.HOTKEY_DEFAULTS_REVISION])
def test_bad_shortcut_types_cannot_register_key_codes_or_break_the_editor(temporary_profile, app, revision):
    path, launch = temporary_profile
    bad = dict(copy_hotkey=23, game_translate_hotkey=True, repeat_area_hotkey=["Ctrl+A"],
               translate_selection_hotkey=None, radial_menu_hotkey={"shortcut": "F1"})
    write_profile(path, dict(main.fresh_config("de"), hotkey_defaults_revision=revision, theme="winter_forest",
                             translate_hotkey="Ctrl+F10", area_result_compact="false", **bad))
    window = launch()
    window.show_settings()
    window.settings_window.show_hotkeys_screen()
    app.processEvents()
    stored = json.loads(path.read_text(encoding="utf-8"))
    for key in bad:
        assert window.config[key] == stored[key] == ""
        assert getattr(window.settings_window, key + "_input").hotkeyText() == ""
    assert stored["translate_hotkey"] == "Ctrl+F10" and stored["theme"] == "winter_forest"
    assert stored["area_result_compact"] is False
    assert not main.merge_config_defaults(stored)[1]


def test_palette_and_area_preferences_survive_relaunch_in_rtl(temporary_profile, app):
    from combo_popup import CHECKED_ROLE

    path, launch = temporary_profile
    write_profile(path, dict(main.fresh_config("en"), theme="sand", repeat_area_hotkey="Ctrl+Alt+R",
                             area_result_compact=True))
    window = launch()
    window.show_settings()
    combo = window.settings_window.theme_combo
    combo.setCurrentIndex(combo.findData("winter_forest"))
    wait_until(app, lambda: not window._ui_operation.active)
    window.set_interface_language("ar")
    window.close()
    assert json.loads(path.read_text(encoding="utf-8"))["theme"] == "winter_forest"
    fresh = launch()
    fresh.show_settings()
    picker = fresh.settings_window.theme_combo
    assert picker.currentData() == "winter_forest"
    assert picker.currentText() == settings.settings_text("ar", "theme_forest")
    assert fresh.settings_window.result_window_control._item("area_card").data(CHECKED_ROLE)
    assert fresh.config["repeat_area_hotkey"] == "Ctrl+Alt+R"
    fresh.theme_button.click()
    wait_until(app, lambda: not fresh._ui_operation.active)
    assert fresh.current_theme == "forest"


def test_invalid_fields_do_not_prevent_opening_the_rest_of_a_profile(temporary_profile, app):
    path, launch = temporary_profile
    valid = dict(main.fresh_config("fr"), main_translation_source_language="ja",
                 main_translation_target_language="ko", history=False,
                 translate_selection_hotkey="", toggle_window_hotkey="Ctrl+F10",
                 custom_extension={"retain": 123})
    broken = dict(valid, translator_engine=None, translation_defaults_language=[],
                  hotkey_defaults_revision=float("inf"), game_capture_interval_ms=float("inf"),
                  ocr_dim_strength=float("inf"), game_text_similarity="NaN",
                  game_overlay_opacity=[], copy_translated_text="false", start_minimized="false",
                  keep_visible_on_ocr=1, freeze_screen_on_ocr=None, copy_history="false")
    # A valid JSON exponent can overflow Python's float on decode.
    path.write_text(json.dumps(broken).replace("Infinity", "1e309"), encoding="utf-8")
    window = launch()
    stored = json.loads(path.read_text(encoding="utf-8"))
    for key in ("translator_engine", "hotkey_defaults_revision", "game_capture_interval_ms",
                "ocr_dim_strength", "game_text_similarity", "game_overlay_opacity"):
        assert stored[key] == main.DEFAULT_CONFIG[key]
    assert stored["translation_defaults_language"] == ""
    assert stored["keep_visible_on_ocr"] is True
    assert all(stored[key] is False for key in (
        "freeze_screen_on_ocr", "copy_history", "copy_translated_text", "start_minimized"))
    assert not main.merge_config_defaults(stored)[1]
    window.show_settings()
    window.set_interface_language("ar")
    window.show_main_screen()
    app.processEvents()
    window.close()
    reopened = launch()
    assert reopened._configured_main_translation_pair() == ("ja", "ko")
    for key in ("translate_selection_hotkey", "toggle_window_hotkey", "custom_extension", "history"):
        assert reopened.config[key] == valid[key]


@pytest.mark.parametrize("where", ["home", "settings", "welcome"])
@pytest.mark.parametrize("before,after,custom", [
    ("en", "ar", None), ("fr", "de", ("ja", "ko")), ("ar", "en", ("auto", "it"))])
def test_switching_ui_language_does_not_save_old_labels_as_new_codes(
        temporary_profile, app, monkeypatch, where, before, after, custom):
    path, launch = temporary_profile
    initial = main.fresh_config(before)
    if custom:
        initial["main_translation_source_language"], initial["main_translation_target_language"] = custom
    write_profile(path, initial)
    window = launch()
    monkeypatch.setattr(window, "_maybe_start_first_run_guide", lambda: None)
    window.show()
    window.text_input.setPlainText("Untouched draft")
    if where == "settings":
        window.show_settings()
    if where == "welcome":
        window._maybe_show_startup_news()
        welcome = window._startup_news_dialog
        welcome.flag_button.setCurrentIndex(welcome.flag_button.findData(after))
        welcome.skip_btn.click()
    else:
        window.set_interface_language(after)
    # A subsequent save while the relabeled page is visible must not
    # capture a stale, hidden language dropdown from an earlier visit.
    window.save_config()
    if where == "settings":
        window.show_main_screen()
    app.processEvents()
    expected = custom or ("en", after)
    stored = json.loads(path.read_text(encoding="utf-8"))
    assert (stored["main_translation_source_language"], stored["main_translation_target_language"]) == expected
    assert stored["selection_translate_target_language"] == after
    assert window.current_interface_language == after
    assert window.source_lang.currentText() == main.language_display_name(expected[0], after)
    assert window.target_lang.currentText() == main.language_display_name(expected[1], after)
    assert window.text_input.toPlainText() == "Untouched draft"
    window.close()
    reopened = launch()
    assert reopened.current_interface_language == after
    assert reopened._configured_main_translation_pair() == expected


@pytest.mark.parametrize("before,after", [("en", "ar"), ("ar", "en")])
def test_first_welcome_language_sets_the_new_home_direction(
        temporary_profile, app, monkeypatch, before, after):
    path, launch = temporary_profile
    write_profile(path, main.fresh_config(before))
    build_home = main.DarkThemeApp.init_ui

    def welcome_before_home(owner):
        # On the first run the modal card runs before the home controls are
        # constructed. Exercise that ordering without starting native services.
        welcome = main.WelcomeDialog(owner)
        welcome.flag_button.setCurrentIndex(welcome.flag_button.findData(after))
        welcome.skip_btn.click()
        welcome.deleteLater()
        build_home(owner)

    monkeypatch.setattr(main.DarkThemeApp, "init_ui", welcome_before_home)
    window = launch()
    expected = QtCore.Qt.RightToLeft if after == "ar" else QtCore.Qt.LeftToRight
    assert app.layoutDirection() == window.layoutDirection() == window.ui_root.layoutDirection() == expected
    assert window._configured_main_translation_pair()[1] == after
    assert json.loads(path.read_text(encoding="utf-8"))["interface_language"] == after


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


def test_temporary_migration_write_failure_keeps_the_loaded_profile(temporary_profile, caplog):
    path, launch = temporary_profile
    valid = {"interface_language": "de", "history": False, "toggle_window_hotkey": "Ctrl+F10",
             "main_translation_source_language": "ja", "main_translation_target_language": "ko"}
    write_profile(path, valid)
    original = path.read_bytes()
    with mock.patch.object(main, "write_json", side_effect=OSError(errno.ENOSPC, "disk full")):
        window = launch()
        assert window.current_interface_language == "de"
        assert window._configured_main_translation_pair() == ("ja", "ko")
        assert window.config["history"] is False
        assert path.read_bytes() == original
    assert "disk full" in caplog.text
    # A later ordinary save can persist the migration after the fault clears.
    window.close()
    stored = json.loads(path.read_text(encoding="utf-8"))
    assert all(stored[key] == value for key, value in valid.items())
    assert stored["hotkey_defaults_revision"] == main.HOTKEY_DEFAULTS_REVISION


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
