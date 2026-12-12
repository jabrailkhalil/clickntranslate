"""Companion selection capture is tied to its source; all native I/O is fake."""
from types import SimpleNamespace
from threading import Thread, get_ident
from unittest import mock
import sys

import pytest

import assistant_text
import clipboard_preservation
import main
from main import simulate_copy as native_copy_action
import macos_desktop
import platform_support
import translater
from test_selection_clipboard_preservation import FakeClipboard
from test_translation_result_ui import _SelectionHarness, _immediate_thread
from selection_test_support import editable_editor


class SelectionRequest(_SelectionHarness):
    def __init__(self, **config):
        super().__init__({'copy_translated_text': False,
                          'restore_clipboard_after_selection': True, **config})
        self.finished = []
        self._selection_finished_signal = SimpleNamespace(emit=self.finished.append)


@pytest.fixture
def capture(monkeypatch, editable_editor):
    clipboard = FakeClipboard()
    state = SimpleNamespace(clipboard=clipboard, foreground=42)
    state.read = mock.Mock(side_effect=clipboard.paste)
    state.copy = mock.Mock(side_effect=clipboard.copy)
    state.foreground_read = mock.Mock(side_effect=lambda: state.foreground)
    state.copy_shortcut = mock.Mock(side_effect=lambda: clipboard.copy('Source selection'))
    state.provider = mock.Mock(return_value='Translated selection')
    state.thread = mock.Mock(side_effect=_immediate_thread)
    state.keys = mock.Mock()
    monkeypatch.setattr(platform_support, 'IS_WINDOWS', True)
    monkeypatch.setattr(platform_support, 'IS_MAC', False)
    monkeypatch.setattr(platform_support, 'IS_LINUX', False)
    monkeypatch.setattr(main.ctypes, 'windll', SimpleNamespace(user32=SimpleNamespace(
        keybd_event=state.keys)), raising=False)
    monkeypatch.setattr(platform_support, 'copy_text', state.copy)
    monkeypatch.setattr(main.pyperclip, 'paste', state.read)
    monkeypatch.setattr(main, '_windows_foreground_window', state.foreground_read)
    monkeypatch.setattr(main, '_clipboard_sequence_number', lambda: clipboard.sequence)
    monkeypatch.setattr(clipboard_preservation, 'clipboard_sequence_number', lambda: clipboard.sequence)
    monkeypatch.setattr(main, 'simulate_copy', state.copy_shortcut)
    monkeypatch.setattr(main.threading, 'Thread', state.thread)
    monkeypatch.setattr(main.time, 'sleep', lambda _: None)
    monkeypatch.setattr(main, 'save_translation_history', mock.Mock())
    monkeypatch.setattr(main, 'save_copy_history', mock.Mock())
    monkeypatch.setattr(main, 'notify_copy_failed', mock.Mock())
    monkeypatch.setattr(translater, 'translate_text', state.provider)
    monkeypatch.setattr(assistant_text, 'assistant_text', lambda language, key: f'{language}:{key}')
    return state


def assert_focus_rejected(owner, capture):
    capture.provider.assert_not_called()
    assert owner.finished == [False]
    assert not owner.shown_dialogs
    assert 'en:selection_focus_lost' in owner.statuses


def test_existing_wrong_target_is_rejected_before_any_clipboard_change(capture):
    owner = SelectionRequest()
    capture.foreground = 99
    assert owner.launch_translate_selection(expected_target=42) is True
    assert_focus_rejected(owner, capture)
    capture.read.assert_not_called()
    capture.copy.assert_not_called()
    capture.copy_shortcut.assert_not_called()
    capture.keys.assert_not_called()
    assert capture.clipboard.text == 'Clipboard before selection'


def test_focus_is_rechecked_after_releasing_modifiers(capture, monkeypatch):
    owner = SelectionRequest()

    def release():
        capture.foreground = 99
        return True

    monkeypatch.setattr('windows_selection.wait_for_modifier_release', release)
    owner.launch_translate_selection(expected_target=42)
    assert_focus_rejected(owner, capture)
    capture.copy.assert_not_called()
    capture.copy_shortcut.assert_not_called()


