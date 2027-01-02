"""Arrange program and translation preferences in the fixed settings viewport."""
from PyQt5.QtCore import Qt, QRect, QSize
from PyQt5 import sip
from PyQt5.QtWidgets import (
    QBoxLayout, QFrame, QGridLayout, QHBoxLayout, QLabel, QLayout,
    QScrollArea, QSizePolicy, QStyleOptionButton, QVBoxLayout, QWidget,
)
from settings_sections import PAGE_OCR, section_text
from ui_scaling import AlignedCheckBox, AlignedLabel
from settings_metrics import SETTINGS_CHECKBOX_STYLE, SETTINGS_FONT_SIZE, SETTINGS_ROW_GAP, SETTINGS_ROW_HEIGHT


CAPTIONS = {
    'en': ('Translation and OCR', 'OCR options', 'Quick translation'),
    'ru': ('Перевод и OCR', 'Параметры OCR', 'Быстрый перевод'),
    'es': ('Traducción y OCR', 'Opciones de OCR', 'Traducción rápida'),
    'de': ('Übersetzung und OCR', 'OCR-Optionen', 'Schnellübersetzung'),
    'fr': ('Traduction et OCR', 'Options OCR', 'Traduction rapide'),
    'zh': ('翻译与 OCR', 'OCR 选项', '快速翻译'),

    'pt': ('Tradução e OCR', 'Opções de OCR', 'Tradução rápida'),
    'it': ('Traduzione e OCR', "Opzioni dell'OCR", 'Traduzione veloce'),

    'ar': ('الترجمة والتعرف على النص', 'خيارات التعرف على النص', 'الترجمة السريعة'),

    'tr': ('Çeviri ve OCR', 'OCR seçenekleri', 'Hızlı çeviri'),
    'hi': ('अनुवाद और OCR', 'OCR विकल्प', 'त्वरित अनुवाद'),
    'id': ('Terjemahan dan OCR', 'Opsi OCR', 'Terjemahan cepat'),
}

COMPACT = {
    'en': ('Restore clipboard', 'Close result on outside click', 'Quick selection translation',
           'Show a button', 'Translate now'),
    'ru': ('Сохранять буфер обмена', 'Закрывать результат кликом снаружи', 'Быстрый перевод выделения',
           'Кнопка у текста', 'Сразу'),
    'es': ('Restaurar portapapeles', 'Cerrar resultado al pulsar fuera', 'Traducción rápida de selección',
           'Mostrar botón', 'Traducir ahora'),
    'de': ('Zwischenablage erhalten', 'Ergebnis bei Außenklick schließen', 'Auswahl schnell übersetzen',
           'Mit Schaltfläche', 'Sofort übersetzen'),
    'fr': ('Restaurer le presse-papiers', 'Fermer le résultat au clic extérieur', 'Traduction rapide de sélection',
           'Bouton de texte', 'Traduire aussitôt'),
    'zh': ('恢复剪贴板', '点击外部关闭结果', '快速翻译选中文本', '显示按钮', '立即翻译'),

    'pt': ('Restaurar área de transferência',
     'Fechar resultado ao clicar fora',
     'Tradução de seleção rápida',
     'Mostrar um botão',
     'Traduzir agora'),
    'it': ('Ripristina appunti',
     'Chiudi risultato con clic esterno',
     'Traduzione di selezione rapida',
     'Mostra un pulsante',
     'Traduci adesso'),

    'ar': ('استعادة الحافظة',
     'إغلاق النتيجة بالنقر خارجها',
     'الترجمة السريعة للنص المحدد',
     'إظهار زر',
     'الترجمة الآن'),

    'tr': ('Panoyu geri yükle',
     'Dışarı tıklanınca sonucu kapat',
     'Hızlı seçim çevirisi',
     'Düğme göster',
     'Şimdi çevir'),
    'hi': ('क्लिपबोर्ड बहाल करें',
     'बाहर क्लिक पर परिणाम बंद करें',
     'त्वरित चयन अनुवाद',
     'बटन दिखाएँ',
     'अभी अनुवाद करें'),
    'id': ('Pulihkan papan klip',
     'Tutup hasil saat klik di luar',
     'Terjemahan pilihan cepat',
     'Tampilkan tombol',
     'Terjemahkan sekarang'),
}


