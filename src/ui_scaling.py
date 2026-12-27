"""Fit and scale the main UI as one scene, independently of desktop/OCR DPI."""

import os
import math
import sys
import weakref

from PyQt5.QtCore import QEvent, QObject, QPoint, QPointF, QRect, QRectF, QSize, QRegularExpression, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QCursor, QFont, QFontDatabase, QFontMetricsF, QIcon, QPainter, QPainterPath, QPalette, QRegularExpressionValidator
from PyQt5.QtWidgets import (
    QApplication, QCheckBox, QGraphicsScene, QGraphicsView, QLabel, QLineEdit, QMainWindow, QMenu, QPushButton,
    QGraphicsProxyWidget, QStyle, QStyleOption, QStyleOptionButton, QStyleOptionFrame,
    QStyleOptionToolButton, QStylePainter, QToolButton, QToolTip, QWidget,
)


BASE_WIDTH, BASE_HEIGHT = 700, 400
# The compact Mac default is 560x320; keep the logical canvas unchanged.
BASE_SCALE = 125 if sys.platform == 'darwin' else 80
MIN_SCALE, DEFAULT_SCALE, MAX_SCALE, SCALE_STEP = 80, 100, 200, 1


def configure_qt_platform():
    """Select scalable font rasterization before Qt initializes Windows."""
    if sys.platform != 'win32' or QApplication.instance() is not None:
        return
    platform = os.environ.get('QT_QPA_PLATFORM', 'windows')
    name, _, options = platform.partition(':')
    if name == 'windows' and not any(option.startswith('fontengine=') for option in options.split(':')):
        os.environ['QT_QPA_PLATFORM'] = platform.rstrip(':') + ':fontengine=freetype'


def configure_interface_style():
    """Keep the custom canvas geometry independent of native Aqua insets."""
    app = QApplication.instance()
    if app is not None and not getattr(app, '_cnt_script_fonts_ready', False):
        from project_paths import resource_root
        font_dir = resource_root() / 'icons' / 'fonts'
        database = QFontDatabase()
        fallbacks = (
            (QFontDatabase.Devanagari, 'NotoSansDevanagari', 'ttf'),
            (QFontDatabase.SimplifiedChinese, 'ClicknTranslateHan', 'otf'),
        )
        for script, family, extension in fallbacks:
            if not database.families(script):
                for weight in ('Regular', 'Bold'):
                    path = font_dir / f'{family}-{weight}.{extension}'
                    if path.is_file():
                        QFontDatabase.addApplicationFont(str(path))
        app._cnt_script_fonts_ready = True
    if sys.platform.startswith('linux') and app is not None and not getattr(app, '_cnt_font_alias_ready', False):
        # QSS names Segoe UI throughout the fixed canvas. Its generic Linux
        # fallback is substantially wider; use the installed Arial-compatible
        # face before Qt computes any control's minimum size.
        families = set(QFontDatabase().families())
        if 'Segoe UI' not in families:
            from project_paths import resource_root
            for name in ('LiberationSans-Regular.ttf', 'LiberationSans-Bold.ttf'):
                path = resource_root() / 'icons' / 'fonts' / name
                if path.is_file():
                    QFontDatabase.addApplicationFont(str(path))
            families = set(QFontDatabase().families())
        if 'Segoe UI' not in families and 'Liberation Sans' in families:
            QFont.insertSubstitution('Segoe UI', 'Liberation Sans')
            font = QFont(app.font())
            font.setFamily('Liberation Sans')
            app.setFont(font)
        app._cnt_font_alias_ready = True
    if sys.platform == 'darwin' and app is not None and not getattr(app, '_cnt_style_ready', False):
        # Aqua extends checkbox/button layout rectangles and uses native menu
        # popups, which overlap controls inside our transformed canvas. Fusion
        # supplies predictable widget metrics; Cocoa still owns native windows,
        # input, Retina rendering and accessibility.
        app.setStyle('Fusion')
        app._cnt_style_ready = True


def configure_interface_font():
    """Use grayscale glyph edges that remain clean under the scene transform."""
    app = QApplication.instance()
    configure_interface_style()
    font = QFont(app.font())
    if sys.platform == 'win32':
        if font.family() in ('MS Shell Dlg', 'MS Shell Dlg 2', 'MS Sans Serif'):
            font.setFamily('Segoe UI')
        # FreeType rasterizes the outlines at the final scale; vertical hinting
        # keeps stems crisp without forcing glyph widths onto the base grid.
        font.setHintingPreference(QFont.PreferVerticalHinting)
    font.setStyleStrategy(QFont.PreferAntialias | QFont.NoSubpixelAntialias)
    if font != app.font():
        # Set the base before stylesheets resolve their fonts. Changing only
        # the canvas font later does not reach stylesheet-rendered controls.
        app.setFont(font)


def normalize_ui_scale(value):
    if isinstance(value, bool):
        return DEFAULT_SCALE
    try:
        value = int(value)
    except (TypeError, ValueError, OverflowError):
        return DEFAULT_SCALE
    return max(MIN_SCALE, min(MAX_SCALE, value))