def test_focus_change_while_clearing_clipboard_does_not_send_copy_to_another_app(capture):
    owner = SelectionRequest()

    def copy(text):
        result = capture.clipboard.copy(text)
        if text == '':
            capture.foreground = 99
        return result

    capture.copy.side_effect = copy
    owner.launch_translate_selection(expected_target=42)
    assert_focus_rejected(owner, capture)
    capture.copy_shortcut.assert_not_called()
    assert capture.clipboard.text == 'Clipboard before selection'


@pytest.mark.parametrize('when', ('copy_shortcut', 'copy_publication', 'clipboard_read'))
def test_lost_focus_after_copy_never_translates_another_window(capture, monkeypatch, when):
    owner = SelectionRequest()

    if when == 'copy_shortcut':
        def copy_shortcut():
            capture.clipboard.copy('Source selection')
            capture.foreground = 99
        capture.copy_shortcut.side_effect = copy_shortcut
    elif when == 'copy_publication':
        def sleep(seconds):
            if seconds == .25:
                capture.foreground = 99
        monkeypatch.setattr(main.time, 'sleep', sleep)
    else:
        def read():
            if capture.clipboard.text == 'Source selection':
                capture.foreground = 99
            return capture.clipboard.paste()
        capture.read.side_effect = read

    owner.launch_translate_selection(expected_target=42)
    assert_focus_rejected(owner, capture)
    capture.copy_shortcut.assert_called_once_with()


def test_retry_checks_the_target_before_reading_again(capture, monkeypatch):
    owner = SelectionRequest()
    capture.copy_shortcut.side_effect = lambda: capture.clipboard.copy('')
    read_foregrounds = []

    def read():
        read_foregrounds.append(capture.foreground)
        return capture.clipboard.paste()

    capture.read.side_effect = read

    def sleep(seconds):
        if seconds == .3:
            capture.foreground = 99

    monkeypatch.setattr(main.time, 'sleep', sleep)
    owner.launch_translate_selection(expected_target=42)
    assert_focus_rejected(owner, capture)
    assert read_foregrounds and set(read_foregrounds) == {42}
    assert capture.clipboard.text == 'Clipboard before selection'


def test_success_reports_completion_and_preserves_normal_result_behavior(capture):
    owner = SelectionRequest()
    assert owner.launch_translate_selection(expected_target=42) is True
    capture.copy_shortcut.assert_called_once_with()
    capture.provider.assert_called_once_with('Source selection', 'es', 'en')
    assert owner.finished == [True]
    assert len(owner.shown_dialogs) == 1
    assert owner.shown_dialogs[0][0] == 'Translated selection'
    assert capture.clipboard.text == 'Clipboard before selection'


@pytest.mark.parametrize('result', ('', None, '   '))
def test_empty_provider_result_reports_failure_once(capture, result):
    owner = SelectionRequest()
    capture.provider.return_value = result
    owner.launch_translate_selection(expected_target=42)
    assert owner.finished == [False]
    assert not owner.shown_dialogs
    assert capture.clipboard.text == 'Clipboard before selection'


def test_provider_error_reports_failure_once(capture):
    owner = SelectionRequest()
    capture.provider.side_effect = RuntimeError('Fake provider failure')
    owner.launch_translate_selection(expected_target=42)
    assert owner.finished == [False]
    assert not owner.shown_dialogs
    assert capture.clipboard.text == 'Clipboard before selection'


def test_no_selected_text_reports_failure_once(capture):
    owner = SelectionRequest()
    capture.copy_shortcut.side_effect = lambda: capture.clipboard.copy('')
    owner.launch_translate_selection(expected_target=42)
    capture.provider.assert_not_called()
    assert 'en:selection_empty' in owner.statuses
    assert owner.finished == [False]
    assert capture.clipboard.text == 'Clipboard before selection'


