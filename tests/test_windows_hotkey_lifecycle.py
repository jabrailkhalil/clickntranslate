"""Hotkey lifecycle contracts using fake WinAPI or Carbon, never OS shortcuts."""
import ctypes
import threading
from types import SimpleNamespace
from unittest import mock

import pytest
from PyQt5 import QtWidgets
from PyQt5.QtTest import QTest

import main
from test_desktop_ux import app, window


class FakeUser32:
    def __init__(self, *, success=True, fail_loop=False):
        self.success, self.fail_loop = success, fail_loop
        self.registered = threading.Event()
        self.owner = None
        self.calls = []

    def RegisterHotKey(self, hwnd, identifier, modifiers, key):
        self.calls.append(('register', threading.get_ident(), identifier))
        if self.success:
            self.owner = threading.get_ident()
        self.registered.set()
        return int(self.success)

    def UnregisterHotKey(self, hwnd, identifier):
        self.calls.append(('unregister', threading.get_ident(), identifier))
        if self.owner != threading.get_ident():
            return 0  # Windows thread-owned hotkeys cannot be freed by the GUI.
        self.owner = None
        return 1

    def MsgWaitForMultipleObjects(self, *_args):
        if self.fail_loop:
            raise OSError('simulated message pump failure')
        threading.Event().wait(.002)
        return 258

    def PeekMessageW(self, *_args):
        return 0


@pytest.fixture
def fake_api(monkeypatch):
    user = FakeUser32()
    kernel = SimpleNamespace(GetCurrentThread=lambda: 1, SetThreadPriority=lambda *args: 1)
    monkeypatch.setattr(main.ctypes, 'windll', SimpleNamespace(user32=user, kernel32=kernel), raising=False)
    monkeypatch.setattr(main.platform_support, 'IS_MAC', False)
    return user


def test_listener_unregisters_on_its_registering_thread_before_replacement(fake_api):
    caller = threading.get_ident()
    for _ in range(3):
        fake_api.registered.clear()
        listener = main.HotkeyListenerThread('Ctrl+Alt+F23', lambda: None)
        listener.start()
        assert fake_api.registered.wait(2)
        listener.stop()
        listener.join(timeout=1)
        assert not listener.is_alive() and fake_api.owner is None
        register, unregister = fake_api.calls[-2:]
        assert register[1] == unregister[1] != caller
        assert not listener._registered


def test_message_pump_failure_still_releases_the_thread_owned_key(fake_api):
    fake_api.fail_loop = True
    listener = main.HotkeyListenerThread('Ctrl+Alt+F23', lambda: None)
    listener.start()
    listener.join(timeout=1)
    assert not listener.is_alive() and fake_api.owner is None
    assert [call[0] for call in fake_api.calls] == ['register', 'unregister']


def test_cancelled_listener_does_not_register_after_stop(fake_api):
    listener = main.HotkeyListenerThread('Ctrl+Alt+F23', lambda: None)
    listener.stop()
    listener.start()
    listener.join(timeout=1)
    assert not fake_api.calls


def test_failed_registration_never_unregisters_another_listeners_key(fake_api):
    fake_api.success = False
    listener = main.HotkeyListenerThread('Ctrl+Alt+F23', lambda: None)
    listener.start()
    listener.join(timeout=1)
    assert [call[0] for call in fake_api.calls] == ['register']
    assert not listener._registered


def test_queued_action_after_stop_is_ignored_and_recording_shortcuts_does_not_launch(app):
    callback = mock.Mock()
    listener = main.HotkeyListenerThread('Ctrl+Alt+F23', callback)
    editor = QtWidgets.QKeySequenceEdit()
    with mock.patch.object(main.QApplication, 'focusWidget', return_value=editor):
        listener._invoke()
    callback.assert_not_called()
    with mock.patch.object(main.QApplication, 'focusWidget', return_value=None):
        listener._invoke()
    callback.assert_called_once_with()
    listener.stop()
    listener._invoke()
    callback.assert_called_once_with()
    editor.deleteLater()


