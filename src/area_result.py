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
    card.show()
    if config.get('copy_translated_text') is True:
        card.copy_result()
    return True


class AreaResultCard(QtWidgets.QWidget):
    def __init__(self, value, config, expand, repeat, anchor, bounds):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        from main import (TRANSLATION_RESULT_DIALOG_TEXT, clipboard_copy_icon,
                          document_expand_icon, translation_result_font_px)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setProperty('_cntTransientChrome', True)
        self.value = value
        self._config = config
        self._drag = None
        self.display = None
        self._expand = expand
        self._repeat = repeat
        locale = config.get('interface_language', 'en')
        apply_interface_direction(locale, self)
        self.words = TRANSLATION_RESULT_DIALOG_TEXT.get(locale, TRANSLATION_RESULT_DIALOG_TEXT['en'])
        self.setWindowTitle(self.words['title'])
        theme = config.get('theme', 'Темная')
        colors = chrome_tokens(theme)
        factor = min(config.get('ui_scale_percent', 100) / 100, bounds.width() / 256, bounds.height() / 142)
        self.setProperty('ui_effective_scale', factor)
        def px(n):
            return max(1, round(n * factor))

        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        frame = QtWidgets.QFrame()
        frame.setObjectName('areaCard')
        outer.addWidget(frame)
        clip_rounded_window(self, frame, 10)
        frame.setStyleSheet(
            f"QFrame#areaCard {{background: {colors['combo_popup_bg']}; "
            f"border: 1px solid {colors['combo_field_border']}; border-radius: {px(10)}px;}}")
        layout = QtWidgets.QVBoxLayout(frame)
        layout.setContentsMargins(px(10), px(7), px(10), px(9))
        layout.setSpacing(px(5))
        bar = QtWidgets.QHBoxLayout()
        bar.setSpacing(px(5))
        layout.addLayout(bar)
        self.status = QtWidgets.QLabel()
        self.status.setMinimumWidth(0)
        self.status.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
        self.status.setStyleSheet(f"font-size: {px(12)}px; color: {colors['settings_text']};")
        self.status.setAttribute(Qt.WA_TransparentForMouseEvents)
        bar.addWidget(self.status, 1)
        style = scaled_stylesheet(button_qss(is_dark_theme(theme), compact=True, icon=True, theme=theme), factor)

        def action(name, icon, callback):
            button = QtWidgets.QPushButton()
            button.setStyleSheet(style)
            button.setFixedSize(px(30), px(28))
            if isinstance(icon, str):
                button.setText(icon)
            else:
                button.setIcon(icon)
                button.setIconSize(QtCore.QSize(px(18), px(18)))
            button.setAccessibleName(name)
            button.setToolTip(tooltip_text(name))
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(callback)
            bar.addWidget(button)
            return button

        _, _, again, copy, close = labels(locale)
        self.copy_button = action(copy, clipboard_copy_icon(theme), self.copy_result)
        self.repeat_button = action(again, _repeat_icon(colors['combo_focus']), self.retry)
        self.expand_button = action(self.words['open_result'], document_expand_icon(theme), self.expand)
        self.close_button = action(close + ' (Esc)', '×', self.close)
        QtWidgets.QShortcut(QtGui.QKeySequence(Qt.Key_Escape), self, activated=self.close)

        self.body = body = QtWidgets.QTextEdit()
        body.setReadOnly(True)
        body.setFrameShape(QtWidgets.QFrame.NoFrame)
        body.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body.setWordWrapMode(QtGui.QTextOption.WrapAtWordBoundaryOrAnywhere)
        body.setAccessibleName(self.words['title'])
        body.setStyleSheet(f"background: transparent; color: {colors['settings_text']}; "
                           f"font-size: {px(translation_result_font_px(config))}px;")
        body.setMinimumSize(0, 0)
        body.setPlainText(value)
        layout.addWidget(body, 1)
        body.ensurePolished()
        width = min(max(px(300), anchor.width()), px(620), bounds.width() - 12)
        body.document().setTextWidth(width - px(25))
        height = min(max(px(96), int(body.document().size().height()) + px(56)),
                     max(px(110), int(bounds.height() * .55)), bounds.height() - 12)
        self._bounds = bounds.adjusted(6, 6, -6, -6)
        self.resize(width, height)
        self._place(anchor.topLeft())

    def _place(self, pos):
        bounds = self._bounds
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
        msg = self.words['copied' if ok else 'copy_failed']
        self.status.setAccessibleName(msg)
        self.status.setToolTip(tooltip_text(msg))
        self.status.setText(self.status.fontMetrics().elidedText(msg, Qt.ElideRight, self.status.width()))

    def expand(self):
        expand = self._expand
        self.close()
        expand()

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
