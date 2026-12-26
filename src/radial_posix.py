"""Mouse gesture adapters for the optional desktop radial menu."""

import logging
import sys
import threading
import weakref

from PyQt5 import QtCore, QtGui, QtWidgets


class _QtMouseMonitor(QtCore.QObject):
    """Linux owns global shortcuts. Observe only this application's widgets."""

    def __init__(self, feed):
        super().__init__()
        self.feed = feed
        self.held = set()
        self.chord = False
        self.context = None
        self.ignore_release_context = False
        self.app = QtWidgets.QApplication.instance()
        self.app.installEventFilter(self)

    def eventFilter(self, receiver, event):
        kind = event.type()
        if kind == QtCore.QEvent.ApplicationDeactivate:
            self.feed("escape", 0, 0)
            for button in self.held:
                self.feed(button + "up", 0, 0)
            self.held.clear()
            self.chord = False
            self.context = None
            self.ignore_release_context = False
        if not isinstance(receiver, QtWidgets.QWidget):
            return False
        if kind == QtCore.QEvent.ContextMenu and event.reason() == QtGui.QContextMenuEvent.Mouse:
            if self.ignore_release_context:
                # X11 can deliver the native context request after the chord's right-up.
                self.ignore_release_context = False
                return True
            if "r" in self.held:
                if not self.chord:
                    self.context = (weakref.ref(receiver), QtGui.QContextMenuEvent(
                        event.reason(), event.pos(), event.globalPos(), event.modifiers()))
                return True
            return False
        if kind == QtCore.QEvent.KeyPress:
            return event.key() == QtCore.Qt.Key_Escape and self.feed("escape", 0, 0)
        if kind == QtCore.QEvent.MouseMove and self.held:
            point = event.globalPos()
            return self.feed("move", point.x(), point.y())
        if kind not in (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseButtonDblClick,
                        QtCore.QEvent.MouseButtonRelease):
            return False
        button = {QtCore.Qt.LeftButton: "l", QtCore.Qt.RightButton: "r"}.get(event.button())
        if not button:
            return False
        down = kind != QtCore.QEvent.MouseButtonRelease
        if down == (button in self.held):  # Qt may also offer the event to a parent.
            return False
        if down:
            self.held.add(button)
            if button == "r":
                self.ignore_release_context = False
        else:
            self.held.remove(button)
        point = event.globalPos()
        consumed = self.feed(button + ("down" if down else "up"), point.x(), point.y())
        # A right click that cancels an open wheel owns its context request
        # just like the right + left chord that opened it.
        if down and "r" in self.held and consumed:
            self.chord = True
            self.context = None
        if not down and button == "r":
            self.ignore_release_context = self.chord
            if self.context is not None and not self.chord:
                target, menu_event = self.context
                widget = target()
                if widget is not None:
                    try:
                        QtCore.QCoreApplication.postEvent(widget, menu_event)
                    except RuntimeError:  # widget was destroyed while the mouse was held
                        pass
            self.context = None
            self.chord = False
        return consumed

    def stop(self):
        if self.app is not None:
            self.app.removeEventFilter(self)
            self.app = None
            self.deleteLater()


class _QuartzMouseEvents:
    """Defer right-down on Cocoa, which can open a context menu on press."""

    REPLAY_TAG = 0x43544D52

    def __init__(self, quartz, gesture, schedule):
        self.q = quartz
        self.gesture = gesture
        self.schedule = schedule
        self.pending = None
        self.origin = None
        self.types = {quartz.kCGEventRightMouseDown: "rdown", quartz.kCGEventRightMouseUp: "rup",
                      quartz.kCGEventLeftMouseDown: "ldown", quartz.kCGEventLeftMouseUp: "lup",
                      quartz.kCGEventRightMouseDragged: "move", quartz.kCGEventLeftMouseDragged: "move"}

    def flush_pending(self):
        if self.pending is not None:
            event, self.pending = self.pending, None
            self.gesture.disarm_right()
            self.q.CGEventSetIntegerValueField(event, self.q.kCGEventSourceUserData, self.REPLAY_TAG)
            self.q.CGEventPost(self.q.kCGSessionEventTap, event)

    def handle(self, proxy, event_type, event):
        kind = self.types.get(event_type)
        if kind is None or self.q.CGEventGetIntegerValueField(event, self.q.kCGEventSourceUserData) == self.REPLAY_TAG:
            return event
        point = self.q.CGEventGetLocation(event)
        xy = int(point.x), int(point.y)
        if kind == "move" and self.pending is not None:
            if max(abs(xy[0] - self.origin[0]), abs(xy[1] - self.origin[1])) <= 4:
                return None
            # Preserve the source app's native right-drag, including its original down position.
            self.schedule(None)
            self.q.CGEventTapPostEvent(proxy, self.pending)
            self.pending = None
            self.gesture.disarm_right()
            return event
        consumed = self.gesture.feed(kind, *xy)
        if kind == "rdown" and not consumed and self.gesture.origin is not None:
            self.pending = self.q.CGEventCreateCopy(event)
            if self.pending is not None:
                self.origin = xy
                self.schedule(self.flush_pending)
                return None
            self.gesture.disarm_right()
        if kind == "ldown" and consumed:
            self.schedule(None)
            self.pending = None
        if kind == "rup" and self.pending is not None:
            self.schedule(None)
            self.q.CGEventTapPostEvent(proxy, self.pending)
            self.pending = None
        return None if consumed else event