def maximum_ui_scale(available, content_size=None):
    size = content_size if content_size is not None else QSize(BASE_WIDTH, BASE_HEIGHT)
    percent = min(available.width() * BASE_SCALE // size.width(),
                  available.height() * BASE_SCALE // size.height())
    # The user's preference is 80–200%, but a small logical desktop may need
    # less than 80% to show every control (e.g. a high-DPI secondary monitor).
    return max(1, min(MAX_SCALE, percent))


def interface_scale_factor(config=None, widget=None):
    """One logical UI scale; Qt applies monitor DPI separately, exactly once.

    Screen rectangles and OCR coordinates must never use this factor.
    A dialog's local scale overrides the global preference for its own hints.
    """
    if config is not None:
        return normalize_ui_scale(config.get('ui_scale_percent', DEFAULT_SCALE)) / BASE_SCALE
    if isinstance(widget, QWidget):
        owner = native_window_parent(widget)
        owner = owner.window() if owner is not None else None
        factor = owner.property('ui_effective_scale') if owner is not None else None
        if factor:
            return float(factor)
        controller = getattr(owner, '_ui_scale_controller', None)
        if controller is not None:
            return controller.effective_percent / BASE_SCALE
    app = QApplication.instance()
    value = app.property('ui_scale_percent') if app is not None else DEFAULT_SCALE
    return normalize_ui_scale(value) / BASE_SCALE


def desktop_control_scale(screen=None):
    """DPI-sized capture/desktop chrome, independent of main-window zoom.

    Windows currently keeps screen coordinates in native pixels. Its logical
    DPI therefore still reports e.g. 144 at 150%. When Qt high-DPI scaling is
    enabled, Qt normalizes logical DPI to 96 and applies the DPR itself. Using
    logical DPI (never multiplying DPR) covers both without double scaling.
    """
    screen = screen or QApplication.primaryScreen()
    baseline = 72.0 if sys.platform == 'darwin' else 96.0
    dpi = screen.logicalDotsPerInch() if screen is not None else baseline
    return max(1.0, min(3.0, dpi / baseline))


def paint_centered_glyph(painter, rect, text, font, color):
    """Center the visible outline of a symbol, independent of the font baseline."""
    path = QPainterPath()
    # The single chevron is a physical direction, even in an RTL interface.
    path.addText(0, 0, font, '\u200e' + text)
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    painter.translate(QRectF(rect).center() - path.boundingRect().center())
    painter.fillPath(path, color)
    painter.restore()


class ScaleArrowButton(QToolButton):
    """Every rapid click counts; remember the real pointer through proxy events."""
    click_global = None

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setProperty('pointerHover', False)

    def setEnabled(self, enabled):
        if not enabled:
            # Disabling a focused mouse-clicked arrow makes Qt tab to the next
            # control with TabFocusReason. Clear mouse focus first so it cannot
            # leave a false keyboard outline on the opposite arrow.
            if self.hasFocus() and not self.property('keyboardFocus'):
                self.clearFocus()
            self.setDown(False)
            self.set_pointer_hover(False)
        super().setEnabled(enabled)

    def set_pointer_hover(self, hovered):
        from button_styles import set_pointer_hover
        set_pointer_hover(self, hovered)

    def enterEvent(self, event):
        self.set_pointer_hover(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.set_pointer_hover(False)
        super().leaveEvent(event)

    def hideEvent(self, event):
        self.set_pointer_hover(False)
        self.setDown(False)
        super().hideEvent(event)

    def paintEvent(self, event):
        self.ensurePolished()
        option = QStyleOptionToolButton()
        self.initStyleOption(option)
        option.direction = Qt.LeftToRight
        glyph = option.text
        option.text = ''
        if not self.property('keyboardFocus'):
            option.state &= ~QStyle.State_HasFocus
        if not self.property('pointerHover'):
            option.state &= ~QStyle.State_MouseOver
        painter = QStylePainter(self)
        painter.setLayoutDirection(Qt.LeftToRight)
        painter.drawComplexControl(QStyle.CC_ToolButton, option)
        group = QPalette.Active if self.isEnabled() else QPalette.Disabled
        paint_centered_glyph(painter, self.rect(), glyph, self.font(),
                             option.palette.color(group, QPalette.ButtonText))

    def mouseDoubleClickEvent(self, event):
        self.mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self.click_global = event.globalPos() if event.button() == Qt.LeftButton else None
        try:
            super().mouseReleaseEvent(event)
        finally:
            self.click_global = None


def retain_scale_click(button, global_point):
    """At a screen edge the window cannot move further: keep the arrow reachable.

    Only an explicit mouse click on a scale arrow may reposition the pointer.
    Never warp it on keyboard changes, programmatic changes, or offscreen QA.
    """
    if (isinstance(button, ScaleArrowButton) and button.click_global is not None
            and QApplication.platformName() != 'offscreen'
            and (QCursor.pos() - global_point).manhattanLength() > 1):
        QCursor.setPos(global_point)


def native_window_parent(widget):
    """Keep dialogs/native menus outside the embedded, clipped main canvas."""
    if isinstance(widget, QWidget):
        reference = getattr(widget.window(), '_ui_native_owner', None)
        if reference is not None and reference() is not None:
            return reference()
    return widget


def widget_global_point(widget, point=None):
    """Map through the visible viewport, including a moved/scaled proxy canvas."""
    point = QPoint() if point is None else point
    root = widget.window()
    proxy = root.graphicsProxyWidget()
    if proxy is not None and proxy.scene() is not None:
        views = [view for view in proxy.scene().views() if view.isVisible()]
        if views:
            view = views[0]
            scene_point = proxy.mapToScene(QPointF(widget.mapTo(root, point)))
            return view.viewport().mapToGlobal(view.mapFromScene(scene_point))
    return widget.mapToGlobal(point)


def widget_global_rect(widget):
    origin = widget_global_point(widget)
    end = widget_global_point(widget, QPoint(widget.width(), widget.height()))
    return QRect(origin, QSize(max(1, end.x()-origin.x()), max(1, end.y()-origin.y())))


def widget_popup_geometry(widget, desired, gap=2):
    anchor = widget_global_rect(widget)
    screen = QApplication.screenAt(anchor.center()) or native_window_parent(widget).window().screen()
    bounds = screen.availableGeometry()
    return combo_popup_geometry(anchor, desired, bounds, gap, margin=4)


class _NativeMenuAnchor(QObject):
    """Keep an open native menu attached if its owner changes screen or size."""

    def __init__(self, menu):
        super().__init__(menu)
        anchor = menu.parentWidget()
        self._owner = native_window_parent(anchor).window()
        self._button = anchor if isinstance(anchor, QToolButton) else None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._place)
        self._owner.installEventFilter(self)
        if self._button is not None:
            self._button.installEventFilter(self)
        handle = self._owner.windowHandle()
        if handle is not None:
            handle.screenChanged.connect(self._schedule)

    def record(self, point):
        relative = self._owner.mapFromGlobal(point)
        self._x = relative.x() / max(1, self._owner.width())
        self._y = relative.y() / max(1, self._owner.height())

    def _schedule(self, *_):
        if self.parent().isVisible():
            self._timer.start(0)

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Move, QEvent.Resize):
            self._schedule()
        elif event.type() == QEvent.Hide and self.parent().isVisible():
            self.parent().close()
        return False

    def _place(self):
        menu = self.parent()
        if not menu.isVisible():
            return
        if self._button is not None:
            target = widget_popup_geometry(self._button, menu.size(), gap=0).topLeft()
        else:
            owner = self._owner
            point = owner.mapToGlobal(QPoint(round(self._x * owner.width()), round(self._y * owner.height())))
            screen = QApplication.screenAt(point) or owner.screen()
            bounds = screen.availableGeometry()
            target = QPoint(max(bounds.left(), min(point.x(), bounds.right() - menu.width() + 1)),
                            max(bounds.top(), min(point.y(), bounds.bottom() - menu.height() + 1)))
        menu.move(target)


