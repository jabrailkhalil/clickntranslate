"""A rejected settings import must leave the running profile and OS state intact."""
import copy
import json
from unittest import mock

import pytest
from PyQt5 import QtWidgets, QtCore

import main
import settings_window as sw
from test_desktop_ux import app


class ImportOwner(QtWidgets.QWidget):
    save_config = main.DarkThemeApp.save_config

    def __init__(self):
        super().__init__()
        self.config = main.fresh_config('en')
        self.current_theme = self.config['theme']
        self.current_interface_language = 'en'
        self.start_minimized = False
        self.translation_mode = self.config['translation_mode']
        self.autostart = False
        self.set_autostart = mock.Mock(return_value=True)
        self.restart_all_hotkey_listeners = mock.Mock()
        self.apply_theme = mock.Mock()
        self.refresh_interface_language_ui = mock.Mock()
        self._sync_selection_quick_translate = mock.Mock()


class ImportPanel(QtWidgets.QWidget):
    import_settings = sw.SettingsWindow.import_settings

    def __init__(self, owner, export_path):
        super().__init__(owner)
        self.parent = owner
        self._settings_default_export_path = lambda: str(export_path)
        self.init_ui = mock.Mock()
        self.apply_theme = mock.Mock()
        self._set_settings_page = mock.Mock()


@pytest.fixture
def import_context(app, tmp_path, monkeypatch):
    export_path = tmp_path/'import.json'
    export_path.write_text(json.dumps(sw.settings_export_payload({
        'interface_language': 'ar', 'theme': 'Темная',
        'button_tooltips_enabled': False, 'autostart': True,
        'copy_history': False,
    })), encoding='utf-8')
    config_path = tmp_path/'config.json'
    owner = ImportOwner()
    panel = ImportPanel(owner, export_path)
    config_path.write_text(json.dumps(owner.config), encoding='utf-8')
    old_tooltips = app.property('buttonTooltipsEnabled')
    app.setProperty('buttonTooltipsEnabled', True)
    monkeypatch.setattr(main, 'get_data_file', lambda _name: str(config_path))
    monkeypatch.setattr(sw.QtWidgets.QFileDialog, 'getOpenFileName', lambda *_args: (str(export_path), ''))
    with mock.patch.object(sw.QMessageBox, 'warning') as warning, \
            mock.patch.object(sw.QMessageBox, 'information') as information:
        yield owner, panel, config_path, warning, information
    app.setProperty('buttonTooltipsEnabled', old_tooltips)
    owner.deleteLater()
    app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    app.processEvents()


@pytest.mark.parametrize('error', [OSError('disk full'), PermissionError('locked config')])
def test_failed_import_restores_runtime_profile_without_changing_autostart(import_context, app, error):
    owner, panel, path, warning, information = import_context
    original_config = owner.config
    original_values = copy.deepcopy(owner.config)
    original_bytes = path.read_bytes()
    with mock.patch.object(main, 'write_json', side_effect=error):
        assert panel.import_settings() is None
    warning.assert_called_once()
    information.assert_not_called()
    assert path.read_bytes() == original_bytes
    assert owner.config is original_config
    assert owner.config == original_values
    assert owner.current_interface_language == 'en'
    assert owner.current_theme == original_values['theme']
    assert owner.autostart is False
    assert app.property('buttonTooltipsEnabled') is True
    owner.set_autostart.assert_not_called()
    owner.restart_all_hotkey_listeners.assert_not_called()
    owner.apply_theme.assert_not_called()
    panel.init_ui.assert_not_called()


def test_successful_import_commits_before_changing_autostart_and_refreshing_ui(import_context, app):
    owner, panel, path, warning, information = import_context
    def apply_autostart(enabled):
        persisted = json.loads(path.read_text(encoding='utf-8'))
        assert persisted['interface_language'] == 'ar'
        assert persisted['autostart'] is enabled
        return enabled
    owner.set_autostart.side_effect = apply_autostart
    assert panel.import_settings().name == 'import.json'
    warning.assert_not_called()
    information.assert_called_once()
    assert owner.config['interface_language'] == 'ar'
    assert owner.config['copy_history'] is False
    assert owner.current_theme == 'Темная'
    assert app.property('buttonTooltipsEnabled') is False
    owner.set_autostart.assert_called_once_with(True)
    owner.restart_all_hotkey_listeners.assert_called_once_with()
    panel.init_ui.assert_called_once_with()