def test_recorded_key_is_not_replayed_when_focus_moves_before_delivery(app, monkeypatch):
    dispatch = main._HotkeyDispatcher()
    monkeypatch.setattr(main, 'hotkey_dispatcher', dispatch)
    monkeypatch.setattr(app, '_hotkey_focus_dispatcher', None, raising=False)
    dispatch.track_editor_focus(app)
    queued = []
    dispatch.triggered.connect(queued.append)
    callback = mock.Mock()
    listener = main.HotkeyListenerThread('Ctrl+F9', callback)
    dialog = QtWidgets.QDialog()
    recorder = QtWidgets.QKeySequenceEdit(dialog)
    plain = QtWidgets.QLineEdit(dialog)
    layout = QtWidgets.QVBoxLayout(dialog)
    layout.addWidget(recorder)
    layout.addWidget(plain)
    try:
        dialog.show()
        dialog.activateWindow()
        recorder.setFocus()
        app.processEvents()
        assert dispatch.recording_shortcut
        listener._queue_invoke()
        plain.setFocus()
        assert not dispatch.recording_shortcut
        app.processEvents()
        assert queued == []
        listener._queue_invoke()
        assert len(queued) == 1
        queued.pop()()
        callback.assert_called_once_with()
    finally:
        app.focusChanged.disconnect(dispatch._editor_focus_changed)
        dialog.close()
        dialog.deleteLater()


BINDINGS = (
    ('copy_hotkey', 'save_copy_hotkey', 'launch_copy', 1),
    ('translate_hotkey', 'save_translate_hotkey', 'launch_translate', 2),
    ('fullscreen_translate_hotkey', 'save_fullscreen_translate_hotkey', 'launch_fullscreen_translate', 3),
    ('translate_selection_hotkey', 'save_translate_selection_hotkey', 'launch_translate_selection', 4),
    ('translate_replace_selection_hotkey', 'save_translate_replace_selection_hotkey', 'launch_translate_replace_selection', 6),
    ('toggle_window_hotkey', 'save_toggle_window_hotkey', 'toggle_window_visibility', 5),
    ('game_translate_hotkey', 'save_game_translate_hotkey', 'launch_game_translate', 7),
    ('radial_menu_hotkey', 'save_radial_menu_hotkey', 'show_radial_menu', 8),
)


@pytest.fixture
def windows_hotkey_settings(window, monkeypatch):
    monkeypatch.setattr(main.platform_support, 'IS_WINDOWS', True)
    monkeypatch.setattr(main.platform_support, 'IS_MAC', False)
    monkeypatch.setattr(main.platform_support, 'IS_LINUX', False)
    window.show_settings()
    settings = window.settings_window
    settings.show_hotkeys_screen()
    return settings


@pytest.mark.parametrize('binding', BINDINGS, ids=lambda item: item[0])
def test_preview_and_layout_modes_save_preferences_without_registering_keys(window, windows_hotkey_settings, binding):
    key, method, _callback, _identifier = binding
    assert window._hotkey_services_enabled is False  # Fixture uses layout mode.
    settings = windows_hotkey_settings
    window.HotkeyListenerThread = mock.Mock()
    getattr(settings, key+'_input').setHotkeyText('Ctrl+Alt+F23')
    getattr(settings, method)()
    assert window.config[key] == 'Ctrl+Alt+F23'
    window.HotkeyListenerThread.assert_not_called()


@pytest.mark.parametrize('binding', BINDINGS, ids=lambda item: item[0])
def test_focus_out_without_editing_does_not_restart_a_working_shortcut(window, windows_hotkey_settings, binding):
    key, method, _callback, _identifier = binding
    settings = windows_hotkey_settings
    old = mock.Mock()
    old.is_alive.return_value = True
    setattr(window, key+'_thread', old)
    window.HotkeyListenerThread = mock.Mock()
    window._hotkey_services_enabled = True
    window.save_config.reset_mock()
    try:
        getattr(settings, method)()
        old.stop.assert_not_called()
        window.HotkeyListenerThread.assert_not_called()
        window.save_config.assert_not_called()
    finally:
        window._hotkey_services_enabled = False