PARAGRAPH_TEXT = {
    'en': ('Join OCR lines into paragraphs', 'Before translating captured text, joins wrapped lines within a paragraph. Visible gaps, columns and list items remain separate. Useful for books and dialogue; turn off to keep the original line layout.'),
    'ru': ('Объединять строки в абзацы', 'Перед переводом текста с экрана убирает переносы внутри абзацев. Видимые промежутки, колонки и пункты списков сохраняются. Удобно для книг и диалогов; выключите, чтобы сохранить исходные строки.'),
    'es': ('Unir líneas OCR en párrafos', 'Antes de traducir el texto capturado, une las líneas de cada párrafo. Conserva espacios visibles entre bloques, columnas y elementos de listas. Útil para libros y diálogos; desactiva para conservar las líneas originales.'),
    'de': ('OCR-Zeilen zu Absätzen verbinden', 'Verbindet umgebrochene Zeilen vor der Übersetzung. Sichtbare Absatzabstände, Spalten und Listeneinträge bleiben getrennt. Für Bücher und Dialoge; ausschalten, um die ursprünglichen Zeilen beizubehalten.'),
    'fr': ('Réunir les lignes OCR en paragraphes', 'Réunit les lignes d’un paragraphe avant de traduire le texte capturé. Préserve les espacements visibles, colonnes et éléments de liste. Utile pour les livres et dialogues ; désactivez pour conserver les lignes d’origine.'),
    'zh': ('将 OCR 行合并为段落', '翻译屏幕文字前，合并段落内因排版产生的换行。保留可见的段落间距、分栏和列表项。适合书籍和对话；关闭后保留原始行布局。'),
    'pt': ('Unir linhas OCR em parágrafos', 'Antes de traduzir o texto capturado, une as linhas de cada parágrafo. Mantém separados os espaços visíveis entre blocos, as colunas e os itens de listas. Útil para livros e diálogos; desative para manter as linhas originais.'),
    'it': ('Unisci le righe OCR in paragrafi', 'Prima di tradurre il testo acquisito, unisce le righe di ogni paragrafo. Mantiene separati spazi visibili tra blocchi, colonne e voci degli elenchi. Utile per libri e dialoghi; disattiva per mantenere le righe originali.'),

    'ar': ('دمج أسطر OCR في فقرات',
     'يدمج الأسطر الملتفة داخل الفقرة قبل ترجمة النص الملتقط. تبقى الفواصل المرئية والأعمدة وعناصر '
     'القوائم منفصلة. مفيد للكتب والحوارات؛ عطّله للحفاظ على توزيع الأسطر الأصلي.'),

    'tr': ('OCR satırlarını paragraflarda birleştir',
     'Yakalanan metni çevirmeden önce aynı paragraftaki satırları birleştirir. Boşluklar, sütunlar ve '
     'liste öğeleri ayrı kalır. Kitap ve diyaloglar için yararlıdır; özgün satır düzeni için kapatın.'),
    'hi': ('OCR पंक्तियाँ अनुच्छेद में जोड़ें',
     'कैप्चर किए टेक्स्ट के अनुवाद से पहले अनुच्छेद की टूटी पंक्तियाँ जोड़ता है। खाली जगह, कॉलम और '
     'सूची बिंदु अलग रहते हैं। किताबों और संवादों में उपयोगी; मूल पंक्तियाँ रखने के लिए बंद करें।'),
    'id': ('Gabung baris OCR menjadi paragraf',
     'Sebelum menerjemahkan, gabungkan baris terbungkus dalam satu paragraf. Jarak, kolom, dan butir '
     'daftar tetap terpisah. Berguna untuk buku dan dialog; nonaktifkan untuk tata baris asli.'),
}


SMART_OCR_TEXT = {
    'en': ('Smart OCR (experimental)',
           'When translating an area with RapidOCR or Tesseract, chooses how to process supported lines on this device. '
           'On Windows, it can also speed up Dynamic translation with RapidOCR. Turn off to use standard OCR.'),
    'ru': ('Smart OCR (эксперимент)',
           'При переводе области с RapidOCR или Tesseract локально подбирает способ обработки для поддерживаемых строк. '
           'В Windows также может ускорить динамический перевод с RapidOCR. Выключите для обычного распознавания.'),
    'es': ('Smart OCR (experimental)',
           'Al traducir un área con RapidOCR o Tesseract, elige en el dispositivo cómo procesar las líneas compatibles. '
           'En Windows también puede acelerar la traducción dinámica con RapidOCR. Desactívalo para usar el OCR estándar.'),
    'de': ('Smart OCR (experimentell)',
           'Wählt bei der Bereichsübersetzung mit RapidOCR oder Tesseract lokal die Verarbeitung für unterstützte Zeilen. '
           'Unter Windows kann es auch die dynamische Übersetzung mit RapidOCR beschleunigen. Für die normale Texterkennung ausschalten.'),
    'fr': ('Smart OCR (expérimental)',
           'Lors de la traduction d’une zone avec RapidOCR ou Tesseract, choisit sur l’appareil le traitement des lignes prises en charge. '
           'Sous Windows, peut aussi accélérer la traduction dynamique avec RapidOCR. Désactivez cette option pour utiliser l’OCR standard.'),
    'zh': ('Smart OCR（实验性）',
           '使用 RapidOCR 或 Tesseract 翻译选定区域时，在本机为支持的文本行选择处理方式。'
           '在 Windows 上，还可加快使用 RapidOCR 的动态翻译。关闭后使用常规文字识别。'),
    'pt': ('Smart OCR (experimental)',
           'Ao traduzir uma área com RapidOCR ou Tesseract, escolhe no dispositivo como processar as linhas compatíveis. '
           'No Windows, também pode acelerar a tradução dinâmica com RapidOCR. Desative para usar o OCR padrão.'),
    'it': ('Smart OCR (sperimentale)',
           'Quando traduci un’area con RapidOCR o Tesseract, sceglie sul dispositivo come elaborare le righe supportate. '
           'Su Windows può anche velocizzare la traduzione dinamica con RapidOCR. Disattiva per usare il riconoscimento standard.'),
    'ar': ('Smart OCR (تجريبي)',
           'عند ترجمة منطقة باستخدام RapidOCR أو Tesseract، يختار طريقة معالجة الأسطر المدعومة على جهازك. '
           'على Windows، قد يسرّع أيضًا الترجمة المباشرة باستخدام RapidOCR. عطّله للعودة إلى التعرف العادي على النص.'),
    'tr': ('Smart OCR (deneysel)',
           'RapidOCR veya Tesseract ile bir bölgeyi çevirirken desteklenen satırların nasıl işleneceğini cihazda seçer. '
           'Windows’ta RapidOCR ile dinamik çeviriyi de hızlandırabilir. Standart OCR için kapatın.'),
    'hi': ('Smart OCR (प्रायोगिक)',
           'RapidOCR या Tesseract से किसी क्षेत्र का अनुवाद करते समय समर्थित पंक्तियों को संसाधित करने का तरीका इसी डिवाइस पर चुनता है। '
           'Windows पर यह RapidOCR के साथ डायनामिक अनुवाद को भी तेज़ कर सकता है। सामान्य OCR के लिए इसे बंद करें।'),
    'id': ('Smart OCR (eksperimental)',
           'Saat menerjemahkan area dengan RapidOCR atau Tesseract, fitur ini memilih cara memproses baris yang didukung di perangkat ini. '
           'Di Windows, fitur ini juga dapat mempercepat terjemahan dinamis dengan RapidOCR. Nonaktifkan untuk memakai OCR standar.'),
}


