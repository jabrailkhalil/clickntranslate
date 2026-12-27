"""A short-lived, selectable translation anchored to its source display."""
from PyQt5 import QtCore, QtGui, QtWidgets, sip
from PyQt5.QtCore import Qt

from button_styles import button_qss
from interface_direction import apply_interface_direction
from rounded_windows import clip_rounded_window
from styled_dialogs import tooltip_text
from theme_presets import chrome_tokens, is_dark_theme
from window_appearance import scaled_stylesheet


# Each option is an alternative to the full area dialog. The other actions
# in the same popup (selection and main) have their own delivery settings.
LABELS = {
    'en': ('Screen area: compact card', 'Show a small translation over the area. You can expand it or capture the area again.', 'Translate the same area again', 'Copy', 'Close'),
    'ru': ('Область экрана: поверх текста', 'Показать перевод поверх области. Его можно развернуть или заново захватить эту область.', 'Перевести ту же область ещё раз', 'Копировать', 'Закрыть'),
    'es': ('Área de pantalla: tarjeta', 'Muestra la traducción sobre el área. Puedes ampliarla o volver a capturarla.', 'Volver a traducir la misma área', 'Copiar', 'Cerrar'),
    'de': ('Bildschirmbereich: kompakt', 'Zeigt die Übersetzung über dem Bereich. Du kannst sie vergrößern oder den Bereich erneut erfassen.', 'Denselben Bereich erneut übersetzen', 'Kopieren', 'Schließen'),
    'fr': ('Zone de l’écran : fiche', 'Affiche la traduction sur la zone. Vous pouvez l’agrandir ou reprendre la capture.', 'Retraduire la même zone', 'Copier', 'Fermer'),
    'zh': ('屏幕区域：悬浮卡片', '在选区上方显示译文。可展开卡片或重新截取该区域。', '再次翻译同一区域', '复制', '关闭'),
    'pt': ('Área da tela: cartão', 'Mostra a tradução sobre a área. Você pode ampliar o cartão ou capturar a área novamente.', 'Traduzir a mesma área novamente', 'Copiar', 'Fechar'),
    'it': ('Area dello schermo: scheda', 'Mostra la traduzione sopra l’area. Puoi espandere la scheda o acquisire di nuovo l’area.', 'Traduci di nuovo la stessa area', 'Copia', 'Chiudi'),
    'ar': ('منطقة الشاشة: بطاقة', 'اعرض الترجمة فوق المنطقة المحددة. يمكنك تكبير البطاقة أو التقاط المنطقة مجددًا.', 'إعادة ترجمة المنطقة نفسها', 'نسخ', 'إغلاق'),
    'tr': ('Ekran alanı: küçük kart', 'Çeviriyi alanın üzerinde gösterir. Kartı genişletebilir veya alanı tekrar yakalayabilirsiniz.', 'Aynı alanı tekrar çevir', 'Kopyala', 'Kapat'),
    'hi': ('स्क्रीन का हिस्सा: छोटा कार्ड', 'चुने हुए हिस्से पर अनुवाद दिखाएँ। आप कार्ड बड़ा कर सकते हैं या वही हिस्सा फिर से कैप्चर कर सकते हैं।', 'उसी हिस्से का फिर से अनुवाद करें', 'कॉपी करें', 'बंद करें'),
    'id': ('Area layar: kartu ringkas', 'Tampilkan terjemahan di atas area. Anda dapat memperbesar kartu atau menangkap ulang area tersebut.', 'Terjemahkan ulang area yang sama', 'Salin', 'Tutup'),
}


def labels(lang):
    return LABELS.get(lang, LABELS['en'])