@pytest.mark.parametrize('binding', BINDINGS, ids=lambda item: item[0])
def test_changed_shortcut_replaces_only_its_listener_and_clear_keeps_it_disabled(window, windows_hotkey_settings, binding):
    key, method, callback, identifier = binding
    settings = windows_hotkey_settings
    old, new = mock.Mock(), mock.Mock()
    setattr(window, key+'_thread', old)
    window.HotkeyListenerThread = mock.Mock(return_value=new)
    window._hotkey_services_enabled = True
    field = getattr(settings, key+'_input')
    try:
        field.setHotkeyText('Ctrl+Alt+F23')
        getattr(settings, method)()
        assert window.config[key] == 'Ctrl+Alt+F23'
        old.stop.assert_called_once_with()
        old.join.assert_called_once_with(timeout=.5)
        window.HotkeyListenerThread.assert_called_once_with(
            'Ctrl+Alt+F23', getattr(window, callback), hotkey_id=identifier)
        new.start.assert_called_once_with()
        window.HotkeyListenerThread.reset_mock()
        field.clear()
        getattr(settings, method)()
        assert window.config[key] == ''
        assert getattr(window, key+'_thread') is None
        new.stop.assert_called_once_with()
        window.HotkeyListenerThread.assert_not_called()
    finally:
        window._hotkey_services_enabled = False


def test_external_registration_conflict_preserves_saved_shortcut_and_editor(window, windows_hotkey_settings, app, fake_api, monkeypatch):
    fake_api.success = False
    settings = windows_hotkey_settings
    window._hotkey_services_enabled = True
    field = settings.copy_hotkey_input
    field.setHotkeyText('Ctrl+Alt+F23')
    messages = []
    monkeypatch.setattr(window, '_show_hotkey_error_dialog', lambda title, text: messages.append(text))
    try:
        settings.save_copy_hotkey()
        window.copy_hotkey_thread.join(timeout=1)
        # Delivery crosses from the native listener to Qt and then a short
        # GUI timer; allow both event turns without relying on a 100 ms race.
        for _ in range(20):
            if messages:
                break
            QTest.qWait(50)
        assert window.config['copy_hotkey'] == field.hotkeyText() == 'Ctrl+Alt+F23'
        assert messages and 'Ctrl+Alt+F23' in messages[0]
    finally:
        window._hotkey_services_enabled = False


@pytest.fixture
def rebind(window, windows_hotkey_settings, fake_api, monkeypatch):
    """Keep the original action live while a controlled native backend admits an edit."""
    listeners, saved, messages = [], [], []
    gate, entered = threading.Event(), threading.Event()
    native_register = fake_api.RegisterHotKey

    def blocked(*args):
        entered.set()
        return native_register(*args) if gate.wait(2) else 0

    def listener(*args, **kwargs):
        instance = main.HotkeyListenerThread(*args, **kwargs)
        listeners.append(instance)
        return instance

    old = window.copy_hotkey_thread = mock.Mock(is_alive=lambda: True)
    window.launch_copy = mock.Mock()
    window.HotkeyListenerThread = listener
    writer_threads = []

    def persist(**kwargs):
        writer_threads.append(threading.get_ident())
        saved.append(window.config['copy_hotkey'])

    window.save_config.side_effect = persist
    monkeypatch.setattr(window, '_show_hotkey_error_dialog', lambda *_args: messages.append(_args))
    monkeypatch.setattr(window, '_hotkey_services_enabled', True)
    monkeypatch.setattr(fake_api, 'RegisterHotKey', blocked)
    field = windows_hotkey_settings.copy_hotkey_input
    previous = window.config['copy_hotkey']
    try:
        yield SimpleNamespace(old=old, listeners=listeners, saved=saved, messages=messages,
                              api=fake_api, field=field, previous=previous, gate=gate, entered=entered,
                              settings=windows_hotkey_settings)
    finally:
        window._hotkey_services_enabled = False
        gate.set()
        for item in listeners:
            item.stop()
            item.join(timeout=1)
            assert not item.is_alive()
        window.save_config.side_effect = None
        assert all(thread == threading.get_ident() for thread in writer_threads)