def translate_ocr_flags(settings, lang):
    from styled_dialogs import tooltip_text
    for control, catalog in ((settings.ocr_join_paragraphs_checkbox, PARAGRAPH_TEXT),
                             (settings.smart_ocr_checkbox, SMART_OCR_TEXT)):
        caption, hint = catalog.get(lang, catalog['en'])
        control.setText(caption)
        control.setToolTip(tooltip_text(hint))
        control.setAccessibleDescription(hint)


# The compact Dynamic column keeps full explanations in the existing hints.
DYNAMIC_COMPACT = {
    'en': ('Interval:', 'Opacity:', 'Pause when inactive', 'Pause / Stop toolbar'),
    'ru': ('Интервал:', 'Непрозрачность:', 'Пауза, если окно неактивно', 'Кнопки «Пауза» и «Стоп»'),
    'es': ('Intervalo:', 'Opacidad:', 'Pausa si la ventana está inactiva', 'Barra Pausa / Detener'),
    'de': ('Intervall:', 'Deckkraft:', 'Pause bei inaktivem Fenster', 'Pause-/Stopp-Leiste'),
    'fr': ('Intervalle :', 'Opacité :', 'Pause si fenêtre inactive', 'Barre Pause / Arrêt'),
    'zh': ('检测间隔：', '背景不透明度：', '窗口未激活时暂停', '显示暂停/停止工具栏'),
    'pt': ('Intervalo:', 'Opacidade:', 'Pausar com o app inativo', 'Barra Pausar / Parar'),
    'it': ('Intervallo:', 'Opacità:', 'Pausa con l’app inattiva', 'Barra Pausa / Interrompi'),
    'ar': ('الفاصل:', 'عتامة الخلفية:', 'إيقاف مؤقت عند عدم النشاط', 'شريط الإيقاف المؤقت والإيقاف'),
    'tr': ('Aralık:', 'Opaklık:', 'Etkin değilken duraklat', 'Duraklat / Durdur çubuğu'),
    'hi': ('जाँच अंतराल:', 'अपारदर्शिता:', 'ऐप निष्क्रिय हो तो विराम', 'विराम / रोकें टूलबार'),
    'id': ('Interval:', 'Opasitas:', 'Jeda saat aplikasi tidak aktif', 'Bilah Jeda / Hentikan'),
}


def _empty(layout):
    while layout.count():
        layout.takeAt(0)


def _scroll(page, content, name):
    """Only the body scrolls; action buttons keep one predictable position."""
    scroll = QScrollArea(page)
    scroll.setObjectName(name)
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    scroll.setMinimumSize(0, 0)
    scroll.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Ignored)
    content.setObjectName(name + 'Content')
    content.setMinimumWidth(0)
    if content.layout() is not None:
        content.layout().setSizeConstraint(QLayout.SetMinimumSize)
    scroll.setWidget(content)
    scroll.viewport().setAutoFillBackground(False)
    scroll.setStyleSheet('QScrollArea { background:transparent; border:none; } '
                        'QWidget#' + content.objectName() + ' { background:transparent; border:none; }')
    return scroll