def prepare_native_popup(popup, position):
    """Bind native popup placement to the monitor containing its anchor.

    QMenu.exec_ can clamp correct desktop coordinates to the primary screen
    when its QWindow has not been created yet. Creating that handle and
    selecting its screen before exec_/popup avoids the wrong-screen clamp.
    Scene-rendered combo lists retain their existing proxy placement.
    """
    if popup.graphicsProxyWidget() is not None:
        return
    screen = QApplication.screenAt(position)
    if screen is not None:
        popup.winId()
        popup.windowHandle().setScreen(screen)
    if isinstance(popup, QMenu) and popup.parentWidget() is not None:
        # QToolButton reuses the same QMenu on every click.
        if not hasattr(popup, '_native_anchor'):
            popup._native_anchor = _NativeMenuAnchor(popup)
        popup._native_anchor.record(position)


def window_position_context(window, owner=None):
    """Resolve an embedded owner to its visible native window and monitor."""
    owner = native_window_parent(owner if owner is not None else window.parentWidget())
    if isinstance(owner, QWidget):
        owner = owner.window()
        if owner is not window and owner.isVisible() and not owner.isMinimized():
            target = owner.frameGeometry()
            screen = QApplication.screenAt(target.center()) or owner.screen()
            return target, screen.availableGeometry()
    screen = QApplication.screenAt(QCursor.pos()) or window.screen() or QApplication.primaryScreen()
    available = screen.availableGeometry() if screen is not None else QRect(0, 0, 1920, 1080)
    return available, available


def centered_window_geometry(frame, target, available, offset=None):
    frame = QRect(frame)
    frame.moveCenter(target.center())
    if offset is not None:
        frame.translate(offset)
    frame.moveLeft(max(available.left(), min(frame.left(), available.right() - frame.width() + 1)))
    frame.moveTop(max(available.top(), min(frame.top(), available.bottom() - frame.height() + 1)))
    return frame


def center_window(window, owner=None, offset=None, available=None):
    target, screen_area = window_position_context(window, owner)
    if available is not None and target == screen_area:
        target = available
    frame = centered_window_geometry(window.frameGeometry(), target,
                                     available if available is not None else screen_area, offset)
    window.move(frame.topLeft())


def paint_scaled_icon(painter, button, option):
    """Request source pixels for the final size, not a stretched 24px preview."""
    from icon_rendering import paint_icon
    size = button.iconSize()
    mode = QIcon.Disabled if not button.isEnabled() else (
        QIcon.Active if option.state & QStyle.State_MouseOver else QIcon.Normal)
    state = QIcon.On if button.isChecked() else QIcon.Off
    target = QRectF((button.width()-size.width())/2, (button.height()-size.height())/2,
                    size.width(), size.height())
    paint_icon(painter, button.icon(), target, mode, state)


class ScaledIconButton(QPushButton):
    def paintEvent(self, event):
        if self.icon().isNull() and self.text():
            self.ensurePolished()
            option = QStyleOptionButton()
            self.initStyleOption(option)
            option.text = ''
            painter = QStylePainter(self)
            painter.drawControl(QStyle.CE_PushButton, option)
            group = QPalette.Active if self.isEnabled() else QPalette.Disabled
            paint_centered_glyph(painter, self.rect(), self.text(), self.font(),
                                 option.palette.color(group, QPalette.ButtonText))
            return
        if self.icon().isNull() or self.text():
            return super().paintEvent(event)
        option = QStyleOptionButton()
        self.initStyleOption(option)
        option.icon = QIcon()
        if not self.property('keyboardFocus'):
            option.state &= ~QStyle.State_HasFocus
        painter = QStylePainter(self)
        painter.drawControl(QStyle.CE_PushButton, option)
        paint_scaled_icon(painter, self, option)


