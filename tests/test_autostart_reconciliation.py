"""Reconcile a portable Startup shortcut without touching the shell or registry."""
import json
import subprocess
from types import MethodType, SimpleNamespace
from unittest import mock

import pytest

import main
from test_desktop_ux import app, window


class _InlineProbe:
    def __init__(self, *, target, **_kwargs):
        self.target = target

    def start(self):
        self.target()


@pytest.fixture
def callbacks(monkeypatch):
    queue = []
    dispatcher = SimpleNamespace(triggered=SimpleNamespace(emit=queue.append))
    monkeypatch.setattr(main, 'hotkey_dispatcher', dispatcher)
    monkeypatch.setattr(main, 'threading', SimpleNamespace(Thread=_InlineProbe))
    return queue


@pytest.mark.parametrize('cached', [True, False])
@pytest.mark.parametrize('initial', [True, False])
def test_probe_refreshes_already_created_settings_without_writing_back(
        window, app, callbacks, monkeypatch, cached, initial):
    window.config.update(autostart=initial, autostart_backend=main.AUTOSTART_BACKEND)
    window.autostart = window._autostart_probe_stored_value = initial
    window._autostart_sync_pending = True
    write = mock.Mock()
    monkeypatch.setattr(window, 'set_autostart', write)
    monkeypatch.setattr(window, '_probe_portable_windows_autostart', lambda *_args: not initial)
    window._start_deferred_autostart_sync()
    window.settings_button.click()
    app.processEvents()
    assert window.settings_window.autostart_checkbox.isChecked() is initial
    if cached:
        window.settings_button.click()
    callback, = callbacks
    callback()
    if cached:
        window.settings_button.click()
    app.processEvents()
    assert window.config['autostart'] is window.autostart is not initial
    assert window.settings_window.autostart_checkbox.isChecked() is not initial
    write.assert_not_called()


@pytest.fixture
def profile(monkeypatch, tmp_path):
    """Use the production JSON load/save path across two simulated launches."""
    path = tmp_path / 'config.json'
    monkeypatch.setattr(main.platform_support, 'IS_WINDOWS', True)
    monkeypatch.setattr(main.platform_support, 'IS_MAC', False)
    monkeypatch.setattr(main.platform_support, 'IS_LINUX', False)
    monkeypatch.setattr(main.portable_paths, 'is_windows_packaged', lambda: False)
    monkeypatch.setattr(main, 'AUTOSTART_BACKEND', 'startup_shortcut')
    monkeypatch.setattr(main, 'get_data_file', lambda _name: str(path))
    monkeypatch.setattr('interface_direction.apply_interface_direction', mock.Mock())
    owner = SimpleNamespace(_capture_main_translation_languages=mock.Mock())
    for name in ('load_config', 'save_config', '_start_deferred_autostart_sync'):
        setattr(owner, name, MethodType(getattr(main.DarkThemeApp, name), owner))
    owner._probe_portable_windows_autostart = main.DarkThemeApp._probe_portable_windows_autostart
    return owner, path


@pytest.mark.parametrize('previous', [None, 'legacy_registry'])
def test_legacy_migration_survives_exit_before_background_probe(profile, callbacks, previous):
    owner, path = profile
    old = {'autostart': True}
    if previous is not None:
        old['autostart_backend'] = previous
    path.write_text(json.dumps(old), encoding='utf-8')
    owner.load_config()
    owner.save_config()
    owner.load_config()
    assert owner._autostart_probe_stored_backend != main.AUTOSTART_BACKEND
    with (mock.patch.object(main, '_read_autostart_shortcut', side_effect=[None, {'current': True}]),
          mock.patch.object(main, '_autostart_shortcut_matches_current', side_effect=bool),
          mock.patch.object(main, '_read_legacy_autostart_command', return_value=''),
          mock.patch.object(main, '_remove_legacy_autostart_command'),
          mock.patch.object(main, '_write_autostart_command') as write):
        owner._start_deferred_autostart_sync()
        write.assert_called_once_with(True)
        callback, = callbacks
        callback()
    persisted = json.loads(path.read_text(encoding='utf-8'))
    assert persisted['autostart_backend'] == main.AUTOSTART_BACKEND
    assert persisted['autostart'] is True