@pytest.mark.parametrize('backend', ['windows', 'windows-error', 'mac', 'double', 'disk'])
def test_refused_rebind_keeps_previous_action_profile_and_editor(window, rebind, monkeypatch, backend):
    import double_tap_hotkeys
    import macos_hotkeys
    blocked = mock.Mock(register=mock.Mock(side_effect=RuntimeError('busy')))
    monkeypatch.setattr(macos_hotkeys, 'registry', lambda: blocked)
    monkeypatch.setattr(double_tap_hotkeys, 'registry', lambda: blocked)
    if backend == 'mac':
        monkeypatch.setattr(main.platform_support, 'IS_MAC', True)
        monkeypatch.setattr(main.platform_support, 'IS_WINDOWS', False)
    if backend == 'disk':
        window.save_config.side_effect = lambda **kwargs: False
    elif backend == 'windows-error':
        monkeypatch.setattr(rebind.api, 'RegisterHotKey', mock.Mock(side_effect=OSError('unavailable')))
    rebind.api.success = backend == 'disk'
    rebind.gate.set()
    requested = 'Ctrl, Ctrl' if backend == 'double' else 'Ctrl+Alt+F12'
    rebind.field.setHotkeyText(requested)
    rebind.settings.save_copy_hotkey()
    for _ in range(50):
        if rebind.field.hotkeyText() == rebind.previous and rebind.field.toolTip():
            break
        QTest.qWait(10)
    assert rebind.field.hotkeyText() == rebind.previous == window.config['copy_hotkey']
    assert rebind.field.toolTip() == rebind.settings.hotkey_hint_label.toolTip()
    assert rebind.field.toolTip()
    assert window.copy_hotkey_thread is rebind.old
    rebind.old.stop.assert_not_called()
    assert not rebind.listeners[0].is_alive() and not rebind.api.owner
    assert not rebind.saved and not rebind.messages


@pytest.mark.parametrize('finish', ['success', 'cancel', 'disable', 'quit', 'reset', 'home', 'reopen', 'collision'])
def test_wait_for_native_rebind_without_committing_or_dispatching_early(window, rebind, finish):
    requested = 'Ctrl+Alt+F23'
    settings = rebind.settings
    rebind.field.setHotkeyText(requested)
    settings.save_copy_hotkey()
    assert rebind.entered.wait(1)
    # Focus loss can repeat editingFinished while the OS call is pending.
    settings.save_copy_hotkey()
    pending, = rebind.listeners
    rebind.old.stop.assert_not_called()
    assert window.copy_hotkey_thread is rebind.old
    assert window.config['copy_hotkey'] == rebind.previous and not rebind.saved
    with mock.patch.object(main.QApplication, 'focusWidget', return_value=None):
        pending._invoke()
    window.launch_copy.assert_not_called()
    if finish == 'cancel':
        rebind.field.setHotkeyText(rebind.previous)
        settings.save_copy_hotkey()
    elif finish == 'disable':
        rebind.field.clear()
        settings.save_copy_hotkey()
    elif finish == 'quit':
        window.force_quit = True
        window.close()
    elif finish == 'reset':
        window._hotkey_services_enabled = False
        window.restart_all_hotkey_listeners()
    elif finish == 'home':
        window.show_main_screen()
        window.text_input.setPlainText('unsubmitted draft')
    elif finish == 'reopen':
        settings.back_from_hotkeys()
        settings.show_hotkeys_screen()
        assert settings.copy_hotkey_input is not rebind.field
    elif finish == 'collision':
        other = window.config['translate_hotkey']
        settings.translate_hotkey_input.setHotkeyText(requested)
        settings.save_translate_hotkey()
        assert other == window.config['translate_hotkey'] == settings.translate_hotkey_input.hotkeyText()
        assert settings.translate_hotkey_input.toolTip()
        assert rebind.listeners == [pending]
    rebind.gate.set()
    accepted = finish in {'success', 'home', 'reopen', 'collision'}
    for _ in range(100):
        if (window.copy_hotkey_thread is pending if accepted else not pending.is_alive()):
            break
        QTest.qWait(10)
    if accepted:
        assert window.copy_hotkey_thread is pending and pending.is_alive()
        assert rebind.saved == [requested] and window.config['copy_hotkey'] == requested
        rebind.old.stop.assert_called_once_with()
        with mock.patch.object(main.QApplication, 'focusWidget', return_value=None):
            pending._invoke()
        window.launch_copy.assert_called_once_with()
        if finish == 'home':
            assert window.main_hotkey_references['copy'].value_label.text() == requested
            assert window.text_input.toPlainText() == 'unsubmitted draft'
        if finish == 'reopen':
            assert settings.copy_hotkey_input.hotkeyText() == requested
    else:
        assert requested not in rebind.saved
        assert window.config['copy_hotkey'] == ('' if finish == 'disable' else rebind.previous)
        assert not pending.is_alive() and not rebind.api.owner
        assert not getattr(window, '_pending_hotkey_replacements', None)
    assert not rebind.messages


