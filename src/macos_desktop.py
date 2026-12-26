"""macOS integration. Native frameworks are loaded only on demand on a Mac."""

import os
import logging
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import time
from typing import NamedTuple
from xml.parsers.expat import ExpatError

from platform_support import APP_ID
from project_paths import repository_root, source_entry


def user_data_dir():
    # Never write into a signed .app, including when launched from a disk image.
    return str(Path.home() / "Library" / "Application Support" / "ClicknTranslate")


def app_bundle(executable=None):
    for parent in Path(executable or sys.executable).resolve().parents:
        if parent.suffix.lower() == ".app" and (parent / "Contents" / "Info.plist").is_file():
            return str(parent)
    return ""


def launch_arguments():
    if getattr(sys, "frozen", False):
        bundle = app_bundle()
        if not bundle:
            raise RuntimeError("Autostart requires an installed .app bundle.")
        # LaunchServices gives the app its own identity for privacy permissions.
        return ["/usr/bin/open", "-a", bundle, "--args", "--autostart"]
    script = str(source_entry())
    return [sys.executable, script, "--autostart"]


def autostart_path():
    return Path.home() / "Library" / "LaunchAgents" / f"{APP_ID}.plist"


def autostart_enabled():
    try:
        with autostart_path().open("rb") as stream:
            entry = plistlib.load(stream)
        return (isinstance(entry, dict)
                and entry.get("Label") == APP_ID and entry.get("RunAtLoad") is True
                and not entry.get("Disabled", False)
                and entry.get("ProgramArguments") == launch_arguments())
    except (OSError, ValueError, plistlib.InvalidFileException, ExpatError, RuntimeError):
        return False


def set_autostart(enabled):
    path = autostart_path()
    if not enabled:
        path.unlink(missing_ok=True)
        # No KeepAlive: removing the plist is sufficient for the next login and
        # does not terminate the user's current session via launchctl bootout.
        return False
    entry = {"Label": APP_ID, "ProgramArguments": launch_arguments(),
             "RunAtLoad": True, "LimitLoadToSessionType": "Aqua"}
    if not getattr(sys, "frozen", False):
        entry["WorkingDirectory"] = str(repository_root())
    _write_launchagent(path, entry)
    return autostart_enabled()