def test_busy_clipboard_reports_completion_without_sending_ctrl_c(capture):
    owner = SelectionRequest()
    capture.copy.return_value = False
    capture.copy.side_effect = None
    owner.launch_translate_selection(expected_target=42)
    capture.copy_shortcut.assert_not_called()
    capture.provider.assert_not_called()
    main.notify_copy_failed.assert_called_once_with(owner.config)
    assert owner.finished == [False]
    assert capture.clipboard.text == 'Clipboard before selection'


def test_hotkey_pins_its_source_window_without_panel_completion(capture):
    owner = SelectionRequest()
    assert owner.launch_translate_selection() is True
    assert capture.foreground_read.call_count >= 2
    capture.copy_shortcut.assert_called_once_with()
    assert len(owner.shown_dialogs) == 1
    assert owner.finished == []


def test_hotkey_without_selected_text_keeps_its_existing_localized_message(capture):
    owner = SelectionRequest()
    capture.copy_shortcut.side_effect = lambda: capture.clipboard.copy('')
    owner.launch_translate_selection()
    assert main.ui_text('en', 'no_text_selected') in owner.statuses
    assert 'en:selection_empty' not in owner.statuses
    assert owner.finished == []


def test_explicit_missing_windows_target_never_synthesizes_a_key(capture):
    owner = SelectionRequest()
    capture.foreground = 0
    owner.launch_translate_selection(expected_target=0)
    assert_focus_rejected(owner, capture)
    capture.keys.assert_not_called()
    capture.copy_shortcut.assert_not_called()


def test_replacement_uses_the_explicit_source_instead_of_a_later_focus_snapshot(capture, monkeypatch):
    owner = SelectionRequest()
    replace = mock.Mock(return_value=(True, 'replaced'))
    monkeypatch.setattr(main, 'replace_selected_text_in_foreground', replace)
    assert owner.launch_translate_replace_selection(expected_target=42) is True
    assert replace.call_args.args == ('Source selection', 'Translated selection', 42)
    assert owner.finished == [True]
    assert not owner.shown_dialogs


@pytest.mark.parametrize("system", ["windows", "macos"])
@pytest.mark.parametrize("stage", ["select_all", "capture", "verify", "paste"])
def test_ordinary_replacement_stops_if_owner_exits_while_waiting_for_modifiers(
        capture, monkeypatch, system, stage):
    owner = SelectionRequest(replace_selection_select_all=stage == "select_all")
    paste = mock.Mock()
    monkeypatch.setattr(main, "simulate_paste", paste)

    def interrupt(step):
        if step == stage:
            owner.force_quit = True
        return True

    if system == "windows":
        after = iter(["initial", *(["select_all"] if stage == "select_all" else []),
                      "capture", "verify", "paste"])
        monkeypatch.setattr("windows_selection.wait_for_modifier_release", lambda: interrupt(next(after)))
    else:
        _, native = setup_fake_mac(capture, monkeypatch)

        def guarded_edit(key, validate_target=None):
            step = {"a": "select_all", "c": "verify" if capture.copy_shortcut.called else "capture",
                    "v": "paste"}[key]
            interrupt(step)
            if not validate_target():
                return False
            {"a": capture.keys, "c": capture.copy_shortcut, "v": paste}[key]()
            return True

        native.send_edit_shortcut.side_effect = guarded_edit

    assert owner.launch_translate_replace_selection()
    assert owner.force_quit
    assert capture.copy_shortcut.call_count == {"select_all": 0, "capture": 0, "verify": 1, "paste": 2}[stage]
    capture.keys.assert_not_called()
    paste.assert_not_called()
    assert capture.clipboard.text == "Clipboard before selection"
    assert not owner.shown_dialogs


def test_select_all_revalidates_focus_before_copying(capture, monkeypatch):
    owner = SelectionRequest(replace_selection_select_all=True)

    def select_all(_target, **_kwargs):
        capture.foreground = 99
        return True

    monkeypatch.setattr(main, 'select_all_text_in_foreground', select_all)
    owner.launch_translate_replace_selection(expected_target=42)
    assert_focus_rejected(owner, capture)
    capture.copy_shortcut.assert_not_called()
    capture.copy.assert_not_called()