@pytest.mark.parametrize('success', [True, False])
def test_native_registration_response_does_not_replace_an_incomplete_next_edit(window, rebind, success):
    rebind.api.success = success
    requested = 'Ctrl+Alt+F23'
    rebind.field.setHotkeyText(requested)
    rebind.settings.save_copy_hotkey()
    assert rebind.entered.wait(1)
    rebind.field.setHotkeyText('Ctrl+Alt+F22')
    rebind.gate.set()
    for _ in range(100):
        if not window._pending_hotkey_replacements:
            break
        QTest.qWait(10)
    assert not window._pending_hotkey_replacements
    assert window.config['copy_hotkey'] == (requested if success else rebind.previous)
    assert rebind.field.hotkeyText() == 'Ctrl+Alt+F22'


def test_import_exchanges_actions_and_labels_during_a_pending_edit(window, rebind, tmp_path):
    from settings_window import settings_export_payload
    requested = 'Ctrl+Alt+F23'
    rebind.field.setHotkeyText(requested)
    rebind.settings.save_copy_hotkey()
    assert rebind.entered.wait(1)
    active = {}

    class Binding:
        def __init__(self, value, callback, hotkey_id):
            self.value, self.callback = value, callback

        def start(self):
            if self.value in active:
                raise OSError('already registered')
            active[self.value] = self.callback

        def stop(self):
            active.pop(self.value, None)

        def join(self, **kwargs):
            pass

    copy = rebind.previous
    translate = window.config['translate_hotkey']
    window.launch_translate = mock.Mock()
    window.set_autostart = mock.Mock()
    active.update({copy: window.launch_copy, translate: window.launch_translate})
    rebind.old.stop.side_effect = lambda: active.pop(copy)
    window.translate_hotkey_thread = Binding(translate, window.launch_translate, 2)
    window.HotkeyListenerThread = Binding
    settings = rebind.settings
    profile = dict(window.config, copy_hotkey=translate, translate_hotkey=copy)
    list(settings._import_settings_steps(tmp_path / 'exchange.json', 'en', settings_export_payload(profile)))
    rebind.gate.set()
    rebind.listeners[0].join(timeout=1)
    QTest.qWait(20)
    assert not rebind.listeners[0].is_alive() and not rebind.api.owner
    assert active[copy] is window.launch_translate and active[translate] is window.launch_copy
    assert requested not in rebind.saved and requested not in active
    settings.show_hotkeys_screen()
    assert window.config['copy_hotkey'] == settings.copy_hotkey_input.hotkeyText() == translate
    assert window.config['translate_hotkey'] == settings.translate_hotkey_input.hotkeyText() == copy
    window.show_main_screen()
    assert window.main_hotkey_references['copy'].value_label.text() == translate
    assert window.main_hotkey_references['ocr'].value_label.text() == copy
    window.set_autostart.assert_not_called()