def test_refused_profile_write_does_not_apply_imported_shortcuts(import_context):
    owner, panel, path, warning, information = import_context
    before = owner.config
    owner.save_config = mock.Mock(return_value=False)
    original = path.read_bytes()
    assert panel.import_settings() is None
    assert owner.config is before and path.read_bytes() == original
    owner.set_autostart.assert_not_called()
    owner.restart_all_hotkey_listeners.assert_not_called()
    owner.apply_theme.assert_not_called()
    warning.assert_called_once()
    information.assert_not_called()


@pytest.mark.parametrize("mac,first,second", [
    (False, "Ctrl+Alt+F21", "Ctrl+Alt+F21"),
    (False, "Ctrl+Enter", "Ctrl+Return"),
    (False, "Ctrl, Ctrl", "control, control"),
    (True, "Ctrl+Enter", "Ctrl+Return"),
])
def test_conflicting_import_reverts_only_affected_shortcuts_and_reports_them(
        import_context, monkeypatch, mac, first, second):
    owner, panel, path, warning, information = import_context
    monkeypatch.setattr(sw.platform_support, 'IS_WINDOWS', not mac)
    monkeypatch.setattr(sw.platform_support, 'IS_MAC', mac)
    monkeypatch.setattr(sw.platform_support, 'IS_LINUX', False)
    before = owner.config.copy()
    # Restoring the first binding would collide with the requested third.
    # The other edits, including two deliberately cleared bindings, are safe.
    payload = sw.settings_export_payload(dict(
        before, interface_language="ru", copy_hotkey=first, translate_hotkey=second,
        fullscreen_translate_hotkey=before["copy_hotkey"], game_translate_hotkey="Ctrl+F17",
        translate_selection_hotkey="", translate_replace_selection_hotkey="",
    ))
    (path.parent / "import.json").write_text(json.dumps(payload), encoding="utf-8")
    assert panel.import_settings() is not None
    saved = json.loads(path.read_text(encoding="utf-8"))
    for key in ("copy_hotkey", "translate_hotkey", "fullscreen_translate_hotkey"):
        assert saved[key] == owner.config[key] == before[key]
    assert saved["interface_language"] == "ru"
    assert saved["game_translate_hotkey"] == "Ctrl+F17"
    assert saved["translate_selection_hotkey"] == saved["translate_replace_selection_hotkey"] == ""
    owner.restart_all_hotkey_listeners.assert_called_once_with()
    warning.assert_called_once()
    information.assert_not_called()
    message = warning.call_args.args[-1]
    for label in ("copy_hotkey_label", "translate_hotkey_label", "fullscreen_translate_label"):
        assert sw.settings_text("ru", label).rstrip(":") in message


@pytest.mark.parametrize("locale", main.INTERFACE_LANGUAGE_BY_CODE)
def test_import_exchanges_nonempty_shortcuts_and_keeps_cleared_ones(import_context, locale, monkeypatch):
    owner, panel, path, warning, information = import_context
    monkeypatch.setattr(sw.platform_support, 'IS_WINDOWS', True)
    monkeypatch.setattr(sw.platform_support, 'IS_MAC', False)
    monkeypatch.setattr(sw.platform_support, 'IS_LINUX', False)
    before = owner.config.copy()
    payload = sw.settings_export_payload(dict(
        before, interface_language=locale, copy_hotkey=before["translate_hotkey"],
        translate_hotkey=before["copy_hotkey"], translate_selection_hotkey="",
        translate_replace_selection_hotkey="", game_translate_hotkey="",
    ))
    (path.parent / "import.json").write_text(json.dumps(payload), encoding="utf-8")
    assert panel.import_settings() is not None
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["interface_language"] == locale
    assert saved["copy_hotkey"] == before["translate_hotkey"]
    assert saved["translate_hotkey"] == before["copy_hotkey"]
    assert saved["translate_selection_hotkey"] == saved["translate_replace_selection_hotkey"] == ""
    assert saved["game_translate_hotkey"] == ""
    owner.restart_all_hotkey_listeners.assert_called_once_with()
    warning.assert_not_called()
    information.assert_called_once()


