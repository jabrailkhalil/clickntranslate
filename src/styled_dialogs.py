"""Shared, consistently styled dialogs used by every application process."""

from __future__ import annotations

from button_styles import standard_buttons
from theme_presets import SOFT_WHITE
from scrollbar_styles import scrollbar_stylesheet, install_scrollbar_theme
from ui_scaling import native_window_parent, interface_scale_factor, paint_centered_glyph, ScaledIconToolButton
from dialog_text import LANGUAGES as DIALOG_LANGUAGES, dialog_action_text

import ctypes
import logging
import math
import os
import re
import sys
from functools import lru_cache
from pathlib import Path

from PyQt5 import QtCore, QtGui, QtWidgets, sip


class CenteredFramelessDialog(QtWidgets.QDialog):
    """Native, movable shell shared by the application's secondary windows."""

    def __init__(self, parent=None, drag_height=86):
        super().__init__(native_window_parent(parent), QtCore.Qt.Dialog | QtCore.Qt.FramelessWindowHint)
        self._drag_position = None
        self._drag_height = int(drag_height)
        self._centered_once = False

    def _center_on_owner(self):
        from ui_scaling import center_window
        center_window(self)

    def showEvent(self, event):
        super().showEvent(event)
        if not self._centered_once:
            self._centered_once = True
            self._center_on_owner()
            QtCore.QTimer.singleShot(0, self._center_on_owner)

    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton and event.pos().y() <= self._drag_height:
            self._drag_position = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_position is not None and event.buttons() & QtCore.Qt.LeftButton:
            self.move(event.globalPos() - self._drag_position)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_position = None
        super().mouseReleaseEvent(event)


# One definition for every tooltip in the application.  It used to be pasted
# into four separate stylesheets, so any widget outside those four got the
# system default instead and the popups did not match each other.
def tooltip_stylesheet(dark=None, *, use_palette=False) -> str:
    """Use the same theme-aware surface for native tips and status popups."""
    if dark is None:
        dark = _uses_dark_theme()
    background, foreground, border = (
        ("#303030", SOFT_WHITE, "#505050") if dark else
        ("#f7f7f7", "#252525", "#c9c9c9")
    )
    from theme_presets import active_theme, chrome_tokens, is_dark_theme
    active = active_theme()
    if active and is_dark_theme(active) == bool(dark):
        tokens = chrome_tokens(active)
        background, foreground, border = (
            tokens['tooltip_bg'], tokens['tooltip_text'], tokens['tooltip_border'])
    if QtWidgets.QApplication.instance() is not None:
        family = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.GeneralFont).family()
    else:
        family = 'Helvetica Neue' if sys.platform == 'darwin' else 'Sans Serif'
    if use_palette:
        background, foreground, border = 'palette(tool-tip-base)', 'palette(tool-tip-text)', 'palette(mid)'
    return f"""
    QToolTip {{
        background-color: {background};
        color: {foreground};
        border: 1px solid {border};
        border-radius: 4px;
        padding: 3px 6px;
        font-family: '{family}';
        font-size: 13px;
        font-weight: 400;
        opacity: 245;
    }}
"""


# Kept for callers that inspect the shared style; runtime uses the function.
TOOLTIP_QSS = tooltip_stylesheet(True)

# Qt only word-wraps a tooltip when the text looks like rich text
# (QTipLabel does `setWordWrap(Qt::mightBeRichText(text))`).  A long plain
# string is therefore laid out on one endless line and runs off the screen,
# which is why the engine-picker hint was clipped.  Anything longer than this
# gets wrapped to a fixed width; short labels stay snug so "Close" does not
# become a fixed-width box.
TOOLTIP_WRAP_THRESHOLD = 44
TOOLTIP_WRAP_WIDTH = 240


def tooltip_text(text, width: int = TOOLTIP_WRAP_WIDTH) -> str:
    """Return tooltip markup that wraps consistently at a readable width."""
    value = str(text or "")
    if not tooltip_has_text(value):
        return ""
    if value.startswith('<qt>') and value.endswith('</qt>'):
        value = _tooltip_plain_text(value)
    import html as _html

    escaped = _html.escape(value).replace("\n", "<br>")
    if len(value) <= TOOLTIP_WRAP_THRESHOLD and "\n" not in value:
        return f'<qt>{escaped}</qt>' if '<' in value or '&' in value else value
    return f'<qt><div style="width:{int(width)}px">{escaped}</div></qt>'


def _tooltip_plain_text(value):
    """Visible tooltip copy, without HTML chrome or direction-only content."""
    return _cached_tooltip_plain_text(str(value or ''))


@lru_cache(maxsize=1024)
def _cached_tooltip_plain_text(text):
    if re.search(r'<(?:qt|html|body|div|span|p|br|b|i|strong|em|a|table)\b', text, re.I):
        document = QtGui.QTextDocument()
        document.setHtml(text)
        text = document.toPlainText()
    return text


def tooltip_has_text(value):
    # A language direction mark is useful around real copy, but cannot form a
    # tooltip on its own. Painting it produced the empty grey bubbles.
    text = _tooltip_plain_text(value)
    return bool(text.strip(' \t\r\n\u00a0\u200b\u200c\u200d\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069'))


def _ensure_control_tooltip(widget):
    """Fill missing control hints without overwriting dedicated explanations.

    Resolve generated tips again after label/locale changes. Editors inside
    composite controls inherit their parent's explanation.
    """
    generated = widget.property('automaticHoverHint')
    if tooltip_has_text(widget.toolTip()) and widget.toolTip() != generated:
        return
    if not isinstance(widget, (QtWidgets.QAbstractButton, QtWidgets.QComboBox,
                              QtWidgets.QLineEdit, QtWidgets.QAbstractSpinBox,
                              QtWidgets.QAbstractSlider, QtWidgets.QKeySequenceEdit,
                              QtWidgets.QTextEdit, QtWidgets.QPlainTextEdit)):
        return
    text = widget.accessibleDescription() or widget.accessibleName()
    if not tooltip_has_text(text) and isinstance(widget, QtWidgets.QLineEdit):
        parent = widget.parentWidget()
        while parent is not None:
            if tooltip_has_text(parent.toolTip()):
                text = parent.toolTip()
                break
            parent = parent.parentWidget()
    if not tooltip_has_text(text) and isinstance(widget, QtWidgets.QAbstractButton):
        text = widget.text().replace('&&', '\0').replace('&', '').replace('\0', '&')
    if not tooltip_has_text(text):
        root = widget.parentWidget()
        if root is not None:
            label = next((label for label in root.findChildren(
                          QtWidgets.QLabel, options=QtCore.Qt.FindDirectChildrenOnly)
                          if label.buddy() is widget), None)
            text = label.text().rstrip(':： ') if label is not None else ''
    if not tooltip_has_text(text) and isinstance(widget, QtWidgets.QComboBox):
        text = widget.currentData(QtCore.Qt.ToolTipRole) or widget.currentText()
    if not tooltip_has_text(text) and hasattr(widget, 'placeholderText'):
        text = widget.placeholderText()
    value = str(text or '')
    if not value.startswith('<qt>'):
        value = tooltip_text(value)
    if widget.toolTip() != value:
        widget.setToolTip(value)
    widget.setProperty('automaticHoverHint', value)