def setup_fake_mac(capture, monkeypatch, *, permission=True):
    target = macos_desktop.ForegroundTarget(1234, 'Fake accessibility window', 'Source field')
    capture.foreground = target
    native = SimpleNamespace(
        ensure_permission=mock.Mock(return_value=permission),
        same_foreground_target=mock.Mock(side_effect=lambda expected, **_: capture.foreground == expected),
        foreground_target=mock.Mock(side_effect=lambda: capture.foreground))
    def send_shortcut(key, validate_target=None):
        if validate_target is not None and not validate_target():
            return False
        assert key == 'c'
        capture.copy_shortcut()
        return True
    native.send_edit_shortcut = mock.Mock(side_effect=send_shortcut)
    monkeypatch.setattr(platform_support, 'IS_WINDOWS', False)
    monkeypatch.setattr(platform_support, 'IS_MAC', True)
    monkeypatch.setitem(sys.modules, 'macos_desktop', native)
    return target, native


def test_mac_target_checks_use_the_accessibility_window_identity(capture, monkeypatch):
    owner = SelectionRequest()
    target, native = setup_fake_mac(capture, monkeypatch)
    assert owner.launch_translate_selection(expected_target=target) is True
    capture.foreground_read.assert_not_called()
    assert native.same_foreground_target.call_count >= 4
    assert all(call.args == (target,) for call in native.same_foreground_target.call_args_list)
    assert owner.finished == [True]


def test_mac_focus_change_does_not_copy(capture, monkeypatch):
    owner = SelectionRequest()
    target, _native = setup_fake_mac(capture, monkeypatch)
    capture.foreground = (9999, 'Another application')
    owner.launch_translate_selection(expected_target=target)
    assert_focus_rejected(owner, capture)
    capture.copy_shortcut.assert_not_called()


@pytest.mark.parametrize('replace', [False, True])
def test_mac_hotkey_does_not_copy_from_the_window_activated_during_worker_start(capture, monkeypatch, replace):
    owner = SelectionRequest()
    _target, native = setup_fake_mac(capture, monkeypatch)
    def change_window(seconds):
        if seconds == .35:
            capture.foreground = (9999, 'Other window')
    monkeypatch.setattr(main.time, 'sleep', change_window)
    action = owner.launch_translate_replace_selection if replace else owner.launch_translate_selection
    assert action() is True
    native.foreground_target.assert_called_once_with()
    capture.copy_shortcut.assert_not_called()
    capture.copy.assert_not_called()
    capture.provider.assert_not_called()
    assert owner.finished == []  # A hotkey is independent of the companion panel.


@pytest.mark.parametrize('verification', [False, True])
def test_mac_copy_rechecks_the_source_after_waiting_for_held_modifiers(capture, monkeypatch, verification):
    owner = SelectionRequest()
    target, native = setup_fake_mac(capture, monkeypatch)
    monkeypatch.setattr(main, 'simulate_copy', native_copy_action)
    delivered = []
    def send_after_modifiers(key, validate_target=None):
        capture.foreground = (9999, 'Other window')
        if validate_target is not None and not validate_target():
            return False
        delivered.append((key, capture.foreground))
        return True
    native.send_edit_shortcut.side_effect = send_after_modifiers
    if verification:
        replaced, _reason = main.replace_selected_text_in_foreground('Source selection', 'Result', target)
        assert not replaced
    else:
        owner.launch_translate_selection(expected_target=target)
        assert capture.clipboard.text == 'Clipboard before selection'
    native.send_edit_shortcut.assert_called_once()
    assert delivered == []
    capture.provider.assert_not_called()