def _write_launchagent(path, entry):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{APP_ID}-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            plistlib.dump(entry, stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def repair_autostart(restore_missing=False):
    """Follow a moved app without re-enabling disabled or replacing bad agents."""
    path = autostart_path()
    try:
        if not os.path.lexists(path):
            return set_autostart(True) if restore_missing else False
        with path.open('rb') as stream:
            entry = plistlib.load(stream)
        if (not isinstance(entry, dict) or entry.get('Label') != APP_ID
                or entry.get('RunAtLoad') is not True or entry.get('Disabled', False)):
            return False
        expected = launch_arguments()
        if entry.get('ProgramArguments') == expected:
            return True
        entry['ProgramArguments'] = expected
        if not getattr(sys, 'frozen', False):
            entry['WorkingDirectory'] = str(repository_root())
        _write_launchagent(path, entry)
    except (OSError, ValueError, plistlib.InvalidFileException, ExpatError, RuntimeError):
        logging.exception('Could not repair macOS autostart; existing LaunchAgent preserved')
    return autostart_enabled()


def permission_granted(kind):
    if kind == "screen":
        import Quartz
        return bool(Quartz.CGPreflightScreenCaptureAccess())
    if kind == "accessibility":
        import ApplicationServices
        return bool(ApplicationServices.AXIsProcessTrusted())
    raise ValueError(f"Unknown macOS permission: {kind}")


def write_permission_report(output_path, capture=False):
    """Diagnose the installed identity without running OCR or the full UI suite.

    A capture check is explicit, respects the OS grant, and saves dimensions
    only. No screenshot pixels, clipboard content or recognized text are saved.
    """
    import json
    from datetime import datetime, timezone
    report = {'time': datetime.now(timezone.utc).isoformat(), 'pid': os.getpid(),
              'executable': sys.executable, 'bundle': app_bundle(),
              'permissions': {kind: permission_granted(kind) for kind in ('screen', 'accessibility')}}
    if capture:
        report['capture'] = {'attempted': False, 'reason': 'Screen Recording is not granted'}
        if report['permissions']['screen']:
            from PyQt5 import QtWidgets, sip
            app = QtWidgets.QApplication.instance()
            created = app is None
            if created:
                app = QtWidgets.QApplication([])
            screen = app.primaryScreen()
            from macos_capture import grab_qt_display
            pixmap = grab_qt_display(screen) if screen is not None else None
            report['capture'] = {
                'attempted': True, 'nonempty': pixmap is not None and not pixmap.isNull(),
                'width': pixmap.width() if pixmap is not None else 0,
                'height': pixmap.height() if pixmap is not None else 0,
                'dpr': pixmap.devicePixelRatioF() if pixmap is not None else 0,
            }
            del pixmap
            if created:
                sip.delete(app)
    path = Path(output_path).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    return report


def request_permission(kind):
    """Request access for this process and open the matching System Settings pane."""
    if kind not in ('screen', 'accessibility'):
        raise ValueError(f'Unknown macOS permission: {kind}')
    if permission_granted(kind):
        return True
    if kind == 'screen':
        import Quartz
        Quartz.CGRequestScreenCaptureAccess()
    else:
        import ApplicationServices as AX
        AX.AXIsProcessTrustedWithOptions({AX.kAXTrustedCheckOptionPrompt: True})
    # A native prompt can grant access immediately. Opening System Settings
    # and hiding the app in that case would interrupt an already complete flow.
    if permission_granted(kind):
        return True
    pane = 'Privacy_ScreenCapture' if kind == 'screen' else 'Privacy_Accessibility'
    subprocess.Popen(['/usr/bin/open', f'x-apple.systempreferences:com.apple.preference.security?{pane}'])
    # The main window floats above other apps. Hide this application's native
    # windows together so neither it nor its modal guide covers System Settings.
    # Dock / Cmd+Tab restores them with their original state and window levels.
    import AppKit
    AppKit.NSApplication.sharedApplication().hide_(None)
    return permission_granted(kind)


def ensure_permission(kind, parent=None, language="en"):
    """Explain a missing permission in the app's style, only on a user action.

    OS prompts are displayed only after a user clicks the settings button.
    The startup permissions guide uses the same request function.
    """
    if kind not in ('screen', 'accessibility'):
        raise ValueError(f'Unknown macOS permission: {kind}')
    try:
        if permission_granted(kind):
            return True
    except Exception:
        logging.exception('Could not check macOS %s permission', kind)
    from PyQt5 import QtCore, QtWidgets, sip
    app = QtWidgets.QApplication.instance()
    if app is None or app.closingDown() or app.thread() != QtCore.QThread.currentThread():
        return False
    # The modal loop dispatches Carbon hotkeys. Never stack a second prompt
    # while the user is handling this one or the native system dialog.
    if getattr(app, '_macos_permission_pending', False):
        return False
    if kind == 'screen':
        # A repeat hotkey must still stop the current mode if the grant was
        # revoked while it was active. Drop pending timers before box.exec_().
        from mode_coordinator import stop_active_mode
        stop_active_mode()
    from styled_dialogs import StyledMessageBox
    from macos_text import macos_text
    message = macos_text(language, kind) + "\n\n" + macos_text(language, "retry")
    if not getattr(sys, "frozen", False):
        message += "\n\n" + macos_text(language, "python")
    box = StyledMessageBox(parent)
    box.setWindowTitle(macos_text(language, "title"))
    box.setText(message)
    box.setIcon(StyledMessageBox.Information)
    settings = box.addButton(macos_text(language, "open"), StyledMessageBox.AcceptRole)
    box.addButton(macos_text(language, "later"), StyledMessageBox.RejectRole)
    app._macos_permission_pending = True
    try:
        box.exec_()
        if not sip.isdeleted(box) and box.clickedButton() is settings:
            try:
                request_permission(kind)
            except Exception:
                logging.exception('Could not request macOS %s permission', kind)
                if not sip.isdeleted(box):
                    from macos_permissions import settings_error_text
                    StyledMessageBox.warning(parent, macos_text(language, 'title'),
                                             settings_error_text(language))
    finally:
        app._macos_permission_pending = False
        if not sip.isdeleted(box):
            box.deleteLater()
    return False


class ForegroundTarget(NamedTuple):
    pid: int
    window: object
    focused_element: object | None


def foreground_target():
    """Remember the accessibility control when its application exposes one."""
    try:
        import AppKit
        import ApplicationServices as AX
        workspace = AppKit.NSWorkspace.sharedWorkspace()
        application = workspace.frontmostApplication()
        if application is None:
            return None
        pid = int(application.processIdentifier())
        element = AX.AXUIElementCreateApplication(pid)
        error, window = AX.AXUIElementCopyAttributeValue(element, AX.kAXFocusedWindowAttribute, None)
        if error or window is None:
            return None
        error, focused = AX.AXUIElementCopyAttributeValue(element, AX.kAXFocusedUIElementAttribute, None)
        # AX queries are synchronous and still answer for the original process
        # if the user switches applications while that process is responding.
        current = workspace.frontmostApplication()
        if current is None or int(current.processIdentifier()) != pid:
            return None
        return ForegroundTarget(pid, window, None if error else focused)
    except Exception:
        # AX can disappear while a window is closing. Keep capture commands
        # available without passing a substitute edit target to the UI.
        logging.debug("Could not inspect the macOS foreground window", exc_info=True)
        return None


def same_foreground_target(expected, *, require_focused_element=False):
    if expected is None or (require_focused_element and expected.focused_element is None):
        return False
    current = foreground_target()
    if current is None or current.pid != expected.pid:
        return False
    import CoreFoundation
    if not CoreFoundation.CFEqual(current.window, expected.window):
        return False
    if expected.focused_element is None:
        return True
    return current.focused_element is not None and bool(
        CoreFoundation.CFEqual(current.focused_element, expected.focused_element))


def clipboard_sequence():
    import AppKit
    return int(AppKit.NSPasteboard.generalPasteboard().changeCount())


def window_info(number):
    import Quartz
    entries = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionIncludingWindow, int(number))
    return next((dict(entry) for entry in entries or () if int(entry.get('kCGWindowNumber', 0)) == number), {})


