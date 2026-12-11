"""Opt-in Windows mouse chord. No timers or keyboard observation while idle."""
import ctypes
import threading
from ctypes import wintypes as W
from functools import lru_cache


TAG = 0x43544D52
WM_TIMER, WM_HOTKEY, WM_WAKE = 0x113, 0x312, 0x8001
EVENTS = {0x200: 'move', 0x201: 'ldown', 0x202: 'lup', 0x204: 'rdown', 0x205: 'rup'}


class MouseInfo(ctypes.Structure):
    _fields_ = [('point', W.POINT), ('data', W.DWORD), ('flags', W.DWORD),
                ('time', W.DWORD), ('extra', ctypes.c_size_t)]


class MonitorInfo(ctypes.Structure):
    _fields_ = [('size', W.DWORD), ('bounds', W.RECT), ('work', W.RECT),
                ('flags', W.DWORD), ('name', W.WCHAR * 32)]


@lru_cache(maxsize=1)
def _monitor_api():
    user = ctypes.WinDLL('user32', use_last_error=True)
    user.MonitorFromPoint.argtypes = [W.POINT, W.DWORD]
    user.MonitorFromPoint.restype = W.HANDLE
    user.GetMonitorInfoW.argtypes = [W.HANDLE, ctypes.POINTER(MonitorInfo)]
    return user


class WindowsMonitor:
    def __init__(self, gesture, ready):
        self.gesture, self.ready = gesture, ready
        self._stop = threading.Event()
        self._id = 0
        self._thread = threading.Thread(target=self._run, name='Radial mouse gesture', daemon=True)
        self._thread.start()

    def set_open(self, opened):
        if self._id:
            ctypes.windll.user32.PostThreadMessageW(self._id, WM_WAKE, int(opened), 0)

    def stop(self):
        self._stop.set()
        if self._id:
            ctypes.windll.user32.PostThreadMessageW(self._id, 0x12, 0, 0)

    def _run(self):
        user = ctypes.WinDLL('user32', use_last_error=True)
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        proc = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, W.WPARAM, W.LPARAM)
        user.SetWindowsHookExW.argtypes = [ctypes.c_int, proc, W.HMODULE, W.DWORD]
        user.SetWindowsHookExW.restype = W.HANDLE
        user.CallNextHookEx.argtypes = [W.HANDLE, ctypes.c_int, W.WPARAM, W.LPARAM]
        user.CallNextHookEx.restype = ctypes.c_ssize_t
        user.UnhookWindowsHookEx.argtypes = [W.HANDLE]
        user.mouse_event.argtypes = [W.DWORD, W.DWORD, W.DWORD, W.DWORD, ctypes.c_size_t]
        user.SetTimer.argtypes = [W.HWND, ctypes.c_size_t, W.UINT, ctypes.c_void_p]
        user.SetTimer.restype = ctypes.c_size_t
        user.KillTimer.argtypes = [W.HWND, ctypes.c_size_t]
        kernel.GetModuleHandleW.argtypes = [W.LPCWSTR]
        kernel.GetModuleHandleW.restype = W.HMODULE
        timer = 0
        deferred = None
        escape = False

        def finish_deferred(replay):
            nonlocal timer, deferred
            if timer:
                user.KillTimer(None, timer)
                timer = 0
            if deferred is not None and replay:
                self.gesture.disarm_right()
                user.mouse_event(0x0008, 0, 0, 0, TAG)
            deferred = None

        def escape_shortcut(opened):
            nonlocal escape
            if opened and not escape:
                escape = bool(user.RegisterHotKey(None, 1, 0x4000, 0x1B))
            elif not opened and escape:
                user.UnregisterHotKey(None, 1)
                escape = False

        @proc
        def callback(code, message, address):
            nonlocal deferred, timer
            if code >= 0:
                info = ctypes.cast(address, ctypes.POINTER(MouseInfo)).contents
                if info.extra != TAG:
                    kind = EVENTS.get(message)
                    x, y = info.point.x, info.point.y
                    if deferred is not None and (kind is None or
                            (kind == 'move' and max(abs(x - deferred[0]), abs(y - deferred[1])) > 4)):
                        finish_deferred(True)  # Ordinary drag/wheel; yield the original button.
                    if kind and (kind != 'move' or deferred is not None or self.gesture.showing):
                        consumed = self.gesture.feed(kind, x, y)
                        if kind == 'rdown' and not consumed and self.gesture.origin is not None:
                            # A right down alone can focus a different control or erase
                            # its selection. Buffer only the short chord window. A plain
                            # click replays both edges together at its usual release.
                            deferred = (x, y)
                            timer = user.SetTimer(None, 0, 350, None)
                            if timer:
                                return 1
                            deferred = None
                            self.gesture.disarm_right()
                        elif kind == 'ldown' and consumed and deferred is not None:
                            finish_deferred(False)
                            escape_shortcut(True)
                        elif kind == 'rup' and deferred is not None:
                            finish_deferred(True)
                            user.mouse_event(0x0010, 0, 0, 0, TAG)
                            return 1
                        if consumed:
                            return 1
            return user.CallNextHookEx(None, code, message, address)

        msg = W.MSG()
        user.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)  # Create thread message queue first.
        self._id = kernel.GetCurrentThreadId()
        hook = user.SetWindowsHookExW(14, callback, kernel.GetModuleHandleW(None), 0)
        if not hook:
            self._id = 0
            self.ready(False, 'unavailable')
            return
        try:
            self.ready(True, '')
            while not self._stop.is_set() and user.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_TIMER and timer and msg.wParam == timer:
                    finish_deferred(True)
                elif msg.message == WM_HOTKEY and msg.wParam == 1:
                    self.gesture.feed('escape')
                    escape_shortcut(False)
                elif msg.message == WM_WAKE:
                    escape_shortcut(bool(msg.wParam))
                else:
                    user.TranslateMessage(ctypes.byref(msg))
                    user.DispatchMessageW(ctypes.byref(msg))
        finally:
            self._id = 0
            finish_deferred(True)
            escape_shortcut(False)
            user.UnhookWindowsHookEx(hook)


def logical_point(x, y, screens):
    """Convert native hook pixels using the containing monitor's own scale and origin."""
    from PyQt5.QtCore import QPoint

    user = _monitor_api()
    info = MonitorInfo()
    info.size = ctypes.sizeof(info)
    if user.GetMonitorInfoW(user.MonitorFromPoint(W.POINT(x, y), 2), ctypes.byref(info)):
        for screen in screens:
            if screen.name().split('\\')[-1].lower() == info.name.split('\\')[-1].lower():
                rect, bounds = screen.geometry(), info.bounds
                left = rect.x() + (x - bounds.left) * rect.width() / max(1, bounds.right - bounds.left)
                top = rect.y() + (y - bounds.top) * rect.height() / max(1, bounds.bottom - bounds.top)
                # At 200% and above rounding the last physical pixel can place
                # the wheel on the neighbouring screen (or in a desktop gap).
                return QPoint(max(rect.left(), min(rect.right(), round(left))),
                              max(rect.top(), min(rect.bottom(), round(top))))
    return QPoint(x, y)