@pytest.fixture
def ax_fields(capture, monkeypatch):
    monkeypatch.setattr(platform_support, 'IS_WINDOWS', False)
    monkeypatch.setattr(platform_support, 'IS_MAC', True)
    state = SimpleNamespace(focused='Field A', delivered=[])
    front = SimpleNamespace(processIdentifier=lambda: 1234)
    workspace = SimpleNamespace(frontmostApplication=lambda: front)
    appkit = SimpleNamespace(NSWorkspace=SimpleNamespace(sharedWorkspace=lambda: workspace))
    def attribute(_application, name, _out):
        if name == 'window':
            return 0, 'Source window'
        assert name == 'focused element'
        return (0, state.focused) if state.focused is not None else (-25205, None)
    accessibility = SimpleNamespace(AXUIElementCreateApplication=lambda pid: pid,
                                    AXUIElementCopyAttributeValue=attribute,
                                    kAXFocusedWindowAttribute='window', kAXFocusedUIElementAttribute='focused element')
    monkeypatch.setitem(sys.modules, 'AppKit', appkit)
    monkeypatch.setitem(sys.modules, 'ApplicationServices', accessibility)
    monkeypatch.setitem(sys.modules, 'CoreFoundation', SimpleNamespace(CFEqual=lambda a, b: a == b))
    monkeypatch.setattr(macos_desktop, 'ensure_permission', lambda *_: True)
    def send(key, validate_target=None):
        if validate_target is not None and not validate_target():
            return False
        state.delivered.append((key, state.focused))
        if key == 'c':
            # Both editors contain the same highlighted string.
            capture.copy_shortcut()
        return True
    monkeypatch.setattr(macos_desktop, 'send_edit_shortcut', send)
    return state


@pytest.mark.parametrize('operation', ['copy', 'select_all', 'replace'])
@pytest.mark.parametrize('new_pid', [9999, None])
def test_mac_delayed_ax_response_cannot_authorize_shortcut_in_another_app(
        capture, ax_fields, monkeypatch, operation, new_pid):
    original = macos_desktop.foreground_target()
    workspace = sys.modules['AppKit'].NSWorkspace.sharedWorkspace()
    ax = sys.modules['ApplicationServices']
    read = ax.AXUIElementCopyAttributeValue

    def switch_during_query(application, attribute, out):
        response = read(application, attribute, out)
        if (attribute == ax.kAXFocusedUIElementAttribute
                and (operation != 'replace' or capture.clipboard.text == 'Translation')):
            # AX still answers for the previous process after an app switch.
            front = None if new_pid is None else SimpleNamespace(processIdentifier=lambda: new_pid)
            workspace.frontmostApplication = lambda: front
        return response

    monkeypatch.setattr(ax, 'AXUIElementCopyAttributeValue', switch_during_query)
    if operation == 'copy':
        assert not main._copy_from_focused_target(lambda: macos_desktop.same_foreground_target(original))
    elif operation == 'select_all':
        assert not main.select_all_text_in_foreground(original)
    else:
        assert main.replace_selected_text_in_foreground(
            'Source selection', 'Translation', original) == (False, 'focus_changed')
    assert ax_fields.delivered == ([('c', 'Field A')] if operation == 'replace' else [])


@pytest.mark.parametrize('new_focus', ['Field B', None])
@pytest.mark.parametrize('operation', ['select_all', 'replace'])
def test_mac_replacement_never_targets_a_different_control_with_identical_text(capture, ax_fields, new_focus, operation):
    original = macos_desktop.foreground_target()
    ax_fields.focused = new_focus
    if operation == 'select_all':
        assert not main.select_all_text_in_foreground(original)
    else:
        replaced, _ = main.replace_selected_text_in_foreground('Source selection', 'Translation', original)
        assert not replaced
    assert ax_fields.delivered == []
    capture.copy.assert_not_called()


def test_mac_window_only_accessibility_preserves_reading_but_refuses_replacement(capture, ax_fields):
    ax_fields.focused = None
    owner = SelectionRequest()
    owner.launch_translate_selection()
    assert ax_fields.delivered == [('c', None)]
    assert len(owner.shown_dialogs) == 1
    ax_fields.delivered.clear()
    capture.provider.reset_mock()
    owner.launch_translate_replace_selection()
    assert ax_fields.delivered == []
    capture.provider.assert_not_called()


def test_mac_replacement_still_verifies_selection_and_pastes_in_the_original_control(capture, ax_fields):
    original = macos_desktop.foreground_target()
    assert main.select_all_text_in_foreground(original)
    assert main.replace_selected_text_in_foreground('Source selection', 'Translation', original) == (True, 'replaced')
    assert ax_fields.delivered == [('a', 'Field A'), ('c', 'Field A'), ('v', 'Field A')]