def foreground_window_number():
    import AppKit
    import Quartz
    application = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
    if application is None:
        return 0
    pid = int(application.processIdentifier())
    entries = Quartz.CGWindowListCopyWindowInfo(
        Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements, 0)
    return next((int(entry['kCGWindowNumber']) for entry in entries or ()
                 if int(entry.get('kCGWindowOwnerPID', 0)) == pid
                 and int(entry.get('kCGWindowLayer', -1)) == 0), 0)


def window_application_is_active(number):
    """A transient sibling window must not pause capture of the same app."""
    import AppKit

    info = window_info(number)
    if not info or not info.get('kCGWindowIsOnscreen', False):
        return False
    front = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
    return front is not None and int(front.processIdentifier()) == int(info.get('kCGWindowOwnerPID', 0))


def window_number_at_point(x, y):
    """Find the visible source window beneath our region selector."""
    import Quartz

    entries = Quartz.CGWindowListCopyWindowInfo(
        Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements, 0)
    for entry in entries or ():
        if (int(entry.get('kCGWindowOwnerPID', 0)) == os.getpid()
                or int(entry.get('kCGWindowLayer', -1)) != 0
                or float(entry.get('kCGWindowAlpha', 1)) <= 0):
            continue
        bounds = entry.get('kCGWindowBounds', {})
        left, top = bounds.get('X', 0), bounds.get('Y', 0)
        if (left <= x < left + bounds.get('Width', 0)
                and top <= y < top + bounds.get('Height', 0)):
            return int(entry['kCGWindowNumber'])
    return 0


def return_focus_to_window_application(number):
    """Hand off selection focus once; never steal it back on capture ticks."""
    import AppKit

    info = window_info(number)
    pid = int(info.get('kCGWindowOwnerPID', 0))
    if not pid or pid == os.getpid() or not info.get('kCGWindowIsOnscreen', False):
        return False
    front = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
    if front is not None and int(front.processIdentifier()) != os.getpid():
        # The user may have switched apps between selection and this callback.
        return int(front.processIdentifier()) == pid
    target = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    if target is None:
        return False
    application = AppKit.NSApplication.sharedApplication()
    if application.respondsToSelector_('yieldActivationToApplication:'):
        application.yieldActivationToApplication_(target)
    return bool(target.activateWithOptions_(AppKit.NSApplicationActivateIgnoringOtherApps))


def _ax_string(element, attribute):
    import ApplicationServices as AX

    error, value = AX.AXUIElementCopyAttributeValue(element, attribute, None)
    if error or value is None:
        return ""
    return str(value).strip()


