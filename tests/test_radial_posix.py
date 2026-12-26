from types import SimpleNamespace
import sys
import threading
from unittest.mock import Mock

import pytest
from PyQt5 import QtCore, QtGui, QtTest, QtWidgets

from radial_gesture import RadialGesture
import radial_posix


class QuartzEvents:
    kCGEventRightMouseDown, kCGEventRightMouseUp = 3, 4
    kCGEventLeftMouseDown, kCGEventLeftMouseUp = 1, 2
    kCGEventRightMouseDragged, kCGEventLeftMouseDragged = 7, 6
    kCGEventSourceUserData, kCGSessionEventTap = 42, 1

    def __init__(self):
        self.posted = []

    def CGEventCreateCopy(self, event):
        return dict(event)

    def CGEventGetLocation(self, event):
        return SimpleNamespace(x=event["x"], y=event["y"])

    def CGEventGetIntegerValueField(self, event, field):
        return event.get(field, 0)

    def CGEventSetIntegerValueField(self, event, field, value):
        event[field] = value

    def CGEventTapPostEvent(self, proxy, event):
        self.posted.append(event)

    def CGEventPost(self, location, event):
        self.posted.append(event)


@pytest.fixture
def mouse():
    log, scheduled = [], []
    q = QuartzEvents()
    gesture = RadialGesture(lambda *args: log.append(args[0]))
    events = radial_posix._QuartzMouseEvents(q, gesture, scheduled.append)
    def send(kind, x=100, y=80):
        event = {"kind": kind, "x": x, "y": y}
        return events.handle(None, kind, event)
    return SimpleNamespace(q=q, send=send, events=events, scheduled=scheduled, log=log)


def test_cocoa_chord_consumes_both_buttons_without_opening_source_context_menu(mouse):
    q, send = mouse.q, mouse.send
    assert send(q.kCGEventRightMouseDown) is None
    assert send(q.kCGEventRightMouseDragged, 102, 80) is None
    assert send(q.kCGEventLeftMouseDown) is None
    assert send(q.kCGEventLeftMouseUp, 130, 80) is None
    assert send(q.kCGEventRightMouseUp) is None
    assert mouse.log == ["open", "release"]
    assert not q.posted and mouse.scheduled[-1] is None


@pytest.mark.parametrize("release_by", ["up", "drag", "hold"])
def test_cocoa_delivers_original_right_click_drag_or_hold_once_at_original_position(mouse, release_by):
    q, send = mouse.q, mouse.send
    assert send(q.kCGEventRightMouseDown) is None
    if release_by == "drag":
        assert send(q.kCGEventRightMouseDragged, 115)["kind"] == q.kCGEventRightMouseDragged
    elif release_by == "hold":
        mouse.scheduled[-1]()
        replay = q.posted[0]
        assert mouse.events.handle(None, q.kCGEventRightMouseDown, replay) is replay
    if release_by != "up":
        assert send(q.kCGEventLeftMouseDown)["kind"] == q.kCGEventLeftMouseDown
        assert send(q.kCGEventLeftMouseUp)["kind"] == q.kCGEventLeftMouseUp
    assert send(q.kCGEventRightMouseUp)["kind"] == q.kCGEventRightMouseUp
    assert len(q.posted) == 1
    assert (q.posted[0]["kind"], q.posted[0]["x"], q.posted[0]["y"]) == (q.kCGEventRightMouseDown, 100, 80)
    assert mouse.log == []


def test_cocoa_leaves_reverse_order_chord_to_source_application(mouse):
    q, send = mouse.q, mouse.send
    for kind in (q.kCGEventLeftMouseDown, q.kCGEventRightMouseDown, q.kCGEventRightMouseUp, q.kCGEventLeftMouseUp):
        assert send(kind)["kind"] == kind
    assert not mouse.log and not q.posted


def test_missing_accessibility_permission_leaves_manual_menu_available(monkeypatch):
    import macos_desktop
    status = []
    monkeypatch.setitem(sys.modules, "Quartz", SimpleNamespace())
    monkeypatch.setitem(sys.modules, "CoreFoundation", SimpleNamespace())
    monkeypatch.setattr(macos_desktop, "permission_granted", lambda kind: False)
    monitor = radial_posix._MacMouseMonitor(RadialGesture(lambda *_: None), lambda *args: status.append(args))
    monitor.thread.join(2)
    monitor.stop()
    assert not monitor.thread.is_alive()
    assert status == [(False, "mac-accessibility")]