class _MacMouseMonitor:
    def __init__(self, gesture, ready):
        self.gesture = gesture
        self.ready = ready
        self.stopped = threading.Event()
        self.loop = None
        self.escape = None
        self.thread = threading.Thread(target=self._run, name="Radial mouse gesture", daemon=True)
        self.thread.start()

    def set_open(self, opened):
        from macos_hotkeys import registry
        if opened and self.escape is None:
            try:
                self.escape = registry().register_menu_escape(lambda: self.gesture.feed("escape"))
            except (OSError, RuntimeError):
                logging.debug("Escape is already in use", exc_info=True)
        elif not opened and self.escape is not None:
            registry().unregister(self.escape)
            self.escape = None

    def _run(self):
        tap = source = timer = events = None
        try:
            import CoreFoundation as cf
            import Quartz as q
            from macos_desktop import permission_granted

            if not permission_granted("accessibility"):
                if not self.stopped.is_set():
                    self.ready(False, "mac-accessibility")
                return
            def schedule(callback):
                nonlocal timer
                if timer is not None:
                    cf.CFRunLoopTimerInvalidate(timer)
                    timer = None
                if callback is not None:
                    timer = cf.CFRunLoopTimerCreateWithHandler(
                        None, cf.CFAbsoluteTimeGetCurrent() + 0.35, 0, 0, 0, lambda _: callback())
                    cf.CFRunLoopAddTimer(self.loop, timer, cf.kCFRunLoopDefaultMode)

            events = _QuartzMouseEvents(q, self.gesture, schedule)

            def callback(proxy, kind, event, _):
                if self.stopped.is_set():
                    return event
                if kind in (q.kCGEventTapDisabledByTimeout, q.kCGEventTapDisabledByUserInput):
                    self.gesture.feed("escape")
                    self.ready(False, "unavailable")
                    cf.CFRunLoopStop(self.loop)
                    return event
                try:
                    return events.handle(proxy, kind, event)
                except Exception:
                    logging.exception("Radial mouse gesture failed")
                    self.ready(False, "unavailable")
                    cf.CFRunLoopStop(self.loop)
                    return event

            mask = sum(1 << key for key in events.types)
            tap = q.CGEventTapCreate(q.kCGSessionEventTap, q.kCGHeadInsertEventTap,
                                     q.kCGEventTapOptionDefault, mask, callback, None)
            if not tap:
                if not self.stopped.is_set():
                    self.ready(False, "mac-accessibility")
                return
            self.loop = cf.CFRunLoopGetCurrent()
            source = cf.CFMachPortCreateRunLoopSource(None, tap, 0)
            cf.CFRunLoopAddSource(self.loop, source, cf.kCFRunLoopDefaultMode)
            if not self.stopped.is_set():
                q.CGEventTapEnable(tap, True)
                self.ready(True, "")
                cf.CFRunLoopRun()
        except Exception:
            logging.exception("Could not start radial mouse gesture")
            if not self.stopped.is_set():
                self.ready(False, "unavailable")
        finally:
            if tap:
                q.CGEventTapEnable(tap, False)
                if timer is not None:
                    cf.CFRunLoopTimerInvalidate(timer)
                if source:
                    cf.CFRunLoopRemoveSource(self.loop, source, cf.kCFRunLoopDefaultMode)
                cf.CFMachPortInvalidate(tap)
                events.flush_pending()
            self.loop = None

    def stop(self):
        self.stopped.set()
        self.set_open(False)
        loop = self.loop
        if loop is not None:
            import CoreFoundation as cf
            cf.CFRunLoopPerformBlock(loop, cf.kCFRunLoopDefaultMode, lambda: cf.CFRunLoopStop(loop))
            cf.CFRunLoopWakeUp(loop)


def start_monitor(gesture, ready):
    if sys.platform == "darwin":
        return _MacMouseMonitor(gesture, ready)
    monitor = _QtMouseMonitor(gesture.feed)
    ready(True, "app-only")
    return monitor