def read_foreground_selected_text():
    """Return highlighted text in the frontmost application when Accessibility is granted."""
    import AppKit
    import ApplicationServices as AX

    if not permission_granted("accessibility"):
        return ""
    application = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
    if application is None or int(application.processIdentifier()) == os.getpid():
        return ""
    app_element = AX.AXUIElementCreateApplication(int(application.processIdentifier()))
    error, focused = AX.AXUIElementCopyAttributeValue(
        app_element, AX.kAXFocusedUIElementAttribute, None
    )
    if error or focused is None:
        error, focused = AX.AXUIElementCopyAttributeValue(
            app_element, AX.kAXFocusedWindowAttribute, None
        )
        if error or focused is None:
            return ""
    selected = _ax_string(focused, AX.kAXSelectedTextAttribute)
    if selected:
        return selected
    return ""


def send_edit_shortcut(key, validate_target=None):
    """Send Cmd+C/V without synthesizing releases of keys the user is holding."""
    import Quartz
    if not permission_granted("accessibility"):
        raise RuntimeError("macOS Accessibility permission is required.")
    codes = {"a": 0, "c": 8, "v": 9}
    code = codes[key]
    mask = (Quartz.kCGEventFlagMaskControl | Quartz.kCGEventFlagMaskAlternate
            | Quartz.kCGEventFlagMaskShift | Quartz.kCGEventFlagMaskCommand)
    deadline = time.monotonic() + 1.5
    while Quartz.CGEventSourceFlagsState(Quartz.kCGEventSourceStateCombinedSessionState) & mask:
        if time.monotonic() >= deadline:
            raise RuntimeError("Release the shortcut keys and try again.")
        time.sleep(0.02)
    if validate_target is not None and not validate_target():
        return False
    for pressed in (True, False):
        event = Quartz.CGEventCreateKeyboardEvent(None, code, pressed)
        # Leaving Command on the key-up event also leaves it in Quartz's
        # combined session flags. The following Cmd+V then mistakes our own
        # synthetic Cmd+C for a modifier the user is still holding.
        Quartz.CGEventSetFlags(event, Quartz.kCGEventFlagMaskCommand if pressed else 0)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
    return True


def set_dock_visible(visible):
    """Keep the status item usable while shadow mode opts out of the Dock."""
    import AppKit
    application = AppKit.NSApplication.sharedApplication()
    policy = (AppKit.NSApplicationActivationPolicyRegular if visible
              else AppKit.NSApplicationActivationPolicyAccessory)
    if application.activationPolicy() != policy and not application.setActivationPolicy_(policy):
        raise RuntimeError("macOS could not change the application's Dock visibility.")


def _native_window(widget):
    import ctypes
    import objc
    handle = int(widget.winId())
    if not handle:
        return None
    view = objc.objc_object(c_void_p=ctypes.c_void_p(handle))
    return view.window() if view is not None else None


def _place_in_space(window, *, all_spaces, floating):
    import AppKit
    previous = int(window.collectionBehavior())
    conflicting = (AppKit.NSWindowCollectionBehaviorMoveToActiveSpace |
                   AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces |
                   AppKit.NSWindowCollectionBehaviorFullScreenPrimary |
                   AppKit.NSWindowCollectionBehaviorFullScreenNone)
    desired = (AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces if all_spaces
               else AppKit.NSWindowCollectionBehaviorMoveToActiveSpace)
    # Stage Manager has a separate, mutually exclusive set of collection flags.
    join_apps = getattr(AppKit, 'NSWindowCollectionBehaviorCanJoinAllApplications', 0)
    if join_apps:
        conflicting |= (AppKit.NSWindowCollectionBehaviorPrimary |
                        AppKit.NSWindowCollectionBehaviorAuxiliary)
        desired |= join_apps
    behavior = (previous & ~conflicting) | desired | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary
    if behavior != previous:
        window.setCollectionBehavior_(behavior)
    # Qt 5's Cocoa activation handler resets normal/floating levels when the
    # front app changes. Match the panel level it uses for WindowStaysOnTopHint.
    if floating and window.level() < AppKit.NSModalPanelWindowLevel:
        window.setLevel_(AppKit.NSModalPanelWindowLevel)


def prepare_dynamic_window(widget):
    """Configure Qt's real NSWindow before Cocoa first orders it on screen."""
    import AppKit
    from PyQt5.QtCore import Qt
    # Cocoa hides ordinary Qt::Tool windows while the game stays active.
    # The region selector and the passive output need the same visibility.
    widget.setAttribute(Qt.WA_MacAlwaysShowToolWindow, True)
    window = _native_window(widget)
    if window is not None:
        if window.isKindOfClass_(AppKit.NSPanel):
            window.setFloatingPanel_(True)
            if window.hidesOnDeactivate():
                window.setHidesOnDeactivate_(False)
            if widget.testAttribute(Qt.WA_ShowWithoutActivating):
                mask = window.styleMask() | AppKit.NSWindowStyleMaskNonactivatingPanel
                if mask != window.styleMask():
                    window.setStyleMask_(mask)
        _place_in_space(window, all_spaces=True, floating=True)
    return window