def _panel(settings, parent, rows):
    """All categories use the same connected action grid and physical edges."""
    panel = QWidget(parent)
    panel.setObjectName('settingsActionPanel')
    panel.setAttribute(Qt.WA_StyledBackground, True)
    height = 29
    panel.setFixedHeight(len(rows) * height + max(0, len(rows)-1) + 2)
    grid = QGridLayout(panel)
    grid.setContentsMargins(1, 1, 1, 1)
    grid.setHorizontalSpacing(0)
    grid.setVerticalSpacing(1)
    from math import lcm
    columns = lcm(*(len(row) for row in rows))
    for column in range(columns):
        grid.setColumnStretch(column, 1)
    for row, buttons in enumerate(rows):
        for column, button in enumerate(buttons):
            button.setParent(panel)
            button.setFixedHeight(height)
            button.setMinimumWidth(0)
            button.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            grid.addWidget(button, row, column * (columns // len(buttons)),
                           1, columns // len(buttons))
    return panel


def _new_action(settings, key, hint, callback):
    from settings_window import OpticallyCenteredPushButton
    from styled_dialogs import tooltip_text
    lang = settings.parent.current_interface_language
    button = OpticallyCenteredPushButton(section_text(lang, key))
    button.setToolTip(tooltip_text(section_text(lang, hint)))
    button.setAccessibleName(section_text(lang, key))
    button.setAccessibleDescription(section_text(lang, hint))
    button.clicked.connect(callback)
    return button


def _flag(control):
    control.setObjectName('settingsPageCheckbox')
    control.setFixedHeight(SETTINGS_ROW_HEIGHT)
    control.setStyleSheet(SETTINGS_CHECKBOX_STYLE)
    return control


def _form(content):
    grid = QGridLayout(content)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(10)
    grid.setVerticalSpacing(SETTINGS_ROW_GAP)
    grid.setColumnStretch(0, 1)
    return grid


def _fit_dynamic_flag(control, width):
    """Keep long localized labels readable beside the compact options column."""
    original = control.property('dynamicFlagLabel')
    if original is None:
        original = control.text()
        control.setProperty('dynamicFlagLabel', original)
    control.setText(original)
    control.ensurePolished()
    metrics = control.fontMetrics()
    chrome = control.sizeHint().width() - metrics.horizontalAdvance(original)
    available = max(1, width-chrome)
    lines, line = [], ''
    for word in original.split():
        candidate = word if not line else line+' '+word
        if line and metrics.horizontalAdvance(candidate) > available:
            lines.append(line)
            line = word
        else:
            line = candidate
    if line:
        lines.append(line)
    control.setText('\n'.join(lines))
    control.setAccessibleName(original)
    # A fallback font can add padding to sizeHint without needing a taller
    # row. Keep the two columns aligned when the label and indicator fit.
    if len(lines) == 1:
        option = QStyleOptionButton()
        control.initStyleOption(option)
        option.rect = QRect(0, 0, width, SETTINGS_ROW_HEIGHT)
        style = control.style()
        label = style.subElementRect(style.SE_CheckBoxContents, option, control)
        indicator = style.subElementRect(style.SE_CheckBoxIndicator, option, control)
        if (option.rect.contains(indicator) and metrics.height() <= label.height()
                and metrics.horizontalAdvance(control.text()) <= label.width()):
            control.setFixedHeight(SETTINGS_ROW_HEIGHT)
            return
    control.setFixedHeight(max(SETTINGS_ROW_HEIGHT, control.sizeHint().height()+2))


def fit_dynamic_flags(settings):
    # Histories and the hotkey editor temporarily replace and destroy the
    # category pages. Their Python attributes survive until init_ui rebuilds
    # them; a theme change must not measure those deleted Qt controls.
    panel = getattr(settings, 'game_flags_panel', None)
    if panel is None or sip.isdeleted(panel):
        return
    for control in (settings.game_pause_inactive_checkbox, settings.game_manual_output_checkbox,
                    settings.game_toolbar_checkbox, settings.game_remember_template_checkbox):
        _fit_dynamic_flag(control, 294)


def _wrap_mode_pages(settings):
    # Transfer the existing layouts and controls intact: signals and values
    # retain a single owner, including the optional custom-image row.
    page = settings.settings_game_page
    grid = page.layout()
    for control in (settings.game_languages_label, settings.game_language_row, settings.game_language_controls,
                    settings.game_source_combo, settings.game_target_combo,
                    settings.game_swap_button, settings.game_scan_interval_label,
                    settings.game_interval_controls, settings.game_overlay_opacity_label,
                    settings.game_opacity_controls):
        control.setFixedHeight(SETTINGS_ROW_HEIGHT)
    for control in (settings.game_pause_inactive_checkbox, settings.game_show_original_checkbox,
                    settings.game_manual_output_checkbox, settings.game_toolbar_checkbox,
                    settings.game_remember_template_checkbox):
        _flag(control)
    content = QWidget()
    content.setLayout(grid)
    _empty(grid)
    for column in range(3):
        grid.setColumnStretch(column, 0)
        grid.setColumnMinimumWidth(column, 0)
    for row in range(12):
        grid.setRowStretch(row, 0)
        grid.setRowMinimumHeight(row, 0)
    grid.setColumnStretch(0, 1)
    grid.setHorizontalSpacing(18)
    grid.setVerticalSpacing(0)
    # Flags stay together; the whole options form starts at the same top edge
    # in the trailing column, instead of continuing underneath them.
    settings.game_flags_panel = QWidget(content)
    flags = QVBoxLayout(settings.game_flags_panel)
    flags.setContentsMargins(0, 0, 0, 0)
    flags.setSpacing(SETTINGS_ROW_GAP)
    settings.game_flags_panel.setMinimumWidth(294)
    from text_direction import ui_directional_text
    language = settings.parent.current_interface_language
    compact = [ui_directional_text(value, language) for value in
               DYNAMIC_COMPACT.get(language, DYNAMIC_COMPACT['en'])]
    settings.game_scan_interval_label.setText(compact[0])
    settings.game_overlay_opacity_label.setText(compact[1])
    settings.game_pause_inactive_checkbox.setText(compact[2])
    settings.game_toolbar_checkbox.setText(compact[3])
    for checkbox in (settings.game_pause_inactive_checkbox,
            settings.game_manual_output_checkbox, settings.game_toolbar_checkbox,
            settings.game_remember_template_checkbox):
        _fit_dynamic_flag(checkbox, 294)
        flags.addWidget(checkbox)
    grid.addWidget(settings.game_flags_panel, 0, 0, Qt.AlignTop)

    settings.game_options_panel = QWidget(content)
    settings.game_options_panel.setFixedWidth(350)
    options = QVBoxLayout(settings.game_options_panel)
    options.setContentsMargins(0, 0, 0, 0)
    options.setSpacing(SETTINGS_ROW_GAP)
    grid.addWidget(settings.game_options_panel, 0, 1, Qt.AlignTop)
    grid.setRowStretch(1, 1)
    header = settings.game_language_row.layout()
    _empty(header)
    # QBoxLayout mirrors LeftToRight automatically for an RTL parent. Forcing
    # RightToLeft here would mirror this one row twice.
    header.setDirection(QBoxLayout.LeftToRight)
    header.setSpacing(8)
    settings.game_language_row.setFixedHeight(SETTINGS_ROW_HEIGHT)
    settings.game_language_controls.setFixedSize(214, SETTINGS_ROW_HEIGHT)
    settings.game_language_controls.layout().setSpacing(4)
    for combo in (settings.game_source_combo, settings.game_target_combo):
        combo.setFixedWidth(90)
        combo.setIconSize(QSize(18, 18))
    settings.game_swap_button.setFixedSize(26, SETTINGS_ROW_HEIGHT)
    labels = (settings.game_languages_label, settings.game_scan_interval_label,
              settings.game_overlay_opacity_label, settings.game_template_label)
    for label in labels:
        label.setStyleSheet(f'font-size:{SETTINGS_FONT_SIZE}px; margin:0; padding:0;')
        label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        label.setFixedSize(128, SETTINGS_ROW_HEIGHT)
    header.addWidget(settings.game_languages_label)
    header.addWidget(settings.game_language_controls)
    options.addWidget(settings.game_language_row)

    settings.game_numeric_options = QWidget(settings.game_options_panel)
    numbers = QVBoxLayout(settings.game_numeric_options)
    numbers.setContentsMargins(0, 0, 0, 0)
    numbers.setSpacing(SETTINGS_ROW_GAP)
    for label, control in (
            (settings.game_scan_interval_label, settings.game_interval_controls),
            (settings.game_overlay_opacity_label, settings.game_opacity_controls)):
        group = QWidget(settings.game_numeric_options)
        group.setFixedHeight(SETTINGS_ROW_HEIGHT)
        line = QHBoxLayout(group)
        line.setContentsMargins(0, 0, 0, 0)
        line.setSpacing(8)
        label.setBuddy(control)
        line.addWidget(label)
        control.setFixedWidth(214)
        line.addWidget(control)
        numbers.addWidget(group)
    options.addWidget(settings.game_numeric_options)

    settings.game_template_actions = QWidget(settings.game_options_panel)
    settings.game_template_actions.setFixedHeight(SETTINGS_ROW_HEIGHT)
    template_row = QHBoxLayout(settings.game_template_actions)
    template_row.setContentsMargins(0, 0, 0, 0)
    template_row.setSpacing(8)
    settings.game_template_label.show()
    template_row.addWidget(settings.game_template_label)
    template_fields = QWidget(settings.game_template_actions)
    settings.game_template_controls = template_fields
    template_fields.setFixedSize(214, SETTINGS_ROW_HEIGHT)
    fields = QHBoxLayout(template_fields)
    fields.setContentsMargins(0, 0, 0, 0)
    fields.setSpacing(6)
    settings.game_template_combo.setMinimumWidth(0)
    settings.game_template_combo.setMaximumWidth(template_fields.width())
    settings.game_template_combo.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
    fields.addWidget(settings.game_template_combo, 1)
    fields.addWidget(settings.game_delete_template_button)
    template_row.addWidget(template_fields)
    options.addWidget(settings.game_template_actions)
    settings.game_settings_content = content
    settings.game_settings_scroll = _scroll(page, content, 'dynamicSettingsScroll')
    root = QVBoxLayout(page)
    root.setContentsMargins(0, 0, 0, 0)
    root.setSpacing(4)
    root.addWidget(settings.game_settings_scroll, 1)
    settings.game_action_panel = _panel(settings, page,
        ((settings.game_help_button, settings.game_launch_button),))
    root.addWidget(settings.game_action_panel)

    page = settings.settings_assistant_page
    old_root = page.layout()
    old_root.removeWidget(page.menu_buttons)
    old_root.removeWidget(page.custom_image_row)
    content = QWidget()
    content.setLayout(old_root)
    settings.assistant_settings_content = content
    settings.assistant_settings_scroll = _scroll(page, content, 'companionSettingsScroll')
    root = QVBoxLayout(page)
    root.setContentsMargins(0, 0, 0, 0)
    root.setSpacing(4)
    root.addWidget(settings.assistant_settings_scroll, 1)
    settings.assistant_action_panel = QWidget(page)
    settings.assistant_action_panel.setObjectName('assistantMenuFooter')
    settings.assistant_action_panel.setFixedHeight(34)
    settings.assistant_action_panel.setStyleSheet('QWidget#assistantMenuFooter { background:transparent; border:0; }')
    footer = QHBoxLayout(settings.assistant_action_panel)
    footer.setContentsMargins(0, 1, 0, 1)
    footer.setSpacing(8)
    page.gallery_footer_layout = footer
    footer.addStretch(0)
    footer.addWidget(page.custom_image_row, 1)
    page.menu_buttons.setFixedWidth(max(230, page.menu_buttons.fontMetrics().horizontalAdvance(page.menu_buttons.text())+32))
    footer.addWidget(page.menu_buttons)
    footer.addStretch(0)
    root.addWidget(settings.assistant_action_panel)


def translate_navigation(settings, lang):
    """Keep the entry points named after the screens they open."""
    from main import hotkey_language_text
    from radial_text import radial_text
    from selection_options import TEXT
    from styled_dialogs import tooltip_text

    selection = TEXT.get(lang, TEXT['en'])
    hotkeys = hotkey_language_text(lang, 'hotkey_section')
    settings.hotkeys_button.setText(hotkeys)
    settings.hotkeys_button.setAccessibleName(hotkeys)
    for button, label, hint in (
            (settings.radial_settings_button, radial_text(lang, 'title'), radial_text(lang, 'configure')),
            (settings.selection_mode_button, selection[4], selection[5])):
        button.setText(label)
        button.setAccessibleName(label)
        button.setToolTip(tooltip_text(hint))
        button.setAccessibleDescription(hint)


def organize(settings, general_layout, form, updates_layout, dim_row):
    from settings_window import settings_text
    from styled_dialogs import tooltip_text

    lang = settings.parent.current_interface_language
    compact = COMPACT.get(lang, COMPACT['en'])
    _empty(form)
    _empty(updates_layout)
    _empty(dim_row)
    _empty(general_layout)

    # Application preferences and display controls share the same row grid.
    general = settings.settings_general_page
    content = QWidget()
    content.setLayout(form)
    form.setVerticalSpacing(SETTINGS_ROW_GAP)
    for row, control in enumerate((settings.autostart_checkbox,
            settings.start_minimized_checkbox, settings.copy_history_checkbox,
            settings.history_checkbox, settings.button_tooltips_checkbox,
            settings.update_check_on_launch_checkbox)):
        control.setParent(content)
        # The preview sits directly below the font stepper. Captions beside
        # it may use the label column, but never overlap the sample.
        span = 1 if row < 3 else 2 if row < 5 else 3
        form.addWidget(_flag(control), row, 0, 1, span, Qt.AlignLeft)
    for row, label, control in (
            (1, settings.ui_scale_label, settings.ui_scale_control),
            (2, settings.translation_font_label, settings.translation_font_control)):
        label.setParent(content)
        control.setParent(content)
        label.setStyleSheet(f'margin:0; padding:0; font-size:{SETTINGS_FONT_SIZE}px;')
        label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        form.addWidget(label, row, 1)
        form.addWidget(control, row, 2)
    settings.translation_font_preview.setParent(content)
    form.addWidget(settings.translation_font_preview, 3, 2, 2, 1, Qt.AlignVCenter)
    theme_label = getattr(settings, 'theme_label', None)
    theme_combo = getattr(settings, 'theme_combo', None)
    if theme_label is not None and theme_combo is not None:
        theme_label.setParent(content)
        theme_combo.setParent(content)
        theme_label.setStyleSheet(f'margin:0; padding:0; font-size:{SETTINGS_FONT_SIZE}px;')
        theme_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        theme_combo.setFixedSize(180, 28)
        form.addWidget(theme_label, 0, 1)
        form.addWidget(theme_combo, 0, 2)
    form.setRowStretch(6, 1)
    settings.application_settings_content = content
    settings.application_settings_scroll = _scroll(general, content, 'applicationSettingsScroll')
    general_layout.addWidget(settings.application_settings_scroll, 1)

    # Program tools remain directly in this tab. Reuse the original controls
    # and signals, with one grid owning all three rows and their dividers.
    old_panel = settings.settings_action_panel
    from engine_center import text as center_text
    from settings_window import OpticallyCenteredPushButton
    settings.engines_button = OpticallyCenteredPushButton(center_text(lang, 'title'), general)
    settings.engines_button.setAccessibleName(center_text(lang, 'title'))
    settings.engines_button.setToolTip(tooltip_text(center_text(lang, 'intro')))
    settings.engines_button.clicked.connect(lambda _checked=False: settings.show_ocr_language_manager())
    settings.radial_settings_button = OpticallyCenteredPushButton(parent=general)
    settings.radial_settings_button.setObjectName('settingsRadialButton')
    settings.radial_settings_button.clicked.connect(settings._show_radial_options)
    settings.application_action_panel = _panel(settings, general, (
        (settings.engines_button, settings.hotkeys_button, settings.radial_settings_button),
        (settings.import_settings_btn, settings.export_settings_btn, settings.clear_cache_btn),
        (settings.update_btn, settings.create_bug_report_btn, settings.reset_btn)))
    settings.settings_action_panel = settings.application_action_panel
    general_layout.addWidget(settings.application_action_panel)
    old_panel.hide()
    old_panel.deleteLater()
    settings.settings_transfer_panel.hide()

    # Translation owns result behaviour; OCR no longer competes for its rows.
    page = settings.settings_updates_page
    content = QWidget()
    grid = _form(content)
    settings.translation_settings_grid = grid
    for row, label, control in (
            (0, settings.translator_engine_label, settings.translator_combo),
            (1, settings.result_window_label, settings.result_window_control)):
        label.setParent(content)
        control.setParent(content)
        label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        label.setStyleSheet(f'margin:0; padding:0; font-size:{SETTINGS_FONT_SIZE}px;')
        control.setFixedSize(180, 28)
        grid.addWidget(label, row, 1)
        grid.addWidget(control, row, 2)
    settings.restore_clipboard_checkbox.setText(compact[0])
    settings.close_result_on_outside_click_checkbox = AlignedCheckBox(compact[1], content)
    close_flag = settings.close_result_on_outside_click_checkbox
    close_flag.setChecked(settings.parent.config.get('close_result_window_on_outside_click', True) is True)
    close_flag.setToolTip(tooltip_text(settings_text(lang, 'close_result_window_on_outside_click_tooltip')))
    close_flag.toggled.connect(lambda checked: settings.auto_save_setting(
        'close_result_window_on_outside_click', bool(checked)))
    for row, control in enumerate((settings.copy_translated_checkbox,
            settings.replace_select_all_checkbox, settings.restore_clipboard_checkbox)):
        control.setParent(content)
        grid.addWidget(_flag(control), row, 0, Qt.AlignLeft)
    grid.addWidget(_flag(close_flag), 4, 0, 1, 3, Qt.AlignLeft)
    settings.auto_translate_checkbox = auto = AlignedCheckBox(settings_text(lang, 'auto_translate_enabled'), content)
    auto.setToolTip(tooltip_text(settings_text(lang, 'auto_translate_hint')))
    auto.setAccessibleDescription(settings_text(lang, 'auto_translate_hint'))
    auto.setChecked(settings.parent.config.get('auto_translate_enabled') is True)
    def set_delay_enabled(enabled):
        settings.auto_translate_delay_label.setEnabled(enabled)
        settings.auto_translate_delay_controls.setEnabled(enabled)
    set_delay_enabled(auto.isChecked())
    def save_auto_translate(enabled):
        settings.auto_save_setting('auto_translate_enabled', enabled)
        # A failed save rolls the checkbox back with signals blocked.
        set_delay_enabled(auto.isChecked())

    auto.toggled.connect(save_auto_translate)
    grid.addWidget(_flag(auto), 3, 0, Qt.AlignLeft)
    from capture_memory_settings import make_control, text as memory_text
    settings.capture_memory_label = AlignedLabel(memory_text(lang, 'label'), content)
    settings.capture_memory_label.setFixedHeight(SETTINGS_ROW_HEIGHT)
    settings.capture_memory_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    settings.capture_memory_label.setStyleSheet(f'font-size:{SETTINGS_FONT_SIZE}px; margin:0; padding:0;')
    settings.capture_memory_modes = make_control(settings, content)
    settings.capture_memory_modes.setFixedSize(180, 28)
    settings.capture_memory_label.setBuddy(settings.capture_memory_modes)
    settings.capture_memory_label.setToolTip(tooltip_text(memory_text(lang, 'hint')))
    grid.addWidget(settings.capture_memory_label, 2, 1)
    grid.addWidget(settings.capture_memory_modes, 2, 2)
    for control in (settings.auto_translate_delay_label, settings.auto_translate_delay_controls):
        control.setParent(content)
    settings.auto_translate_delay_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    settings.auto_translate_delay_label.setStyleSheet(f'margin:0; padding:0; font-size:{SETTINGS_FONT_SIZE}px;')
    settings.auto_translate_delay_controls.setFixedSize(180, 28)
    grid.addWidget(settings.auto_translate_delay_label, 3, 1)
    grid.addWidget(settings.auto_translate_delay_controls, 3, 2)
    settings.provider_routing_note = QLabel(content)
    settings.provider_routing_note.setObjectName('assistantNote')
    settings.provider_routing_note.setFixedHeight(28)
    settings.provider_routing_note.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    def open_image_api(_link):
        from api_providers import VISION_ENGINES
        from provider_settings import show_provider_settings
        show_provider_settings(settings, VISION_ENGINES.get(settings.parent.config.get('ocr_engine')))
    settings.provider_routing_note.linkActivated.connect(open_image_api)
    grid.addWidget(settings.provider_routing_note, 5, 0, 1, 3)
    grid.setRowStretch(6, 1)
    settings.translation_settings_content = content
    settings.translation_settings_scroll = _scroll(page, content, 'translationSettingsScroll')
    updates_layout.setSpacing(4)
    updates_layout.addWidget(settings.translation_settings_scroll, 1)
    # One entry point belongs to Application. These aliases keep existing
    # guide/task integrations bound to that same widget, not duplicate routes.
    settings.translation_offline_button = settings.engines_button
    settings.translation_api_button = settings.engines_button
    settings.selection_mode_button = OpticallyCenteredPushButton(parent=page)
    settings.selection_mode_button.setObjectName('settingsSelectionModeButton')
    settings.selection_mode_button.clicked.connect(settings._show_selection_mode_options)
    translate_navigation(settings, lang)
    settings.translation_action_panel = _panel(settings, page, (
        (settings.selection_mode_button, settings.copy_history_btn, settings.translation_history_btn),))
    updates_layout.addWidget(settings.translation_action_panel)

    # OCR has its own complete form and package/API routes.
    settings.settings_ocr_page = QWidget(settings)
    settings.settings_ocr_page.setObjectName('settingsOcrPage')
    root = QVBoxLayout(settings.settings_ocr_page)
    root.setContentsMargins(0, 0, 0, 0)
    root.setSpacing(4)
    content = QWidget()
    grid = _form(content)
    settings.ocr_settings_grid = grid
    settings.ocr_engine_label.setParent(content)
    settings.ocr_engine_label.setText('OCR:')
    settings.ocr_engine_label.setToolTip(section_text(lang, 'recognition').rstrip(':： '))
    settings.ocr_engine_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    settings.ocr_engine_label.setStyleSheet(f'margin:0; padding:0; font-size:{SETTINGS_FONT_SIZE}px;')
    settings.ocr_engine_combo.setParent(content)
    settings.ocr_engine_combo.setFixedSize(180, 28)
    grid.addWidget(settings.ocr_engine_label, 0, 1)
    grid.addWidget(settings.ocr_engine_combo, 0, 2)
    settings.ocr_join_paragraphs_checkbox = AlignedCheckBox(content)
    settings.smart_ocr_checkbox = AlignedCheckBox(content)
    translate_ocr_flags(settings, lang)
    for control, key, default in (
            (settings.ocr_join_paragraphs_checkbox, 'ocr_join_paragraphs', True),
            (settings.smart_ocr_checkbox, 'smart_ocr_enabled', False)):
        control.setChecked(settings.parent.config.get(key, default) is True)
        control.toggled.connect(lambda checked, key=key: settings.auto_save_setting(key, checked))
    for row, control in enumerate((settings.ocr_join_paragraphs_checkbox, settings.smart_ocr_checkbox,
                                   settings.keep_visible_checkbox, settings.freeze_screen_checkbox)):
        control.setParent(content)
        grid.addWidget(_flag(control), row, 0, 1, 1 if row == 0 else 3, Qt.AlignLeft)
    settings.dim_screen_during_ocr_checkbox.setParent(content)
    grid.addWidget(_flag(settings.dim_screen_during_ocr_checkbox), 4, 0, Qt.AlignLeft)
    dim_controls = QWidget(content)
    settings.ocr_dimming_options = dim_controls
    dim_controls.setFixedHeight(28)
    dim_layout = QHBoxLayout(dim_controls)
    dim_layout.setContentsMargins(0, 0, 0, 0)
    dim_layout.setSpacing(grid.horizontalSpacing())
    dim_layout.addStretch(1)
    settings.ocr_dim_strength_label = AlignedLabel(section_text(lang, 'dim_strength'), dim_controls)
    settings.ocr_dim_strength_label.setStyleSheet(f'font-size:{SETTINGS_FONT_SIZE}px; margin:0; padding:0;')
    settings.ocr_dim_strength_label.setBuddy(settings.ocr_dim_strength_control)
    settings.ocr_dim_strength_label.setToolTip(settings.ocr_dim_strength_control.toolTip())
    dim_layout.addWidget(settings.ocr_dim_strength_label)
    dim_layout.addWidget(settings.ocr_dim_strength_control)
    dim_controls.setEnabled(settings.dim_screen_during_ocr_checkbox.isChecked())
    grid.addWidget(dim_controls, 4, 1, 1, 2)
    settings.copy_notification_checkbox.setParent(content)
    grid.addWidget(_flag(settings.copy_notification_checkbox), 5, 0, 1, 3, Qt.AlignLeft)
    grid.setRowStretch(6, 1)
    settings.ocr_settings_content = content
    settings.ocr_settings_scroll = _scroll(settings.settings_ocr_page, content, 'ocrSettingsScroll')
    root.addWidget(settings.ocr_settings_scroll, 1)
    settings.ocr_languages_btn.hide()
    settings.ocr_languages_btn = settings.engines_button
    settings.ocr_api_button = settings.engines_button
    settings._apply_language_package_task_status()
    settings.ocr_action_panel = QWidget(settings.settings_ocr_page)
    settings.ocr_action_panel.hide()
    settings.settings_pages.addWidget(settings.settings_ocr_page)
    assert settings.settings_pages.indexOf(settings.settings_ocr_page) == PAGE_OCR
    settings.settings_ocr_page.hide()
    _wrap_mode_pages(settings)
    from provider_settings import refresh_provider_routing
    refresh_provider_routing(settings)


def reveal(settings, widget):
    """Guide links follow their control after category or secondary-page moves."""
    for page, name in ((0, 'application_settings_scroll'), (1, 'translation_settings_scroll'),
                       (4, 'ocr_settings_scroll'), (2, 'game_settings_scroll'),
                       (3, 'assistant_settings_scroll')):
        scroll = getattr(settings, name, None)
        if scroll is not None and scroll.widget().isAncestorOf(widget):
            settings._set_settings_page(page)
            scroll.ensureWidgetVisible(widget)
            return
