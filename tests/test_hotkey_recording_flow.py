"""Exercise the shortcut editor and dispatch with disposable profiles and fake native APIs."""
from collections import defaultdict, deque
import json
import threading
from types import SimpleNamespace
from unittest import mock

import pytest
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtTest import QTest

import main
import macos_hotkeys as carbon
import mode_coordinator
import ocr


class WindowsMessages:
    """Isolate Win32 registration and WM_HOTKEY, never access desktop input."""

    def __init__(self):
        self.by_thread = {}
        self.inbox = defaultdict(deque)
        self.done = {}
        self.denied = set()
        self.scans = {}
        self.refusals = []
        self.calls = []
        self.cv = threading.Condition()

    def VkKeyScanW(self, character):
        return self.scans.get(chr(character), -1)

    def RegisterHotKey(self, _window, identifier, modifiers, key):
        marker = (modifiers, key)
        with self.cv:
            self.calls.append((identifier, marker))
            if marker in self.denied or any(item[1] == marker for item in self.by_thread.values()):
                self.refusals.append((identifier, marker))
                return 0
            self.by_thread[threading.get_ident()] = (identifier, marker)
            return 1

    def UnregisterHotKey(self, _window, _identifier):
        with self.cv:
            self.by_thread.pop(threading.get_ident(), None)
        return 1

    def MsgWaitForMultipleObjects(self, *_args):
        with self.cv:
            return 0 if self.cv.wait_for(lambda: self.inbox[threading.get_ident()], .01) else 258

    def PeekMessageW(self, pointer, *_args):
        with self.cv:
            messages = self.inbox[threading.get_ident()]
            if not messages:
                return 0
            identifier, delivered = messages.popleft()
            pointer._obj.message = main.WM_HOTKEY
            pointer._obj.wParam = identifier
            self.done[threading.get_ident()] = delivered
            return 1

    def TranslateMessage(self, _pointer):
        return 1

    def DispatchMessageW(self, _pointer):
        self.done.pop(threading.get_ident()).set()
        return 1

    def press(self, listener):
        done = threading.Event()
        with self.cv:
            assert listener.ident in self.by_thread, "shortcut is not registered"
            self.inbox[listener.ident].append((listener.hotkey_id, done))
            self.cv.notify_all()
        assert done.wait(timeout=1), "fixture did not post the hotkey to Qt"


class CarbonEvents:
    """Minimal allow/deny and delivery fixture for the app's Carbon bridge."""

    def __init__(self):
        self.registered = {}
        self.calls = []
        self.refusals = []

    def GetApplicationEventTarget(self):
        return 1

    def RegisterEventHotKey(self, key, modifiers, identity, _target, _flags, reference):
        marker = (modifiers, key)
        self.calls.append((identity.id, marker))
        if marker in self.registered.values():
            self.refusals.append((identity.id, marker))
            return -9878
        self.registered[identity.id] = marker
        reference._obj.value = identity.id
        return 0

    def UnregisterEventHotKey(self, reference):
        self.registered.pop(reference.value)
        return 0

    def GetEventParameter(self, event, *_args):
        output = _args[-1]._obj
        output.signature, output.id = event[:2]
        return 0

    def GetEventKind(self, event):
        return event[2]


def wait_until(predicate):
    for _ in range(100):
        if predicate():
            return
        QTest.qWait(10)
    assert predicate(), "expected Qt/backend state not reached"