def test_unchanged_shortcut_can_retry_a_failed_registration(window, windows_hotkey_settings):
    settings = windows_hotkey_settings
    old, new = mock.Mock(), mock.Mock()
    old.is_alive.return_value = False
    window.copy_hotkey_thread = old
    window.HotkeyListenerThread = mock.Mock(return_value=new)
    window._hotkey_services_enabled = True
    try:
        settings.save_copy_hotkey()
        old.stop.assert_called_once_with()
        new.start.assert_called_once_with()
        assert window.config['copy_hotkey'] == settings.copy_hotkey_input.hotkeyText()
    finally:
        window._hotkey_services_enabled = False


@pytest.mark.parametrize('layout,existing,requested,blocked', [
    ('us', 'Ctrl+Shift+=', 'Ctrl++', True),
    ('us', 'Ctrl+;', 'Ctrl+Ж', True),
    ('ru', 'Ctrl+;', 'Ctrl+Ж', False),  # A literal semicolon is Shift+4.
    ('mac', 'Ctrl+Shift+=', 'Ctrl++', True),
    ('mac', 'Ctrl+Enter', 'Ctrl+Return', True),
])
def test_shortcut_aliases_compare_native_keys_before_replacing_a_listener(
        window, windows_hotkey_settings, monkeypatch, layout, existing, requested, blocked):
    settings = windows_hotkey_settings
    monkeypatch.setattr(main.platform_support, 'IS_WINDOWS', layout != 'mac')
    monkeypatch.setattr(main.platform_support, 'IS_MAC', layout == 'mac')
    scans = {ord('='): 0xBB, ord('+'): 0x1BB, ord(';'): 0x134 if layout == 'ru' else 0xBA}
    api = SimpleNamespace(VkKeyScanW=lambda code: scans.get(code, -1))
    monkeypatch.setattr(main.ctypes, 'windll', SimpleNamespace(user32=api), raising=False)
    window.config['translate_hotkey'] = existing
    previous = window.config['copy_hotkey']
    old = window.copy_hotkey_thread = mock.Mock()
    window.HotkeyListenerThread = mock.Mock()
    monkeypatch.setattr(window, '_hotkey_services_enabled', True)
    field = settings.copy_hotkey_input
    field.setHotkeyText(requested)
    window.save_config.reset_mock()
    settings.save_copy_hotkey()
    if blocked:
        assert window.config['copy_hotkey'] == field.hotkeyText() == previous
        assert field.toolTip()
        window.save_config.assert_not_called()
        old.stop.assert_not_called()
        window.HotkeyListenerThread.assert_not_called()
    else:
        assert window.config['copy_hotkey'] == field.hotkeyText() == requested
        old.stop.assert_called_once_with()
        window.HotkeyListenerThread.return_value.start.assert_called_once_with()


@pytest.mark.parametrize('mac,requested', [(False, 'Ctrl+F25'), (True, 'Ctrl+F21'), (True, 'A')])
def test_unregistrable_shortcut_does_not_replace_the_previous_binding(
        window, windows_hotkey_settings, monkeypatch, mac, requested):
    settings = windows_hotkey_settings
    monkeypatch.setattr(main.platform_support, 'IS_WINDOWS', not mac)
    monkeypatch.setattr(main.platform_support, 'IS_MAC', mac)
    monkeypatch.setattr(window, '_hotkey_services_enabled', True)
    old = window.copy_hotkey_thread = mock.Mock()
    window.HotkeyListenerThread = mock.Mock()
    previous = window.config['copy_hotkey']
    field = settings.copy_hotkey_input
    field.setHotkeyText(requested)
    window.save_config.reset_mock()
    settings.save_copy_hotkey()
    assert previous == field.hotkeyText() == window.config['copy_hotkey']
    assert field.toolTip()
    window.save_config.assert_not_called()
    old.stop.assert_not_called()
    window.HotkeyListenerThread.assert_not_called()