class ScaledIconToolButton(QToolButton):
    def paintEvent(self, event):
        if self.icon().isNull() and self.text():
            self.ensurePolished()
            option = QStyleOptionToolButton()
            self.initStyleOption(option)
            option.direction = Qt.LeftToRight
            text = option.text
            option.text = ''
            if not self.property('keyboardFocus'):
                option.state &= ~QStyle.State_HasFocus
            painter = QStylePainter(self)
            painter.setLayoutDirection(Qt.LeftToRight)
            painter.drawComplexControl(QStyle.CC_ToolButton, option)
            group = QPalette.Active if self.isEnabled() else QPalette.Disabled
            paint_centered_glyph(painter, self.rect(), text, self.font(),
                                 option.palette.color(group, QPalette.ButtonText))
            return
        if self.icon().isNull() or self.text():
            return super().paintEvent(event)
        option = QStyleOptionToolButton()
        self.initStyleOption(option)
        option.icon = QIcon()
        if not self.property('keyboardFocus'):
            option.state &= ~QStyle.State_HasFocus
        painter = QStylePainter(self)
        painter.drawComplexControl(QStyle.CC_ToolButton, option)
        paint_scaled_icon(painter, self, option)


def align_row_text(painter):
    """Apply the same optical lift to all text without moving the row chrome."""
    painter.translate(0.0, -1.0 / (painter.deviceTransform().m22() or 1.0))


class AlignedCheckBox(QCheckBox):
    """Match the label baseline while Qt still paints the indicator and focus."""
    def paintEvent(self, event):
        if not self.text() or '\n' in self.text() or not self.icon().isNull():
            return super().paintEvent(event)
        option = QStyleOptionButton()
        self.initStyleOption(option)
        style = self.style()
        contents = style.subElementRect(QStyle.SE_CheckBoxContents, option, self)
        label, option.text = option.text, ''
        painter = QStylePainter(self)
        painter.drawControl(QStyle.CE_CheckBox, option)
        flags = Qt.AlignLeading | Qt.AlignVCenter | Qt.TextShowMnemonic
        if not style.styleHint(QStyle.SH_UnderlineShortcut, option, self):
            flags |= Qt.TextHideMnemonic
        align_row_text(painter)
        style.drawItemText(painter, contents, int(flags), option.palette,
                           self.isEnabled(), label, self.foregroundRole())


class AlignedLabel(QLabel):
    """Settings row label whose visible ink matches its control's value.

    Native QLabel centres the full line box (ascent plus descent), so the
    glyphs sit one device pixel below the value text painted by
    AlignedLineEdit and DropDownCombo. Lift plain single-line labels by one
    device pixel regardless of the fractional proxy scale; rich text, wrapped
    text and pixmaps keep Qt's own multi-line rendering.
    """

    def paintEvent(self, event):
        if (not self.text() or self.pixmap() is not None or self.wordWrap()
                or self.textFormat() == Qt.RichText
                or Qt.mightBeRichText(self.text())):
            super().paintEvent(event)
            return
        option = QStyleOption()
        option.initFrom(self)
        painter = QPainter(self)
        self.style().drawPrimitive(QStyle.PE_Widget, option, painter, self)
        align_row_text(painter)
        self.style().drawItemText(
            painter, self.contentsRect(), int(QStyle.visualAlignment(option.direction, self.alignment())), self.palette(),
            self.isEnabled(), self.text(), self.foregroundRole())