@pytest.fixture
def desktop(tmp_path, monkeypatch):
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    # Native OS handlers are always replaced before another platform is selected.
    monkeypatch.setattr(main.portable_paths, 'portable_base_dir', lambda: str(tmp_path))
    main.invalidate_config_cache()
    profile = tmp_path / 'data' / 'config.json'
    profile.parent.mkdir()
    original = main.fresh_config('en')
    original.update(copy_hotkey='Ctrl+Return', translate_hotkey='Ctrl+Alt+F9',
                    show_update_info=False, main_assistant_visible=False, history=False, copy_history=False,
                    keep_visible_on_ocr=True)
    profile.write_text(json.dumps(original), encoding='utf-8')
    # Keep the primary dispatch wiring, but do not start tray, OCR or native services.
    monkeypatch.setattr(main, 'LAYOUT_EDITOR_MODE', True)
    owner = main.DarkThemeApp(background_services=True)
    owner.show()
    owner.show_settings()
    settings = owner.settings_window
    settings.show_hotkeys_screen()
    owner.activateWindow()
    app.processEvents()
    messages = []
    monkeypatch.setattr(owner, '_show_hotkey_error_dialog', lambda title, message: messages.append(message))
    def overlay_for_fixture(mode):
        assert QtCore.QThread.currentThread() == app.thread(), "capture entry must run on Qt's GUI thread"

    capture = mock.Mock(side_effect=overlay_for_fixture)
    monkeypatch.setattr(ocr, 'get_or_show_overlay', capture)
    owner._hotkey_services_enabled = True
    monkeypatch.setattr(owner, '_ensure_capture_permission', lambda: True)
    listeners = []

    def start(platform, *, copy_shortcut=None, scans=None):
        native = WindowsMessages()
        native.scans.update(scans or {})
        mac = CarbonEvents()
        reg = object.__new__(carbon.HotkeyRegistry)
        reg.library, reg.signature, reg._next_id = mac, 0x434e5451, 0
        reg.callbacks, reg.references, reg.pressed = {}, {}, set()
        monkeypatch.setattr(main.ctypes, 'windll', SimpleNamespace(user32=native), raising=False)
        monkeypatch.setattr(carbon, 'registry', lambda: reg)
        for flag, value in (('IS_MAC', platform == 'mac'), ('IS_WINDOWS', platform == 'windows'), ('IS_LINUX', False)):
            monkeypatch.setattr(main.platform_support, flag, value)

        def create(*args, **kwargs):
            listener = main.HotkeyListenerThread(*args, **kwargs)
            listeners.append(listener)
            return listener

        def press(listener):
            if platform == 'windows':
                native.press(listener)
                return
            assert listener._mac_registration in reg.references
            for kind in (carbon.HOTKEY_PRESSED, carbon.HOTKEY_RELEASED):
                event = (reg.signature, listener._mac_registration, kind)
                assert reg._handle_event(None, event, None) == 0

        monkeypatch.setattr(owner, 'HotkeyListenerThread', create)
        if copy_shortcut is not None:
            # A previously configured binding can have a noncanonical label.
            desktop_copy = create(copy_shortcut, owner.launch_copy, hotkey_id=1)
            owner.config['copy_hotkey'] = copy_shortcut
            owner.copy_hotkey_thread = desktop_copy
            desktop_copy.start()
            with QtCore.QSignalBlocker(settings.copy_hotkey_input):
                settings.copy_hotkey_input.setHotkeyText(copy_shortcut)
        else:
            settings.save_copy_hotkey()
        settings.save_translate_hotkey()
        wait_until(lambda: all(listener.is_alive() and
                    (listener._registered if platform == 'windows' else listener._mac_registration)
                    for listener in listeners))
        return (native if platform == 'windows' else mac), press

    def record(field, key, modifiers=QtCore.Qt.ControlModifier):
        with QtCore.QSignalBlocker(field):
            field.clear()
        field.setFocus(QtCore.Qt.OtherFocusReason)
        if key <= 127 or key >= 0x01000000:
            QTest.keyClick(field, key, modifiers)
        else:
            for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
                app.sendEvent(field, QtGui.QKeyEvent(kind, key, modifiers, chr(key)))
        return field.hotkeyText()

    def finish(field):
        field.clearFocus()
        field.editingFinished.emit()
        app.processEvents()

    yield SimpleNamespace(owner=owner, settings=settings, app=app, profile=profile,
                          messages=messages, capture=capture, start=start, record=record, finish=finish)

    # Closing a focused editor can emit editingFinished during fixture teardown.
    owner._hotkey_services_enabled = False
    owner._background_services = False
    mode_coordinator.stop_active_mode()
    for listener in listeners:
        listener.stop()
        listener.join(timeout=1)
        assert not listener.is_alive()
    owner.force_quit = True
    owner.close()
    owner.deleteLater()
    app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    app.processEvents()
    main.invalidate_config_cache()