def test_mac_permission_denial_returns_false_without_starting_a_worker(capture, monkeypatch):
    owner = SelectionRequest()
    target, _native = setup_fake_mac(capture, monkeypatch, permission=False)
    assert owner.launch_translate_selection(expected_target=target) is False
    capture.thread.assert_not_called()
    capture.provider.assert_not_called()
    assert owner.finished == []


def test_mac_identity_check_failure_fails_closed(capture, monkeypatch):
    owner = SelectionRequest()
    target, native = setup_fake_mac(capture, monkeypatch)
    native.same_foreground_target.side_effect = RuntimeError('Fake accessibility failure')
    owner.launch_translate_selection(expected_target=target)
    assert_focus_rejected(owner, capture)
    capture.copy_shortcut.assert_not_called()


def test_linux_primary_selection_with_zero_target_still_signals_completion(capture, monkeypatch):
    owner = SelectionRequest()
    owner._read_primary_selection = mock.Mock(return_value='Linux PRIMARY selection')
    monkeypatch.setattr(platform_support, 'IS_WINDOWS', False)
    monkeypatch.setattr(platform_support, 'IS_LINUX', True)
    assert owner.launch_translate_selection(expected_target=0) is True
    capture.foreground_read.assert_not_called()
    capture.read.assert_not_called()
    capture.copy.assert_not_called()
    capture.copy_shortcut.assert_not_called()
    capture.provider.assert_called_once_with('Linux PRIMARY selection', 'es', 'en')
    assert owner.finished == [True]


@pytest.mark.parametrize('source', ['qt', 'cli', 'unsupported', 'preloaded'])
def test_linux_primary_is_pinned_before_the_worker_and_only_cli_runs_off_thread(
        capture, monkeypatch, isolated_clipboard, source):
    import selection_platform

    app = main.QApplication.instance() or main.QApplication([])
    gui_thread = get_ident()
    owner = SelectionRequest()
    owner._read_primary_selection = main.DarkThemeApp._read_primary_selection.__get__(owner)
    monkeypatch.setattr(platform_support, 'IS_WINDOWS', False)
    monkeypatch.setattr(platform_support, 'IS_LINUX', True)
    monkeypatch.setattr(platform_support, 'is_wayland', lambda: False)
    clipboard = isolated_clipboard
    clipboard.setText('Clipboard untouched')
    clipboard.setText('Original selection' if source == 'qt' else '', clipboard.Selection)
    reads, jobs, cli = [], [], []
    read = clipboard.text

    def read_selection(mode):
        reads.append((mode, get_ident()))
        return read(mode)

    def read_cli(command, **_kwargs):
        cli.append((command, get_ident()))
        if command[0] == 'xclip':
            raise UnicodeDecodeError('utf-8', b'\xff', 0, 1, 'bad selection')
        return SimpleNamespace(returncode=0, stdout='CLI selection')

    monkeypatch.setattr(clipboard, 'text', read_selection)
    monkeypatch.setattr(clipboard, 'supportsSelection', lambda: source != 'unsupported')
    monkeypatch.setattr(selection_platform.shutil, 'which', lambda name: name)
    monkeypatch.setattr(selection_platform.subprocess, 'run', read_cli)
    capture.thread.side_effect = lambda *, target, **_kw: SimpleNamespace(start=lambda: jobs.append(target))
    preloaded = 'Earlier selection' if source == 'preloaded' else None
    assert owner.launch_translate_selection(expected_target=0, preloaded_text=preloaded)
    clipboard.setText('Unrelated later selection', clipboard.Selection)
    worker = Thread(target=jobs.pop())
    worker.start()
    worker.join(3)
    assert not worker.is_alive()
    assert app.thread() == main.QtCore.QThread.currentThread()
    assert reads == ([(clipboard.Selection, gui_thread)] if source in ('qt', 'cli') else [])
    if source in ('cli', 'unsupported'):
        assert [args[0] for args, _ in cli] == ['xclip', 'xsel']
        assert all(thread == worker.ident for _, thread in cli)
        assert '--output' in cli[-1][0] and '--primary' in cli[-1][0]
        expected = 'CLI selection'
    else:
        assert not cli
        expected = preloaded or 'Original selection'
    capture.provider.assert_called_once_with(expected, 'es', 'en')
    assert owner.finished == [True]
    assert read(clipboard.Clipboard) == 'Clipboard untouched'