class _RoundedTooltipFilter(QtCore.QObject):
    """Paint compact hover tips and keep popup corners transparent.

    `border-radius` only rounds what Qt paints. The tooltip is a window of its
    own with square edges, so each corner kept a square of the window's own
    background — the sharp black corners you see against the rounded purple
    frame. A translucent background lets the corners show what is behind them.
    """

    def eventFilter(self, watched, event):
        event_type = event.type()
        if event_type not in (
            QtCore.QEvent.Polish, QtCore.QEvent.Show, QtCore.QEvent.Resize,
            QtCore.QEvent.StyleChange, QtCore.QEvent.PaletteChange, QtCore.QEvent.Move,
            QtCore.QEvent.Paint, QtCore.QEvent.ToolTip,
        ):
            return False
        if not isinstance(watched, QtWidgets.QWidget) or sip.isdeleted(watched):
            return False
        if event_type in (QtCore.QEvent.Polish, QtCore.QEvent.Show, QtCore.QEvent.ToolTip):
            _ensure_control_tooltip(watched)
        is_tooltip = _is_tooltip(watched)
        if event_type == QtCore.QEvent.Paint:
            if is_tooltip:
                _paint_hover_tooltip(watched)
                return True
            return False
        if is_tooltip and event_type in (QtCore.QEvent.Polish, QtCore.QEvent.StyleChange):
            # Qt repolishes a reused tip against its new owner's stylesheet.
            # Our paint handler supplies the whole surface, including corners.
            watched.setAttribute(QtCore.Qt.WA_StyledBackground, False)
            watched.setAutoFillBackground(False)
        if (is_tooltip and event_type in (QtCore.QEvent.Show, QtCore.QEvent.Move,
                                         QtCore.QEvent.Resize, QtCore.QEvent.StyleChange)
                and not watched.property('clickntranslateTooltipPlacementPending')):
            watched.setProperty('clickntranslateTooltipPlacementPending', True)
            anchor = QtGui.QCursor.pos()
            QtCore.QTimer.singleShot(0, lambda widget=watched, point=anchor: _fit_hover_tooltip(widget, point))
        rounded_popup = (is_tooltip or bool(watched.property("clickntranslateRoundedPopup"))
                         or (sys.platform == 'darwin' and isinstance(watched, QtWidgets.QMenu)))
        if event_type == QtCore.QEvent.Polish and rounded_popup:
            # Both Windows and Cocoa require frameless top-level windows for
            # translucent backing stores. Configure before native creation,
            # not only on macOS: otherwise light tips acquire black corners.
            if not watched.windowFlags() & QtCore.Qt.FramelessWindowHint:
                watched.setWindowFlag(QtCore.Qt.FramelessWindowHint, True)
            watched.setAttribute(QtCore.Qt.WA_TranslucentBackground, True)
            watched.setAttribute(QtCore.Qt.WA_NoSystemBackground, True)
            watched.setAttribute(QtCore.Qt.WA_StyledBackground, not is_tooltip)
        if is_tooltip and event_type == QtCore.QEvent.Show:
            _fit_hover_tooltip(watched, QtGui.QCursor.pos())
        if is_tooltip and event_type == QtCore.QEvent.PaletteChange:
            watched.update()
        if rounded_popup and event_type in (
            QtCore.QEvent.Polish,
            QtCore.QEvent.Show,
            QtCore.QEvent.Resize,
        ):
            # Qt's stylesheet rounds only the paint; on Windows the native
            # tooltip/popup window itself remains rectangular.  A real window
            # mask removes those four square hover corners.  Apply once now
            # and once after Qt has finished laying out a newly shown tip.
            _apply_rounded_popup_mask(watched)
            QtCore.QTimer.singleShot(
                0, lambda widget=watched: _apply_rounded_popup_mask(widget)
            )
        return False


def _is_tooltip(widget) -> bool:
    try:
        return widget.metaObject().className() == "QTipLabel"
    except Exception:
        return False


def _hover_tooltip_document(widget, anchor):
    """Measure the same scaled text that we paint, without QLabel sizeHint.

    QTipLabel inherits the hovered owner's stylesheet and recalculates its
    QLabel size when reused. QLabel also chooses its own rich-text wrap width.
    Smaller QToolTip CSS therefore does not give us predictable bubble bounds.
    Keep Qt's hover lifetime, but own both text layout and painting explicitly.
    """
    text = _tooltip_plain_text(widget.text())
    owner = widget.property('_q_stylesheet_parent')
    factor = interface_scale_factor(widget=owner if isinstance(owner, QtWidgets.QWidget) else widget)
    font = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.GeneralFont)
    # Small CJK fallback fonts lose interior strokes on low-DPI displays.
    # Apply the same minimum to measurement and painting.
    minimum_px = 15 if re.search(r'[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff]', text) else 12
    font.setPixelSize(max(minimum_px, round(13 * factor)))
    font.setWeight(QtGui.QFont.Normal)
    font.setItalic(False)
    document = QtGui.QTextDocument()
    document.setDocumentMargin(0)
    document.setDefaultFont(font)
    option = document.defaultTextOption()
    option.setWrapMode(QtGui.QTextOption.WrapAtWordBoundaryOrAnywhere)
    document.setDefaultTextOption(option)
    document.setPlainText(text)
    screen = QtWidgets.QApplication.screenAt(anchor) or QtWidgets.QApplication.primaryScreen()
    width = round(TOOLTIP_WRAP_WIDTH * factor)
    padding = QtCore.QPoint(round(8 * factor), round(5 * factor))
    if screen is not None:
        width = min(width, max(1, screen.availableGeometry().width() - 2 * padding.x() - 8))
    document.setTextWidth(width)
    # QTextDocument aligns RTL paragraphs against its layout width. Keeping
    # that width at the wrap limit while shrinking the window to idealWidth()
    # placed short Arabic hints entirely to the right of their visible bubble.
    # Reflow can shrink idealWidth() again without moving the RTL origin.
    # Measure and paint with the same final content width in every direction.
    document.setTextWidth(max(1, math.ceil(document.idealWidth())))
    widget.setProperty('tooltip_padding', padding)
    size = QtCore.QSize(math.ceil(document.textWidth()) + 2 * padding.x(),
                        math.ceil(document.size().height()) + 2 * padding.y())
    return document, size


def _paint_hover_tooltip(widget):
    # Reused QTipLabels can change text without a Show or Resize event. Layout
    # at paint time too, so a long hint cannot leave its size on the next one.
    if not tooltip_has_text(widget.text()):
        widget.hide()
        return
    document = _fit_hover_tooltip(widget, QtGui.QCursor.pos())
    if document is None:
        return
    owner = widget.property('_q_stylesheet_parent')
    dark = _uses_dark_theme(owner if isinstance(owner, QtWidgets.QWidget) else widget)
    background, foreground, border = (
        ('#303030', SOFT_WHITE, '#505050') if dark else
        ('#f7f7f7', '#252525', '#c9c9c9')
    )
    painter = QtGui.QPainter(widget)
    try:
        # The same native tip is reused. Clear the old backing-store corners
        # before antialiasing the new light/dark surface.
        painter.setCompositionMode(QtGui.QPainter.CompositionMode_Source)
        painter.fillRect(widget.rect(), QtCore.Qt.transparent)
        painter.setCompositionMode(QtGui.QPainter.CompositionMode_SourceOver)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.setPen(QtGui.QPen(QtGui.QColor(border), 1))
        painter.setBrush(QtGui.QColor(background))
        painter.drawRoundedRect(QtCore.QRectF(widget.rect()).adjusted(.5, .5, -.5, -.5), 4, 4)
        painter.translate(widget.property('tooltip_padding') or QtCore.QPoint(8, 5))
        context = QtGui.QAbstractTextDocumentLayout.PaintContext()
        context.palette.setColor(QtGui.QPalette.Text, QtGui.QColor(foreground))
        document.documentLayout().draw(painter, context)
    finally:
        painter.end()


def position_popup_near_cursor(widget, anchor=None):
    """Place in desktop coordinates even when Qt embeds a tip in the UI scene."""
    anchor = QtGui.QCursor.pos() if anchor is None else anchor
    screen = QtWidgets.QApplication.screenAt(anchor) or QtWidgets.QApplication.primaryScreen()
    if screen is None:
        return
    bounds = screen.availableGeometry().adjusted(4, 4, -4, -4)
    proxy = widget.graphicsProxyWidget()
    views = ([view for view in proxy.scene().views() if view.isVisible()]
             if proxy is not None and proxy.scene() is not None else [])
    view = views[0] if views else None
    if view is not None:
        # Embedded popups are clipped by the view, even when the desktop has
        # space below it. Put footer hints above the cursor in that case.
        viewport = view.viewport()
        visible_bounds = QtCore.QRect(viewport.mapToGlobal(QtCore.QPoint()), viewport.size())
        bounds = bounds.intersected(visible_bounds.adjusted(4, 4, -4, -4))
    x, y = anchor.x() + 7, anchor.y() + 13
    if y + widget.height() > bounds.bottom() + 1:
        y = anchor.y() - widget.height() - 7
    x = max(bounds.left(), min(x, bounds.right() - widget.width() + 1))
    y = max(bounds.top(), min(y, bounds.bottom() - widget.height() + 1))
    if view is not None:
        # Text is already measured at the owner's UI scale. Do not apply the
        # proxy transform again (that would square the scale on the main UI).
        proxy.setFlag(QtWidgets.QGraphicsItem.ItemIgnoresTransformations, True)
        scene_point = view.mapToScene(view.viewport().mapFromGlobal(QtCore.QPoint(x, y)))
        parent = proxy.parentItem()
        proxy.setPos(parent.mapFromScene(scene_point) if parent is not None else scene_point)
        return
    widget.move(x, y)


def _fit_hover_tooltip(widget, anchor):
    try:
        if sip.isdeleted(widget):
            return
        widget.setProperty('clickntranslateTooltipPlacementPending', True)
        document, size = _hover_tooltip_document(widget, anchor)
        if widget.size() != size or widget.minimumSize() != size or widget.maximumSize() != size:
            widget.setFixedSize(size)
        if widget.isVisible():
            position_popup_near_cursor(widget, anchor)
        widget.setProperty('clickntranslateTooltipPlacementPending', False)
        return document
    except RuntimeError:
        pass  # Qt may dispose the shared tip before this queued placement.


def _is_rounded_popup(widget) -> bool:
    try:
        return _is_tooltip(widget) or bool(
            widget.property("clickntranslateRoundedPopup")
        )
    except (AttributeError, RuntimeError):
        return False


