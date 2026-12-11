"""Read highlighted text from other applications without starting a translation."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess

import platform_support

logger = logging.getLogger("clickntranslate.selection")


def read_qt_primary_selection(app=None):
    """A GUI-thread snapshot, or None when Qt cannot read PRIMARY."""
    try:
        from PyQt5.QtCore import QThread
        if app is None:
            from PyQt5.QtWidgets import QApplication

            app = QApplication.instance()
        if app is not None and QThread.currentThread() == app.thread():
            clipboard = app.clipboard()
            if clipboard.supportsSelection():
                return str(clipboard.text(clipboard.Selection) or '').strip()
    except Exception:
        logger.debug("Qt PRIMARY selection read failed", exc_info=True)
    return None


def read_primary_selection(app=None, *, use_qt=True, explicit=False):
    """Read PRIMARY only. Reserve Wayland paste requests for explicit actions."""
    if use_qt:
        selection = read_qt_primary_selection(app)
        if selection:
            return selection
    commands = [["xclip", "-o", "-selection", "primary"], ["xsel", "--primary", "--output"]]
    if explicit and platform_support.is_wayland():
        commands.insert(0, ["wl-paste", "--primary", "--type", "text", "--no-newline"])
    for command in commands:
        if not shutil.which(command[0]):
            continue
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=3,
                env=platform_support.system_subprocess_env(),
            )
            if completed.returncode == 0:
                text = completed.stdout.strip()
                if text or command[0] == "wl-paste":
                    return text  # A blank Wayland selection must not revive old X11 text.
        except (OSError, UnicodeError, subprocess.TimeoutExpired):
            continue
    return ""


def read_selected_text(*, allow_copy_fallback=False, primary_text=None, validate_target=None):
    """Read a selection; copy-key compatibility requires an explicit action."""
    if validate_target is not None and not validate_target():
        return ""
    if platform_support.IS_LINUX:
        if primary_text is not None:
            # An empty PRIMARY is normal between selections. Do not fork
            # xclip and xsel on every 350 ms passive poll or read stale text.
            return primary_text.strip()
        return read_primary_selection()
    if platform_support.IS_MAC:
        from macos_desktop import read_foreground_selected_text

        return read_foreground_selected_text()
    if platform_support.IS_WINDOWS:
        from windows_selection import read_windows_selected_text

        text = read_windows_selected_text()
        if validate_target is not None and not validate_target():
            return ""
        if text or not allow_copy_fallback:
            return text
        return _read_selection_via_copy(validate_target=validate_target)
    return ""


def _read_selection_via_copy(*, validate_target=None):
    """Read via copy off the GUI thread, restoring even empty clipboard text."""
    preservation = None
    try:
        import ctypes
        import time

        import pyperclip

        from clipboard_formats import application_clipboard_formats
        from clipboard_preservation import ClipboardPreservation
        preservation = ClipboardPreservation(pyperclip.paste, platform_support.copy_text,
                                             formats=application_clipboard_formats())
        if not preservation.has_snapshot():
            return ""
        if validate_target is not None and not validate_target():
            return ""
        if not platform_support.copy_text(""):
            return ""
        preservation.claim("")
        if platform_support.IS_MAC:
            from macos_desktop import send_edit_shortcut

            if not send_edit_shortcut("c", validate_target=validate_target):
                return ""
        elif platform_support.IS_WINDOWS:
            VK_CONTROL = 0x11
            VK_C = 0x43
            KEYEVENTF_KEYUP = 0x0002
            if validate_target is not None and not validate_target():
                return ""
            try:
                ctypes.windll.user32.keybd_event(VK_CONTROL, 0, 0, 0)
                ctypes.windll.user32.keybd_event(VK_C, 0, 0, 0)
                time.sleep(0.02)
            finally:
                ctypes.windll.user32.keybd_event(VK_C, 0, KEYEVENTF_KEYUP, 0)
                ctypes.windll.user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
        # Ctrl+C is delivered asynchronously to the source app. Wait for its
        # first publication, then claim that identity immediately; claiming
        # the still-empty clear would reject our own delayed copy as foreign.
        deadline = time.monotonic() + .2
        while True:
            if validate_target is not None and not validate_target():
                return ""
            captured = preservation.claim_changed()
            if captured is not None:
                if not captured:
                    return ""
                break
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return ""
            time.sleep(min(.02, remaining))
        if validate_target is not None and not validate_target():
            return ""
        if not preservation.owns_clipboard():
            return ""  # A newer copy is neither ours to restore nor selected text.
        text = str(pyperclip.paste() or "").strip()
        return text
    except Exception:
        logger.debug("Copy fallback selection read failed", exc_info=True)
        return ""
    finally:
        if preservation is not None:
            preservation.restore()


def foreground_token():
    """Zero means a lost native target. None is reserved for Linux PRIMARY."""
    try:
        if platform_support.IS_WINDOWS:
            import ctypes
            from ctypes import wintypes
            foreground = ctypes.windll.user32.GetForegroundWindow
            foreground.argtypes = []
            foreground.restype = wintypes.HWND
            return int(foreground() or 0)
        if platform_support.IS_MAC:
            import AppKit
            application = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
            return int(application.processIdentifier()) if application is not None else 0
    except Exception:
        # A queued mouse gesture must not adopt a newly focused application.
        logger.debug("Could not identify the foreground application", exc_info=True)
        return 0
    return None


def is_foreign_foreground():
    """True when another application owns the foreground window."""
    if platform_support.IS_WINDOWS:
        import ctypes
        from ctypes import wintypes

        hwnd = foreground_token()
        if not hwnd:
            return False
        try:
            read_pid = ctypes.windll.user32.GetWindowThreadProcessId
            read_pid.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
            read_pid.restype = wintypes.DWORD
            pid = wintypes.DWORD()
            return bool(read_pid(hwnd, ctypes.byref(pid)) and pid.value and pid.value != os.getpid())
        except (OSError, AttributeError, ValueError):
            logger.debug("Could not identify the foreground window owner", exc_info=True)
            return False
    if platform_support.IS_MAC:
        pid = foreground_token()
        return bool(pid and pid != os.getpid())
    from PyQt5.QtWidgets import QApplication
    return QApplication.activeWindow() is None