def test_already_captured_text_needs_no_foreground_or_clipboard_access(capture):
    owner = SelectionRequest()
    capture.foreground = 99
    assert owner._launch_translate_selection(preloaded_text='Captured text', expected_target=42) is True
    capture.foreground_read.assert_not_called()
    capture.read.assert_not_called()
    capture.copy_shortcut.assert_not_called()
    capture.provider.assert_called_once_with('Captured text', 'es', 'en')
    assert owner.finished == [True]


@pytest.mark.parametrize('system', ['windows', 'macos'])
@pytest.mark.parametrize('new_value', ['New external copy', 'Source selection'])
@pytest.mark.parametrize('when', ['after_publication', 'during_read'])
def test_external_copy_wins_over_a_later_cancelled_capture(capture, monkeypatch, system, new_value, when):
    import threading
    owner = SelectionRequest()
    token = threading.Event()
    for name in ('_companion_selection_status_signal', '_companion_selection_hide_status_signal',
                 '_companion_selection_result_signal', '_companion_selection_finished_signal'):
        setattr(owner, name, SimpleNamespace(emit=mock.Mock()))
    target = setup_fake_mac(capture, monkeypatch)[0] if system == 'macos' else 42
    clipboard = capture.clipboard
    generations = []

    def external_copy():
        if not generations:
            clipboard.copy(new_value)
            generations.append(clipboard.sequence)

    def read():
        text = clipboard.paste()
        if when == 'during_read' and text == 'Source selection':
            external_copy()
        return text

    def sleep(seconds):
        if when == 'after_publication' and seconds == .25:
            external_copy()

    def cancel_provider(*_args, **_kwargs):
        token.set()
        return 'Late translation'

    capture.read.side_effect = read
    capture.provider.side_effect = cancel_provider
    monkeypatch.setattr(main.time, 'sleep', sleep)
    owner.launch_translate_selection(expected_target=target, _request_token=token)
    assert generations == [clipboard.sequence] and clipboard.text == new_value
    capture.provider.assert_not_called()
    assert owner.finished == [False]


@pytest.mark.parametrize('system', ['windows', 'macos'])
@pytest.mark.parametrize('when', ['snapshot', 'clear'])
def test_a_copy_made_while_preparing_capture_is_never_replaced_by_the_source(capture, monkeypatch, system, when):
    owner = SelectionRequest()
    target = setup_fake_mac(capture, monkeypatch)[0] if system == 'macos' else 42
    clipboard = capture.clipboard
    external = 'A different application copied this'
    generations = []

    def read():
        value = clipboard.paste()
        if when == 'snapshot' and not generations:
            clipboard.copy(external)
            generations.append(clipboard.sequence)
        return value

    def copy(text):
        clipboard.copy(text)
        if when == 'clear' and text == '' and not generations:
            clipboard.copy(external)
            generations.append(clipboard.sequence)
        return True

    capture.read.side_effect = read
    capture.copy.side_effect = copy
    owner.launch_translate_selection(expected_target=target)
    assert generations == [clipboard.sequence] and clipboard.text == external
    capture.copy_shortcut.assert_not_called()
    capture.provider.assert_not_called()


