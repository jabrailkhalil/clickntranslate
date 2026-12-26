"""Screen capture for Linux.

On X11 Qt can grab the root window directly, which is what the Windows build
does too. Wayland forbids that: a client may not read the screen, so the capture
has to go through the desktop portal (or a compositor helper the user already
trusts).

Order of preference on Wayland:

1. ``org.freedesktop.portal.Screenshot`` — the sanctioned route, shows the
   compositor's own permission prompt on first use,
2. ``grim`` (wlroots/sway), ``gnome-screenshot``, ``spectacle`` — helpers that
   already have the necessary privileges,
3. nothing: the caller gets a message explaining what to install.
"""

import logging
import os
import shutil
import subprocess
import tempfile
import uuid

import platform_support


class CaptureError(RuntimeError):
    """Raised when no capture backend can produce an image."""


class CaptureFrameMismatch(CaptureError):
    """The portal supplied pixels, but not for the requested display."""


class CaptureDeclined(CaptureError):
    """A screenshot permission request ended without authorization to capture."""


class CaptureCancelled(CaptureDeclined):
    """The user cancelled the portal."""


#: External helpers, in the order they are tried. Each entry builds the command
#: that writes a PNG to the given path.
HELPERS = (
    ("grim", lambda path: ["grim", path]),
    ("gnome-screenshot", lambda path: ["gnome-screenshot", "-f", path]),
    ("spectacle", lambda path: ["spectacle", "-b", "-n", "-o", path]),
    ("import", lambda path: ["import", "-window", "root", path]),
)

_HELPER_TIMEOUT = 15
_PORTAL_TIMEOUT_MS = 20000


def _temp_png_path():
    directory = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
    return os.path.join(directory, f"clickntranslate-capture-{uuid.uuid4().hex}.png")


def available_helper():
    """First screenshot helper installed on this system, or ""."""
    for name, _command in HELPERS:
        if shutil.which(name):
            return name
    return ""


def backend_name():
    """Which backend a capture would use right now."""
    if not platform_support.IS_LINUX:
        return "qt"
    if not platform_support.is_wayland():
        return "qt"
    if portal_available():
        return "portal"
    helper = available_helper()
    return helper or ""


def portal_available():
    """Whether the desktop portal exposes the Screenshot interface."""
    if not platform_support.IS_LINUX:
        return False
    try:
        from PyQt5 import QtDBus
    except Exception:
        return False
    try:
        bus = QtDBus.QDBusConnection.sessionBus()
        if not bus.isConnected():
            return False
        interface = QtDBus.QDBusInterface(
            "org.freedesktop.portal.Desktop",
            "/org/freedesktop/portal/desktop",
            "org.freedesktop.DBus.Properties",
            bus,
        )
        # isValid() can be true when the portal exists but exposes no
        # Screenshot interface (e.g. its required backend is missing).
        if not interface.isValid():
            return False
        reply = QtDBus.QDBusReply(interface.call('Get', 'org.freedesktop.portal.Screenshot', 'version'))
        if not reply.isValid():
            return False
        version = reply.value()
        if isinstance(version, QtDBus.QDBusVariant):
            version = version.variant()
        return isinstance(version, int) and version >= 1
    except Exception:
        return False