def present_dynamic_panel(widget, *, take_keyboard=False):
    prepare_dynamic_window(widget)
    widget.show()
    # Cocoa may replace the native surface when Qt first maps a panel or
    # changes a window's type. Apply the policy to that actual surface.
    window = prepare_dynamic_window(widget)
    if window is not None:
        window.orderFrontRegardless()
        if take_keyboard:
            window.makeKeyWindow()


def _front_fullscreen_frame():
    """Return the Quartz frame covered by the foreground app, if known."""
    import AppKit
    from PyQt5.QtCore import QRect

    front = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
    if front is None:
        return None
    import Quartz
    displays = []
    for screen in AppKit.NSScreen.screens():
        number = screen.deviceDescription().get('NSScreenNumber')
        if number is None:
            continue
        display = Quartz.CGDisplayBounds(int(number))
        if display.size.width and display.size.height:
            displays.append((display.origin.x, display.origin.y, display.size.width, display.size.height))
    pid = front.processIdentifier()
    windows = Quartz.CGWindowListCopyWindowInfo(
        Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements, 0)
    for window in windows or ():
        if (window.get('kCGWindowOwnerPID') != pid or window.get('kCGWindowLayer') != 0
                or window.get('kCGWindowAlpha', 1) <= 0):
            continue
        bounds = window.get('kCGWindowBounds') or {}
        frame = tuple(bounds.get(key) for key in ('X', 'Y', 'Width', 'Height'))
        if None not in frame:
            for display in displays:
                # Window and screen frames may differ by one Retina pixel.
                if all(abs(a - b) <= 0.5 for a, b in zip(display, frame)):
                    return QRect(*(round(value) for value in display))
    return None


def _other_application_is_fullscreen():
    import AppKit
    application = AppKit.NSApplication.sharedApplication()
    if application.isActive():
        return False
    if application.currentSystemPresentationOptions() & AppKit.NSApplicationPresentationFullScreen:
        return True
    # A background app may see no presentation flag even after the front app
    # enters its own Space. Inspect only visible frames, without reading titles,
    # pixels or accessibility data.
    return _front_fullscreen_frame() is not None


def main_window_position(widget, position, *, fullscreen=False):
    """Keep normal restores in place, but summon over the game on its screen."""
    from PyQt5.QtCore import QRect
    from PyQt5.QtGui import QCursor, QGuiApplication
    from ui_scaling import centered_window_geometry

    frame = QRect(position, widget.size())
    screen = QGuiApplication.screenAt(frame.center())
    if fullscreen and len(QGuiApplication.screens()) > 1:
        game = _front_fullscreen_frame()
        screen = QGuiApplication.screenAt(game.center() if game is not None else QCursor.pos()) or screen
    if screen is None:
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
    if screen is None:
        return position
    bounds = screen.availableGeometry()
    if bounds.contains(frame):
        return position
    target = frame if bounds.contains(frame.center()) else bounds
    return centered_window_geometry(frame, target, bounds).topLeft()


def main_window_needs_summon(widget):
    """A window in another Space is still visible according to QWidget."""
    window = _native_window(widget)
    return window is None or not window.isOnActiveSpace() or _other_application_is_fullscreen()


def prepare_summoned_window(widget):
    window = _native_window(widget)
    if window is None or not window.isVisible() or window.isOnActiveSpace():
        return None
    original = (window, window.collectionBehavior(), window.level())
    _place_in_space(window, all_spaces=False, floating=False)
    return original


def show_main_panel_over_fullscreen(widget, position):
    """Keep the original main UI editable in the foreground game's own Space."""
    from PyQt5.QtCore import Qt
    flags = widget.windowFlags()
    target = main_window_position(widget, position, fullscreen=True)
    if widget._mac_fullscreen_panel is None:
        original = (flags, widget.testAttribute(Qt.WA_ShowWithoutActivating),
                    widget.testAttribute(Qt.WA_MacAlwaysShowToolWindow), position, target)
        # Cocoa orders a regular, activated NSWindow back into its own desktop.
        # A temporary Qt::Tool gives this same widget a real NSPanel surface.
        widget.setWindowFlags((flags & ~Qt.WindowType_Mask) | Qt.Tool | Qt.WindowStaysOnTopHint)
        widget._mac_fullscreen_panel = original
        widget.setAttribute(Qt.WA_ShowWithoutActivating, True)
        widget.setAttribute(Qt.WA_MacAlwaysShowToolWindow, True)
    if widget.isMinimized():
        widget.setWindowState(widget.windowState() & ~Qt.WindowMinimized)
    widget.move(target)
    present_dynamic_panel(widget)