@pytest.mark.parametrize('system', ['windows', 'macos'])
@pytest.mark.parametrize('hidden', [True, False])
@pytest.mark.parametrize('preloaded', [True, False])
@pytest.mark.parametrize('external_copy', [None, 'same_text', 'different_text'])
def test_plain_translation_preserves_copies_made_while_waiting_for_provider(
        capture, monkeypatch, system, hidden, preloaded, external_copy):
    owner = SelectionRequest(copy_translated_text=not hidden,
                             result_window_hidden_modes=['selection'] if hidden else [])
    target = setup_fake_mac(capture, monkeypatch)[0] if system == 'macos' else 42
    clipboard = capture.clipboard
    monkeypatch.setattr('selection_platform.read_selected_text', lambda **_kwargs: '')
    publication = []

    def translate(*_args):
        if external_copy:
            clipboard.copy(clipboard.text if external_copy == 'same_text' else 'My new copy')
            publication.append((clipboard.sequence, clipboard.text))
        return 'Translated selection'

    capture.provider.side_effect = translate
    owner.launch_translate_selection(expected_target=target, preloaded_text='Source selection' if preloaded else '')
    assert owner.finished == [True]
    if external_copy:
        assert publication == [(clipboard.sequence, clipboard.text)]
        assert owner.shown_dialogs[0][:2] == ('Translated selection', False)
        main.save_copy_history.assert_not_called()
    elif hidden:
        assert clipboard.text == 'Translated selection'
        assert not owner.shown_dialogs
    else:
        assert owner.shown_dialogs[0][:2] == ('Translated selection', True)


@pytest.mark.parametrize('system', ['windows', 'macos'])
@pytest.mark.parametrize('new_value', [None, 'Source selection', 'New external copy'])
def test_replacement_fallback_after_switching_apps_keeps_the_users_new_copy(
        capture, monkeypatch, system, new_value):
    owner = SelectionRequest()
    target = setup_fake_mac(capture, monkeypatch)[0] if system == 'macos' else 42
    clipboard = capture.clipboard
    paste = mock.Mock()
    monkeypatch.setattr(main, 'simulate_paste', paste)
    copied = []

    def translate(*_args):
        capture.foreground = 99
        if new_value:
            clipboard.copy(new_value)
            copied.append(clipboard.sequence)
        return 'Translated selection'

    capture.provider.side_effect = translate
    owner.launch_translate_replace_selection(expected_target=target)
    paste.assert_not_called()
    if new_value:
        assert copied == [clipboard.sequence] and clipboard.text == new_value
        assert len(owner.shown_dialogs) == 1
        assert owner.shown_dialogs[0][:2] == ('Translated selection', False)
    else:
        assert clipboard.text == 'Translated selection'
        assert not owner.shown_dialogs


@pytest.mark.parametrize('system', ['windows', 'macos'])
@pytest.mark.parametrize('when', ['writing_marker', 'reading_verification'])
@pytest.mark.parametrize('new_value', ['Another document', 'Source selection'])
def test_external_copy_during_replacement_verification_keeps_its_generation(
        capture, monkeypatch, system, when, new_value):
    owner = SelectionRequest()
    paste = mock.Mock()
    monkeypatch.setattr(main, 'simulate_paste', paste)
    target = 42
    if system == 'macos':
        target, native = setup_fake_mac(capture, monkeypatch)
        original_send = native.send_edit_shortcut.side_effect

        def send(key, validate_target=None):
            if key == 'v':
                if not validate_target():
                    return False
                paste()
                return True
            return original_send(key, validate_target)
        native.send_edit_shortcut.side_effect = send

    clipboard = capture.clipboard
    verifying = []
    foreign = []

    def publish():
        clipboard.copy(new_value)
        foreign.append(clipboard.sequence)

    def write(value):
        clipboard.copy(value)
        if str(value).startswith('__CLICKNTRANSLATE_SELECTION_'):
            verifying.append(True)
            if when == 'writing_marker':
                publish()
        return True

    def read():
        value = clipboard.paste()
        if verifying and not foreign and when == 'reading_verification' and value == 'Source selection':
            publish()
        return value

    capture.copy.side_effect = write
    capture.read.side_effect = read
    owner.launch_translate_replace_selection(expected_target=target)
    assert foreign == [clipboard.sequence] and clipboard.text == new_value
    paste.assert_not_called()
    capture.provider.assert_called_once_with('Source selection', 'es', 'en')
    assert len(owner.shown_dialogs) == 1 and owner.shown_dialogs[0][0] == 'Translated selection'
