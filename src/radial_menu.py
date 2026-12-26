"""On-demand desktop action wheel. All graphics and action dispatch run in Qt."""
import logging
import math
import sys
import threading

from PyQt5 import QtCore, QtGui, QtWidgets, sip
from PyQt5.QtCore import Qt

from assistant_text import assistant_action_text
from button_styles import button_palette
from radial_gesture import RadialGesture
from radial_text import radial_text
from theme_presets import is_dark_theme
from ui_scaling import DEFAULT_SCALE, desktop_control_scale, native_window_parent, normalize_ui_scale


DEFAULT_ACTIONS = ('area', 'selection', 'copy', 'screen')
PANEL_ACTIONS = {
    'history': 'show_history_view',
    'copy_history': 'show_copy_history_view',
    'engines': 'show_ocr_language_manager',
    'settings': None,
}
ALL_ACTIONS = DEFAULT_ACTIONS + ('dynamic', 'replace', 'text', 'documents', *PANEL_ACTIONS)
WHEEL_CANVAS = 246
RIM_RADIUS = 120


def available_actions():
    return tuple(a for a in ALL_ACTIONS if a != 'replace' or sys.platform in ('win32', 'darwin'))


def preferences(config):
    stored = config.get('radial_menu_actions', DEFAULT_ACTIONS)
    if not isinstance(stored, (list, tuple)):
        stored = DEFAULT_ACTIONS
    actions = tuple(a for a in available_actions() if a in stored) or DEFAULT_ACTIONS
    try:
        seconds = max(1, min(30, int(config.get('radial_menu_seconds', 5))))
    except (ValueError, TypeError, OverflowError):
        seconds = 5
    return actions, seconds


def sector(point, center, radius, count):
    dx, dy = point.x() - center.x(), point.y() - center.y()
    distance = math.hypot(dx, dy)
    if distance < radius * .44 or distance > radius or count < 1:
        return -1
    angle = math.atan2(dx, -dy) * count / math.tau
    return math.floor(angle + .5) % count


def _draw_action(painter, action):
    """Monochrome icons in a 24-point square with the origin at its centre."""
    def line(x1, y1, x2, y2):
        painter.drawLine(QtCore.QLineF(x1, y1, x2, y2))

    def box(x, y, w, h):
        painter.drawRoundedRect(QtCore.QRectF(x, y, w, h), 1.5, 1.5)

    if action == 'area':
        for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            line(9*sx, 9*sy, 4*sx, 9*sy)
            line(9*sx, 9*sy, 9*sx, 4*sy)
    elif action == 'selection':
        line(-8, -8, 8, -8)
        line(0, -8, 0, 9)
        line(-4, 9, 4, 9)
    elif action == 'copy':
        box(-3, -4, 12, 14)
        line(-7, 5, -7, -9)
        line(-7, -9, 4, -9)
    elif action == 'screen':
        box(-10, -8, 20, 14)
        line(0, 6, 0, 10)
        line(-5, 10, 5, 10)
    elif action == 'dynamic':
        line(-10, 2, -6, 2)
        line(-6, 2, -2, -8)
        line(-2, -8, 2, 8)
        line(2, 8, 6, -2)
        line(6, -2, 10, -2)
    elif action == 'replace':
        line(-9, -4, 8, -4)
        line(8, -4, 4, -8)
        line(9, 4, -8, 4)
        line(-8, 4, -4, 8)
    elif action == 'text':
        box(-10, -8, 20, 14)
        line(-5, 6, -7, 10)
        line(-7, 10, 1, 6)
        line(-5, -1, 5, -1)
    elif action == 'documents':
        box(-7, -10, 14, 20)
        for y in (-4, 1, 6):
            line(-3, y, 3, y)
    elif action == 'history':
        painter.drawArc(QtCore.QRectF(-9, -9, 18, 18), 150 * 16, -306 * 16)
        line(-9, -10, -9, -4)
        line(-9, -4, -3, -4)
        line(0, -5, 0, 0)
        line(0, 0, 4, 3)
    elif action == 'copy_history':
        box(-4, -10, 8, 5)
        line(-4, -8, -8, -8)
        line(4, -8, 8, -8)
        line(-8, -8, -8, 10)
        line(8, -8, 8, 10)
        line(-8, 10, 8, 10)
        line(-4, 0, 4, 0)
        line(-4, 5, 1, 5)
    elif action == 'engines':
        box(-7, -7, 14, 14)
        box(-3, -3, 6, 6)
        for side in (-1, 1):
            for pin in (-4, 0, 4):
                line(pin, side * 7, pin, side * 10)
                line(side * 7, pin, side * 10, pin)
    elif action == 'settings':
        for y, x in ((-7, 4), (0, -4), (7, 2)):
            line(-10, y, x - 2, y)
            painter.drawEllipse(QtCore.QPointF(x, y), 2.4, 2.4)
            line(x + 2, y, 10, y)


