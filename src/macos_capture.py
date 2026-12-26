"""Capture underneath our visible overlays, without changing their opacity.

Called from a worker thread. ScreenCaptureKit is used on macOS 14+, and the
window-list compositor on 13.4. Neither path changes privacy settings or includes
our own windows when exclusion fails. Images stay in memory.
"""

import logging
import os
import platform
import sys
import threading
import time


class CaptureCancelled(Exception):
    pass


def _await_completion(start, cancelled, timeout=8):
    if cancelled():
        raise CaptureCancelled()
    completed = threading.Event()
    lock = threading.Lock()
    result = []

    def receive(value, error):
        # A ScreenCaptureKit completion can outlive a closed overlay. Don't
        # keep a full native frame alive in a cancelled callback's closure.
        with lock:
            if not completed.is_set():
                result.extend((value, error))
                completed.set()

    try:
        start(receive)
        deadline = time.monotonic() + timeout
        while not completed.is_set():
            if cancelled():
                raise CaptureCancelled()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError('macOS screen capture timed out')
            completed.wait(min(remaining, 0.05))
        if cancelled():
            raise CaptureCancelled()
        value, error = result
    finally:
        with lock:
            completed.set()
            result.clear()
    if error is not None:
        raise RuntimeError(str(error.localizedDescription()))
    if value is None:
        raise RuntimeError('macOS returned an empty screen capture')
    return value


def grab_qt_display(screen, x=0, y=0, width=-1, height=-1):
    """Translate a screen-local request to Qt 5 Cocoa's global desktop points."""
    from PyQt5 import QtCore, QtGui

    # QCocoaScreen::grabWindow ignores which screen owns the QScreen. Omitting
    # width/height can capture other displays and even change the bitmap DPR.
    area = screen.geometry()
    if width > 0 and height > 0:
        local = QtCore.QRect(x, y, width, height)
        area = area.intersected(local.translated(area.topLeft()))
    return screen.grabWindow(0, *area.getRect()) if area.isValid() else QtGui.QPixmap()


def _display_matches(display_id, screen_rect):
    import Quartz

    # During sleep/hot-unplug the native ID may be invalid before Qt sees
    # screenRemoved. Quartz can report -1 (unsigned 0xffffffff), also truthy.
    for name in ('CGDisplayIsOnline', 'CGDisplayIsActive'):
        probe = getattr(Quartz, name, None)
        if probe is not None and probe(display_id) != 1:
            return False
    sleeping = getattr(Quartz, 'CGDisplayIsAsleep', None)
    if sleeping is not None and sleeping(display_id):
        return False
    bounds = Quartz.CGDisplayBounds(display_id)
    return tuple(round(value) for value in (
        bounds.origin.x, bounds.origin.y, bounds.size.width, bounds.size.height)) == screen_rect


def _direct_screen_image(image, density):
    """Read only native opaque sRGB pixels. Leave all other formats to AppKit."""
    import objc
    import Quartz as cg
    from PyQt5.QtGui import QImage

    if sys.byteorder != 'little' or cg.CGImageGetBitsPerComponent(image) != 8 or cg.CGImageGetBitsPerPixel(image) != 32:
        return None
    flags = cg.CGImageGetBitmapInfo(image)
    opaque = cg.kCGBitmapByteOrder32Little | cg.kCGImageAlphaNoneSkipFirst
    alpha = cg.kCGBitmapByteOrder32Little | cg.kCGImageAlphaPremultipliedFirst
    if flags not in (opaque, alpha):
        return None
    space = cg.CGImageGetColorSpace(image)
    if space is None or cg.CGColorSpaceCopyName(space) != cg.kCGColorSpaceSRGB:
        return None
    if cg.CGImageGetUTType(image) or cg.CGImageGetDecode(image) is not objc.NULL:
        return None
    width, height = cg.CGImageGetWidth(image), cg.CGImageGetHeight(image)
    stride = cg.CGImageGetBytesPerRow(image)
    if min(width, height) <= 0 or stride < width * 4 or stride % 4:
        return None
    provider = cg.CGImageGetDataProvider(image)
    if provider is None:
        return None
    data = cg.CGDataProviderCopyData(provider)
    if data is None:
        return None
    pixels = bytes(data)
    if len(pixels) != stride * height:
        return None
    if flags == alpha and pixels[3::4].count(255) != stride * height // 4:
        return None
    # Copy to owned, tightly packed pixels before leaving the native pool.
    result = QImage(pixels, width, height, stride, QImage.Format_RGB32).copy()
    if result.isNull():
        return None
    result.setDevicePixelRatio(density)
    return result