def restore_main_window_flags(widget):
    from PyQt5.QtCore import Qt
    flags, without_activation, always_show_tool, original, target = widget._mac_fullscreen_panel
    position = widget.pos()
    # Temporary relocation to another display should not overwrite the user's
    # normal desktop placement. Keep an intentional drag of the panel.
    if position == target:
        position = original
    widget._mac_fullscreen_panel = None
    widget.setAttribute(Qt.WA_ShowWithoutActivating, without_activation)
    widget.setAttribute(Qt.WA_MacAlwaysShowToolWindow, always_show_tool)
    widget.setWindowFlags(flags)
    widget.move(main_window_position(widget, position))


def restore_minimized_window(window):
    """Let AppKit restore its frame without Qt forcing a subsequent zoom."""
    if window.isMinimized():
        native = _native_window(window)
        # A fullscreen NSPanel can be replaced while its Dock animation is
        # pending. The new NSWindow may already be normal while Qt still
        # reports minimized. AppKit sends no restore event in that case.
        if native is not None and native.isMiniaturized():
            native.deminiaturize_(None)
        else:
            from PyQt5.QtCore import Qt
            window.setWindowState(window.windowState() & ~Qt.WindowMinimized)


def install_status_item_click_handler(tray_icon):
    """Open Qt's native menu outside NSStatusBarButton's mouse tracking loop.

    Qt 5 opens NSMenu synchronously on mouseDown. The menu can consume the
    mouseUp, leaving NSButton tracking forever after the menu closes. Only
    intercept our own status button; Command-drag must still reach AppKit.
    """
    import AppKit
    import weakref
    from PyQt5 import QtCore, sip

    tray_ref = weakref.ref(tray_icon)
    application = AppKit.NSApplication.sharedApplication()

    def handle_event(event):
        tray = tray_ref()
        if (tray is None or sip.isdeleted(tray) or not tray.isVisible()
                or event.modifierFlags() & AppKit.NSEventModifierFlagCommand):
            return event
        window = event.window()
        if window is None:
            return event
        content = window.contentView()
        if content is None:
            return event
        point = content.convertPoint_fromView_(event.locationInWindow(), None)
        view = content.hitTest_(point)
        while view is not None and not isinstance(view, AppKit.NSStatusBarButton):
            view = view.superview()
        if view is None or view.target() is None or view.action() is None:
            return event
        target, action = view.target(), view.action()

        def open_menu():
            current = tray_ref()
            if current is not None and not sip.isdeleted(current) and current.isVisible():
                application.sendAction_to_from_(action, target, view)

        QtCore.QTimer.singleShot(0, open_menu)
        return None  # NSButton must not start its own nested tracking loop.

    mask = (AppKit.NSEventMaskLeftMouseDown | AppKit.NSEventMaskRightMouseDown
            | AppKit.NSEventMaskOtherMouseDown)
    monitor = AppKit.NSEvent.addLocalMonitorForEventsMatchingMask_handler_(mask, handle_event)
    tray_icon.destroyed.connect(lambda: AppKit.NSEvent.removeMonitor_(monitor))
    return monitor


def install_dock_reopen_handler(app, show_window):
    import Foundation
    import objc
    from PyQt5 import QtCore

    class ClicknTranslateReopenHandler(Foundation.NSObject):
        @objc.typedSelector(b'v@:@@')
        def handleReopen_withReplyEvent_(self, event, reply):
            QtCore.QTimer.singleShot(0, show_window)

    handler = ClicknTranslateReopenHandler.alloc().init()
    # Only override the Dock reopen Apple event. Keep Qt's delegate, activation
    # events and file-open handling intact; activating an OCR overlay must not
    # bring the main window back in front of the captured screen.
    Foundation.NSAppleEventManager.sharedAppleEventManager().setEventHandler_andSelector_forEventClass_andEventID_(
        handler, 'handleReopen:withReplyEvent:', int.from_bytes(b'aevt', 'big'), int.from_bytes(b'rapp', 'big'))
    return handler