def _apply_rounded_popup_mask(widget, radius: float = 8.0) -> None:
    """Clip a tooltip-sized top-level window to true rounded corners."""
    try:
        if sip.isdeleted(widget):
            return
        from rounded_windows import uses_alpha_surface
        if uses_alpha_surface(widget):
            if not widget.mask().isEmpty():
                widget.clearMask()
            return
        rect = widget.rect()
        if rect.width() < 2 or rect.height() < 2:
            return
        if _is_tooltip(widget):
            radius = 4.0
        else:
            radius = float(widget.property('roundedPopupRadius') or radius)
        from rounded_windows import rounded_clip_region
        # The painter stores its geometry on the popup. Do not substitute a
        # different radius here: that cuts away the visible curved outline.
        inset = widget.property('roundedPopupInset')
        stroke = widget.property('roundedPopupStroke')
        inset = .5 if inset is None else float(inset)
        stroke = 1. if stroke is None else float(stroke)
        widget.setMask(rounded_clip_region(rect, radius, inset=inset, stroke_width=stroke))
    except (AttributeError, RuntimeError):
        # The shared QTipLabel can be destroyed before the queued pass runs.
        return


_TOOLTIP_FILTER = None


def set_compact_status(label, message, width, lines=3):
    """Keep transient service messages readable without displacing controls."""
    text = str(message or '')
    label.setTextFormat(QtCore.Qt.PlainText)
    label.ensurePolished()
    metrics = label.fontMetrics()
    bounds = QtCore.QRect(0, 0, max(1, width), lines * metrics.lineSpacing() + 1)

    def fits(candidate):
        size = metrics.boundingRect(bounds, QtCore.Qt.TextWordWrap, candidate).size()
        return size.width() <= bounds.width() and size.height() <= bounds.height()

    shown = text
    if len(text) > 512 or not fits(text):
        # Bound work even if a provider returns a whole HTML response.
        prefix = ' '.join(text[:512].split())
        low, high = 0, len(prefix)
        while low < high:
            middle = (low + high + 1) // 2
            if fits(prefix[:middle] + '…'):
                low = middle
            else:
                high = middle - 1
        shown = prefix[:low].rstrip() + '…'
    label.setAccessibleDescription(text if shown != text else '')
    label.setText(shown)


class StatusPopup(QtWidgets.QLabel):
    """A non-activating status tip with a painted, translucent surface."""

    def __init__(self, parent=None):
        super().__init__(parent, QtCore.Qt.ToolTip | QtCore.Qt.WindowStaysOnTopHint
                         | QtCore.Qt.FramelessWindowHint)
        self.setProperty('clickntranslateRoundedPopup', True)
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground, True)
        self.setAttribute(QtCore.Qt.WA_ShowWithoutActivating, True)
        self.setFocusPolicy(QtCore.Qt.NoFocus)
        self._refresh_theme()

    def _refresh_theme(self):
        from ui_scaling import desktop_control_scale
        from window_appearance import scaled_stylesheet
        screen = (getattr(self, '_placement_screen', None)
                  or QtWidgets.QApplication.screenAt(QtGui.QCursor.pos()) or self.screen())
        factor = desktop_control_scale(screen)
        self.setProperty('roundedPopupRadius', round(4*factor))
        self.setProperty('roundedPopupInset', 0.)
        self.setProperty('roundedPopupStroke', 0.)
        set_widget_stylesheet(self, scaled_stylesheet(
            tooltip_stylesheet().replace('QToolTip', 'QLabel'), factor))

    def showEvent(self, event):
        self._refresh_theme()
        super().showEvent(event)

    def show_status(self, message):
        from ui_scaling import desktop_control_scale
        anchor = QtGui.QCursor.pos()
        screen = QtWidgets.QApplication.screenAt(anchor) or QtWidgets.QApplication.primaryScreen()
        if screen is None:
            return
        self._placement_screen = screen
        self._refresh_theme()
        self.ensurePolished()
        self.setWordWrap(False)
        maximum = max(1, min(round(420 * desktop_control_scale(screen)), screen.availableGeometry().width() - 8))
        margins = self.contentsMargins()
        set_compact_status(self, message, maximum - margins.left() - margins.right() - 4)
        natural = self.sizeHint()
        if natural.width() > maximum:
            self.setWordWrap(True)
            self.resize(maximum, self.heightForWidth(maximum))
        else:
            self.resize(natural)
        position_popup_near_cursor(self, anchor)
        self.show()

    def paintEvent(self, event):
        # QLabel paints its text but can omit the stylesheet surface when
        # WA_TranslucentBackground is set. Draw that surface explicitly.
        painter = QtGui.QPainter(self)
        option = QtWidgets.QStyleOption()
        option.initFrom(self)
        self.style().drawPrimitive(QtWidgets.QStyle.PE_Widget, option, painter, self)
        painter.end()
        super().paintEvent(event)


class CopyNotificationPopup(StatusPopup):
    """Quiet copy confirmation that also works without system notifications."""

    def __init__(self, parent=None):
        super().__init__(parent)
        # A confirmation is independent of hover tips and their native lifetime.
        # Tool windows stay out of the taskbar; these flags also prevent a copy
        # confirmation from stealing focus from the user's current application.
        self.setWindowFlags(QtCore.Qt.Tool | QtCore.Qt.WindowStaysOnTopHint
                            | QtCore.Qt.FramelessWindowHint | QtCore.Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents, True)
        self.setWordWrap(False)
        self._dismiss = QtCore.QTimer(self)
        self._dismiss.setSingleShot(True)
        self._dismiss.timeout.connect(self.hide)

    def hideEvent(self, event):
        self._dismiss.stop()
        super().hideEvent(event)

    def show_message(self, message, duration_ms=3000, anchor=None, *, success=True):
        anchor_rect = None
        if isinstance(anchor, QtWidgets.QWidget) and not sip.isdeleted(anchor) and anchor.isVisible():
            from ui_scaling import widget_global_rect
            anchor_rect = widget_global_rect(anchor)
        screen = (QtWidgets.QApplication.screenAt(anchor_rect.center()) if anchor_rect else None)
        screen = (screen or QtWidgets.QApplication.screenAt(QtGui.QCursor.pos())
                  or QtWidgets.QApplication.primaryScreen())
        if screen is None:
            return
        self._placement_screen = screen
        self._refresh_theme()
        self.setText(('✓  ' if success else '') + str(message))
        bounds = screen.availableGeometry().adjusted(18, 18, -18, -18)
        from ui_scaling import desktop_control_scale
        factor = desktop_control_scale(screen)
        self.setWordWrap(False)
        self.ensurePolished()
        natural = self.sizeHint()
        max_width = max(1, min(round(360 * factor), bounds.width()))
        if natural.width() > max_width:
            self.setWordWrap(True)
            self.resize(max_width, self.heightForWidth(max_width))
        else:
            self.resize(natural)
        destination = bounds
        if anchor_rect:
            inset = round(12 * factor)
            destination = anchor_rect.adjusted(inset, inset, -inset, -inset)
        x = destination.right() - self.width() + 1
        y = destination.bottom() - self.height() + 1
        self.move(max(bounds.left(), min(x, bounds.right() - self.width() + 1)),
                  max(bounds.top(), min(y, bounds.bottom() - self.height() + 1)))
        self.show()
        self.raise_()
        # Repeated copies extend the current notice instead of an older timer
        # hiding a newer one. This window never takes keyboard focus.
        self._dismiss.start(duration_ms)


def install_tooltip_style(app=None, dark=None) -> None:
    """Apply the shared tooltip look to every window, including unstyled ones."""
    global _TOOLTIP_FILTER

    app = app or QtWidgets.QApplication.instance()
    if app is None:
        return
    if not hasattr(app, '_rounded_tooltip_filter'):
        _TOOLTIP_FILTER = _RoundedTooltipFilter(app)
        app.installEventFilter(_TOOLTIP_FILTER)
        app._rounded_tooltip_filter = _TOOLTIP_FILTER
    if dark is None:
        dark = _uses_dark_theme()
    existing = app.styleSheet() or ""
    # The application rule stays constant. Replacing the entire application
    # stylesheet on every theme switch also repolishes rich-text documents and
    # can accidentally turn their already scaled font into a new baseline.
    base = re.sub(r'/\* clickntranslate-scrollbars \*/.*?/\* end-clickntranslate-scrollbars \*/', '', existing, flags=re.S)
    base = re.sub(r'QToolTip\s*\{[^}]*\}', '', base).rstrip()
    style = base + '\n' + tooltip_stylesheet(use_palette=True) + scrollbar_stylesheet()
    if style != existing:
        app.setStyleSheet(style)
    install_scrollbar_theme(app, _uses_dark_theme)
    palette = QtWidgets.QToolTip.palette()
    palette.setColor(QtGui.QPalette.ToolTipBase, QtGui.QColor('#303030' if dark else '#f7f7f7'))
    palette.setColor(QtGui.QPalette.ToolTipText, QtGui.QColor(SOFT_WHITE if dark else '#252525'))
    palette.setColor(QtGui.QPalette.Mid, QtGui.QColor('#505050' if dark else '#c9c9c9'))
    QtWidgets.QToolTip.setPalette(palette)
    font = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.GeneralFont)
    font.setPixelSize(max(12, round(13 * interface_scale_factor())))
    font.setWeight(QtGui.QFont.Normal)
    QtWidgets.QToolTip.setFont(font)
    # Qt effects capture the private QLabel before Show/our final geometry.
    # A plain show uses the compact surface from its first visible frame.
    app.setEffectEnabled(QtCore.Qt.UI_FadeTooltip, False)
    app.setEffectEnabled(QtCore.Qt.UI_AnimateTooltip, False)
    for widget in app.topLevelWidgets():
        if _is_tooltip(widget):
            widget.update()