class OverlayCapture:
    """One session per overlay; reuse its application exclusion filter."""

    def __init__(self):
        self._screen_key = None
        self._display_id = None
        self._filter = None

    def waiting_for_wake(self, screen_rect, density):
        """Only probe sleep after the last known display lost its filter."""
        if self._filter is not None or self._display_id is None or self._screen_key != (screen_rect, density):
            return False
        import Quartz
        online = getattr(Quartz, 'CGDisplayIsOnline', None)
        asleep = getattr(Quartz, 'CGDisplayIsAsleep', None)
        # A stale display ID must not keep a replacement monitor suspended.
        return ((online is None or online(self._display_id) == 1)
                and asleep is not None and asleep(self._display_id) == 1)

    def capture(self, screen_rect, region_rect, density, cancelled=lambda: False):
        import objc
        from PyQt5.QtGui import QImage
        from AppKit import NSBitmapImageRep, NSBitmapImageFileTypePNG
        from macos_desktop import permission_granted

        if cancelled():
            raise CaptureCancelled()
        if not permission_granted('screen'):
            raise PermissionError('Screen recording access is not available to this process')
        with objc.autorelease_pool():
            if int(platform.mac_ver()[0].split('.')[0]) >= 14:
                try:
                    image = self._capture_sck(screen_rect, region_rect, density, cancelled)
                except Exception:
                    self._filter = None
                    if cancelled() or self.waiting_for_wake(screen_rect, density):
                        raise CaptureCancelled() from None
                    raise
            else:
                image = self._capture_window_list(region_rect, cancelled)
            if cancelled():
                raise CaptureCancelled()
            if image is None:
                raise RuntimeError('macOS returned an empty screen capture')
            # ScreenCaptureKit and the window-list compositor can return a
            # variety of color spaces and pixel layouts. Bypass the expensive
            # PNG round trip only for a verified native format.
            try:
                direct = _direct_screen_image(image, density)
            except CaptureCancelled:
                raise
            except Exception:
                logging.debug('Raw macOS pixels unavailable, using AppKit', exc_info=True)
                direct = None
            if cancelled():
                raise CaptureCancelled()
            if direct is not None:
                return direct
            bitmap = NSBitmapImageRep.alloc().initWithCGImage_(image)
            if bitmap is None:
                raise RuntimeError('Unable to read the captured macOS image')
            data = bitmap.representationUsingType_properties_(NSBitmapImageFileTypePNG, {})
            if cancelled():
                raise CaptureCancelled()
            if data is None:
                raise RuntimeError('Unable to read the captured macOS image')
            result = QImage.fromData(bytes(data), 'PNG')
            if result.isNull():
                raise RuntimeError('Unable to decode the captured macOS image')
            result.setDevicePixelRatio(density)
            return result

    def _capture_sck(self, screen_rect, region_rect, density, cancelled):
        import Quartz
        import ScreenCaptureKit as SCK

        key = (screen_rect, density)
        if self._filter is not None and self._screen_key == key:
            if not _display_matches(self._display_id, screen_rect):
                self._filter = None
                raise RuntimeError('The selected display is no longer available')
        else:
            self._filter = None
            content = _await_completion(
                SCK.SCShareableContent.getShareableContentWithCompletionHandler_, cancelled)
            display = next((candidate for candidate in content.displays()
                            if _display_matches(candidate.displayID(), screen_rect)), None)
            if display is None:
                raise RuntimeError('The selected display is no longer available')
            own_apps = [app for app in content.applications() if app.processID() == os.getpid()]
            if not own_apps:
                raise RuntimeError("Unable to exclude Click'n'Translate from screen capture")
            # Application filtering also excludes newly opened translation
            # areas, so multiple simultaneous overlays never capture each other.
            self._filter = SCK.SCContentFilter.alloc().initWithDisplay_excludingApplications_exceptingWindows_(
                display, own_apps, [])
            if self._filter is None:
                raise RuntimeError("Unable to exclude Click'n'Translate from screen capture")
            self._display_id = display.displayID()
            self._screen_key = key

        x, y, width, height = region_rect
        configuration = SCK.SCStreamConfiguration.alloc().init()
        if configuration is None:
            raise RuntimeError('Unable to configure macOS screen capture')
        configuration.setSourceRect_(Quartz.CGRectMake(
            x - screen_rect[0], y - screen_rect[1], width, height))
        configuration.setWidth_(max(1, round(width * density)))
        configuration.setHeight_(max(1, round(height * density)))
        configuration.setShowsCursor_(False)
        configuration.setCapturesAudio_(False)
        configuration.setScalesToFit_(True)
        image = _await_completion(
            lambda completion: SCK.SCScreenshotManager.captureImageWithFilter_configuration_completionHandler_(
                self._filter, configuration, completion), cancelled)
        if not _display_matches(self._display_id, screen_rect):
            self._filter = None
            raise RuntimeError('The selected display changed during capture')
        return image

    @staticmethod
    def _capture_window_list(region_rect, cancelled=lambda: False):
        import Quartz

        if cancelled():
            raise CaptureCancelled()
        windows = Quartz.CGWindowListCopyWindowInfo(
            Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID) or []
        window_ids = []
        for window in windows:
            owner = window.get(Quartz.kCGWindowOwnerPID)
            number = window.get(Quartz.kCGWindowNumber)
            if owner and int(owner) != os.getpid() and number and int(number) > 0:
                window_ids.append(int(number))
        if cancelled():
            raise CaptureCancelled()
        if not window_ids:
            raise RuntimeError('No windows are available for screen capture')
        return Quartz.CGWindowListCreateImageFromArray(
            Quartz.CGRectMake(*region_rect), window_ids, Quartz.kCGWindowImageBestResolution)