@pytest.mark.parametrize('platform', ['windows', 'mac'])
def test_enter_alias_conflict_keeps_previous_shortcut_and_can_still_launch_ocr(desktop, platform):
    backend, press = desktop.start(platform)
    original = desktop.owner.translate_hotkey_thread
    copy = desktop.owner.copy_hotkey_thread
    assert (copy.modifiers, copy.vk) == copy.parse_hotkey('Ctrl+Enter')
    assert desktop.owner.config['copy_hotkey'] == 'Ctrl+Return'
    before = len(backend.calls)
    field = desktop.settings.translate_hotkey_input
    edited = desktop.record(field, QtCore.Qt.Key_Enter)
    assert edited == 'Ctrl+Enter'
    desktop.finish(field)

    assert field.hotkeyText() == 'Ctrl+Alt+F9'
    assert desktop.owner.config['translate_hotkey'] == 'Ctrl+Alt+F9'
    assert json.loads(desktop.profile.read_text(encoding='utf-8'))['translate_hotkey'] == 'Ctrl+Alt+F9'
    assert desktop.owner.translate_hotkey_thread is original and original.is_alive()
    assert desktop.owner.copy_hotkey_thread is copy and copy.is_alive()
    assert len(backend.calls) == before
    assert 'already used' in field.toolTip() and 'Ctrl+Enter' in field.toolTip()
    assert desktop.messages == []
    press(original)
    wait_until(lambda: desktop.capture.call_count == 1)
    desktop.capture.assert_called_once_with('translate')


@pytest.mark.parametrize('platform', ['windows', 'mac'])
def test_russian_yo_records_the_same_grave_key_as_the_latin_layout(desktop, platform):
    backend, press = desktop.start(platform)
    field = desktop.settings.copy_hotkey_input
    previous = desktop.owner.copy_hotkey_thread
    edited = desktop.record(field, ord('Ё'))
    desktop.finish(field)
    assert edited == 'Ctrl+Ё'
    wait_until(lambda: desktop.owner.copy_hotkey_thread is not previous)
    current = desktop.owner.copy_hotkey_thread
    assert not previous.is_alive()
    wait_until(lambda: current.is_alive() and
               (current._registered if platform == 'windows' else current._mac_registration))
    assert json.loads(desktop.profile.read_text(encoding='utf-8'))['copy_hotkey'] == 'Ctrl+Ё'
    expected = ((main.MOD_CONTROL | 0x4000, 0xC0) if platform == 'windows'
                else carbon.parse_hotkey('Ctrl+`'))
    assert (current.modifiers, current.vk) == expected
    assert current.parse_hotkey('Ctrl+ё') == expected
    assert not backend.refusals
    press(current)
    wait_until(lambda: desktop.capture.call_count == 1)
    desktop.capture.assert_called_once_with('copy')


def test_failed_registration_can_retry_same_chord_without_restarting_other_actions(desktop):
    backend, press = desktop.start('windows')
    copy = desktop.owner.copy_hotkey_thread
    previous = desktop.owner.translate_hotkey_thread
    field = desktop.settings.translate_hotkey_input
    possible = main.HotkeyListenerThread('Ctrl+F10', lambda: None)
    marker = (possible.modifiers, possible.vk)
    backend.denied.add(marker)
    assert desktop.record(field, QtCore.Qt.Key_F10) == 'Ctrl+F10'
    desktop.finish(field)
    wait_until(lambda: backend.refusals and not desktop.owner._pending_hotkey_replacements)
    assert previous is desktop.owner.translate_hotkey_thread and previous.is_alive()
    assert field.hotkeyText() == 'Ctrl+Alt+F9'
    assert json.loads(desktop.profile.read_text(encoding='utf-8'))['translate_hotkey'] == 'Ctrl+Alt+F9'
    assert field.toolTip() and not desktop.messages
    assert desktop.owner.copy_hotkey_thread is copy and copy.is_alive()
    backend.denied.remove(marker)
    assert desktop.record(field, QtCore.Qt.Key_F10) == 'Ctrl+F10'
    desktop.finish(field)
    wait_until(lambda: desktop.owner.translate_hotkey_thread is not previous)
    current = desktop.owner.translate_hotkey_thread
    assert not previous.is_alive()
    assert json.loads(desktop.profile.read_text(encoding='utf-8'))['translate_hotkey'] == 'Ctrl+F10'
    wait_until(lambda: current._registered and current.is_alive())
    assert desktop.owner.copy_hotkey_thread is copy and copy.is_alive()
    press(current)
    wait_until(lambda: desktop.capture.call_count == 1)
    desktop.capture.assert_called_once_with('translate')