def test_disabling_mac_gesture_removes_the_event_tap(monkeypatch):
    import macos_desktop
    started, stop = threading.Event(), threading.Event()
    calls = []
    q = QuartzEvents()
    q.kCGHeadInsertEventTap, q.kCGEventTapOptionDefault = 0, 0
    q.CGEventTapCreate = lambda *args: "test-tap"
    q.CGEventTapEnable = lambda tap, enabled: calls.append((tap, enabled))
    cf = SimpleNamespace(
        kCFRunLoopDefaultMode=1, CFRunLoopGetCurrent=lambda: "loop",
        CFMachPortCreateRunLoopSource=lambda *args: "source", CFRunLoopAddSource=lambda *args: None,
        CFRunLoopRun=lambda: stop.wait(2), CFRunLoopStop=lambda _: stop.set(),
        CFRunLoopPerformBlock=lambda loop, mode, action: action(), CFRunLoopWakeUp=lambda _: None,
        CFRunLoopRemoveSource=lambda *args: calls.append("removed"), CFMachPortInvalidate=calls.append)
    monkeypatch.setitem(sys.modules, "Quartz", q)
    monkeypatch.setitem(sys.modules, "CoreFoundation", cf)
    monkeypatch.setattr(macos_desktop, "permission_granted", lambda kind: kind == "accessibility")
    monitor = radial_posix._MacMouseMonitor(RadialGesture(lambda *_: None), lambda ok, _: started.set() if ok else None)
    try:
        assert started.wait(2)
    finally:
        monitor.stop()
        monitor.thread.join(2)
    assert not monitor.thread.is_alive()
    assert calls == [("test-tap", True), ("test-tap", False), "removed", "test-tap"]


def test_linux_local_chord_preserves_context_click_and_uninstalls_cleanly(monkeypatch):
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    widget = QtWidgets.QWidget()
    menus, actions, status = [], [], []
    widget.setContextMenuPolicy(QtCore.Qt.CustomContextMenu)
    widget.customContextMenuRequested.connect(menus.append)
    gesture = RadialGesture(lambda kind, x, y: actions.append(kind))
    monkeypatch.setattr(radial_posix.sys, "platform", "linux")
    monitor = radial_posix.start_monitor(gesture, lambda *args: status.append(args))
    def context_request():
        event = QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, QtCore.QPoint(3, 4))
        app.sendEvent(widget, event)
    try:
        assert status == [(True, "app-only")]
        QtTest.QTest.mousePress(widget, QtCore.Qt.RightButton)
        context_request()
        assert not menus
        QtTest.QTest.mouseRelease(widget, QtCore.Qt.RightButton)
        app.processEvents()
        assert len(menus) == 1 and not actions
        QtTest.QTest.mousePress(widget, QtCore.Qt.RightButton)
        context_request()
        QtTest.QTest.mousePress(widget, QtCore.Qt.LeftButton)
        QtTest.QTest.mouseRelease(widget, QtCore.Qt.LeftButton)
        QtTest.QTest.mouseRelease(widget, QtCore.Qt.RightButton)
        context_request()  # Some backends deliver this after the chord's release.
        app.processEvents()
        assert actions == ["open", "release"] and len(menus) == 1
        # A release at the centre leaves the wheel up. Right click dismisses
        # it and must not replay a context request in the widget below it.
        QtTest.QTest.mousePress(widget, QtCore.Qt.RightButton)
        context_request()
        QtTest.QTest.mouseRelease(widget, QtCore.Qt.RightButton)
        context_request()
        app.processEvents()
        assert actions == ["open", "release", "cancel"] and len(menus) == 1
        QtTest.QTest.mousePress(widget, QtCore.Qt.RightButton)
        context_request()
        QtTest.QTest.mouseRelease(widget, QtCore.Qt.RightButton)
        app.processEvents()
        assert len(menus) == 2
    finally:
        monitor.stop()
        widget.deleteLater()


def test_desktop_shortcut_dispatches_to_the_same_radial_menu(monkeypatch):
    import main
    import platform_support
    import single_instance

    owner = Mock()
    assert "radial-menu" in single_instance.COMMANDS
    assert platform_support.shortcut_command("radial-menu", "/opt/Click n Translate") == '"/opt/Click n Translate" --radial-menu'
    signal = SimpleNamespace(emit=lambda callback: callback())
    monkeypatch.setattr(main, "hotkey_dispatcher", SimpleNamespace(triggered=signal))
    main.DarkThemeApp.handle_shortcut_command(owner, "radial-menu")
    owner.show_radial_menu.assert_called_once_with()