class AlignedLineEdit(QLineEdit):
    """Value text aligned with its settings row label and dropdown values.

    Native line edits and spin boxes centre their line box inside an inset
    field. At fractional UI scales that drifts 1-2 px from the neighbouring
    label depending on the row's pixel phase. Draw the value inside the
    enclosing stepper's row rectangle and lift it one device pixel, the same
    optical shift DropDownCombo applies to its label.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cursor_visible = True
        self._cursor_timer = QTimer(self)
        self._cursor_timer.timeout.connect(self._blink_cursor)

    def _restart_cursor_blink(self):
        self._cursor_visible = True
        self._cursor_timer.start(max(200, QApplication.cursorFlashTime() or 1000))

    def _blink_cursor(self):
        self._cursor_visible = not self._cursor_visible
        self.update()

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self._restart_cursor_blink()

    def focusOutEvent(self, event):
        self._cursor_timer.stop()
        self._cursor_visible = False
        super().focusOutEvent(event)

    def keyPressEvent(self, event):
        self._restart_cursor_blink()
        super().keyPressEvent(event)

    def _value_rect(self):
        frame = self.parentWidget()
        while frame is not None and frame.property('numberStepper') is not True:
            frame = frame.parentWidget()
        if frame is None:
            return QRectF(self.rect())
        frame_top = self.mapFrom(frame, QPoint(0, 0)).y()
        return QRectF(self.rect().left(), frame_top, self.width(), frame.height())

    def _draw_value(self, painter, rect, flags, text, color):
        painter.setFont(self.font())
        painter.setPen(color)
        painter.drawText(rect, int(flags), text)

    def paintEvent(self, event):
        painter = QPainter(self)
        option = QStyleOptionFrame()
        self.initStyleOption(option)
        self.style().drawPrimitive(QStyle.PE_PanelLineEdit, option, painter, self)
        rect = self._value_rect()
        align_row_text(painter)
        metrics = QFontMetricsF(self.font())
        palette = self.palette()
        group = QPalette.Active if self.isEnabled() else QPalette.Disabled
        color = palette.color(group, QPalette.Text)
        text = self.displayText()
        flags = int(self.alignment() & (Qt.AlignLeft | Qt.AlignRight | Qt.AlignHCenter))
        flags |= int(Qt.AlignVCenter)
        width = metrics.horizontalAdvance(text)
        text_left = rect.left() + (rect.width() - width) / 2.0
        baseline = rect.top() + (rect.height() - metrics.height()) / 2.0 + metrics.ascent()
        self._draw_value(painter, rect, flags, text, color)
        if text and self.hasSelectedText():
            start = self.selectionStart()
            selected = self.selectedText()
            if start >= 0 and selected:
                sel_left = text_left + metrics.horizontalAdvance(text[:start])
                sel_width = metrics.horizontalAdvance(selected)
                sel_rect = QRectF(sel_left, baseline - metrics.ascent(),
                                  sel_width, metrics.height())
                painter.fillRect(sel_rect, palette.color(QPalette.Active, QPalette.Highlight))
                painter.save()
                painter.setClipRect(sel_rect)
                self._draw_value(painter, rect, flags, text,
                                 palette.color(QPalette.Active, QPalette.HighlightedText))
                painter.restore()
        if self.hasFocus() and self._cursor_visible and not self.hasSelectedText():
            position = self.cursorPosition()
            cursor_x = text_left + metrics.horizontalAdvance(text[:position])
            cursor_width = 1.0 / (painter.deviceTransform().m11() or 1.0)
            painter.fillRect(QRectF(cursor_x, baseline - metrics.ascent(),
                                    cursor_width, metrics.height()),
                             palette.color(group, QPalette.Text))
        painter.end()


class ScalePercentEdit(AlignedLineEdit):
    step_requested = pyqtSignal(int)
    cancel_requested = pyqtSignal()

    def finish_background_edit(self):
        if self.isModified():
            self.editingFinished.emit()

    def focusOutEvent(self, event):
        self._select_after_click = False
        super().focusOutEvent(event)
        self.deselect()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignCenter)
        self.setMaxLength(4)
        self.setValidator(QRegularExpressionValidator(QRegularExpression(r'[0-9]{0,3}%?'), self))

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self._select_after_click = True
        self.selectAll()

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if getattr(self, '_select_after_click', False):
            self.selectAll()
            self._select_after_click = False

    def keyPressEvent(self, event):
        self._select_after_click = False
        if event.key() == Qt.Key_Escape:
            self.cancel_requested.emit()
            self.selectAll()
            event.accept()
        elif event.key() in (Qt.Key_Up, Qt.Key_Down):
            self.step_requested.emit(1 if event.key() == Qt.Key_Up else -1)
            self.selectAll()
            event.accept()
        else:
            super().keyPressEvent(event)


class _ScaleView(QGraphicsView):
    before_mouse_release = pyqtSignal()
    mouse_global_position = None
    mouse_event_type = None

    def __init__(self, parent=None):
        super().__init__(parent)
        self._hover_target = None
        self._hover_timer = QTimer(self)
        self._hover_timer.setSingleShot(True)
        self._hover_timer.setInterval(600)
        self._hover_timer.timeout.connect(self._show_control_hint)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)

    def _widget_at(self, position):
        scene_point = self.mapToScene(position)
        item = self.scene().itemAt(scene_point, self.transform()) if self.scene() is not None else None
        if not isinstance(item, QGraphicsProxyWidget) or item.widget() is None:
            return None
        root = item.widget()
        return root.childAt(item.mapFromScene(scene_point).toPoint()) or root

    def _hint_target_at(self, position):
        widget = self._widget_at(position)
        while widget is not None:
            if widget.toolTip():
                return widget
            widget = widget.parentWidget()
        return None

    def _sync_button_hover(self, position=None):
        """Use the actual hit target when a proxy omits or reorders Enter/Leave."""
        from PyQt5 import sip
        from PyQt5.QtWidgets import QAbstractButton
        from button_styles import set_pointer_hover
        target = self._widget_at(position) if position is not None else None
        while target is not None and not isinstance(target, QAbstractButton):
            target = target.parentWidget()
        if target is not None and (not target.isEnabled() or not target.isVisible()):
            target = None
        app = QApplication.instance()
        previous = getattr(app, '_hovered_app_button', lambda: None)()
        if previous is not None and not sip.isdeleted(previous) and previous is not target:
            set_pointer_hover(previous, False)
        if target is not None:
            set_pointer_hover(target, True)

    def _cancel_control_hint(self):
        self._hover_timer.stop()
        if self._hover_target is not None:
            QToolTip.hideText()
        self._hover_target = None

    def _track_control_hint(self, event):
        if event.buttons() or QApplication.instance().property('buttonTooltipsEnabled') is False:
            self._cancel_control_hint()
            return
        target = self._hint_target_at(event.pos())
        previous = self._hover_target() if self._hover_target is not None else None
        changed = target is not previous
        if changed:
            self._cancel_control_hint()
            self._hover_target = weakref.ref(target) if target is not None else None
        if target is not None and (changed or not QToolTip.isVisible()):
            self._hover_timer.start()

    def _show_control_hint(self):
        from PyQt5 import sip
        target = self._hover_target() if self._hover_target is not None else None
        if (target is None or sip.isdeleted(target) or not self.isVisible()
                or not self.window().isActiveWindow() or QApplication.activePopupWidget() is not None
                or QApplication.mouseButtons()
                or QApplication.instance().property('buttonTooltipsEnabled') is False):
            return
        position = QCursor.pos()
        local = self.viewport().mapFromGlobal(position)
        if self.viewport().rect().contains(local) and self._hint_target_at(local) is target:
            # QApplication's native hover timer tracks the viewport as one
            # widget. Bridge successive proxy controls so each receives help.
            rect = widget_global_rect(target)
            area = QRect(self.viewport().mapFromGlobal(rect.topLeft()), rect.size())
            from styled_dialogs import _ensure_control_tooltip
            _ensure_control_tooltip(target)
            QToolTip.showText(position, target.toolTip(), self.viewport(), area)

    def hideEvent(self, event):
        self._cancel_control_hint()
        self._sync_button_hover()
        super().hideEvent(event)

    def viewportEvent(self, event):
        if event.type() == QEvent.ToolTip:
            target = self._hint_target_at(event.pos())
            if target is not None:
                # Do not let the native wake-up event replace this tooltip's
                # viewport owner with a proxy child's stale global rectangle.
                self._hover_target = weakref.ref(target)
                self._show_control_hint()
                event.accept()
                return True
        if event.type() in (QEvent.Leave, QEvent.Hide, QEvent.MouseButtonPress):
            self._cancel_control_hint()
            if event.type() in (QEvent.Leave, QEvent.Hide):
                self._sync_button_hover()
        elif event.type() == QEvent.MouseMove:
            self._track_control_hint(event)
        if event.type() in (QEvent.MouseButtonPress, QEvent.MouseMove, QEvent.MouseButtonRelease):
            # Preserve desktop coordinates through proxy rounding and focus changes.
            self.mouse_global_position = event.globalPos()
            self.mouse_event_type = event.type()
            try:
                if event.type() == QEvent.MouseButtonRelease:
                    self.before_mouse_release.emit()
                result = super().viewportEvent(event)
                if event.type() in (QEvent.MouseMove, QEvent.MouseButtonRelease):
                    # Qt forwards these moves through the proxy after native
                    # hover notifications. Resolve the final state once, with
                    # the same coordinate mapping as the visible canvas.
                    self._sync_button_hover(event.pos())
                return result
            finally:
                self.mouse_global_position = None
                self.mouse_event_type = None
        return super().viewportEvent(event)


class _InterfaceCanvas(QMainWindow):
    def __init__(self, owner):
        super().__init__()
        self._ui_native_owner = weakref.ref(owner)
        self.setWindowFlags(Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_QuitOnClose, False)
        self.setFixedSize(BASE_WIDTH, BASE_HEIGHT)
        self.setAcceptDrops(True)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Content can force the canvas wider than its 700px base size. Keep
        # the header controls attached to the visible canvas edges after that
        # resize instead of leaving a short title strip at the top.
        owner = self._ui_native_owner()
        layout_title = getattr(owner, '_layout_title_buttons', None)
        if layout_title is not None:
            layout_title()

    def mousePressEvent(self, event):
        self._ui_native_owner().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        self._ui_native_owner().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._ui_native_owner().mouseReleaseEvent(event)

    def dragEnterEvent(self, event):
        self._ui_native_owner().dragEnterEvent(event)

    def dropEvent(self, event):
        self._ui_native_owner().dropEvent(event)

    def keyPressEvent(self, event):
        self._ui_native_owner().keyPressEvent(event)


class MainWindowScaleController(QObject):
    changed = pyqtSignal(int, int)  # effective percentage, screen maximum

    def __init__(self, owner):
        super().__init__(owner)
        configure_interface_font()
        self.owner = owner
        self.requested_percent = MIN_SCALE
        self.effective_percent = MIN_SCALE
        self.maximum_percent = MAX_SCALE
        self._screen = None
        self._window_handle = None
        self._shown = False
        self._initial_position = owner.pos()
        self._initial_area = QRect()
        self._welcome_frame = QRect()
        self._welcome_screen = None
        self._hidden_screen = None
        self._hidden_position = QPoint()
        self._hidden_area = QRect()
        self.canvas = _InterfaceCanvas(owner)
        self._content_timer = QTimer(self)
        self._content_timer.setSingleShot(True)
        self._content_timer.timeout.connect(self._refresh_content_size)
        self._screen_timer = QTimer(self)
        self._screen_timer.setSingleShot(True)
        self._screen_timer.timeout.connect(self.refresh)
        self.canvas.installEventFilter(self)
        owner.installEventFilter(self)
        self.view = _ScaleView(owner)
        self.view.setObjectName('mainUiScaleView')
        self.view.viewport().setObjectName('mainUiViewport')
        self.view.setFrameShape(QGraphicsView.NoFrame)
        self.view.setStyleSheet('QGraphicsView#mainUiScaleView { border:0; padding:0; margin:0; }')
        self.view.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        # Ordinary child changes (including the 16px companion) must not
        # repaint the entire scaled window. Theme/scale transitions explicitly
        # invalidate the whole viewport below, avoiding old-theme edge strips.
        self.view.setViewportUpdateMode(QGraphicsView.BoundingRectViewportUpdate)
        self.view.setFocusPolicy(Qt.StrongFocus)
        self.scene = QGraphicsScene(self.view)
        self.view.setScene(self.scene)
        self.proxy = self.scene.addWidget(self.canvas)
        self.proxy.setPos(0, 0)
        self.canvas.hide()
        self.view.setSceneRect(0, 0, BASE_WIDTH, BASE_HEIGHT)
        self.owner.setCentralWidget(self.view)
        self._bind_window_screen()

    def eventFilter(self, watched, event):
        if watched is self.owner and event.type() == QEvent.Hide and self._shown:
            self._hidden_screen = self._frame_screen()
            self._hidden_position = self.owner.pos()
            self._hidden_area = QRect(self.available_geometry())
        if watched is self.owner and event.type() == QEvent.Show:
            self._bind_window_screen()
            # A hidden native window can miss a work-area change without
            # changing its handle. Refit before the first visible frame.
            if self.owner.pos() != self._initial_position:
                self._shown = True
            available = self.available_geometry()
            frame = self.owner.frameGeometry()
            # On an unchanged desktop preserve a deliberate partial overhang
            # as long as the user still has the title to drag the window.
            if ((not self._shown and available != self._initial_area)
                    or (self._hidden_screen is not None and available != self._hidden_area)
                    or not available.contains(QPoint(frame.center().x(), frame.top()))
                    or self.maximum_percent != maximum_ui_scale(available, self.content_size())):
                self.refresh()
            self._shown = True
            self._welcome_screen = None
            self._hidden_screen = None
        if watched is self.canvas and event.type() == QEvent.LayoutRequest:
            # Fonts, language, theme and page changes can change the layout's
            # minimum. Measure after Qt finishes laying out the new children.
            self._content_timer.start(0)
        return False

    def content_size(self):
        return self.canvas.minimumSizeHint().expandedTo(QSize(BASE_WIDTH, BASE_HEIGHT))

    def _refresh_content_size(self):
        if self.content_size() != self.canvas.size():
            self.refresh()

    def _bind_window_screen(self):
        handle = self.owner.windowHandle()
        if handle is not None and handle is not self._window_handle:
            if self._window_handle is not None:
                # Changing native window flags can leave the old surface
                # alive briefly. Ignore its late screen notifications.
                try:
                    self._window_handle.screenChanged.disconnect(self._screen_changed)
                except (TypeError, RuntimeError):
                    pass
            self._window_handle = handle
            handle.screenChanged.connect(self._screen_changed)
            self._screen_changed(handle.screen())

    def _frame_screen(self):
        # The native handle can still report its old screen for one event
        # after a move. Clamping against it then undoes the move entirely.
        # Wayland does not provide global positions for top-level windows.
        if not QApplication.platformName().startswith("wayland"):
            screen = QApplication.screenAt(self.owner.frameGeometry().center())
            if screen is not None:
                return screen
        return self.owner.screen()

    def available_geometry(self):
        preferred = self._welcome_screen if not self._shown else None
        if self._hidden_screen is not None and self.owner.pos() == self._hidden_position:
            preferred = self._hidden_screen
        if preferred is not None:
            # A DPI change can put the old coordinates on another monitor.
            # Preserve the chosen display until it is unplugged or the window
            # is explicitly moved while hidden.
            screen = next((s for s in QApplication.screens() if s is preferred), None)
        elif self._shown:
            screen = self._frame_screen()
        else:
            screen = QApplication.screenAt(self._welcome_frame.center()) if self._welcome_frame.isValid() else None
        screen = screen or QApplication.primaryScreen()
        return screen.availableGeometry() if screen is not None else QRect(0, 0, 1920, 1080)

    def place_welcome(self, dialog):
        if self.owner.isVisible() and not self.owner.isMinimized():
            target = self.owner.frameGeometry()
            screen = QApplication.screenAt(target.center()) or self.owner.screen()
        else:
            screen = QApplication.primaryScreen()
            target = screen.availableGeometry()
        bounds = screen.availableGeometry()
        # Bind the hidden dialog to its monitor before measuring its scaled layout.
        dialog.winId()
        handle = dialog.windowHandle()
        if handle.screen() != screen:
            handle.setScreen(screen)
        dialog.move(centered_window_geometry(dialog.frameGeometry(), target, bounds).topLeft())
        appearance = getattr(QApplication.instance(), '_dialog_appearance', None)
        if appearance is not None:
            appearance.apply(dialog)
        dialog.move(centered_window_geometry(dialog.frameGeometry(), target, bounds).topLeft())

    def continue_from_welcome(self, dialog):
        frame = dialog.frameGeometry()
        screen = QApplication.screenAt(frame.center()) or dialog.screen() or QApplication.primaryScreen()
        if not self._shown:
            self._welcome_frame = frame if screen.geometry().contains(frame.center()) else screen.availableGeometry()
            self._welcome_screen = screen
            self._initial_position = self.owner.pos()
            self.refresh()
        elif self._frame_screen() != screen:
            self.owner.move(centered_window_geometry(self.owner.frameGeometry(), frame,
                                                     screen.availableGeometry()).topLeft())

    def _screen_changed(self, screen):
        if self._screen is not None:
            try:
                self._screen.availableGeometryChanged.disconnect(self._screen_geometry_changed)
            except (TypeError, RuntimeError):
                pass
        self._screen = screen
        if screen is not None:
            screen.availableGeometryChanged.connect(self._screen_geometry_changed)
        # A move across a DPI boundary can produce multiple changes before
        # Qt settles on the final logical coordinates. Fit only that display.
        self._screen_timer.start(0)

    def _screen_geometry_changed(self, _geometry):
        self._screen_timer.stop()
        self.refresh()

    def refresh(self):
        self.set_percent(self.requested_percent)

    def set_percent(self, value, anchor_widget=None):
        self.requested_percent = normalize_ui_scale(value)
        available = self.available_geometry()
        content_size = self.content_size()
        self.maximum_percent = maximum_ui_scale(available, content_size)
        actual = min(self.requested_percent, self.maximum_percent)
        factor = actual / BASE_SCALE
        width, height = round(content_size.width() * factor), round(content_size.height() * factor)
        position = self.owner.pos()
        initial = not self._shown and anchor_widget is None and position == self._initial_position
        restoring = self._hidden_screen is not None and position == self._hidden_position
        if restoring:
            position += available.topLeft() - self._hidden_area.topLeft()
        if initial:
            target = self._welcome_frame if available.intersects(self._welcome_frame) else available
            position = centered_window_geometry(QRect(0, 0, width, height), target, available).topLeft()
        if anchor_widget is not None:
            anchor_global = self.view.mouse_global_position
            if anchor_global is None or not self.view.viewport().rect().contains(self.view.viewport().mapFromGlobal(anchor_global)):
                anchor_global = self.view.viewport().mapToGlobal(self.map_widget_to_view(anchor_widget))
            point = (QPointF(anchor_widget.mapTo(self.canvas, anchor_widget.rect().center()))
                     if isinstance(anchor_widget, ScaleArrowButton) else
                     self.proxy.mapFromScene(self.view.mapToScene(self.view.viewport().mapFromGlobal(anchor_global))))
            viewport_offset = self.view.viewport().mapTo(self.owner, QPoint())
            position = (QPointF(anchor_global) - point * factor - QPointF(viewport_offset)).toPoint()
        position.setX(max(available.left(), min(position.x(), available.right() - width + 1)))
        position.setY(max(available.top(), min(position.y(), available.bottom() - height + 1)))
        # Apply each click as a complete size change. Proxy image caches can
        # expose a stretched dirty region while the native window is resizing.
        updates_enabled = self.owner.updatesEnabled()
        self.owner.setUpdatesEnabled(False)
        try:
            self.effective_percent = actual
            self.canvas.setFixedSize(content_size)
            self.canvas.layout().activate()
            # The proxy retained the original fixed 700x400 constraints even
            # after QWidget grew; without syncing both, it clips the footer.
            self.proxy.setMinimumSize(content_size.width(), content_size.height())
            self.proxy.setMaximumSize(content_size.width(), content_size.height())
            self.proxy.resize(content_size.width(), content_size.height())
            self.proxy.setScale(factor)
            self.view.setSceneRect(QRectF(0, 0, width, height))
            self.owner.setFixedSize(width, height)
            self.owner.layout().activate()
            self.owner.move(position)
            if initial:
                self._initial_position = QPoint(position)
                self._initial_area = QRect(available)
            if restoring:
                self._hidden_position = QPoint(position)
                self._hidden_area = QRect(available)
        finally:
            self.owner.setUpdatesEnabled(updates_enabled)
        self.view.viewport().update()
        self.changed.emit(actual, self.maximum_percent)
        if isinstance(anchor_widget, ScaleArrowButton):
            retain_scale_click(anchor_widget, self.view.viewport().mapToGlobal(self.map_widget_to_view(anchor_widget)))
        return actual

    def apply_theme(self, stylesheet, background):
        from styled_dialogs import set_widget_stylesheet
        set_widget_stylesheet(self.canvas, stylesheet)
        # The exposed backing surface must use the theme too, including the
        # newly exposed strips before Qt paints the resized canvas over them.
        color = QColor(background)
        # A palette alone is reset by Qt's stylesheet unpolish/polish cycle.
        set_widget_stylesheet(self.view, f'''
            QGraphicsView#mainUiScaleView {{
                border: 0; padding: 0; margin: 0; background-color: {color.name()};
            }}
            QWidget#mainUiViewport {{ background-color: {color.name()}; }}
        ''')
        for widget in (self.owner, self.canvas, self.view, self.view.viewport()):
            palette = widget.palette()
            palette.setColor(QPalette.Window, color)
            if widget is not self.owner:
                palette.setColor(QPalette.Base, color)
            if widget.palette() != palette:
                widget.setPalette(palette)
        self.view.viewport().setAutoFillBackground(True)
        self.view.setBackgroundBrush(color)
        self.scene.setBackgroundBrush(color)
        self.view.viewport().update()

    def map_widget_to_view(self, widget, point=None):
        point = point if point is not None else widget.rect().center()
        local = widget.mapTo(self.canvas, point)
        return self.view.mapFromScene(self.proxy.mapToScene(QPointF(local)))


def combo_popup_geometry(anchor, desired, bounds, gap, margin=0, *, prefer_below=False, minimum_height=1,
                        align_right=False, row_step=0):
    """Fit a list beside its field, in one coordinate system and on one screen."""
    bounds = bounds.adjusted(margin, margin, -margin, -margin)
    below = anchor.y() + anchor.height() + gap
    below_space = max(0, bounds.y() + bounds.height() - below)
    above_space = max(0, anchor.y() - gap - bounds.y())
    open_below = prefer_below or desired.height() <= below_space or below_space >= above_space
    room = max(below_space, minimum_height) if open_below else above_space
    height = max(1, min(desired.height(), bounds.height(), room))
    # Fit once before Qt measures the scrollbar, including at fractional scales.
    if row_step > 0 and minimum_height < height < desired.height():
        height -= (height - minimum_height) % row_step
    width = max(1, min(desired.width(), bounds.width()))
    start = anchor.right() + 1 - width if align_right else anchor.left()
    x = max(bounds.left(), min(start, bounds.x() + bounds.width() - width))
    y = below if open_below else anchor.y() - gap - height
    y = max(bounds.top(), min(y, bounds.y() + bounds.height() - height))
    return QRect(x, y, width, height)


def is_embedded_combo_popup(combo, popup):
    """Use the actual rendering host, even when a bypass flag was requested."""
    root = combo.window()
    reference = getattr(root, '_ui_native_owner', None)
    proxy = popup.graphicsProxyWidget()
    if reference is None or proxy is None:
        return False
    if sys.platform != 'darwin' and not popup.testAttribute(Qt.WA_DontShowOnScreen):
        return False
    return True


def position_embedded_combo_popup(combo, popup, gap, desired_size=None, *, minimum_height=1, align_right=False, row_step=0):
    """Fit scene-rendered lists to the canvas; native popups use screen bounds.

    Qt can retain a popup proxy on Windows after BypassGraphicsProxyWidget.
    Its native handle does not mean it is drawn there: the scene supplies its
    scale and coordinates while WA_DontShowOnScreen remains set.
    """
    if not is_embedded_combo_popup(combo, popup):
        return False
    root = combo.window()
    proxy = popup.graphicsProxyWidget()
    anchor = QRect(combo.mapTo(root, QPoint()), combo.size())
    geometry = combo_popup_geometry(anchor, desired_size or popup.size(), root.rect(), gap, margin=4,
                                   prefer_below=True, minimum_height=minimum_height, align_right=align_right,
                                   row_step=row_step)
    popup.resize(geometry.size())
    if popup.layout() is not None:
        popup.layout().activate()
    scene_position = root.graphicsProxyWidget().mapToScene(QPointF(geometry.topLeft()))
    parent = proxy.parentItem()
    proxy.setPos(parent.mapFromScene(scene_position) if parent is not None else scene_position)
    return True