def install_qt_exception_guard() -> None:
    """Log uncaught Qt callback errors instead of letting PyQt abort the GUI."""
    if getattr(sys.excepthook, "_clickntranslate_qt_guard", False):
        return

    previous_hook = sys.excepthook

    def _guard(exc_type, exc_value, exc_traceback):
        if issubclass(exc_type, (KeyboardInterrupt, SystemExit)):
            previous_hook(exc_type, exc_value, exc_traceback)
            return
        try:
            logging.getLogger("clickntranslate.qt").critical(
                "Unhandled exception in Qt callback",
                exc_info=(exc_type, exc_value, exc_traceback),
            )
        except Exception:
            try:
                previous_hook(exc_type, exc_value, exc_traceback)
            except Exception:
                pass

    _guard._clickntranslate_qt_guard = True
    sys.excepthook = _guard


def _resource_path(relative_path: str) -> str:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return str(base / relative_path)


def _theme_value(widget) -> str:
    """Find the nearest explicit application theme without importing app modules."""
    seen = set()
    current = widget
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        try:
            attributes = vars(current)
            for attr in ("current_theme", "theme", "theme_name"):
                # A missing PyQt attribute falls through to meta-object lookup.
                # Most children have none of these attributes; a theme change
                # used to repeat that slow path for every scrollbar/style event.
                value = attributes.get(attr)
                if value is None and hasattr(type(current), attr):
                    value = getattr(current, attr, None)
                if isinstance(value, str) and value:
                    return value.lower()

            owner = attributes.get("owner")
            if owner is not None:
                current = owner
                continue

            # SettingsWindow intentionally stores its QWidget parent in a
            # ``parent`` instance attribute, shadowing QObject.parent().  Both
            # forms are valid in this project, so never assume it is callable.
            parent_ref = attributes.get("parent") if 'parent' in attributes else getattr(current, "parent", None)
            current = parent_ref() if callable(parent_ref) else parent_ref
        except (RuntimeError, TypeError):
            # Theme detection must never escape into a Qt signal handler: an
            # unhandled Python exception there aborts a windowed PyQt process.
            return ""
    return ""


def _uses_dark_theme(widget=None) -> bool:
    value = _theme_value(widget)
    if not value:
        app = QtWidgets.QApplication.instance()
        value = str(app.property('ui_theme') or _theme_value(app.activeWindow())) if app is not None else ""
    if not value:
        # The application's default and release screenshots use the dark theme.
        return True
    from theme_presets import is_dark_theme
    return is_dark_theme(value)


#: The accent used by every purple control in the application.
ACCENT = "#7a5fa1"
ACCENT_LIGHT = "#c5b3e9"
ACCENT_HOVER = "#a985d2"