@pytest.mark.parametrize('platform', ['windows', 'mac'])
def test_recording_focus_suppresses_capture_with_a_modal_open_then_focus_change_recovers(desktop, platform):
    _backend, press = desktop.start(platform)
    listener = desktop.owner.translate_hotkey_thread
    dialog = QtWidgets.QDialog(desktop.owner)
    dialog.setWindowModality(QtCore.Qt.ApplicationModal)
    controls = QtWidgets.QFormLayout(dialog)
    recorder, plain = QtWidgets.QKeySequenceEdit(dialog), QtWidgets.QLineEdit(dialog)
    controls.addRow('Record', recorder)
    controls.addRow('Other input', plain)
    try:
        dialog.show()
        dialog.activateWindow()
        recorder.setFocus()
        desktop.app.processEvents()
        assert desktop.app.activeModalWidget() is dialog
        focus = desktop.app.focusWidget()
        assert recorder is focus or recorder.isAncestorOf(focus)
        press(listener)
        desktop.app.processEvents()
        desktop.capture.assert_not_called()

        plain.setFocus()
        assert desktop.app.focusWidget() is plain
        press(listener)
        wait_until(lambda: desktop.capture.call_count == 1)
        desktop.capture.assert_called_once_with('translate')
    finally:
        dialog.close()
        dialog.deleteLater()
        desktop.app.processEvents()

def test_layout_change_does_not_reinterpret_a_shortcut_still_registered_by_another_action(desktop):
    native, press = desktop.start('windows', copy_shortcut='ctrl+?',
                                  scans={'?': 0x01BF, '/': 0x00BF})
    copy = desktop.owner.copy_hotkey_thread
    translate = desktop.owner.translate_hotkey_thread
    assert copy.hotkey_str == 'ctrl+?'
    assert (copy.modifiers, copy.vk) == (main.MOD_CONTROL | main.MOD_SHIFT | 0x4000, 0xBF)
    native.scans['?'] = 0x01BC  # A new layout, but the live registration has not changed.
    assert copy.parse_hotkey('Ctrl+?')[1] == 0xBC
    field = desktop.settings.translate_hotkey_input
    edited = desktop.record(field, QtCore.Qt.Key_Slash,
                            QtCore.Qt.ControlModifier | QtCore.Qt.ShiftModifier)
    assert edited == 'Ctrl+Shift+/'
    desktop.finish(field)
    assert desktop.owner.translate_hotkey_thread is translate and translate.is_alive()
    assert desktop.owner.copy_hotkey_thread is copy and copy.is_alive()
    assert field.hotkeyText() == 'Ctrl+Alt+F9'
    assert 'already used' in field.toolTip()
    assert not native.refusals
    press(copy)
    wait_until(lambda: desktop.capture.call_count == 1)
    desktop.capture.assert_called_once_with('copy')

def test_queued_press_from_recording_is_not_replayed_after_focus_moves(desktop):
    _native, press = desktop.start('windows')
    listener = desktop.owner.translate_hotkey_thread
    dialog = QtWidgets.QDialog(desktop.owner)
    layout = QtWidgets.QFormLayout(dialog)
    recorder, plain = QtWidgets.QKeySequenceEdit(dialog), QtWidgets.QLineEdit(dialog)
    layout.addRow('Record', recorder)
    layout.addRow('Other input', plain)
    try:
        dialog.show()
        dialog.activateWindow()
        recorder.setFocus()
        desktop.app.processEvents()
        focus = desktop.app.focusWidget()
        assert recorder is focus or recorder.isAncestorOf(focus)
        press(listener)  # Wait for the worker, but do not deliver its Qt event yet.
        plain.setFocus()
        assert desktop.app.focusWidget() is plain
        desktop.app.processEvents()
        desktop.capture.assert_not_called()

        press(listener)
        wait_until(lambda: desktop.capture.call_count == 1)
        desktop.capture.assert_called_once_with('translate')
    finally:
        dialog.close()
        dialog.deleteLater()
        desktop.app.processEvents()