def test_equivalent_edit_uses_live_listener_after_layout_switch(window, windows_hotkey_settings, monkeypatch):
    settings = windows_hotkey_settings
    monkeypatch.setattr(window, '_hotkey_services_enabled', True)
    api = SimpleNamespace(VkKeyScanW=lambda code: 0x134 if code == ord(';') else -1)
    monkeypatch.setattr(main.ctypes, 'windll', SimpleNamespace(user32=api), raising=False)
    # Ctrl+; registered under US as Ctrl+VK_OEM_1. Russian Ctrl+Ж has that
    # same physical key even though a literal semicolon is now Shift+4.
    window.config['copy_hotkey'] = 'Ctrl+;'
    old = window.copy_hotkey_thread = mock.Mock(
        hotkey_str='Ctrl+;', modifiers=main.MOD_CONTROL | 0x4000, vk=0xBA, is_alive=lambda: True)
    window.HotkeyListenerThread = mock.Mock()
    field = settings.copy_hotkey_input
    field.setHotkeyText('Ctrl+Ж')
    settings.save_copy_hotkey()
    assert field.hotkeyText() == window.config['copy_hotkey']
    old.stop.assert_not_called()
    window.HotkeyListenerThread.assert_not_called()


@pytest.mark.parametrize('stage', ['disk', 'constructor', 'start'])
def test_failed_shortcut_change_keeps_old_binding_and_allows_retry(
        window, windows_hotkey_settings, monkeypatch, stage):
    settings = windows_hotkey_settings
    old = window.copy_hotkey_thread = mock.Mock()
    factory = window.HotkeyListenerThread = mock.Mock()
    monkeypatch.setattr(window, '_hotkey_services_enabled', True)
    previous = window.config['copy_hotkey']
    saved = []

    def persist(**_kwargs):
        saved.append(window.config['copy_hotkey'])

    window.save_config.side_effect = persist
    field = settings.copy_hotkey_input
    field.setHotkeyText('Ctrl+Alt+F23')
    failure = {'disk': window.save_config, 'constructor': factory, 'start': factory.return_value.start}[stage]
    failure.side_effect = PermissionError('failed')
    try:
        settings.save_copy_hotkey()
    finally:
        failure.side_effect = persist if stage == 'disk' else None
    assert previous == field.hotkeyText() == window.config['copy_hotkey']
    assert not saved or saved[-1] == previous
    assert field.toolTip() and settings.hotkey_hint_label.text()
    assert window.copy_hotkey_thread is old
    old.stop.assert_not_called()
    if stage in {'start', 'disk'}:
        # A registered candidate must be released if persistence fails.
        factory.return_value.stop.assert_called_once()
    factory.reset_mock()
    field.setHotkeyText('Ctrl+Alt+F23')
    settings.save_copy_hotkey()
    assert window.config['copy_hotkey'] == saved[-1] == 'Ctrl+Alt+F23'
    assert not field.toolTip()
    old.stop.assert_called_once_with()
    factory.return_value.start.assert_called_once_with()