class AccentControlStyle(QtWidgets.QProxyStyle):
    """Paints check boxes in the application's palette.

    Qt draws the platform's own indicator, which on Windows is a bright white
    square — the lightest thing on a dark purple window, and the first thing the
    eye lands on. A stylesheet cannot fix it: styling ``QCheckBox::indicator``
    with colours replaces the native rendering entirely, and the check mark
    disappears with it unless an image file is supplied. Painting the indicator
    here keeps the mark, needs no image assets, and applies to every check box
    under the widget the style is installed on.
    """

    def __init__(self, dark: bool = True):
        # Never pass QApplication.style() here: QProxyStyle takes ownership of
        # the style it is given and would delete the application's own, which
        # crashes the process the next time anything paints. On macOS the
        # default proxy creates Aqua even when the app uses Fusion, bringing
        # back negative layout insets. Give it its own Fusion instance.
        if sys.platform == 'darwin':
            super().__init__(QtWidgets.QStyleFactory.create('Fusion'))
        else:
            super().__init__()
        self.dark = bool(dark)

    def subElementRect(self, element, option, widget=None):
        rect = super().subElementRect(element, option, widget)
        if (element == QtWidgets.QStyle.SE_CheckBoxIndicator
                and isinstance(widget, QtWidgets.QCheckBox) and '\n' in widget.text()):
            # Match the first rendered line. The primary font's line spacing
            # can be smaller than the fallback glyphs used for Arabic or Hindi.
            text = widget.text()
            contents = super().subElementRect(QtWidgets.QStyle.SE_CheckBoxContents, option, widget)
            flags = QtCore.Qt.AlignVCenter | QtCore.Qt.TextShowMnemonic
            full = option.fontMetrics.boundingRect(contents, flags, text).height()
            first = option.fontMetrics.boundingRect(contents, flags, text.partition('\n')[0] or ' ').height()
            offset = round(max(0, full - first) / 2)
            rect.moveTop(max(option.rect.top(), rect.top() - offset))
        return rect

    def _draw_chevron(self, option, painter):
        """The drop-down marker for combo boxes.

        A stylesheet that touches ``QComboBox::drop-down`` suppresses the
        platform arrow, and QSS cannot draw a triangle from borders the way CSS
        does — it fills the box instead. So the chevron is painted here.
        """
        rect = QtCore.QRectF(option.rect)
        size = min(rect.width(), rect.height()) * 0.5
        center = rect.center()
        half = size / 2.0
        enabled = bool(option.state & QtWidgets.QStyle.State_Enabled)

        from theme_presets import custom_classic_palette
        custom = custom_classic_palette(self.dark)
        color = QtGui.QColor(custom['accent_text'] if custom else
                             (ACCENT_LIGHT if self.dark else "#6c5b8c"))
        if not enabled:
            color.setAlpha(110)

        pen = QtGui.QPen(color, max(1.6, size * 0.22))
        pen.setCapStyle(QtCore.Qt.RoundCap)
        pen.setJoinStyle(QtCore.Qt.RoundJoin)

        painter.save()
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        painter.setPen(pen)
        painter.setBrush(QtCore.Qt.NoBrush)
        path = QtGui.QPainterPath()
        path.moveTo(center.x() - half, center.y() - half * 0.45)
        path.lineTo(center.x(), center.y() + half * 0.55)
        path.lineTo(center.x() + half, center.y() - half * 0.45)
        painter.drawPath(path)
        painter.restore()

    def _colors(self, option):
        state = option.state
        enabled = bool(state & QtWidgets.QStyle.State_Enabled)
        hovered = bool(state & QtWidgets.QStyle.State_MouseOver)
        checked = bool(state & QtWidgets.QStyle.State_On)
        partially = bool(state & QtWidgets.QStyle.State_NoChange)

        from theme_presets import custom_classic_palette
        custom = custom_classic_palette(self.dark)
        if custom:
            empty = QtGui.QColor(custom['field'])
            border = QtGui.QColor(custom['border'])
            accent, accent_hover = custom['accent'], custom['accent_hover']
        else:
            if self.dark:
                empty, border = QtGui.QColor("#17181d"), QtGui.QColor("#4b415d")
            else:
                empty, border = QtGui.QColor("#ffffff"), QtGui.QColor("#c9bdd8")
            accent, accent_hover = ACCENT, ACCENT_HOVER

        if checked or partially:
            fill = QtGui.QColor(accent)
            border = QtGui.QColor(accent_hover)
        else:
            fill = empty
            if hovered:
                border = QtGui.QColor(accent_hover)

        if not enabled:
            fill.setAlpha(110)
            border.setAlpha(110)
        return fill, border, checked, partially

    #: Check boxes in a list row are a different primitive from a stand-alone
    #: check box, and a checkable drop-down uses the list one.
    _CHECK_ELEMENTS = tuple(
        element for element in (
            getattr(QtWidgets.QStyle, "PE_IndicatorCheckBox", None),
            getattr(QtWidgets.QStyle, "PE_IndicatorViewItemCheck", None),
            getattr(QtWidgets.QStyle, "PE_IndicatorItemViewItemCheck", None),
        )
        if element is not None
    )

    def drawPrimitive(self, element, option, painter, widget=None):
        if (element == QtWidgets.QStyle.PE_FrameFocusRect and isinstance(widget, QtWidgets.QAbstractButton)
                and hasattr(QtWidgets.QApplication.instance(), '_keyboard_navigation')):
            # KeyboardNavigation paints one accent outline. The native dotted
            # rectangle can otherwise remain around a mouse-clicked checkbox.
            return
        if element == QtWidgets.QStyle.PE_IndicatorArrowDown:
            self._draw_chevron(option, painter)
            return
        if element == QtWidgets.QStyle.PE_IndicatorRadioButton:
            fill, border, checked, _ = self._colors(option)
            rect = QtCore.QRectF(option.rect).adjusted(1.5, 1.5, -1.5, -1.5)
            painter.save()
            painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
            painter.setPen(QtGui.QPen(border, 1.6))
            painter.setBrush(fill)
            painter.drawEllipse(rect)
            if checked:
                inset = rect.width() * .3
                painter.setPen(QtCore.Qt.NoPen)
                painter.setBrush(QtGui.QColor('#ffffff'))
                painter.drawEllipse(rect.adjusted(inset, inset, -inset, -inset))
            painter.restore()
            return
        if element not in self._CHECK_ELEMENTS:
            super().drawPrimitive(element, option, painter, widget)
            return

        fill, border, checked, partially = self._colors(option)
        rect = QtCore.QRectF(option.rect).adjusted(1.5, 1.5, -1.5, -1.5)
        radius = max(3.0, rect.height() * 0.22)

        painter.save()
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        painter.setPen(QtGui.QPen(border, 1.6))
        painter.setBrush(QtGui.QBrush(fill))
        painter.drawRoundedRect(rect, radius, radius)

        if checked:
            mark = QtGui.QPainterPath()
            # Proportional so the mark stays centred at any DPI.
            mark.moveTo(rect.left() + rect.width() * 0.24, rect.top() + rect.height() * 0.52)
            mark.lineTo(rect.left() + rect.width() * 0.43, rect.top() + rect.height() * 0.72)
            mark.lineTo(rect.left() + rect.width() * 0.78, rect.top() + rect.height() * 0.29)
            pen = QtGui.QPen(QtGui.QColor("#ffffff"), max(1.8, rect.height() * 0.14))
            pen.setCapStyle(QtCore.Qt.RoundCap)
            pen.setJoinStyle(QtCore.Qt.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(QtCore.Qt.NoBrush)
            painter.drawPath(mark)
        elif partially:
            painter.setPen(QtGui.QPen(QtGui.QColor("#ffffff"), max(1.8, rect.height() * 0.14)))
            painter.drawLine(
                QtCore.QPointF(rect.left() + rect.width() * 0.26, rect.center().y()),
                QtCore.QPointF(rect.right() - rect.width() * 0.26, rect.center().y()),
            )
        painter.restore()


def accent_check_pixmap(checked: bool, dark: bool = True, size: int = 18) -> QtGui.QPixmap:
    """A check box indicator as a pixmap, for rows in a drop-down list.

    A stylesheet on a combo box makes Qt paint the popup itself, so a proxy
    style never gets to draw the row indicators. Handing the row an icon keeps
    the same look under our own control.
    """
    ratio = QtWidgets.QApplication.instance().devicePixelRatio() if QtWidgets.QApplication.instance() else 1.0
    ratio = max(1.0, float(ratio))
    pixmap = QtGui.QPixmap(int(size * ratio), int(size * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(QtCore.Qt.transparent)

    option = QtWidgets.QStyleOptionButton()
    option.rect = QtCore.QRect(0, 0, size, size)
    option.state = QtWidgets.QStyle.State_Enabled
    option.state |= QtWidgets.QStyle.State_On if checked else QtWidgets.QStyle.State_Off

    painter = QtGui.QPainter(pixmap)
    try:
        AccentControlStyle(dark).drawPrimitive(
            QtWidgets.QStyle.PE_IndicatorCheckBox, option, painter, None
        )
    finally:
        painter.end()
    return pixmap


def set_widget_stylesheet(widget, stylesheet):
    """Avoid a full Qt repolish when the requested stylesheet is unchanged."""
    if widget.styleSheet() != stylesheet:
        widget.setStyleSheet(stylesheet)


def retain_control_style(widget, style):
    """Destroy a proxy style only after all of its widgets finish teardown."""
    # QProxyStyle forwards events to its base style; sending DeferredDelete to
    # the proxy itself can leave the proxy alive with a deleted base. Queue
    # deletion of a plain QObject owner instead, which deletes the whole tree.
    lifetime = QtCore.QObject(QtWidgets.QApplication.instance())
    style.setParent(lifetime)
    widget.destroyed.connect(lifetime.deleteLater)


def install_accent_controls(widget, dark: bool = True) -> None:
    """Use the accent-painted controls for `widget` and everything inside it."""
    if widget is None:
        return
    try:
        style = getattr(widget, '_accent_control_style', None)
        if style is None or sip.isdeleted(style):
            style = AccentControlStyle(dark)
            # Children can still paint/clear focus while their owner is being
            # destroyed. Keep the shared proxy alive until teardown finishes,
            # then release it on the next event-loop pass.
            retain_control_style(widget, style)
            widget._accent_control_style = style
        style.dark = bool(dark)
        # Drop-down popups are separate top-level widgets, so the check boxes on
        # checkable rows would otherwise keep the platform's white squares.
        controls = [widget, *widget.findChildren(QtWidgets.QCheckBox),
                    *widget.findChildren(QtWidgets.QRadioButton),
                    *widget.findChildren(QtWidgets.QAbstractItemView)]
        for control in controls:
            if control.property('_cntAccentStyle') is not style:
                control.setStyle(style)
                control.setProperty('_cntAccentStyle', style)
            control.update()
    except Exception:
        # Styling must never break a window that is otherwise fine.
        logging.getLogger("clickntranslate.style").debug("accent controls unavailable", exc_info=True)


def apply_dark_native_frame(widget, enabled: bool = True) -> None:
    """Ask Windows to render a native Qt dialog frame with a dark title bar."""
    if os.name != "nt" or widget is None:
        return
    try:
        hwnd = int(widget.winId())
        value = ctypes.c_int(1 if enabled else 0)
        dwmapi = ctypes.windll.dwmapi
        for attribute in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE variants
            try:
                if dwmapi.DwmSetWindowAttribute(
                    hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)
                ) == 0:
                    break
            except Exception:
                continue
        # Reset explicit colours too when switching back to the light theme.
        colors = ((35, 0x00151515), (36, 0x00FFFFFF), (34, 0x002C2C2C)) if enabled else (
            (35, 0xFFFFFFFF), (36, 0xFFFFFFFF), (34, 0xFFFFFFFF))
        for attribute, color in colors:
            try:
                color_value = ctypes.c_uint(color)
                dwmapi.DwmSetWindowAttribute(
                    hwnd,
                    attribute,
                    ctypes.byref(color_value),
                    ctypes.sizeof(color_value),
                )
            except Exception:
                continue
    except Exception:
        pass


class NativeDialogFrameFilter(QtCore.QObject):
    """Keeps the title bars of remaining native Qt dialogs consistently dark."""

    def eventFilter(self, watched, event):
        if (
            event.type() == QtCore.QEvent.Show
            and isinstance(watched, QtWidgets.QDialog)
            and not (watched.windowFlags() & QtCore.Qt.FramelessWindowHint)
        ):
            QtCore.QTimer.singleShot(0, lambda dialog=watched: apply_dark_native_frame(dialog, _uses_dark_theme(dialog)))
        return super().eventFilter(watched, event)


class _TitleBar(QtWidgets.QFrame):
    def __init__(self, dialog):
        super().__init__(dialog)
        self.dialog = dialog
        self._drag_offset = None
        self.setObjectName("styledMessageTitleBar")
        self.setFixedHeight(42)

        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 6, 0)
        layout.setSpacing(9)

        self.icon_label = QtWidgets.QLabel(self)
        self.icon_label.setObjectName("styledMessageAppIcon")
        self.icon_label.setFixedSize(20, 20)
        icon = QtGui.QIcon(_resource_path("icons/icon.ico"))
        if not icon.isNull():
            self.icon_label.setPixmap(icon.pixmap(18, 18))
        layout.addWidget(self.icon_label)

        self.title_label = QtWidgets.QLabel(self)
        self.title_label.setObjectName("styledMessageTitle")
        layout.addWidget(self.title_label, 1)

        self.close_button = ScaledIconToolButton(self)
        self.close_button.setObjectName("styledMessageClose")
        self.close_button.setText("×")
        self.close_button.setCursor(QtCore.Qt.PointingHandCursor)
        self.close_button.setFixedSize(34, 32)
        close_label = dialog_action_text(dialog, 'Close')
        self.close_button.setToolTip(close_label)
        self.close_button.setAccessibleName(close_label)
        self.close_button.clicked.connect(dialog.reject)
        layout.addWidget(self.close_button)

    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton:
            self._drag_offset = event.globalPos() - self.dialog.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & QtCore.Qt.LeftButton:
            self.dialog.move(event.globalPos() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        super().mouseReleaseEvent(event)


def _message_status_pixmap(color, glyph, size, ratio):
    if color is None:
        return QtGui.QPixmap()
    pixels = round(size * ratio)
    pixmap = QtGui.QPixmap(pixels, pixels)
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(QtCore.Qt.transparent)
    painter = QtGui.QPainter(pixmap)
    painter.setRenderHint(QtGui.QPainter.Antialiasing)
    painter.setPen(QtCore.Qt.NoPen)
    painter.setBrush(QtGui.QColor(color))
    bounds = QtCore.QRectF(0, 0, pixels / ratio, pixels / ratio)
    painter.drawEllipse(bounds.adjusted(2, 2, -2, -2))
    font = QtGui.QFont("Segoe UI")
    font.setBold(True)
    font.setPixelSize(round(size * 2 / 3))
    paint_centered_glyph(painter, bounds, glyph, font, QtGui.QColor("#ffffff"))
    painter.end()
    return pixmap


class StyledMessageBox(QtWidgets.QMessageBox):
    """Drop-in QMessageBox with the same chrome as Click'n'Translate windows."""

    _TITLE_HEIGHT = 42

    def __init__(self, parent=None):
        self._styled_ready = False
        self._external_stylesheet = ""
        super().__init__(native_window_parent(parent))
        self._styled_ready = True
        self._dark = _uses_dark_theme(parent)
        self._message_icon = self.NoIcon
        self._positioned = False

        self.setWindowFlags(
            (self.windowFlags() | QtCore.Qt.Dialog)
            & ~QtCore.Qt.WindowContextHelpButtonHint
            | QtCore.Qt.FramelessWindowHint
        )
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground, False)
        self.setObjectName("styledMessageBox")
        self.setMinimumWidth(500)
        self.setMaximumWidth(650)

        layout = self.layout()
        if layout is not None:
            margins = layout.contentsMargins()
            layout.setContentsMargins(
                max(20, margins.left()),
                self._TITLE_HEIGHT + 18,
                max(20, margins.right()),
                max(16, margins.bottom()),
            )

        self.title_bar = _TitleBar(self)
        self.title_bar.raise_()
        self._apply_style()

    def setWindowTitle(self, title):
        super().setWindowTitle(title)
        bar = getattr(self, "title_bar", None)
        if bar is not None:
            bar.title_label.setText(str(title))

    def setWindowIcon(self, icon):
        super().setWindowIcon(icon)
        bar = getattr(self, "title_bar", None)
        if bar is not None and isinstance(icon, QtGui.QIcon) and not icon.isNull():
            bar.icon_label.setPixmap(icon.pixmap(18, 18))

    def setIcon(self, icon):
        self._message_icon = icon
        super().setIcon(icon)
        if getattr(self, "_styled_ready", False):
            QtCore.QTimer.singleShot(0, self._refresh_status_icon)

    def setIconPixmap(self, pixmap):
        self._message_icon = None
        super().setIconPixmap(pixmap)

    def setStyleSheet(self, style):
        if not getattr(self, "_styled_ready", False):
            super().setStyleSheet(style)
            return
        self._external_stylesheet = str(style or "")
        white_box = re.search(
            r"QMessageBox\s*\{[^}]*background(?:-color)?\s*:\s*(?:#fff(?:fff)?|white)",
            self._external_stylesheet,
            re.IGNORECASE | re.DOTALL,
        )
        dark_box = re.search(
            r"QMessageBox\s*\{[^}]*background(?:-color)?\s*:\s*(?:#(?:0[0-9a-f]{5}|1[0-9a-f]{5}|2[0-9a-f]{5})|black)",
            self._external_stylesheet,
            re.IGNORECASE | re.DOTALL,
        )
        if white_box:
            self._dark = False
        elif dark_box:
            self._dark = True
        self._apply_style()

    def _apply_style(self):
        dark = getattr(self, "_dark", True)
        from classic_style import classic_palette
        c = classic_palette(dark)
        background, panel, text, muted, border = (c[key] for key in
            ('background', 'field', 'text', 'muted', 'border'))
        button = "#211f28" if dark else "#e8e3ec"
        button_hover = "#322d3d" if dark else "#dcd4e3"
        qss = f"""
            QWidget#styledMessageBox {{
                background: {background};
                color: {text};
                border: 1px solid {border};
            }}
            QFrame#styledMessageTitleBar {{
                background: #151515;
                border: none;
                border-bottom: 1px solid #29292d;
            }}
            QLabel#styledMessageTitle {{
                color: {SOFT_WHITE};
                background: transparent;
                border: none;
                font-size: 13px;
                font-weight: 600;
            }}
            QLabel#styledMessageAppIcon {{
                background: transparent;
                border: none;
            }}
            QToolButton#styledMessageClose {{
                color: #eeeeee;
                background: transparent;
                border: none;
                border-radius: 4px;
                font-size: 22px;
                font-weight: 300;
            }}
            QToolButton#styledMessageClose:hover {{
                color: {SOFT_WHITE};
                background: #c42b1c;
            }}
            QWidget#styledMessageBox QLabel {{
                color: {text};
                background: transparent;
                border: none;
                font-size: 13px;
            }}
            QWidget#styledMessageBox QLabel#qt_msgbox_informativelabel {{
                color: {muted};
                font-size: 12px;
            }}
            QWidget#styledMessageBox QPushButton {{
                min-width: 92px;
                min-height: 34px;
                padding: 0 14px;
                color: {text};
                background: {button};
                border: 1px solid #8060a8;
                border-radius: 5px;
                font-size: 13px;
                font-weight: 500;
            }}
            QWidget#styledMessageBox QPushButton:hover {{
                background: {button_hover};
                border-color: #a985d2;
            }}
            QWidget#styledMessageBox QPushButton:pressed {{
                background: #735397;
                color: {SOFT_WHITE};
            }}
            QWidget#styledMessageBox QPushButton:default {{
                background: #7959a0;
                color: {SOFT_WHITE};
                border-color: #a985d2;
            }}
        """
        super().setStyleSheet((self._external_stylesheet + "\n" + qss).strip())

    def _status_color_and_glyph(self):
        icon = self._message_icon
        if icon == self.Question:
            return "#2788d7", "?"
        if icon == self.Warning:
            return "#e7a619", "!"
        if icon == self.Critical:
            return "#d94a4a", "×"
        if icon == self.Information:
            return "#7959a0", "i"
        return None, ""

    def _status_pixmap(self, size=42):
        return _message_status_pixmap(*self._status_color_and_glyph(), size, max(1.0, self.devicePixelRatioF()))

    def _refresh_status_icon(self):
        label = self.findChild(QtWidgets.QLabel, "qt_msgboxex_icon_label")
        if label is None:
            return
        pixmap = self._status_pixmap()
        if pixmap.isNull():
            label.hide()
            return
        label.setFixedSize(48, 48)
        label.setAlignment(QtCore.Qt.AlignCenter)
        label.setPixmap(pixmap)
        label.show()

    def _prepare_contents(self):
        layout = self.layout()
        if layout is not None:
            layout.setContentsMargins(20, self._TITLE_HEIGHT + 18, 20, 16)
        for label in self.findChildren(QtWidgets.QLabel):
            if label.objectName() in {
                "styledMessageTitle",
                "styledMessageAppIcon",
                "qt_msgboxex_icon_label",
            }:
                continue
            label.setWordWrap(True)
            label.setMinimumWidth(0)
            label.setMaximumWidth(505)
        self._refresh_status_icon()
        if layout is not None:
            layout.invalidate()
            layout.activate()
        self.adjustSize()
        if self.width() < self.minimumWidth():
            self.resize(self.minimumWidth(), self.height())
        bar = getattr(self, "title_bar", None)
        if bar is not None:
            bar.title_label.setText(self.windowTitle())
            bar.setGeometry(0, 0, self.width(), self._TITLE_HEIGHT)
            bar.raise_()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        bar = getattr(self, "title_bar", None)
        if bar is not None:
            bar.setGeometry(0, 0, self.width(), self._TITLE_HEIGHT)
            bar.raise_()

    def showEvent(self, event):
        super().showEvent(event)
        QtCore.QTimer.singleShot(0, self._finish_show)

    def _finish_show(self):
        self._prepare_contents()
        if not self._positioned:
            self._positioned = True
            self._center_on_owner()

    def _center_on_owner(self):
        parent = self.parentWidget()
        if parent is not None and parent.isVisible():
            available = QtWidgets.QApplication.desktop().availableGeometry(parent)
            # SettingsWindow is embedded inside the frameless main window, so
            # its frameGeometry is parent-relative. Convert its visible center
            # to desktop coordinates before positioning this top-level dialog.
            center = parent.mapToGlobal(parent.rect().center())
        else:
            app = QtWidgets.QApplication.instance()
            active = app.activeWindow() if app is not None else None
            if active is not None and active is not self and active.isVisible():
                available = QtWidgets.QApplication.desktop().availableGeometry(active)
                center = active.mapToGlobal(active.rect().center())
            else:
                available = QtWidgets.QApplication.desktop().availableGeometry(self)
                center = available.center()
        frame = self.frameGeometry()
        frame.moveCenter(center)
        x = max(available.left(), min(frame.left(), available.right() - frame.width() + 1))
        y = max(available.top(), min(frame.top(), available.bottom() - frame.height() + 1))
        self.move(x, y)

    @classmethod
    def _run_standard(cls, parent, title, text, icon, buttons, default_button):
        box = cls(parent)
        box.setWindowTitle(title)
        box.setText(text)
        box.setIcon(icon)
        box.setStandardButtons(buttons)
        if default_button not in (cls.NoButton, None):
            try:
                box.setDefaultButton(default_button)
            except TypeError:
                pass
        return box.exec_()

    @classmethod
    def information(cls, parent, title, text, buttons=None, defaultButton=None):
        return cls._run_standard(
            parent,
            title,
            text,
            cls.Information,
            cls.Ok if buttons is None else buttons,
            cls.NoButton if defaultButton is None else defaultButton,
        )

    @classmethod
    def warning(cls, parent, title, text, buttons=None, defaultButton=None):
        return cls._run_standard(
            parent,
            title,
            text,
            cls.Warning,
            cls.Ok if buttons is None else buttons,
            cls.NoButton if defaultButton is None else defaultButton,
        )

    @classmethod
    def critical(cls, parent, title, text, buttons=None, defaultButton=None):
        return cls._run_standard(
            parent,
            title,
            text,
            cls.Critical,
            cls.Ok if buttons is None else buttons,
            cls.NoButton if defaultButton is None else defaultButton,
        )

    @classmethod
    def question(cls, parent, title, text, buttons=None, defaultButton=None):
        return cls._run_standard(
            parent,
            title,
            text,
            cls.Question,
            (cls.Yes | cls.No) if buttons is None else buttons,
            cls.NoButton if defaultButton is None else defaultButton,
        )


class SilentStyledMessageBox(QtWidgets.QDialog):
    """A QMessageBox-compatible dialog that never asks Windows to play a sound."""

    NoIcon = QtWidgets.QMessageBox.NoIcon
    Information = QtWidgets.QMessageBox.Information
    Warning = QtWidgets.QMessageBox.Warning
    Critical = QtWidgets.QMessageBox.Critical
    Question = QtWidgets.QMessageBox.Question

    NoButton = QtWidgets.QMessageBox.NoButton
    Ok = QtWidgets.QMessageBox.Ok
    Save = QtWidgets.QMessageBox.Save
    SaveAll = QtWidgets.QMessageBox.SaveAll
    Open = QtWidgets.QMessageBox.Open
    Yes = QtWidgets.QMessageBox.Yes
    YesToAll = QtWidgets.QMessageBox.YesToAll
    No = QtWidgets.QMessageBox.No
    NoToAll = QtWidgets.QMessageBox.NoToAll
    Abort = QtWidgets.QMessageBox.Abort
    Retry = QtWidgets.QMessageBox.Retry
    Ignore = QtWidgets.QMessageBox.Ignore
    Close = QtWidgets.QMessageBox.Close
    Cancel = QtWidgets.QMessageBox.Cancel
    Discard = QtWidgets.QMessageBox.Discard
    Help = QtWidgets.QMessageBox.Help
    Apply = QtWidgets.QMessageBox.Apply
    Reset = QtWidgets.QMessageBox.Reset
    RestoreDefaults = QtWidgets.QMessageBox.RestoreDefaults

    InvalidRole = QtWidgets.QMessageBox.InvalidRole
    AcceptRole = QtWidgets.QMessageBox.AcceptRole
    RejectRole = QtWidgets.QMessageBox.RejectRole
    DestructiveRole = QtWidgets.QMessageBox.DestructiveRole
    ActionRole = QtWidgets.QMessageBox.ActionRole
    HelpRole = QtWidgets.QMessageBox.HelpRole
    YesRole = QtWidgets.QMessageBox.YesRole
    NoRole = QtWidgets.QMessageBox.NoRole
    ApplyRole = QtWidgets.QMessageBox.ApplyRole
    ResetRole = QtWidgets.QMessageBox.ResetRole

    _STANDARD_BUTTONS = (
        (Ok, "OK", AcceptRole),
        (Save, "Save", AcceptRole),
        (SaveAll, "Save all", AcceptRole),
        (Open, "Open", AcceptRole),
        (Yes, "Yes", YesRole),
        (YesToAll, "Yes to all", YesRole),
        (No, "No", NoRole),
        (NoToAll, "No to all", NoRole),
        (Abort, "Abort", RejectRole),
        (Retry, "Retry", AcceptRole),
        (Ignore, "Ignore", AcceptRole),
        (Close, "Close", RejectRole),
        (Cancel, "Cancel", RejectRole),
        (Discard, "Discard", DestructiveRole),
        (Help, "Help", HelpRole),
        (Apply, "Apply", ApplyRole),
        (Reset, "Reset", ResetRole),
        (RestoreDefaults, "Restore defaults", ResetRole),
    )

    def __init__(self, parent=None):
        super().__init__(native_window_parent(parent))
        self._dark = _uses_dark_theme(parent)
        self._external_stylesheet = ""
        self._message_icon = self.NoIcon
        self._clicked_button = None
        self._button_roles = {}
        self._button_standards = {}
        self._standard_buttons = self.NoButton
        self._text_format = QtCore.Qt.AutoText
        self._positioned = False

        self.setWindowFlags(
            QtCore.Qt.Dialog
            | QtCore.Qt.FramelessWindowHint
            | QtCore.Qt.WindowSystemMenuHint
        )
        self.setModal(True)
        self.setObjectName("styledMessageBox")
        self.setMinimumWidth(500)
        self.setMaximumWidth(650)

        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(1, 1, 1, 1)
        outer.setSpacing(0)
        self.title_bar = _TitleBar(self)
        outer.addWidget(self.title_bar)

        body = QtWidgets.QVBoxLayout()
        self.body_layout = body
        body.setContentsMargins(20, 18, 20, 16)
        body.setSpacing(12)
        outer.addLayout(body)

        message_row = QtWidgets.QHBoxLayout()
        message_row.setSpacing(14)
        self.status_label = QtWidgets.QLabel(self)
        self.status_label.setObjectName("styledMessageStatus")
        self.status_label.setFixedSize(48, 48)
        self.status_label.setAlignment(QtCore.Qt.AlignCenter)
        self.status_label.hide()
        message_row.addWidget(self.status_label, 0, QtCore.Qt.AlignTop)

        text_column = QtWidgets.QVBoxLayout()
        text_column.setSpacing(8)
        self.message_label = QtWidgets.QLabel(self)
        self.message_label.setObjectName("styledMessageText")
        self.message_label.setWordWrap(True)
        self.message_label.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        self.message_label.setMaximumWidth(505)
        text_column.addWidget(self.message_label)
        self.informative_label = QtWidgets.QLabel(self)
        self.informative_label.setObjectName("styledMessageInformation")
        self.informative_label.setWordWrap(True)
        self.informative_label.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        self.informative_label.setMaximumWidth(505)
        self.informative_label.hide()
        text_column.addWidget(self.informative_label)
        message_row.addLayout(text_column, 1)
        body.addLayout(message_row)

        self.details_edit = QtWidgets.QPlainTextEdit(self)
        self.details_edit.setObjectName("styledMessageDetails")
        self.details_edit.setReadOnly(True)
        self.details_edit.setMaximumHeight(145)
        self.details_edit.hide()
        body.addWidget(self.details_edit)

        self.button_row = QtWidgets.QHBoxLayout()
        self.button_row.setSpacing(8)
        self.button_row.addStretch(1)
        body.addLayout(self.button_row)
        self._apply_style()

    def setWindowTitle(self, title):
        super().setWindowTitle(str(title))
        self.title_bar.title_label.setText(str(title))

    def setInterfaceLanguage(self, language):
        """Use an explicit language for dialogs opened before the main window."""
        self._dialog_language_code = language if language in DIALOG_LANGUAGES else 'en'
        self._refresh_action_labels()

    def _refresh_action_labels(self):
        close_label = dialog_action_text(self, 'Close')
        self.title_bar.close_button.setToolTip(close_label)
        self.title_bar.close_button.setAccessibleName(close_label)
        for button in self._button_standards:
            key = button.property('dialogStandardLabel')
            previous = button.property('dialogAutomaticLabel')
            if key and button.text() == previous:
                label = dialog_action_text(self, key)
                button.setText(label)
                button.setAccessibleName(label)
                button.setProperty('dialogAutomaticLabel', label)
            elif key and button.accessibleName() == previous:
                button.setAccessibleName(button.text())

    def setWindowIcon(self, icon):
        super().setWindowIcon(icon)
        if isinstance(icon, QtGui.QIcon) and not icon.isNull():
            self.title_bar.icon_label.setPixmap(icon.pixmap(18, 18))

    def setText(self, text):
        self.message_label.setTextFormat(self._text_format)
        self.message_label.setText(str(text or ""))

    def text(self):
        return self.message_label.text()

    def setTextFormat(self, text_format):
        self._text_format = text_format
        self.message_label.setTextFormat(text_format)

    def setInformativeText(self, text):
        value = str(text or "")
        self.informative_label.setText(value)
        self.informative_label.setVisible(bool(value))

    def informativeText(self):
        return self.informative_label.text()

    def setDetailedText(self, text):
        value = str(text or "")
        self.details_edit.setPlainText(value)
        self.details_edit.setVisible(bool(value))

    def detailedText(self):
        return self.details_edit.toPlainText()

    def setIcon(self, icon):
        self._message_icon = icon
        self._refresh_status_icon()

    def icon(self):
        return self._message_icon

    def setIconPixmap(self, pixmap):
        self._message_icon = None
        self.status_label.setPixmap(pixmap)
        self.status_label.setVisible(not pixmap.isNull())

    def _status_color_and_glyph(self):
        if self._message_icon == self.Question:
            return "#2788d7", "?"
        if self._message_icon == self.Warning:
            return "#e7a619", "!"
        if self._message_icon == self.Critical:
            return "#d94a4a", "×"
        if self._message_icon == self.Information:
            return "#7959a0", "i"
        return None, ""

    def _status_pixmap(self, size=42):
        return _message_status_pixmap(*self._status_color_and_glyph(), size, max(1.0, self.devicePixelRatioF()))

    def _refresh_status_icon(self):
        pixmap = self._status_pixmap()
        self.status_label.setPixmap(pixmap)
        self.status_label.setVisible(not pixmap.isNull())

    def _clear_buttons(self):
        for button in list(self._button_roles):
            self.button_row.removeWidget(button)
            button.deleteLater()
        self._button_roles.clear()
        self._button_standards.clear()
        self._clicked_button = None

    def addButton(self, button_or_text, role=None):
        if isinstance(button_or_text, QtWidgets.QAbstractButton):
            button = button_or_text
            actual_role = self.ActionRole if role is None else role
        elif role is None and isinstance(button_or_text, int):
            standard = button_or_text
            key, actual_role = self._standard_button_details(standard)
            label = dialog_action_text(self, key)
            button = QtWidgets.QPushButton(label, self)
            button.setAccessibleName(label)
            button.setProperty('dialogStandardLabel', key)
            button.setProperty('dialogAutomaticLabel', label)
            self._button_standards[button] = standard
        else:
            button = QtWidgets.QPushButton(str(button_or_text), self)
            actual_role = self.ActionRole if role is None else role
        self._button_roles[button] = actual_role
        button.setProperty("buttonRole", "danger" if actual_role == self.DestructiveRole else
                           "primary" if actual_role in (self.AcceptRole, self.YesRole) else "secondary")
        button.clicked.connect(lambda _checked=False, current=button: self._button_clicked(current))
        self.button_row.addWidget(button)
        return button

    def _standard_button_details(self, standard):
        for value, label, role in self._STANDARD_BUTTONS:
            if value == standard:
                return label, role
        return "OK", self.AcceptRole

    def setStandardButtons(self, buttons):
        self._clear_buttons()
        self._standard_buttons = buttons
        for standard, _label, _role in self._STANDARD_BUTTONS:
            if buttons & standard:
                self.addButton(standard)

    def standardButtons(self):
        return self._standard_buttons

    def setDefaultButton(self, button):
        if isinstance(button, int):
            button = self.button(button)
        if isinstance(button, QtWidgets.QPushButton):
            button.setDefault(True)
            button.setFocus(QtCore.Qt.OtherFocusReason)

    def setEscapeButton(self, button):
        self._escape_button = self.button(button) if isinstance(button, int) else button

    def button(self, standard):
        for button, value in self._button_standards.items():
            if value == standard:
                return button
        return None

    def clickedButton(self):
        return self._clicked_button

    def buttonRole(self, button):
        return self._button_roles.get(button, self.InvalidRole)

    def standardButton(self, button):
        return self._button_standards.get(button, self.NoButton)

    def _button_clicked(self, button):
        self._clicked_button = button
        standard = self._button_standards.get(button, self.NoButton)
        role = self._button_roles.get(button, self.InvalidRole)
        result = standard if standard != self.NoButton else QtWidgets.QDialog.Accepted
        if role in (self.RejectRole, self.NoRole):
            result = standard if standard != self.NoButton else QtWidgets.QDialog.Rejected
        self.done(result)

    def setStyleSheet(self, style):
        self._external_stylesheet = str(style or "")
        if re.search(r"QMessageBox\s*\{[^}]*background(?:-color)?\s*:\s*(?:#fff(?:fff)?|white)", self._external_stylesheet, re.I | re.S):
            self._dark = False
        elif re.search(r"QMessageBox\s*\{[^}]*background(?:-color)?\s*:\s*(?:#(?:0[0-9a-f]{5}|1[0-9a-f]{5}|2[0-9a-f]{5})|black)", self._external_stylesheet, re.I | re.S):
            self._dark = True
        self._apply_style()

    def _apply_style(self):
        dark = self._dark
        from classic_style import classic_palette
        c = classic_palette(dark)
        background, panel, text, muted, border = (c[key] for key in
            ('background', 'field', 'text', 'muted', 'border'))
        qss = f"""
            QDialog#styledMessageBox {{ background: {background}; color: {text}; border: 1px solid {border}; }}
            QFrame#styledMessageTitleBar {{ background: {panel}; border: none; border-bottom: 1px solid {border}; }}
            QLabel#styledMessageTitle {{ color: {text}; background: transparent; border: none; font-size: 13px; font-weight: 600; }}
            QLabel#styledMessageAppIcon {{ background: transparent; border: none; }}

            QLabel#styledMessageText {{ color: {text}; font-size: 13px; background: transparent; }}
            QLabel#styledMessageInformation {{ color: {muted}; font-size: 12px; background: transparent; }}
            QPlainTextEdit#styledMessageDetails {{ color: {muted}; background: {panel}; border: 1px solid {border}; border-radius: 5px; padding: 7px; }}
            QDialog#styledMessageBox QPushButton {{ min-width: 92px; min-height: 34px; }}

        """ + standard_buttons(dark, compact=True)
        super().setStyleSheet((self._external_stylesheet + "\n" + qss).strip())

    def _center_on_owner(self):
        parent = self.parentWidget()
        if parent is not None and parent.isVisible():
            available = QtWidgets.QApplication.desktop().availableGeometry(parent)
            center = parent.mapToGlobal(parent.rect().center())
        else:
            app = QtWidgets.QApplication.instance()
            active = app.activeWindow() if app is not None else None
            if active is not None and active is not self and active.isVisible():
                available = QtWidgets.QApplication.desktop().availableGeometry(active)
                center = active.mapToGlobal(active.rect().center())
            else:
                available = QtWidgets.QApplication.desktop().availableGeometry(self)
                center = available.center()
        frame = self.frameGeometry()
        frame.moveCenter(center)
        x = max(available.left(), min(frame.left(), available.right() - frame.width() + 1))
        y = max(available.top(), min(frame.top(), available.bottom() - frame.height() + 1))
        self.move(x, y)

    def showEvent(self, event):
        super().showEvent(event)
        self._refresh_action_labels()
        self.adjustSize()
        if self.width() < self.minimumWidth():
            self.resize(self.minimumWidth(), self.height())
        if not self._positioned:
            self._positioned = True
            QtCore.QTimer.singleShot(0, self._center_on_owner)

    @classmethod
    def _run_standard(cls, parent, title, text, icon, buttons, default_button):
        box = cls(parent)
        box.setWindowTitle(title)
        box.setText(text)
        box.setIcon(icon)
        box.setStandardButtons(buttons)
        if default_button not in (cls.NoButton, None):
            box.setDefaultButton(default_button)
        return box.exec_()

    @classmethod
    def information(cls, parent, title, text, buttons=None, defaultButton=None):
        return cls._run_standard(parent, title, text, cls.Information, cls.Ok if buttons is None else buttons, cls.NoButton if defaultButton is None else defaultButton)

    @classmethod
    def warning(cls, parent, title, text, buttons=None, defaultButton=None):
        return cls._run_standard(parent, title, text, cls.Warning, cls.Ok if buttons is None else buttons, cls.NoButton if defaultButton is None else defaultButton)

    @classmethod
    def critical(cls, parent, title, text, buttons=None, defaultButton=None):
        return cls._run_standard(parent, title, text, cls.Critical, cls.Ok if buttons is None else buttons, cls.NoButton if defaultButton is None else defaultButton)

    @classmethod
    def question(cls, parent, title, text, buttons=None, defaultButton=None):
        return cls._run_standard(parent, title, text, cls.Question, (cls.Yes | cls.No) if buttons is None else buttons, cls.NoButton if defaultButton is None else defaultButton)


# All application modules import this public name.  Keeping the legacy class
# above makes old pickles/tests harmless while the actual UI uses only QDialog,
# never QMessageBox (which can trigger the Windows notification sound).
StyledMessageBox = SilentStyledMessageBox