def capture_with_portal(*, capture_mode=None):
    """Ask the desktop portal for a screenshot. Returns a PNG path.

    The portal answers asynchronously: the method call returns the object path
    of a request, and the image URI arrives on that request's Response signal.
    """
    from PyQt5 import QtCore, QtDBus

    bus = QtDBus.QDBusConnection.sessionBus()
    if not bus.isConnected():
        raise CaptureError("The session D-Bus is not reachable.")

    interface = QtDBus.QDBusInterface(
        "org.freedesktop.portal.Desktop",
        "/org/freedesktop/portal/desktop",
        "org.freedesktop.portal.Screenshot",
        bus,
    )
    if not interface.isValid():
        raise CaptureError("The desktop portal does not provide a Screenshot interface.")

    token = f"clickntranslate_{uuid.uuid4().hex}"
    options = {
        "handle_token": token,
        # Non-interactive: we want the whole screen, the app does its own
        # region selection afterwards.
        "interactive": False,
    }
    result = {"uri": "", "response": None}
    loop = QtCore.QEventLoop()

    class PortalResponseReceiver(QtCore.QObject):
        """QtDBus requires a real QObject slot for signal delivery.

        A plain nested Python function looks callable but QDBusConnection
        rejects it at runtime.  Unit tests did not expose that distinction;
        wlroots' real ``Response(uint, a{sv})`` signal does.
        """

        owner_changed = QtCore.pyqtSignal()

        @QtCore.pyqtSlot("uint", "QVariantMap")
        def receive(self, response_code, results):
            result["response"] = int(response_code)
            try:
                result["uri"] = str(results.get("uri", "") or "")
            except AttributeError:
                result["uri"] = ""
            loop.quit()

    receiver = PortalResponseReceiver()

    # The portal is allowed to emit Response before the Screenshot method call
    # itself returns.  Subscribe to the deterministic request path first or a
    # fast compositor (wlroots is one) can finish the screenshot while nobody
    # is listening, leaving the application to wait until the timeout.
    sender = str(bus.baseService() or "").lstrip(":").replace(".", "_")
    request_path = f"/org/freedesktop/portal/desktop/request/{sender}/{token}"

    connected = bus.connect(
        "org.freedesktop.portal.Desktop",
        request_path,
        "org.freedesktop.portal.Request",
        "Response",
        receiver.receive,
    )
    if not connected:
        raise CaptureError("Could not listen for the portal response.")

    reply = QtDBus.QDBusReply(interface.call("Screenshot", "", options))
    if not reply.isValid():
        bus.disconnect(
            "org.freedesktop.portal.Desktop",
            request_path,
            "org.freedesktop.portal.Request",
            "Response",
            receiver.receive,
        )
        error = reply.error()
        if error.name() in ('org.freedesktop.portal.Error.NotAllowed', 'org.freedesktop.DBus.Error.AccessDenied'):
            raise CaptureDeclined(f"The portal denied screenshot access: {error.message()}")
        raise CaptureError(f"The portal refused the screenshot request: {error.message()}")

    returned_path = (
        str(reply.value().path()) if hasattr(reply.value(), "path") else str(reply.value())
    )
    if not returned_path:
        bus.disconnect(
            "org.freedesktop.portal.Desktop",
            request_path,
            "org.freedesktop.portal.Request",
            "Response",
            receiver.receive,
        )
        raise CaptureError("The portal returned no request handle.")
    if returned_path != request_path:
        # This should not happen for a valid handle_token, but keep unusual
        # portal implementations usable when their response is not immediate.
        bus.disconnect(
            "org.freedesktop.portal.Desktop",
            request_path,
            "org.freedesktop.portal.Request",
            "Response",
            receiver.receive,
        )
        request_path = returned_path
        if not bus.connect(
            "org.freedesktop.portal.Desktop",
            request_path,
            "org.freedesktop.portal.Request",
            "Response",
            receiver.receive,
        ):
            raise CaptureError("Could not listen for the portal response.")

    def close_request():
        message = QtDBus.QDBusMessage.createMethodCall(
            "org.freedesktop.portal.Desktop", request_path,
            "org.freedesktop.portal.Request", "Close",
        )
        try:
            bus.asyncCall(message)
        except RuntimeError as exc:
            logging.debug("Could not close the pending portal request: %s", exc)

    superseded = False
    def stop_waiting():
        nonlocal superseded
        if result["response"] is None and not superseded:
            superseded = True
            close_request()
            # A closed portal request sends no Response.
            loop.quit()

    from mode_coordinator import active_mode, subscribe
    unsubscribe = None
    if result["response"] is None and capture_mode is not None and active_mode() == capture_mode:
        receiver.owner_changed.connect(stop_waiting)
        unsubscribe = subscribe(receiver.owner_changed.emit)
    timer = QtCore.QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    timer.start(_PORTAL_TIMEOUT_MS)
    try:
        if result["response"] is None and not superseded:
            loop.exec_()
    finally:
        if unsubscribe is not None:
            unsubscribe()
        timer.stop()
        bus.disconnect(
            "org.freedesktop.portal.Desktop",
            request_path,
            "org.freedesktop.portal.Request",
            "Response",
            receiver.receive,
        )

    if superseded:
        raise CaptureCancelled("The capture mode was stopped while waiting for the screenshot.")
    if result["response"] is None:
        # A timeout only ends our wait. Explicitly dismiss the outstanding
        # request so its permission dialog cannot remain on the desktop.
        close_request()
        raise CaptureDeclined("The desktop portal did not answer the screenshot request.")
    if result["response"] == 1:
        raise CaptureCancelled("The screenshot request was cancelled.")
    if result["response"] != 0:
        # Response 2 includes both a stored denial and the portal's Deny button.
        raise CaptureDeclined("The desktop portal ended the screenshot request without an image.")

    path = uri_to_path(result["uri"])
    if not path or not os.path.isfile(path):
        raise CaptureError("The portal reported success but produced no image.")
    return path