class ActionWheel(QtWidgets.QWidget):
    clicked = QtCore.pyqtSignal(QtCore.QPoint)
    dismissed = QtCore.pyqtSignal()

    def __init__(self, *, presentation='tool', owner=None):
        on_surface = presentation in ('child', 'preview')
        local_popup = presentation == 'popup'
        flags = Qt.Widget
        if not on_surface:
            flags = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.NoDropShadowWindowHint
            flags |= {'popup': Qt.Popup, 'dialog': Qt.Dialog, 'tool': Qt.Tool | Qt.WindowDoesNotAcceptFocus}[presentation]
        super().__init__(owner, flags)
        self.presentation = presentation
        self.local_popup = local_popup
        self.on_surface = on_surface
        self.setAttribute(Qt.WA_TranslucentBackground)
        accepts_keyboard = presentation in ('popup', 'dialog')
        self.setAttribute(Qt.WA_ShowWithoutActivating, not accepts_keyboard)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setFocusPolicy(Qt.StrongFocus if accepts_keyboard else Qt.NoFocus)
        self.setMouseTracking(True)
        self.hover = -1
        self.actions = ()

    def present(self, anchor, config, language, dark):
        screen = QtGui.QGuiApplication.screenAt(anchor) or QtGui.QGuiApplication.primaryScreen()
        if screen is None:
            return False
        bounds = screen.availableGeometry()
        if self.on_surface:
            parent = self.parentWidget()
            bounds = bounds.intersected(QtCore.QRect(parent.mapToGlobal(QtCore.QPoint()), parent.size()))
            if bounds.isEmpty():
                return False
        # Desktop chrome follows this monitor. Only the user's zoom percentage
        # applies on top; the fixed main canvas has a separate baseline.
        zoom = normalize_ui_scale(config.get('ui_scale_percent', DEFAULT_SCALE)) / 100
        side = min(bounds.width(), bounds.height(), max(96, round(216 * desktop_control_scale(screen) * zoom)))
        self.setFixedSize(side, side)
        if QtGui.QGuiApplication.platformName() == 'xcb':
            self._update_x11_shape(side)
        self.anchor = QtCore.QPoint(anchor)
        left = max(bounds.left(), min(anchor.x() - side // 2, bounds.right() - side + 1))
        top = max(bounds.top(), min(anchor.y() - side // 2, bounds.bottom() - side + 1))
        position = QtCore.QPoint(left, top)
        if self.presentation != 'dialog':
            self.move(parent.mapFromGlobal(position) if self.on_surface else position)
        self.actions, _ = preferences(config)
        self.language, self.colors, self.hover = language, button_palette(dark), -1
        self.setLayoutDirection(Qt.RightToLeft if language == 'ar' else Qt.LeftToRight)
        self.setAccessibleName(radial_text(language, 'title'))
        self.setAccessibleDescription(radial_text(language, 'help'))
        self.setWindowTitle(radial_text(language, 'title'))
        if sys.platform == 'darwin' and QtGui.QGuiApplication.platformName() == 'cocoa' and not self.local_popup:
            from macos_desktop import present_dynamic_panel
            present_dynamic_panel(self)
        else:
            self.show()
            if self.on_surface:
                self.raise_()
            elif self.presentation == 'dialog':
                self.setFocus(Qt.ShortcutFocusReason)
        self.update()
        return True

    def index_at(self, global_point):
        return sector(self.mapFromGlobal(global_point), QtCore.QPointF(self.width()/2, self.height()/2),
                      self.width() * .49, len(self.actions))

    def highlight(self, index):
        if index != self.hover:
            self.hover = index
            self.update()

    def mouseMoveEvent(self, event):
        self.highlight(self.index_at(event.globalPos()))

    def leaveEvent(self, event):
        if self.presentation == 'preview':
            self.highlight(-1)
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(event.globalPos())
        event.accept()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.dismissed.emit()

    def _update_x11_shape(self, side):
        try:
            from PyQt5.QtX11Extras import QX11Info
        except ImportError:
            QX11Info = None
        # Some PyQt5 wheels ship QtX11Extras without exposing this Qt method.
        # Use the same conservative rim as on X11 without QtX11Extras.
        probe = getattr(QX11Info, 'isCompositingManagerRunning', None)
        if callable(probe) and probe():
            if not self.mask().isEmpty():
                self.clearMask()
            return
        from rounded_windows import rounded_clip_region
        scale = side / WHEEL_CANVAS
        inset = side / 2 - RIM_RADIUS * scale
        self.setMask(rounded_clip_region(self.rect(), RIM_RADIUS * scale, inset=inset, stroke_width=scale))

    def paintEvent(self, _event):
        if not self.actions and self.presentation != 'preview':
            return
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        # A single coordinate space for every path, stroke, icon and label.
        p.translate(self.width()/2, self.height()/2)
        p.scale(self.width()/WHEEL_CANVAS, self.height()/WHEEL_CANVAS)
        colors = {k: QtGui.QColor(v) for k, v in self.colors.items()}
        rim = QtCore.QRectF(-RIM_RADIUS, -RIM_RADIUS, 2 * RIM_RADIUS, 2 * RIM_RADIUS)
        core = QtCore.QRectF(-53, -53, 106, 106)
        count = len(self.actions)
        angle = 360 / max(1, count)
        for index, action in enumerate(self.actions):
            start = 90 - index * angle + angle/2
            path = QtGui.QPainterPath()
            path.arcMoveTo(rim, start)
            path.arcTo(rim, start, -angle)
            path.arcTo(core, start - angle, angle)
            path.closeSubpath()
            p.setPen(QtGui.QPen(colors['border'], 1))
            p.setBrush(colors['accent'] if index == self.hover else colors['surface'])
            p.drawPath(path)
            radians = index * math.tau/count
            p.save()
            p.translate(86 * math.sin(radians), -86 * math.cos(radians))
            p.scale(1.12, 1.12)
            p.setPen(QtGui.QPen(QtGui.QColor('white') if index == self.hover else colors['text'],
                                1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            _draw_action(p, action)
            p.restore()
        p.setPen(QtGui.QPen(colors['border'], 1))
        p.setBrush(colors['hover'])
        p.drawEllipse(core)
        selected = 0 <= self.hover < count
        if selected:
            label = assistant_action_text(self.language, self.actions[self.hover])[0]
        else:
            label = f'{count} / {len(available_actions())}' if self.presentation == 'preview' else 'Esc'
        bounds = QtCore.QRectF(-43, -36, 86, 72)
        font = self.font()
        layout = QtGui.QTextOption(Qt.AlignCenter)
        layout.setWrapMode(QtGui.QTextOption.WordWrap)
        layout.setTextDirection(self.layoutDirection() if selected else Qt.LeftToRight)
        for pixel_size in range(14, 8, -1):
            if pixel_size == 11:
                # Break long compound words before shrinking an entire label
                # to tiny text in the centre of the wheel.
                layout.setWrapMode(QtGui.QTextOption.WrapAtWordBoundaryOrAnywhere)
            font.setPixelSize(pixel_size)
            p.setFont(font)
            extent = p.boundingRect(bounds, label, layout)
            if extent.width() <= bounds.width() and extent.height() <= bounds.height():
                break
        p.setPen(colors['text'])
        p.drawText(bounds, label, layout)


class RadialMenuController(QtCore.QObject):
    _input = QtCore.pyqtSignal(object, str, int, int, object)
    _motion = QtCore.pyqtSignal()
    _status = QtCore.pyqtSignal(int, bool, str)
    availability_changed = QtCore.pyqtSignal(str)

    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.gesture = self._new_gesture()
        self.monitor = self.wheel = self.target = None
        self.reason = ''
        self.generation = 0
        self._closed = False
        self._pending = None
        self._motion_lock = threading.Lock()
        self._input.connect(self._receive, Qt.QueuedConnection)
        self._motion.connect(self._move_latest, Qt.QueuedConnection)
        self._status.connect(self._set_available, Qt.QueuedConnection)
        self.timeout = QtCore.QTimer(self)
        self.timeout.setSingleShot(True)
        self.timeout.timeout.connect(self.close)
        QtWidgets.QApplication.instance().aboutToQuit.connect(self.dispose)

    def configure(self, enabled):
        if self._closed:
            return
        self.close()
        if self.monitor is not None and (not enabled or self.reason in ('mac-accessibility', 'unavailable')):
            self.generation += 1
            self.monitor.stop()
            self.monitor = None
            self.reason = ''
            self.gesture = self._new_gesture()
        if enabled and self.monitor is None:
            self.generation += 1
            generation = self.generation

            def report(ok, reason):
                if not self._closed:
                    self._status.emit(generation, ok, reason)

            try:
                if sys.platform == 'win32':
                    from radial_windows import WindowsMonitor
                    self.monitor = WindowsMonitor(self.gesture, report)
                else:
                    from radial_posix import start_monitor
                    self.monitor = start_monitor(self.gesture, report)
            except (ImportError, OSError):
                logging.exception('Radial mouse gesture unavailable')
                report(False, 'unavailable')

    def _new_gesture(self):
        gesture = RadialGesture(lambda kind, x, y: self._notify(gesture, kind, x, y))
        return gesture

    def _current_session(self):
        return self.gesture, self.gesture.session

    def _set_available(self, generation, ok, reason):
        if generation == self.generation and not self._closed:
            self.reason = reason or ('' if ok else 'unavailable')
            self.availability_changed.emit(self.reason)

    def _notify(self, gesture, kind, x, y):
        if self._closed:
            return
        token = (gesture, gesture.session)
        if kind == 'move':
            with self._motion_lock:
                was_empty = self._pending is None
                self._pending = (token, x, y)
            if was_empty:
                self._motion.emit()
        else:
            source = None
            if kind == 'open' and sys.platform in ('win32', 'darwin'):
                from selection_platform import foreground_token
                source = foreground_token()
            self._input.emit(token, kind, x, y, source)

    def _point(self, x, y):
        if sys.platform == 'win32':
            from radial_windows import logical_point
            return logical_point(x, y, QtGui.QGuiApplication.screens())
        # Cocoa event locations and the local Qt filter both use desktop points.
        return QtCore.QPoint(x, y)

    def _move_latest(self):
        with self._motion_lock:
            pending, self._pending = self._pending, None
        if pending and pending[0] == self._current_session() and self._wheel_visible():
            self.wheel.highlight(self.wheel.index_at(self._point(*pending[1:])))

    def _receive(self, token, kind, x, y, source):
        if self._closed or token != self._current_session():
            return
        if kind == 'cancel':
            self.close()
            return
        # A native Escape or right click can arrive while a release is still
        # queued on the GUI thread. Do not start a cancelled action.
        if not self.gesture.showing:
            return
        point = self._point(x, y)
        if kind == 'open':
            self._present(point, source)
        elif self._wheel_visible():
            if kind == 'release' and (point - self.wheel.anchor).manhattanLength() < 7:
                return  # Release in place, then click an icon at leisure.
            if kind == 'release' and self.wheel.index_at(point) < 0:
                if self.wheel.rect().contains(self.wheel.mapFromGlobal(point)):
                    return  # Released at the centre.
            self._choose(point)

    def toggle_at_cursor(self):
        if self._wheel_visible():
            self.close()
        else:
            self.open_at_cursor()

    def open_at_cursor(self):
        if not self._closed:
            self.gesture.manual()
            # Explicitly opened menus must accept Escape and outside clicks
            # when no system gesture observer is running (notably Wayland).
            local = (not self.monitor or bool(self.reason) or sys.platform.startswith('linux'))
            self._present(QtGui.QCursor.pos(), local_popup=local)

    def _present(self, point, source=None, *, local_popup=False):
        app = QtWidgets.QApplication.instance()
        popup = app.activePopupWidget()
        if app.activeModalWidget() or (popup is not None and popup is not self.wheel):
            self.close()
            return
        if sys.platform == 'darwin':
            from macos_desktop import foreground_target
            self.target = foreground_target()
            if source is not None and (not self.target or self.target.pid != source):
                self.target = None
        elif sys.platform == 'win32':
            from selection_platform import foreground_token
            self.target = foreground_token() if source is None else source
        presentation = 'popup' if local_popup else 'tool'
        parent = self.owner
        if app.platformName().startswith('wayland'):
            # Wayland owns top-level placement and popup grabs. Keep a held
            # button gesture on the surface that will receive its releases.
            active = app.activeWindow()
            if active is not None and active is not self.wheel and active.isVisible() and not active.isMinimized():
                parent = active
            if not local_popup:
                presentation = 'child'
            elif (app.applicationState() != Qt.ApplicationActive or active is None or active.isMinimized()
                  or not active.isVisible()):
                # With another client focused there is no popup parent or input
                # serial. Give the compositor an ordinary keyboard-usable dialog.
                presentation = 'dialog'
        parent = native_window_parent(parent) if presentation in ('popup', 'child') else None
        if presentation == 'child' and (parent is None or not parent.isVisible()):
            self.close()
            return
        if self.wheel is not None and (self.wheel.presentation != presentation
                or self.wheel.parentWidget() is not parent):
            self.wheel.dismissed.disconnect(self._dismissed)
            self.wheel.destroyed.disconnect(self._wheel_destroyed)
            self.wheel.hide()
            self.wheel.deleteLater()
            self.wheel = None
        if self.wheel is None:
            self.wheel = ActionWheel(presentation=presentation, owner=parent)
            self.wheel.clicked.connect(self._choose)
            self.wheel.dismissed.connect(self._dismissed)
            self.wheel.destroyed.connect(self._wheel_destroyed)
        if not self.wheel.present(point, self.owner.config, self.owner.current_interface_language,
                                  is_dark_theme(self.owner.current_theme)):
            self.close()
            return
        if hasattr(self.monitor, 'set_open'):
            self.monitor.set_open(True)
        app.installEventFilter(self)
        self.timeout.start(preferences(self.owner.config)[1] * 1000)

    def _dismissed(self):
        if self.gesture.showing:
            self.close()

    def _wheel_destroyed(self):
        self.wheel = None
        if not self._closed:
            self.close()

    def _wheel_visible(self):
        # The application filter can receive destruction events before the
        # wheel's destroyed signal clears its Python wrapper.
        return self.wheel is not None and not sip.isdeleted(self.wheel) and self.wheel.isVisible()

    def eventFilter(self, watched, event):
        if self.gesture.showing and self._wheel_visible():
            if event.type() == QtCore.QEvent.KeyPress:
                key = event.key()
                if key == Qt.Key_Escape:
                    self.close()
                    return True
                if key in (Qt.Key_Right, Qt.Key_Down, Qt.Key_Left, Qt.Key_Up, Qt.Key_Tab, Qt.Key_Backtab):
                    reverse = (key in (Qt.Key_Up, Qt.Key_Left, Qt.Key_Backtab)
                               or (key == Qt.Key_Tab and event.modifiers() & Qt.ShiftModifier))
                    current = self.wheel.hover
                    # The centre has no sector. Enter the ring from either end.
                    index = max(0, current) - 1 if reverse else current + 1
                    self.wheel.highlight(index % len(self.wheel.actions))
                    return True
                if key in (Qt.Key_Enter, Qt.Key_Return, Qt.Key_Space) and self.wheel.hover >= 0:
                    self._finish(self.wheel.actions[self.wheel.hover])
                    return True
            elif event.type() == QtCore.QEvent.MouseButtonPress and isinstance(watched, QtWidgets.QWidget):
                if (watched is not self.wheel and not self.wheel.isAncestorOf(watched)) or not self.wheel.rect().contains(
                        self.wheel.mapFromGlobal(event.globalPos())):
                    self.close()
        return False

    def _choose(self, point):
        if self.gesture.showing and self._wheel_visible():
            index = self.wheel.index_at(point)
            self._finish(None if index < 0 else self.wheel.actions[index])

    def _finish(self, action):
        target = self.target
        token = self._current_session()
        self.close()
        if action:
            QtCore.QTimer.singleShot(0, lambda: self._dispatch(action, target)
                                     if token == self._current_session() else None)

    def _dispatch(self, action, target):
        if self._closed or sip.isdeleted(self) or QtWidgets.QApplication.activeModalWidget():
            return
        popup = QtWidgets.QApplication.activePopupWidget()
        if popup is not None and popup is not self.wheel:
            return
        from desktop_assistant import ACTION_METHODS
        try:
            if action in ('selection', 'replace'):
                if sys.platform == 'darwin':
                    from macos_desktop import same_foreground_target
                    if not same_foreground_target(target, require_focused_element=action == 'replace'):
                        return
                elif sys.platform == 'win32':
                    from selection_platform import foreground_token
                    if not target or target != foreground_token():
                        return
                getattr(self.owner, ACTION_METHODS[action])(expected_target=target)
            elif action == 'text':
                self.owner.open_text_translation()
            elif action in PANEL_ACTIONS:
                # The gesture can be used from another app with our window in
                # the tray. A second invocation must not toggle it back off.
                self.owner.show_window_from_tray(force_show=True)
                self.owner.show_settings()
                method = PANEL_ACTIONS[action]
                if method:
                    getattr(self.owner.settings_window, method)()
            else:
                getattr(self.owner, ACTION_METHODS[action])()
        except Exception:
            logging.exception('Radial menu action failed: %s', action)

    def close(self):
        self.gesture.close()
        self.timeout.stop()
        self.target = None
        if self._wheel_visible():
            self.wheel.hide()
        app = QtWidgets.QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        if hasattr(self.monitor, 'set_open'):
            self.monitor.set_open(False)

    def dispose(self):
        if not self._closed:
            self.configure(False)
            self._closed = True
            if self.wheel:
                self.wheel.deleteLater()
                self.wheel = None