def test_restore_shortcut_conflict_keeps_previous_disabled_binding_and_ignores_linux(monkeypatch):
    profile = {"copy_hotkey": "Ctrl+Return", "translate_hotkey": "Ctrl+Enter"}
    previous = {"copy_hotkey": "", "translate_hotkey": "Ctrl+Alt+T"}
    monkeypatch.setattr(sw.platform_support, "IS_LINUX", True)
    untouched = profile.copy()
    assert not sw._resolve_import_shortcuts(profile, previous)
    assert profile == untouched
    monkeypatch.setattr(sw.platform_support, "IS_LINUX", False)
    monkeypatch.setattr(sw.platform_support, "IS_WINDOWS", True)
    monkeypatch.setattr(sw.platform_support, "IS_MAC", False)
    assert sw._resolve_import_shortcuts(profile, previous) == ("copy_hotkey", "translate_hotkey")
    assert profile == previous


def test_declined_autostart_persists_the_actual_disabled_state(import_context):
    owner, panel, path, warning, information = import_context
    owner.set_autostart.return_value = False
    assert panel.import_settings() is not None
    assert owner.autostart is False
    assert owner.config['autostart'] is False
    assert json.loads(path.read_text(encoding='utf-8'))['autostart'] is False
    warning.assert_called_once()
    information.assert_not_called()


def test_unchanged_autostart_is_not_written_to_the_operating_system(import_context):
    owner, panel, path, warning, information = import_context
    payload = sw.settings_export_payload({'interface_language': 'ar', 'autostart': False})
    path.with_name('import.json').write_text(json.dumps(payload), encoding='utf-8')
    assert panel.import_settings() is not None
    owner.set_autostart.assert_not_called()
    assert json.loads(path.read_text(encoding='utf-8'))['autostart'] is False
    warning.assert_not_called()
    information.assert_called_once()


@pytest.mark.parametrize('locale', ('en', 'ru', 'de', 'es', 'fr', 'zh', 'pt', 'it', 'ar', 'tr', 'hi', 'id'))
@pytest.mark.parametrize('failure', ('declined', 'raised', 'correction_write'))
def test_autostart_followup_failure_finishes_the_committed_import(import_context, locale, failure):
    owner, panel, path, warning, information = import_context
    path.with_name('import.json').write_text(json.dumps(sw.settings_export_payload({
        'interface_language': locale, 'autostart': True, 'copy_history': False,
    })), encoding='utf-8')
    owner.set_autostart.return_value = False
    if failure == 'raised':
        owner.set_autostart.side_effect = OSError('audit-only OS failure')
    writer = main.write_json
    writes = []
    def publish(*args, **kwargs):
        writes.append(True)
        if failure == 'correction_write' and len(writes) > 1:
            raise PermissionError('audit-only correction write failure')
        return writer(*args, **kwargs)
    with mock.patch.object(main, 'write_json', side_effect=publish):
        imported = panel.import_settings()
    assert imported is not None and imported.name == 'import.json'
    assert owner.current_interface_language == locale
    assert owner.config['copy_history'] is False
    assert owner.autostart is False and owner.config['autostart'] is False
    persisted = json.loads(path.read_text(encoding='utf-8'))
    assert persisted['interface_language'] == locale and persisted['copy_history'] is False
    assert persisted['autostart'] is (failure == 'correction_write')
    owner.restart_all_hotkey_listeners.assert_called_once_with()
    owner._sync_selection_quick_translate.assert_called_once_with()
    owner.refresh_interface_language_ui.assert_called_once_with()
    owner.apply_theme.assert_called_once_with()
    panel.init_ui.assert_called_once_with()
    panel.apply_theme.assert_called_once_with()
    warning.assert_called_once()
    assert sw.settings_text(locale, 'settings_imported') in warning.call_args.args[2]
    assert 'audit-only' not in warning.call_args.args[2]
    information.assert_not_called()


def test_native_autostart_error_keeps_the_previous_actual_state_during_import(import_context):
    owner, panel, path, warning, information = import_context
    owner.set_autostart = main.DarkThemeApp.set_autostart.__get__(owner)
    with mock.patch.object(main.platform_support, 'IS_MAC', False), \
         mock.patch.object(main.platform_support, 'IS_LINUX', False), \
         mock.patch.object(main.portable_paths, 'is_windows_packaged', return_value=False), \
         mock.patch.object(main, '_write_autostart_command', side_effect=PermissionError('audit-only denied')):
        assert panel.import_settings() is not None
    assert owner.autostart is False
    assert json.loads(path.read_text(encoding='utf-8'))['autostart'] is False
    panel.init_ui.assert_called_once_with()
    owner.restart_all_hotkey_listeners.assert_called_once_with()
    warning.assert_called_once()
    information.assert_not_called()