def uri_to_path(uri):
    """Decode explicitly local file URIs, retaining legacy plain paths."""
    from urllib.parse import unquote, urlparse

    text = str(uri or "")
    if not text:
        return ""
    if not text.lower().startswith("file:"):
        return text
    try:
        parsed = urlparse(text)
    except ValueError:
        return ""
    # Dropping a remote authority could load and then delete a different local
    # file with the same path. No hostname lookup is needed for local forms.
    if parsed.netloc.lower() not in ("", "localhost") or not parsed.path.startswith('/'):
        return ""
    return unquote(parsed.path)


def capture_with_helper(helper=None):
    """Run an external screenshot helper. Returns a PNG path."""
    commands = dict(HELPERS)
    names = [helper] if helper else [name for name, _ in HELPERS]
    errors = []
    for name in names:
        if name not in commands or not shutil.which(name):
            continue
        path = _temp_png_path()
        try:
            completed = subprocess.run(
                commands[name](path),
                capture_output=True,
                text=True,
                timeout=_HELPER_TIMEOUT,
                env=platform_support.system_subprocess_env(),
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            errors.append(f"{name}: {exc}")
            _discard(path)
            continue
        if completed.returncode == 0 and os.path.isfile(path) and os.path.getsize(path) > 0:
            return path
        errors.append(f"{name}: exit {completed.returncode} {(completed.stderr or '').strip()[:120]}")
        _discard(path)
    raise CaptureError("; ".join(errors) if errors else "No screenshot helper is installed.")


def _discard(path):
    try:
        if path and os.path.isfile(path):
            os.unlink(path)
    except OSError:
        pass


def crop_to_screen(pixmap, screen):
    """Cut one screen out of a whole-desktop grab.

    Portals and helpers hand back every monitor in one image, while the caller
    works per screen, so a multi-monitor result has to be cropped to the screen
    it asked for.
    """
    from PyQt5.QtGui import QPixmap

    if pixmap.isNull():
        return pixmap
    if screen is None:
        return QPixmap()
    try:
        geometry = screen.geometry()
        desktop = _desktop_geometry(screen)
    except RuntimeError:
        # A QScreen can be deleted while the portal is preparing its image.
        # Never pass the uncut desktop through when that crop is unknown.
        return QPixmap()
    if desktop.isEmpty() or geometry.isEmpty():
        return QPixmap()
    ratio = pixmap.width() / desktop.width()
    # A compositor can round 853.33 logical pixels to 853. Dividing the
    # composite width by that integer changes which physical pixels are
    # selected. Fractional Wayland scales use units of 1/120. Accept that
    # scale only when both dimensions agree within one physical pixel.
    candidate = round(ratio * 120) / 120
    if (candidate > 0 and abs(desktop.width() * candidate - pixmap.width()) <= 1
            and abs(desktop.height() * candidate - pixmap.height()) <= 1):
        ratio = candidate
    from capture_regions import scaled_pixel_rect
    region = scaled_pixel_rect(geometry.translated(-desktop.topLeft()), ratio)
    region = region.intersected(pixmap.rect())
    if region.isEmpty():
        return QPixmap()
    if region == pixmap.rect():
        pixmap.setDevicePixelRatio(ratio)
        return pixmap
    result = pixmap.copy(region)
    # PNG has no Qt DPR metadata. Selection overlays use that metadata to map
    # logical coordinates back to pixels. A compositor may capture every output
    # at its highest scale, so screen.devicePixelRatio() is not sufficient.
    result.setDevicePixelRatio(ratio)
    return result


def _desktop_geometry(screen):
    """Bounds of the virtual desktop, including monitors left/above primary."""
    from PyQt5.QtCore import QRect
    from PyQt5.QtWidgets import QApplication

    screens = QApplication.screens()
    if screen not in screens:
        return QRect()
    bounds = QRect()
    for item in screens:
        bounds = bounds.united(item.geometry())
    return bounds


def looks_blank(pixmap):
    """Whether a grab came back as a single flat black (or empty) image.

    An X11 client on an Xwayland session gets a root window with nothing in it:
    the grab succeeds, reports the full screen size, and every pixel is black,
    because each application is its own Wayland surface. Handing that on as a
    screenshot sends an empty image to OCR, which then reports "no text found" —
    a wrong answer to the wrong question. Only black counts, so a desktop with a
    plain coloured background is not mistaken for a failure.
    """
    if pixmap is None or pixmap.isNull():
        return True
    image = pixmap.toImage()
    if image.isNull() or image.width() < 2 or image.height() < 2:
        return True
    step_x = max(1, image.width() // 24)
    step_y = max(1, image.height() // 24)
    for y in range(0, image.height(), step_y):
        for x in range(0, image.width(), step_x):
            if (image.pixel(x, y) & 0xFFFFFF) != 0x000000:
                return False
    return True


def qt_platform_name():
    """The windowing system Qt actually connected to, not what the environment
    advertises."""
    try:
        from PyQt5.QtWidgets import QApplication

        app = QApplication.instance()
        return str(app.platformName()) if app is not None else ""
    except Exception:
        return ""


def grab_screen(screen, *, capture_mode=None):
    """Full-screen pixmap for `screen`, using the best available backend.

    Raises CaptureError when nothing on this system can produce a screenshot.
    """
    from PyQt5 import QtGui

    if not platform_support.IS_LINUX:
        return screen.grabWindow(0)

    errors = []
    # Ask Qt what it is running on rather than trusting the environment. A
    # session can export WAYLAND_DISPLAY while this process is an ordinary X11
    # client — every Xwayland app is, and so is anything started on a nested X
    # server from a Wayland login. Reading the environment alone sent those to
    # the portal, which is not there, and capture failed on a display where the
    # plain X11 grab works perfectly.
    blank_x11 = False
    blank_pixmap = None
    platform_name = qt_platform_name()
    logging.info(
        "Screen capture: qt platform=%s, session=%s",
        platform_name or "unknown",
        platform_support.linux_session_type() or "unknown",
    )
    if platform_name == "xcb":
        pixmap = screen.grabWindow(0)
        if not looks_blank(pixmap):
            logging.info("Screen capture: used the X11 root grab")
            return pixmap
        # A real Wayland compositor hands an X11 client an empty root. That is
        # not a failure yet: the portal below is exactly for this case.
        blank_x11 = True
        blank_pixmap = pixmap
        errors.append("the X11 screen grab came back empty")

    if portal_available():
        try:
            path = capture_with_portal(capture_mode=capture_mode)
            try:
                pixmap = QtGui.QPixmap(path)
                if not pixmap.isNull():
                    cropped = crop_to_screen(pixmap, screen)
                    if cropped.isNull():
                        # A successful portal image can be restricted. Do not
                        # widen the capture by requesting pixels via a helper.
                        raise CaptureFrameMismatch(
                            "The portal image does not include the requested screen. Try capturing again."
                        )
                    return cropped
                errors.append("portal: the returned image could not be read")
            finally:
                _discard(path)
        except (CaptureDeclined, CaptureFrameMismatch):
            raise
        except CaptureError as exc:
            errors.append(str(exc))

    try:
        path = capture_with_helper()
        try:
            pixmap = QtGui.QPixmap(path)
            if not pixmap.isNull():
                cropped = crop_to_screen(pixmap, screen)
                if not cropped.isNull():
                    return cropped
                errors.append("helper: the image does not include the requested screen")
            else:
                errors.append("helper: the returned image could not be read")
        finally:
            _discard(path)
    except CaptureError as exc:
        errors.append(str(exc))

    if blank_x11:
        # An all-black grab has two causes and they are not distinguishable from
        # here: an X11 client on a Wayland desktop reading an empty root, or a
        # desktop that is simply black — no wallpaper, and this app hides itself
        # before capturing. The portal above is the fix for the first; if it is
        # not there, hand back what X11 gave us rather than refusing to capture a
        # dark screen. OCR finding no text says the same thing without lying.
        logging.warning(
            "Screen capture: the X11 grab is entirely black. %s", blank_grab_message()
        )
        return blank_pixmap
    raise CaptureError(unavailable_message(errors))


def blank_grab_message():
    """Actionable message for an X11 grab that returned an empty screen."""
    return (
        "Screen capture returned an empty image. This happens when the desktop is "
        f"Wayland and the app is running through Xwayland: only the compositor can read "
        f"the screen. Install {_portal_package()} and log back in, or run an X11 session."
    )


def _portal_package():
    desktop = platform_support.desktop_environment()
    if desktop == "gnome":
        return "xdg-desktop-portal-gnome"
    if desktop == "kde":
        return "xdg-desktop-portal-kde"
    return "xdg-desktop-portal plus the backend for your desktop"


def unavailable_message(errors=()):
    """Actionable message for a Wayland session that cannot be captured."""
    desktop = platform_support.desktop_environment()
    if desktop == "gnome":
        package = "xdg-desktop-portal-gnome"
    elif desktop == "kde":
        package = "xdg-desktop-portal-kde"
    else:
        package = "xdg-desktop-portal plus the backend for your desktop"
    detail = f" ({'; '.join(errors)})" if errors else ""
    return (
        "Screen capture is not permitted in this Wayland session. "
        f"Install {package} and log back in, or start an X11 session instead." + detail
    )