def test_mac_rebind_uses_distinct_carbon_ids_and_retires_held_shortcut(
        window, windows_hotkey_settings, monkeypatch):
    import macos_hotkeys as carbon
    settings = windows_hotkey_settings
    monkeypatch.setattr(main.platform_support, 'IS_WINDOWS', False)
    monkeypatch.setattr(main.platform_support, 'IS_MAC', True)
    monkeypatch.setattr(window, '_hotkey_services_enabled', True)
    registry = carbon.HotkeyRegistry.__new__(carbon.HotkeyRegistry)
    registry._next_id = 0
    registry.signature = carbon._fourcc('CnTr')
    registry.callbacks, registry.references, registry.pressed = {}, {}, set()
    pending, events = [], []

    def register(_key, _mods, identity, _target, _flags, reference):
        events.append(('register', identity.id))
        ctypes.cast(reference, ctypes.POINTER(ctypes.c_void_p)).contents.value = identity.id
        return 0

    def parameter(event, *args):
        identity = carbon._HotkeyID(registry.signature, event[0])
        ctypes.memmove(args[-1], ctypes.byref(identity), ctypes.sizeof(identity))
        return 0

    registry.library = SimpleNamespace(
        GetApplicationEventTarget=lambda: 1, RegisterEventHotKey=register,
        UnregisterEventHotKey=lambda ref: events.append(('unregister', ref.value)),
        GetEventKind=lambda event: event[1], GetEventParameter=parameter)
    monkeypatch.setattr(carbon, '_registry', registry)
    monkeypatch.setattr(main, 'hotkey_dispatcher', SimpleNamespace(triggered=SimpleNamespace(emit=pending.append)))
    monkeypatch.setattr(main.QApplication, 'focusWidget', staticmethod(lambda: None))
    window.HotkeyListenerThread = main.HotkeyListenerThread
    window.launch_copy = mock.Mock()
    settings.save_copy_hotkey()
    old = window.copy_hotkey_thread
    registry._handle_event(None, (1, carbon.HOTKEY_PRESSED), None)
    assert registry.pressed == {1}
    settings.copy_hotkey_input.setHotkeyText('Ctrl+F18')
    settings.save_copy_hotkey()
    new = window.copy_hotkey_thread
    try:
        assert old.hotkey_id == new.hotkey_id == 1
        assert events == [('register', 1), ('register', 2), ('unregister', 1)]
        assert not registry.pressed and set(registry.references) == {2}
        pending.pop()()  # A press queued before the old listener stopped.
        window.launch_copy.assert_not_called()
        assert registry._handle_event(None, (1, carbon.HOTKEY_RELEASED), None) == -9874
        for _ in range(2):
            registry._handle_event(None, (2, carbon.HOTKEY_PRESSED), None)
        assert len(pending) == 1
        pending.pop()()
        window.launch_copy.assert_called_once_with()
    finally:
        new.stop()
        window.copy_hotkey_thread = None
    assert not registry.references and not registry.callbacks and not registry.pressed


def test_linux_saves_changed_shortcut_without_registering_a_windows_listener(window, monkeypatch):
    monkeypatch.setattr(main.platform_support, 'IS_WINDOWS', False)
    monkeypatch.setattr(main.platform_support, 'IS_MAC', False)
    monkeypatch.setattr(main.platform_support, 'IS_LINUX', True)
    window.show_settings()
    settings = window.settings_window
    settings.show_hotkeys_screen()
    window.HotkeyListenerThread = mock.Mock()
    monkeypatch.setattr(window, '_hotkey_services_enabled', True)
    settings.copy_hotkey_input.setHotkeyText('Ctrl+Alt+F23')
    settings.save_copy_hotkey()
    assert window.config['copy_hotkey'] == 'Ctrl+Alt+F23'
    assert getattr(window, 'copy_hotkey_thread', None) is None
    window.HotkeyListenerThread.assert_not_called()


def test_import_does_not_enable_hotkeys_in_a_preview(window):
    window.HotkeyListenerThread = mock.Mock()
    window.restart_all_hotkey_listeners()
    window.HotkeyListenerThread.assert_not_called()
    assert all(getattr(window, key+'_thread') is None for key, *_ in BINDINGS)


def test_import_stops_all_old_listeners_before_starting_changed_bindings(window):
    events = []
    window.config['radial_menu_hotkey'] = 'Ctrl+Alt+F18'
    for key, *_ in BINDINGS:
        old = mock.Mock()
        old.stop.side_effect = lambda: events.append('stop')
        setattr(window, key+'_thread', old)
    window.HotkeyListenerThread = mock.Mock(side_effect=lambda *_args, **_kwargs: mock.Mock(
        start=lambda: events.append('start')))
    window._hotkey_services_enabled = True
    try:
        window.restart_all_hotkey_listeners()
        assert events == ['stop'] * len(BINDINGS) + ['start'] * len(BINDINGS)
        assert window.HotkeyListenerThread.call_args_list == [
            mock.call(window.config[key], getattr(window, callback), hotkey_id=identifier)
            for key, _method, callback, identifier in BINDINGS]
    finally:
        window._hotkey_services_enabled = False