def _repeat_icon(color):
    # Do not depend on the active UI font containing a circular arrow.
    pixmap = QtGui.QPixmap(96, 96)
    pixmap.fill(Qt.transparent)
    painter = QtGui.QPainter(pixmap)
    painter.setRenderHint(QtGui.QPainter.Antialiasing)
    painter.scale(4, 4)
    painter.setPen(QtGui.QPen(QtGui.QColor(color), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    painter.drawArc(QtCore.QRectF(4, 4, 16, 16), -12 * 16, -298 * 16)
    painter.drawPolyline(QtGui.QPolygonF([
        QtCore.QPointF(12.5, 6), QtCore.QPointF(18.5, 6), QtCore.QPointF(18.5, 0.9)]))
    painter.end()
    return QtGui.QIcon(pixmap)


def close_card():
    app = QtWidgets.QApplication.instance()
    current = getattr(app, '_area_result_card', None)
    if current is not None and not sip.isdeleted(current):
        current.close()


def show_card(area, translated, config, expand, repeat):
    """Return False on a disconnected or ambiguous display, before auto-copy."""
    from capture_regions import resolve_area
    app = QtWidgets.QApplication.instance()
    matches = [(screen, rect) for screen in app.screens()
               if (rect := resolve_area(area, screen)) is not None]
    if len(matches) != 1:
        return False
    screen, rect = matches[0]
    bounds = screen.availableGeometry()
    if bounds.width() < 260 or bounds.height() < 150:
        return False
    close_card()
    card = AreaResultCard(translated, config, expand, repeat, rect, bounds)
    app._area_result_card = card
    app.screenRemoved.connect(card.display_removed)
    card.display = screen
    screen.availableGeometryChanged.connect(card.available_geometry_changed)
    card.show()
    if config.get('copy_translated_text') is True:
        card.copy_result()
    return True


class AreaResultCard(QtWidgets.QWidget):
    def __init__(self, value, config, expand, repeat, anchor, bounds):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setProperty('_cntTransientChrome', True)
        self.value = value
        self._drag = None
        self.display = None
        self._expand = expand
        self._repeat = repeat
        self._anchor = QtCore.QRect(anchor)
        self._bounds = QtCore.QRect(bounds)
        self._appearance = None
        self._copy_status = None

        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.frame = QtWidgets.QFrame()
        self.frame.setObjectName('areaCard')
        outer.addWidget(self.frame)
        clip_rounded_window(self, self.frame, 10)
        self.content = QtWidgets.QVBoxLayout(self.frame)
        self.bar = QtWidgets.QHBoxLayout()
        self.content.addLayout(self.bar)
        self.status = QtWidgets.QLabel()
        self.status.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
        self.status.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.bar.addWidget(self.status, 1)

        def action(callback):
            button = QtWidgets.QPushButton()
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(callback)
            self.bar.addWidget(button)
            return button

        self.copy_button = action(self.copy_result)
        self.repeat_button = action(self.retry)
        self.expand_button = action(self.expand)
        self.close_button = action(self.close)
        self.close_button.setText('×')
        QtWidgets.QShortcut(QtGui.QKeySequence(Qt.Key_Escape), self, activated=self.close)

        self.body = QtWidgets.QTextEdit()
        self.body.setReadOnly(True)
        self.body.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.body.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.body.setWordWrapMode(QtGui.QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.body.setMinimumSize(0, 0)
        self.body.setPlainText(value)
        self.content.addWidget(self.body, 1)
        self._scroll_fraction = None
        self.body.verticalScrollBar().rangeChanged.connect(self._restore_reading_position)
        self.body.verticalScrollBar().actionTriggered.connect(self._stop_restoring_position)
        self.refresh_preferences(config)

    def refresh_preferences(self, config):
        """Repaint in place. Never replace the document or repeat OCR or clipboard actions."""
        from main import (TRANSLATION_RESULT_DIALOG_TEXT, clipboard_copy_icon,
                          document_expand_icon, translation_result_font_px)
        from ui_scaling import normalize_ui_scale
        from theme_presets import normalize_theme

        self._config = config
        locale = config.get('interface_language', 'en')
        self.locale = locale if isinstance(locale, str) and locale in TRANSLATION_RESULT_DIALOG_TEXT else 'en'
        self.theme = normalize_theme(config.get('theme'))
        bounds = self._bounds.adjusted(6, 6, -6, -6)
        factor = min(normalize_ui_scale(config.get('ui_scale_percent')) / 100,
                     bounds.width() / 256, bounds.height() / 142)
        font_px = translation_result_font_px(config)
        appearance = (self.locale, self.theme, factor, font_px, bounds.size())
        if self._appearance == appearance:
            return
        position = self._anchor.topLeft() if self._appearance is None else self.pos()
        self._appearance = appearance
        scroll = self.body.verticalScrollBar()
        self._scroll_fraction = scroll.value() / max(1, scroll.maximum())

        def px(n):
            return max(1, round(n * factor))

        self.setProperty('ui_effective_scale', factor)
        apply_interface_direction(self.locale, self)
        self.words = TRANSLATION_RESULT_DIALOG_TEXT[self.locale]
        self.setWindowTitle(self.words['title'])
        colors = chrome_tokens(self.theme)
        self.frame.setStyleSheet(
            f"QFrame#areaCard {{background: {colors['combo_popup_bg']}; "
            f"border: 1px solid {colors['combo_field_border']}; border-radius: {px(10)}px;}}")
        self.content.setContentsMargins(px(10), px(7), px(10), px(9))
        self.content.setSpacing(px(5))
        self.bar.setSpacing(px(5))
        self.status.setStyleSheet(f"font-size: {px(12)}px; color: {colors['settings_text']};")
        style = scaled_stylesheet(button_qss(is_dark_theme(self.theme), compact=True, icon=True, theme=self.theme), factor)
        _, _, again, copy, close = labels(self.locale)
        self.copy_button.setIcon(clipboard_copy_icon(self.theme))
        self.repeat_button.setIcon(_repeat_icon(colors['combo_focus']))
        self.expand_button.setIcon(document_expand_icon(self.theme))
        for button, name in ((self.copy_button, copy), (self.repeat_button, again),
                             (self.expand_button, self.words['open_result']), (self.close_button, close + ' (Esc)')):
            button.setStyleSheet(style)
            button.setFixedSize(px(30), px(28))
            button.setIconSize(QtCore.QSize(px(18), px(18)))
            button.setAccessibleName(name)
            button.setToolTip(tooltip_text(name))

        self.body.setAccessibleName(self.words['title'])
        self.body.setStyleSheet(f"background: transparent; color: {colors['settings_text']}; "
                                f"font-size: {px(font_px)}px;")
        self.body.ensurePolished()
        width = min(max(px(300), self._anchor.width()), px(620), bounds.width())
        self.body.document().setTextWidth(width - px(25))
        # A small work area may still have room for the whole translation.
        # Avoid adding a scrollbar just to hide the bottom of the last line.
        natural = max(px(96), int(self.body.document().size().height()) + px(56))
        limit = max(px(180), int(bounds.height() * .55))
        if natural - limit <= self.body.fontMetrics().lineSpacing() + px(6):
            limit = natural
        height = min(natural, limit, bounds.height())
        self.layout().activate()
        self.resize(width, height)
        self.content.activate()
        self._place(position)
        self._restore_reading_position()
        if self._copy_status:
            self._show_copy_status()

    def _restore_reading_position(self):
        # QTextEdit may report several ranges as the font and viewport settle.
        if self._scroll_fraction is not None:
            scroll = self.body.verticalScrollBar()
            scroll.setValue(round(self._scroll_fraction * scroll.maximum()))

    def _stop_restoring_position(self):
        self._scroll_fraction = None

    def available_geometry_changed(self, bounds):
        if not self.isVisible():
            return
        if bounds.width() < 260 or bounds.height() < 150:
            self.close()
            return
        position = self.pos() + (bounds.topLeft() - self._bounds.topLeft())
        self._bounds = QtCore.QRect(bounds)
        self.refresh_preferences(self._config)
        self._place(position)

    def _place(self, pos):
        bounds = self._bounds.adjusted(6, 6, -6, -6)
        self.move(max(bounds.left(), min(pos.x(), bounds.right() + 1 - self.width())),
                  max(bounds.top(), min(pos.y(), bounds.bottom() + 1 - self.height())))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag = event.globalPos() - self.pos()

    def mouseMoveEvent(self, event):
        if self._drag is not None and event.buttons() & Qt.LeftButton:
            self._place(event.globalPos() - self._drag)

    def mouseReleaseEvent(self, event):
        self._drag = None

    def copy_result(self):
        from main import copy_result_text
        ok = copy_result_text(self.value, config=self._config)
        self._copy_status = 'copied' if ok else 'copy_failed'
        self._show_copy_status()

    def _show_copy_status(self):
        msg = self.words[self._copy_status]
        self.status.setAccessibleName(msg)
        self.status.setToolTip(tooltip_text(msg))
        self.status.setText(self.status.fontMetrics().elidedText(msg, Qt.ElideRight, self.status.width()))

    def expand(self):
        expand = self._expand
        self.close()
        expand(lang=self.locale, theme=self.theme)

    def retry(self):
        repeat = self._repeat
        self.close()
        repeat()

    def display_removed(self, screen):
        if screen is self.display:
            self.close()

    def closeEvent(self, event):
        app = QtWidgets.QApplication.instance()
        if getattr(app, '_area_result_card', None) is self:
            app._area_result_card = None
        super().closeEvent(event)