@pytest.mark.parametrize('initial', [{'autostart': False}, {}, {'autostart': True, 'autostart_backend': 'startup_shortcut'}])
def test_probe_does_not_create_a_shortcut_without_pending_migration(profile, callbacks, initial):
    owner, path = profile
    path.write_text(json.dumps(initial), encoding='utf-8')
    owner.load_config()
    with (mock.patch.object(main, '_read_autostart_shortcut', return_value=None),
          mock.patch.object(main, '_read_legacy_autostart_command', return_value=''),
          mock.patch.object(main, '_remove_legacy_autostart_command'),
          mock.patch.object(main, '_write_autostart_command') as write):
        owner._start_deferred_autostart_sync()
        callback, = callbacks
        callback()
    write.assert_not_called()
    assert owner.autostart is False


def test_shortcut_result_is_utf8_even_when_windows_uses_an_ansi_codepage(monkeypatch, tmp_path):
    path = tmp_path / "fake.lnk"
    path.touch()
    target = r"C:\Папка\日本語\ClicknTranslate.exe"
    data = json.dumps({'TargetPath': target, 'Arguments': '--autostart'}, ensure_ascii=False).encode('utf-8')

    def fake_shell(command, **kwargs):
        assert 'OutputEncoding' in command[-1]
        result = data.decode(kwargs.get('encoding') or 'cp1252', errors='replace')
        return subprocess.CompletedProcess(command, 0, stdout=result, stderr='')

    monkeypatch.setattr(main, '_autostart_shortcut_path', lambda: str(path))
    monkeypatch.setattr(subprocess, 'run', fake_shell)
    assert main._read_autostart_shortcut()['target'] == target


@pytest.mark.parametrize('failure', ['denied', 'broken-json', 'timeout'])
def test_unreadable_shortcut_is_not_a_stale_target_to_overwrite(
        profile, callbacks, monkeypatch, tmp_path, failure):
    owner, path = profile
    path.write_text(json.dumps({'autostart': True, 'autostart_backend': 'legacy_registry'}), encoding='utf-8')
    owner.load_config()
    shortcut = tmp_path / 'fake.lnk'
    shortcut.touch()
    monkeypatch.setattr(main, '_autostart_shortcut_path', lambda: str(shortcut))
    monkeypatch.setattr(main.sys, 'frozen', True, raising=False)
    failed = subprocess.CompletedProcess([], int(failure == 'denied'), stdout='invalid', stderr='denied')
    with (mock.patch.object(main, '_run_hidden_powershell', return_value=failed) as shell,
          mock.patch.object(main, '_read_legacy_autostart_command', return_value=''),
          mock.patch.object(main, '_remove_legacy_autostart_command') as remove,
          mock.patch.object(main, '_write_autostart_command') as write):
        if failure == 'timeout':
            shell.side_effect = subprocess.TimeoutExpired('fake', 15)
        owner._start_deferred_autostart_sync()
        for callback in callbacks:
            callback()
    write.assert_not_called()
    remove.assert_not_called()
    assert owner.config['autostart'] is True
    assert owner.config['autostart_backend'] == 'legacy_registry'


@pytest.mark.parametrize('failed_at', ['thread', 'write', 'verification'])
def test_optional_probe_failure_keeps_migration_pending_for_next_start(profile, callbacks, monkeypatch, failed_at):
    owner, path = profile
    path.write_text(json.dumps({'autostart': True, 'autostart_backend': 'legacy_registry'}), encoding='utf-8')
    owner.load_config()
    if failed_at == 'thread':
        monkeypatch.setattr(_InlineProbe, 'start', mock.Mock(side_effect=RuntimeError('Thread unavailable')))
    with (mock.patch.object(main, '_read_autostart_shortcut', return_value=None),
          mock.patch.object(main, '_read_legacy_autostart_command', return_value=''),
          mock.patch.object(main, '_remove_legacy_autostart_command'),
          mock.patch.object(main, '_write_autostart_command') as write):
        if failed_at == 'write':
            write.side_effect = PermissionError('Blocked in a test sandbox')
        owner._start_deferred_autostart_sync()
        for callback in callbacks:
            callback()
    owner.save_config()
    owner.load_config()
    assert owner._autostart_probe_stored_value is True
    assert owner._autostart_probe_stored_backend == 'legacy_registry'
