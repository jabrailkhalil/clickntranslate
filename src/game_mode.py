"""Dynamic OCR translation for one or more user-selected screen regions.

The mode uses Click'n'Translate's OCR and translation engines. It skips visually
unchanged frames, ignores small OCR jitter, pauses outside the bound app, and
paints translations over the source location instead of a separate result UI.
"""

from __future__ import annotations

from theme_presets import SOFT_WHITE, chrome_tokens, is_dark_theme
import ctypes
import difflib
from functools import partial
from copy import deepcopy
import logging
import os
import re
import sys
import threading
import time
import unicodedata
import weakref

from button_styles import button_qss
from live_translation import LiveTextState, live_frame_changed
from assistant_motion import notify_current_activity

from PyQt5 import QtCore, QtGui, QtWidgets, sip

import platform_support
from settings_window import LanguageSwapButton
from ui_scaling import ScaledIconToolButton

try:
    from ctypes import wintypes
except ImportError:  # pragma: no cover - only relevant on non-Windows Python builds
    wintypes = None


GAME_TEXT = {
    "en": {
        "title": "Dynamic translation",
        "select": "Select one or more areas whose text should be replaced",
        "select_hint": "Drag to move · × to remove · Enter to start",
        "start": "Start",
        "stop": "Stop",
        "undo": "Undo",
        "undo_hint": "Remove the last selected area",
        "cancel_selection": "Cancel area selection",
        "selected_count": "Selected: {count}",
        "waiting": "Waiting for new text…",
        "scanning": "Reading the selected area…",
        "translating": "Translating…",
        "paused": "Paused while the target app is inactive",
        "paused_manual": "Paused manually",
        "no_text": "No readable text yet",
        "pause": "Pause",
        "resume": "Resume",
        "reselect": "Select another area",
        "close": "Stop dynamic translation",
        "capture_error": "The selected area cannot be captured",
        "ocr_error": "OCR is unavailable for this mode",
        "translation_error": "Translation failed; the mode will retry",
        "wayland_error": "Continuous capture is unavailable through the Wayland screenshot portal. Use an X11 session.",
    },
    "ru": {
        "title": "Динамический перевод",
        "select": "Выделите одну или несколько областей для замены текста",
        "select_hint": "Перетаскивайте области · × — удалить · Enter — запустить",
        "start": "Запустить",
        "stop": "Стоп",
        "undo": "Отменить",
        "undo_hint": "Убрать последнюю выбранную область",
        "cancel_selection": "Отменить выбор областей",
        "selected_count": "Выбрано: {count}",
        "waiting": "Жду новый текст…",
        "scanning": "Читаю выбранную область…",
        "translating": "Перевожу…",
        "paused": "Пауза: целевое окно неактивно",
        "paused_manual": "Пауза включена вручную",
        "no_text": "Читаемого текста пока нет",
        "pause": "Пауза",
        "resume": "Продолжить",
        "reselect": "Выбрать другую область",
        "close": "Остановить динамический перевод",
        "capture_error": "Не удалось захватить выбранную область",
        "ocr_error": "OCR недоступен для динамического режима",
        "translation_error": "Ошибка перевода — режим повторит попытку",
        "wayland_error": "Динамический захват через портал Wayland недоступен. Используйте сеанс X11.",
    },
    "es": {
        "title": "Traducción dinámica",
        "select": "Selecciona una o varias áreas cuyo texto se reemplazará",
        "select_hint": "Arrastra para mover · × para eliminar · Enter para iniciar",
        "start": "Iniciar",
        "stop": "Detener",
        "undo": "Deshacer",
        "undo_hint": "Eliminar la última área seleccionada",
        "cancel_selection": "Cancelar la selección de áreas",
        "selected_count": "Seleccionadas: {count}",
        "waiting": "Esperando texto nuevo…",
        "scanning": "Leyendo el área seleccionada…",
        "translating": "Traduciendo…",
        "paused": "En pausa mientras la aplicación vinculada está inactiva",
        "paused_manual": "Pausado manualmente",
        "no_text": "Aún no hay texto legible",
        "pause": "Pausa",
        "resume": "Continuar",
        "reselect": "Elegir otra área",
        "close": "Detener traducción dinámica",
        "capture_error": "No se puede capturar el área seleccionada",
        "ocr_error": "OCR no está disponible para este modo",
        "translation_error": "Error de traducción; se reintentará",
        "wayland_error": "La captura continua no está disponible mediante el portal Wayland. Usa una sesión X11.",
    },
    "de": {
        "title": "Dynamische Übersetzung",
        "select": "Einen oder mehrere Bereiche zum Ersetzen des Textes auswählen",
        "select_hint": "Ziehen zum Verschieben · × zum Entfernen · Enter zum Starten",
        "start": "Start",
        "stop": "Beenden",
        "undo": "Rückgängig",
        "undo_hint": "Den zuletzt ausgewählten Bereich entfernen",
        "cancel_selection": "Bereichsauswahl abbrechen",
        "selected_count": "Ausgewählt: {count}",
        "waiting": "Warte auf neuen Text…",
        "scanning": "Ausgewählter Bereich wird gelesen…",
        "translating": "Übersetze…",
        "paused": "Pausiert, solange die Ziel-App inaktiv ist",
        "paused_manual": "Manuell pausiert",
        "no_text": "Noch kein lesbarer Text",
        "pause": "Pause",
        "resume": "Fortsetzen",
        "reselect": "Anderen Bereich wählen",
        "close": "Dynamische Übersetzung beenden",
        "capture_error": "Der ausgewählte Bereich kann nicht erfasst werden",
        "ocr_error": "OCR ist für diesen Modus nicht verfügbar",
        "translation_error": "Übersetzung fehlgeschlagen; neuer Versuch folgt",
        "wayland_error": "Daueraufnahme ist über das Wayland-Portal nicht verfügbar. Nutze eine X11-Sitzung.",
    },
    "fr": {
        "title": "Traduction dynamique",
        "select": "Sélectionnez une ou plusieurs zones dont le texte doit être remplacé",
        "select_hint": "Glissez pour déplacer · × pour supprimer · Entrée pour démarrer",
        "start": "Démarrer",
        "stop": "Arrêter",
        "undo": "Annuler",
        "undo_hint": "Retirer la dernière zone sélectionnée",
        "cancel_selection": "Annuler la sélection des zones",
        "selected_count": "Sélectionnées : {count}",
        "waiting": "En attente d’un nouveau texte…",
        "scanning": "Lecture de la zone sélectionnée…",
        "translating": "Traduction…",
        "paused": "En pause tant que l’application liée est inactive",
        "paused_manual": "Mis en pause manuellement",
        "no_text": "Aucun texte lisible pour l’instant",
        "pause": "Pause",
        "resume": "Reprendre",
        "reselect": "Choisir une autre zone",
        "close": "Arrêter la traduction dynamique",
        "capture_error": "Impossible de capturer la zone sélectionnée",
        "ocr_error": "L’OCR est indisponible pour ce mode",
        "translation_error": "Échec de la traduction ; nouvelle tentative à venir",
        "wayland_error": "La capture continue n’est pas disponible via le portail Wayland. Utilisez une session X11.",
    },
    "zh": {
        "title": "动态翻译",
        "select": "选择一个或多个需要替换文字的区域",
        "select_hint": "拖动以移动 · × 删除 · Enter 开始",
        "start": "开始",
        "stop": "停止",
        "undo": "撤销",
        "undo_hint": "移除最后选择的区域",
        "cancel_selection": "取消区域选择",
        "selected_count": "已选择：{count}",
        "waiting": "等待新文字…",
        "scanning": "正在读取所选区域…",
        "translating": "正在翻译…",
        "paused": "绑定应用未激活，已暂停",
        "paused_manual": "已手动暂停",
        "no_text": "暂未发现可读文字",
        "pause": "暂停",
        "resume": "继续",
        "reselect": "重新选择区域",
        "close": "停止动态翻译",
        "capture_error": "无法捕获所选区域",
        "ocr_error": "此模式下 OCR 不可用",
        "translation_error": "翻译失败，稍后将重试",
        "wayland_error": "Wayland 截图门户不支持连续捕获。请使用 X11 会话。",
    },

    'pt': {'title': 'Tradução dinâmica',
     'select': 'Selecione uma ou mais áreas cujo texto deve ser substituído',
     'select_hint': 'Arraste para mover · × para remover · Enter para começar',
     'start': 'Iniciar',
     'stop': 'Parar',
     'undo': 'Desfazer',
     'undo_hint': 'Remova a última área selecionada',
     'cancel_selection': 'Cancelar seleção de área',
     'selected_count': 'Selecionado: {count}',
     'waiting': 'Aguardando novo texto…',
     'scanning': 'Lendo a área selecionada…',
     'translating': 'Traduzindo…',
     'paused': 'Pausado enquanto o aplicativo de destino está inativo',
     'paused_manual': 'Pausado manualmente',
     'no_text': 'Ainda não há texto legível',
     'pause': 'Pausa',
     'resume': 'Continuar',
     'reselect': 'Selecione outra área',
     'close': 'Pare a tradução dinâmica',
     'capture_error': 'A área selecionada não pode ser capturada',
     'ocr_error': 'OCR não está disponível para este modo',
     'translation_error': 'A tradução falhou; o modo tentará novamente',
     'wayland_error': 'A captura contínua não está disponível no portal de capturas de tela do '
                      'Wayland. Use uma sessão X11.'},
    'it': {'title': 'Traduzione dinamica',
     'select': 'Seleziona una o più aree di cui sostituire il testo',
     'select_hint': 'Trascina per spostare · × per rimuovere · Invio per iniziare',
     'start': 'Avvia',
     'stop': 'Interrompi',
     'undo': 'Annulla',
     'undo_hint': "Rimuove l'ultima area selezionata",
     'cancel_selection': "Annulla la selezione dell'area",
     'selected_count': 'Selezionato: {count}',
     'waiting': 'In attesa del nuovo testo...',
     'scanning': "Lettura dell'area selezionata…",
     'translating': 'Traduzione…',
     'paused': "In pausa mentre l'app di destinazione è inattiva",
     'paused_manual': 'In pausa manualmente',
     'no_text': 'Nessun testo ancora leggibile',
     'pause': 'Pausa',
     'resume': 'Riprendi',
     'reselect': "Seleziona un'altra zona",
     'close': 'Arresta la traduzione dinamica',
     'capture_error': "L'area selezionata non può essere catturata",
     'ocr_error': "L'OCR non è disponibile per questa modalità",
     'translation_error': 'Traduzione fallita; la modalità riproverà',
     'wayland_error': "L'acquisizione continua non è disponibile tramite il portale screenshot di "
                      'Wayland. Utilizza una sessione X11.'},

    'ar': {'title': 'الترجمة المستمرة',
     'select': 'حدد منطقة أو أكثر لاستبدال النص فيها',
     'select_hint': 'اسحب للنقل · × للحذف · Enter للبدء',
     'start': 'ابدأ',
     'stop': 'إيقاف',
     'undo': 'تراجع',
     'undo_hint': 'حذف آخر منطقة محددة',
     'cancel_selection': 'إلغاء تحديد المناطق',
     'selected_count': 'المناطق المحددة: {count}',
     'waiting': 'بانتظار نص جديد…',
     'scanning': 'جارٍ قراءة المنطقة المحددة…',
     'translating': 'جارٍ الترجمة…',
     'paused': 'متوقفة مؤقتًا لأن التطبيق المستهدف غير نشط',
     'paused_manual': 'متوقفة مؤقتًا يدويًا',
     'no_text': 'لم يظهر نص مقروء بعد',
     'pause': 'إيقاف مؤقت',
     'resume': 'استئناف',
     'reselect': 'تحديد منطقة أخرى',
     'close': 'إيقاف الترجمة المستمرة',
     'capture_error': 'تعذر التقاط المنطقة المحددة',
     'ocr_error': 'التعرف على النص غير متاح لهذا الوضع',
     'translation_error': 'فشلت الترجمة؛ ستتم إعادة المحاولة',
     'wayland_error': 'الالتقاط المستمر غير متاح عبر بوابة لقطات الشاشة في Wayland. استخدم جلسة X11.'},

    'tr': {'title': 'Dinamik çeviri',
     'select': 'Metni değiştirilecek bir veya daha fazla alan seçin',
     'select_hint': 'Taşımak için sürükleyin · × kaldırır · Enter başlatır',
     'start': 'Başlat',
     'stop': 'Durdur',
     'undo': 'Geri al',
     'undo_hint': 'Son seçilen alanı kaldır',
     'cancel_selection': 'Alan seçimini iptal et',
     'selected_count': 'Seçilen: {count}',
     'waiting': 'Yeni metin bekleniyor…',
     'scanning': 'Seçili alan okunuyor…',
     'translating': 'Çevriliyor…',
     'paused': 'Hedef uygulama etkin olmadığı için duraklatıldı',
     'paused_manual': 'Elle duraklatıldı',
     'no_text': 'Henüz okunabilir metin yok',
     'pause': 'Duraklat',
     'resume': 'Sürdür',
     'reselect': 'Başka alan seç',
     'close': 'Dinamik çeviriyi durdur',
     'capture_error': 'Seçili alan yakalanamıyor',
     'ocr_error': 'Bu mod için OCR kullanılamıyor',
     'translation_error': 'Çeviri başarısız; mod yeniden deneyecek',
     'wayland_error': 'Wayland ekran görüntüsü portalıyla sürekli yakalama kullanılamaz. X11 oturumu '
                      'kullanın.'},
    'hi': {'title': 'गतिशील अनुवाद',
     'select': 'एक या अधिक क्षेत्र चुनें जिनका टेक्स्ट बदलना है',
     'select_hint': 'खिसकाने को खींचें · × से हटाएँ · Enter से शुरू करें',
     'start': 'शुरू करें',
     'stop': 'रोकें',
     'undo': 'पूर्ववत करें',
     'undo_hint': 'आखिरी चुना क्षेत्र हटाएँ',
     'cancel_selection': 'क्षेत्र चयन रद्द करें',
     'selected_count': 'चुने गए: {count}',
     'waiting': 'नए टेक्स्ट की प्रतीक्षा…',
     'scanning': 'चुना क्षेत्र पढ़ा जा रहा है…',
     'translating': 'अनुवाद हो रहा है…',
     'paused': 'लक्ष्य ऐप निष्क्रिय होने से रुका है',
     'paused_manual': 'मैन्युअल रूप से रोका गया',
     'no_text': 'अभी पढ़ने योग्य टेक्स्ट नहीं है',
     'pause': 'विराम दें',
     'resume': 'जारी रखें',
     'reselect': 'दूसरा क्षेत्र चुनें',
     'close': 'गतिशील अनुवाद रोकें',
     'capture_error': 'चुना क्षेत्र कैप्चर नहीं हो सकता',
     'ocr_error': 'इस मोड में OCR उपलब्ध नहीं है',
     'translation_error': 'अनुवाद विफल; मोड फिर कोशिश करेगा',
     'wayland_error': 'Wayland स्क्रीनशॉट पोर्टल से लगातार कैप्चर उपलब्ध नहीं है। X11 सत्र इस्तेमाल '
                      'करें।'},
    'id': {'title': 'Terjemahan dinamis',
     'select': 'Pilih satu atau beberapa area yang teksnya akan diganti',
     'select_hint': 'Seret untuk memindahkan · × hapus · Enter mulai',
     'start': 'Mulai',
     'stop': 'Hentikan',
     'undo': 'Urungkan',
     'undo_hint': 'Hapus area pilihan terakhir',
     'cancel_selection': 'Batalkan pemilihan area',
     'selected_count': 'Dipilih: {count}',
     'waiting': 'Menunggu teks baru…',
     'scanning': 'Membaca area pilihan…',
     'translating': 'Menerjemahkan…',
     'paused': 'Dijeda saat aplikasi tujuan tidak aktif',
     'paused_manual': 'Dijeda secara manual',
     'no_text': 'Belum ada teks terbaca',
     'pause': 'Jeda',
     'resume': 'Lanjutkan',
     'reselect': 'Pilih area lain',
     'close': 'Hentikan terjemahan dinamis',
     'capture_error': 'Area pilihan tidak dapat ditangkap',
     'ocr_error': 'OCR tidak tersedia untuk mode ini',
     'translation_error': 'Terjemahan gagal; mode akan mencoba lagi',
     'wayland_error': 'Tangkapan berkelanjutan tidak tersedia melalui portal tangkapan layar Wayland. '
                      'Gunakan sesi X11.'},
}


def game_text(language, key):
    texts = GAME_TEXT.get(str(language or "en"), GAME_TEXT["en"])
    return texts.get(key, GAME_TEXT["en"].get(key, key))


def normalize_game_ocr_text(text, *, join_paragraphs=False):
    """Normalize OCR spacing while retaining optional paragraph boundaries."""
    if join_paragraphs:
        from ocr_paragraphs import merge_text_lines
        return merge_text_lines(text)
    lines = [re.sub(r"\s+", " ", line).strip() for line in str(text or "").splitlines()]
    return "\n".join(line for line in lines if line).strip()


def _is_readable_game_text(text):
    # A single CJK ideograph or syllable can be a complete word. Retain the
    # existing minimum for Latin glyphs, digits and punctuation/noise.
    return len(text) >= 2 or (
        len(text) == 1
        and unicodedata.category(text) == 'Lo'
        and unicodedata.east_asian_width(text) in {'W', 'F'}
    )


def _caption_numbers(text):
    return re.findall(r'([+\-\u2212]?)\s*(\d+(?:[.,\u066b\u066c]\d+)*)', text)


def game_texts_are_similar(left, right, threshold=0.90):
    left = normalize_game_ocr_text(left).casefold()
    right = normalize_game_ocr_text(right).casefold()
    if not left or not right:
        return False
    if left == right:
        return True
    # A short vowel substitution can change the word even in a long
    # caption. Keep the usual jitter tolerance for a missing mark.
    if re.search(r'[\u064e-\u0650\u0652]', left):
        first = unicodedata.normalize("NFC", left)
        second = unicodedata.normalize("NFC", right)
        if first == second:
            return True
        # Match the underlying letters even if OCR dropped punctuation or
        # another mark. NFC may put shadda before sukun or after a vowel.
        units = r'(\w)\u0651?([\u064e-\u0650\u0652]?)'
        for a, b in zip(re.finditer(units, first), re.finditer(units, second)):
            if a[1] != b[1]:
                break
            if a[2] and b[2] and a[2] != b[2]:
                return False
    # A counter, price or signed value can change only one glyph while the
    # surrounding dialogue remains almost identical.
    if _caption_numbers(left) != _caption_numbers(right):
        return False
    return difflib.SequenceMatcher(None, left, right).ratio() >= float(threshold)


def game_frame_fingerprint(image, width=96, height=48):
    """Retain small text changes that a 24x12 point sample could miss."""
    if image is None or image.isNull():
        return ()
    sample = image.scaled(
        width,
        height,
        QtCore.Qt.IgnoreAspectRatio,
        QtCore.Qt.SmoothTransformation,
    ).convertToFormat(QtGui.QImage.Format_Grayscale8)
    if sample.isNull():
        return ()
    pixels = sample.constBits().asstring(sample.byteCount())
    stride = sample.bytesPerLine()
    if stride == width:
        return pixels
    return b''.join(pixels[y * stride:y * stride + width] for y in range(height))


_FRAME_SAME, _FRAME_DETAIL, _FRAME_CHANGED = range(3)


def _region_change(previous, current, threshold=4.0):
    if not previous or not current or len(previous) != len(current):
        return _FRAME_CHANGED
    if previous == current:
        return _FRAME_CHANGED if 0.0 >= float(threshold) else _FRAME_SAME
    # A moved accent can fall well below the mean and the 0.5% area test.
    # Work on the existing packed thumbnail only. Skip unchanged rows, and
    # retain the old area/mean rule for arbitrary sample sizes.
    region = len(current) == 96 * 48 and isinstance(current, bytes) and isinstance(previous, bytes)
    width = 96 if region else len(current)
    required = max(3, round(len(current) * 0.005))
    total = strong = ink_delta = 0
    top, bottom = len(current), -1
    left, right = width, -1
    brightest = darkest = 0
    bright_x = bright_y = dark_x = dark_y = 0
    for start in range(0, len(current), width):
        old = previous[start:start + width]
        new = current[start:start + width]
        if old == new:
            continue
        for x, (a, b) in enumerate(zip(old, new)):
            difference = abs(a - b)
            total += difference
            if difference >= 16:
                strong += 1
                if strong >= required:
                    return _FRAME_CHANGED
                ink_delta += b - a
                if start < top:
                    top = start
                bottom = start
                if x < left:
                    left = x
                if x > right:
                    right = x
                if b - a > brightest:
                    brightest = b - a
                    bright_x, bright_y = x, start
                if a - b > darkest:
                    darkest = a - b
                    dark_x, dark_y = x, start
    # A stroke moving up or down leaves both a light and a dark trace
    # in a narrow band. A blinking caret, a few specks or a slight fade
    # are not sufficient evidence for another (possibly paid) OCR request.
    if total / len(current) >= float(threshold):
        return _FRAME_CHANGED
    if region and strong >= 4 and right - left < 8 and min(brightest, darkest) >= 24:
        dy = abs(bright_y - dark_y) // width
        if dy >= 3 and dy > abs(bright_x - dark_x):
            return _FRAME_DETAIL
        # A fatha and a damma can both be above a letter. Look for an
        # increase/decrease in ink in the same tiny patch. A rigid nudge
        # usually moves as much ink out as it moves in.
        if right - left < 5 and bottom - top < 7 * width and abs(ink_delta) >= 160:
            return _FRAME_DETAIL
    return _FRAME_SAME


def _smart_live_size(width, height):
    """Admit a wider status row only when it is also very short."""
    return (0 < height <= 170 and 0 < width <= 800) or (0 < height <= 48 and 800 < width <= 1200)


def _smart_live_enabled():
    if sys.platform != 'win32':
        return False
    from ocr import _smart_ocr_enabled
    from smart_ocr_config import enabled
    return _smart_ocr_enabled() and enabled(os.environ.get('CLICKNTRANSLATE_SMART_LIVE_OCR') == '1')


def _local_caption_sample(image):
    # A single digit can vanish entirely from the ordinary 96x48 thumbnail.
    # Limit storage to 96 KiB and never pass the thumbnail to recognition.
    w, h = min(512, image.width()), min(192, image.height())
    return (w, h, game_frame_fingerprint(image, w, h))


def _local_edit(before, after, *, ignore_caret=False):
    if (not before or not after or before[:2] != after[:2] or before[2] == after[2]
            or len(before[2]) != before[0] * before[1] or len(after[2]) != len(before[2])):
        return False
    from PIL import Image, ImageChops
    old = Image.frombytes('L', before[:2], before[2])
    new = Image.frombytes('L', after[:2], after[2])
    # Ignore tiny intensity noise and distant, scattered animation.
    changed = ImageChops.difference(old, new).point([0] * 24 + [255] * 232)
    bounds = changed.getbbox()
    if not bounds:
        return False
    x, y, right, bottom = bounds
    width, height = right - x, bottom - y
    if width > 64 or height > 64:
        return False
    count = changed.crop(bounds).histogram()[255]
    # One narrow, solid bar often blinks beside an unchanged line. A dot
    # or a displaced accent has a different extent or separated strokes.
    if ignore_caret and width <= 3 and height >= 6 and count == width * height:
        # A seven-segment digit can also gain one upright stroke. Preserve
        # connected strokes even before the first counter has been read.
        pad = max(3, height // 3)
        nearby = (max(0, x - pad), max(0, y - pad),
                  min(old.width, right + pad), min(old.height, bottom + pad))
        for plane in (old, new):
            low, high = plane.crop(nearby).getextrema()
            if high - low < 24:
                return False
    return count >= 3


def game_frames_are_different(previous, current, threshold=4.0):
    return _region_change(previous, current, threshold) != _FRAME_SAME


def _foreground_window():
    if platform_support.IS_MAC:
        from macos_desktop import foreground_window_number
        return foreground_window_number()
    if not platform_support.IS_WINDOWS:
        return 0
    try:
        return int(ctypes.windll.user32.GetForegroundWindow() or 0)
    except Exception:
        return 0


def _window_at_point(point):
    """Resolve the selected source after the selection surface has closed."""
    if not platform_support.IS_WINDOWS:
        return 0
    try:
        api = ctypes.WinDLL('user32', use_last_error=True)
        api.WindowFromPoint.argtypes = [wintypes.POINT]
        api.WindowFromPoint.restype = wintypes.HWND
        api.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
        api.GetAncestor.restype = wintypes.HWND
        handle = api.WindowFromPoint(wintypes.POINT(point.x(), point.y()))
        root = api.GetAncestor(handle, 2) if handle else 0  # GA_ROOT
        if not root or _window_belongs_to_this_process(root):
            return 0
        return int(root)
    except Exception:
        logging.getLogger('clickntranslate.game').exception('Unable to resolve selected source window')
        return 0


def _window_rect(handle):
    if platform_support.IS_MAC and handle:
        from macos_desktop import window_info
        bounds = window_info(handle).get('kCGWindowBounds', {})
        return QtCore.QRect(*(round(bounds.get(key, 0)) for key in ('X', 'Y', 'Width', 'Height')))
    if not platform_support.IS_WINDOWS or not handle:
        return QtCore.QRect()
    try:
        if wintypes is None:
            return QtCore.QRect()
        rect = wintypes.RECT()
        if not ctypes.windll.user32.GetWindowRect(int(handle), ctypes.byref(rect)):
            return QtCore.QRect()
        return QtCore.QRect(
            int(rect.left),
            int(rect.top),
            max(0, int(rect.right - rect.left)),
            max(0, int(rect.bottom - rect.top)),
        )
    except Exception:
        return QtCore.QRect()


def _window_is_minimized(handle):
    if platform_support.IS_MAC and handle:
        from macos_desktop import window_info
        return not bool(window_info(handle).get('kCGWindowIsOnscreen', False))
    if not platform_support.IS_WINDOWS or not handle:
        return False
    try:
        return bool(ctypes.windll.user32.IsIconic(int(handle)))
    except Exception:
        return False


def _window_belongs_to_this_process(handle):
    if platform_support.IS_MAC and handle:
        from macos_desktop import window_info
        return window_info(handle).get('kCGWindowOwnerPID') == os.getpid()
    if not platform_support.IS_WINDOWS or not handle:
        return False
    try:
        process_id = wintypes.DWORD()
        ctypes.windll.user32.GetWindowThreadProcessId(
            int(handle), ctypes.byref(process_id)
        )
        return int(process_id.value) == os.getpid()
    except Exception:
        return False


def _exclude_from_windows_capture(widget):
    """Keep our subtitle card out of the frames sent back into OCR."""
    if not platform_support.IS_WINDOWS:
        return False
    from windows_overlay import exclude_from_capture
    return exclude_from_capture(widget)


class _MacOverlayCaptureWorker(QtCore.QThread):
    result_ready = QtCore.pyqtSignal(object, str)

    def __init__(self, capture, screen_rect, region_rect, density):
        super().__init__()
        self.capture = capture
        self.screen_rect = screen_rect
        self.region_rect = region_rect
        self.density = density
        self.screen_access_lost = False

    def run(self):
        from macos_capture import CaptureCancelled
        try:
            image = self.capture.capture(
                self.screen_rect, self.region_rect, self.density, self.isInterruptionRequested)
        except CaptureCancelled:
            return
        except PermissionError as exc:
            if not self.isInterruptionRequested():
                self.screen_access_lost = True
                self.result_ready.emit(None, str(exc))
            return
        except Exception as exc:
            logging.getLogger('clickntranslate.game').exception('macOS overlay capture failed')
            if not self.isInterruptionRequested():
                self.result_ready.emit(None, str(exc))
            return
        if not self.isInterruptionRequested():
            self.result_ready.emit(image, '')


def _connect_game_worker_result(overlay, worker, signal, slot_name, kind):
    """Keep queued deliveries attached to the session which requested them."""
    owner_ref = weakref.ref(overlay)
    worker_ref = weakref.ref(worker)
    generation = overlay._ocr_generation

    def deliver(*values):
        owner, source = owner_ref(), worker_ref()
        if (owner is None or sip.isdeleted(owner) or owner._closed
                or source is None or sip.isdeleted(source)
                or owner._ocr_generation != generation
                or source is not getattr(owner, f'_active_{kind}_worker')):
            return
        getattr(owner, slot_name)(*values)

    signal.connect(deliver)


def _finish_game_worker(overlay, worker, kind):
    overlay._workers.discard(worker)
    if worker is not None and worker is not getattr(overlay, f'_active_{kind}_worker'):
        return False
    setattr(overlay, f'_active_{kind}_worker', None)
    setattr(overlay, f'_{kind}_busy', False)
    return True


def _start_game_worker(overlay, worker, kind):
    # Register before start. By the time an overlay closes, finished may
    # already be queued for GUI delivery or be emitted inside cancel().
    worker_ref = weakref.ref(worker)
    worker.finished.connect(lambda: _lingering_workers.discard(worker_ref()))
    try:
        worker.start()
    except Exception:
        _finish_game_worker(overlay, worker, kind)
        try:
            worker.deleteLater()
        except RuntimeError:
            pass
        raise


def _retire_game_workers(overlay):
    """Keep running QThreads alive only until their own finished signal."""
    for worker in list(overlay._workers):
        if sip.isdeleted(worker):
            continue
        _lingering_workers.add(worker)
        try:
            worker.cancel() if hasattr(worker, 'cancel') else worker.requestInterruption()
        except RuntimeError:
            if sip.isdeleted(worker):
                _lingering_workers.discard(worker)
    overlay._workers.clear()
    overlay._active_ocr_worker = overlay._active_capture_worker = None


def _deliver_game_translation(owner_ref, revision, *values):
    """A network request can outlive the session and its Qt window."""
    owner = owner_ref()
    if owner is None or sip.isdeleted(owner) or owner._closed or owner._revision != revision:
        return
    try:
        owner.translation_ready.emit(revision, *values)
    except RuntimeError:
        # The GUI thread can delete the C++ receiver just before emit().
        if not sip.isdeleted(owner):
            raise


def _discard_game_translation(overlay):
    """Release queued capacity now; an in-flight call still observes its event."""
    if hasattr(overlay, '_caption_sample'):
        overlay._caption_sample = None
        if str(overlay.config.get('translator_engine', '')).casefold() == 'argos':
            from argos_live import release
            release()
    if overlay._translation_cancel is not None:
        overlay._translation_cancel.set()
    task = getattr(overlay, '_queued_translation', None)
    if task is not None:
        from background_tasks import TRANSLATION_EXECUTOR
        TRANSLATION_EXECUTOR.cancel_pending(task)
        overlay._queued_translation = None
    overlay._translation_cancel = None
    overlay._translation_busy = False
    overlay._deferred_translation = None


def _cancel_game_session(overlay):
    overlay._ocr_generation += 1
    overlay._revision += 1
    _discard_game_translation(overlay)
    # Busy remains set until finished: cancellation is cooperative, and a
    # native recognizer/capture must not overlap its replacement after resume.
    for worker in (overlay._active_ocr_worker, overlay._active_capture_worker):
        if worker is not None:
            try:
                worker.cancel() if hasattr(worker, 'cancel') else worker.requestInterruption()
            except RuntimeError:
                pass


def _cloud_frame_for_reuse(worker, result, *, empty):
    """Keep only the key until two reads of this exact request find no visible text."""
    key = getattr(worker, 'frame_key', None)
    if key is None:
        return None
    if empty and not worker.same_frame:
        result = None
    return key, result


def _back_off_cloud_ocr(overlay):
    """Stop capturing on a refused connection and force a fresh scan on recovery."""
    delay = getattr(overlay._active_ocr_worker, 'retry_after', 0)
    if not delay:
        return False
    overlay._ocr_retry_at = time.monotonic() + delay
    overlay._last_frame = ()
    overlay._last_api_frame = None
    return True


def _current_game_capture(overlay, generation):
    return not overlay._closed and not overlay.paused and overlay._ocr_generation == generation


def _game_target_available(overlay):
    """Discard the old scene once per focus loss, even during slow OCR."""
    try:
        if overlay._target_is_active():
            overlay._target_suspended = False
            return True
    except Exception:
        # A window can disappear during a native foreground query. Wait for
        # the next tick instead of capturing whatever is underneath it.
        if not overlay._target_suspended:
            logging.getLogger('clickntranslate.game').debug('Cannot inspect live target', exc_info=True)
    if not overlay._target_suspended:
        overlay._target_suspended = True
        _cancel_game_session(overlay)
        overlay._last_frame = ()
        overlay._empty_ocr_frames = 0
        overlay._clear_inactive_scene()
        notify_current_activity('idle', f'live:{id(overlay)}', only_if_busy=True)
    return False


def _grab_game_frame(overlay, grab):
    """A synchronous window-system grab may dispatch another timer or a stop."""
    generation = overlay._ocr_generation
    overlay._capture_busy = True
    try:
        frame = grab()
    except Exception:
        if _current_game_capture(overlay, generation) and _game_target_available(overlay):
            raise
        return None
    finally:
        overlay._capture_busy = False
    # The user may Alt+Tab while the compositor is copying pixels. Check
    # again before handing a frame to any OCR worker, including a remote API.
    if frame is None or not _current_game_capture(overlay, generation) or not _game_target_available(overlay):
        return None
    return frame


def _grab_game_pixels(overlay, widgets, screen, local):
    """Keep fallback surfaces hidden only while this capture is still current."""
    from ocr import grab_screen_pixmap

    hidden = [(widget, widget.windowOpacity()) for widget in widgets if not widget._capture_excluded]
    if hidden and platform_support.IS_WINDOWS:
        raise RuntimeError('Windows cannot exclude the live overlay from capture; capture stopped to avoid flickering.')
    generation = overlay._ocr_generation
    try:
        if hidden:
            for widget, _ in hidden:
                widget.setWindowOpacity(0.0)
            QtWidgets.QApplication.processEvents(QtCore.QEventLoop.ExcludeUserInputEvents)
            # A stop, display removal or pause/resume during processEvents
            # invalidates the request before any desktop pixels are read.
            if not _current_game_capture(overlay, generation) or not _game_target_available(overlay):
                return None
        return grab_screen_pixmap(screen, *local.getRect())
    finally:
        for widget, opacity in hidden:
            if not overlay._closed and not sip.isdeleted(widget):
                widget.setWindowOpacity(opacity)


def _start_macos_capture(overlay, screen, region):
    from macos_capture import OverlayCapture

    geometry, density = screen.geometry().getRect(), screen.devicePixelRatio()
    previous = getattr(overlay, '_capture_display', None)
    if previous is None or previous[0] is not screen:
        # Two different screens can occupy the same desktop coordinates.
        overlay._native_capture = OverlayCapture()
    elif overlay._native_capture.waiting_for_wake(geometry, density):
        # Do not start a QThread or enumerate shareable applications while
        # this screen sleeps. Its first awake tick rebuilds the native filter.
        return
    overlay._capture_display = (screen, geometry, density)
    overlay._capture_region = QtCore.QRect(region)
    worker = _MacOverlayCaptureWorker(
        overlay._native_capture, geometry, region.getRect(), density)
    overlay._capture_busy = True
    overlay._active_capture_worker = worker
    overlay._workers.add(worker)
    _connect_game_worker_result(overlay, worker, worker.result_ready, '_on_macos_capture', 'capture')
    worker.finished.connect(overlay._capture_finished)
    worker.finished.connect(worker.deleteLater)
    _start_game_worker(overlay, worker, 'capture')


def _mac_capture_matches_display(overlay, screen, region):
    # The same global rectangle may now be on a different physical monitor
    # or backing scale. Check on the GUI thread after the queued delivery.
    original, geometry, density = overlay._capture_display
    return (screen is original and region == overlay._capture_region
            and screen.geometry().getRect() == geometry and screen.devicePixelRatio() == density)


def _stop_on_lost_screen_access(overlay):
    """Treat a revoked grant as terminal for this session, unlike a sleeping display."""
    if getattr(overlay._active_capture_worker, 'screen_access_lost', False) is not True:
        return False
    if overlay not in _game_overlay_refs and overlay is not _game_fullscreen_ref:
        return True
    language = overlay.language
    # All areas share the process grant. Close them together before presenting
    # one passive notice. Neither the notice nor the worker may request access.
    stop_game_mode()
    try:
        from macos_permissions import show_screen_access_lost
        show_screen_access_lost(language)
    except Exception:
        logging.getLogger('clickntranslate.game').exception('Could not show the screen access notice')
    return True


def _keep_overlay_visible_without_focus(widget):
    if platform_support.IS_MAC:
        # Qt::Tool maps to NSPanel, whose default hidesOnDeactivate makes a
        # successful translation disappear as soon as its source app is active.
        widget.setAttribute(QtCore.Qt.WA_MacAlwaysShowToolWindow, True)
        widget.setWindowFlag(QtCore.Qt.WindowDoesNotAcceptFocus, True)


def _show_dynamic_window(widget, *, activate=False, raise_window=True):
    cocoa = platform_support.IS_MAC and QtGui.QGuiApplication.platformName() == 'cocoa'
    if cocoa:
        from macos_desktop import _other_application_is_fullscreen, prepare_dynamic_window, present_dynamic_panel
        if not activate or _other_application_is_fullscreen():
            # Qt 5 raises the entire process on Cocoa. A nonactivating panel
            # may take keyboard input during region selection in the game's Space.
            if activate:
                widget.setAttribute(QtCore.Qt.WA_ShowWithoutActivating, True)
            present_dynamic_panel(widget, take_keyboard=activate)
            return
        prepare_dynamic_window(widget)
    widget.show()
    if raise_window:
        widget.raise_()
    if activate:
        widget.activateWindow()


def _large_smooth_caption(image):
    """Detect one tall antialiased line on a light, normalized background."""
    from PIL import Image

    if image.height < 22:
        return False
    # A horizontal projection separates large glyphs from multiple rows of
    # tiny dialogue. Keep pixel fonts and busy game backgrounds on the old path.
    rows = image.resize((1, image.height), Image.Resampling.BOX).tobytes()
    ink = [i for i, value in enumerate(rows) if value < 250]
    if (len(ink) < 20 or ink[0] == 0 or ink[-1] == image.height - 1
            or ink[-1] - ink[0] + 1 != len(ink)):
        return False
    histogram = image.histogram()
    return 0 < sum(histogram[:224]) <= sum(histogram[32:224]) * 32


def _prepare_game_ocr_variants(qimage, *, windows_ocr=False):
    """Prepare one low-latency, game-font-friendly OCR image."""
    from PIL import Image, ImageEnhance, ImageOps, ImageStat

    converted = qimage.convertToFormat(QtGui.QImage.Format_RGBA8888)
    pointer = converted.constBits()
    pointer.setsize(converted.byteCount())
    image = Image.frombuffer(
        "RGBA",
        (converted.width(), converted.height()),
        bytes(pointer),
        "raw",
        "RGBA",
        0,
        1,
    ).convert("L")
    image = ImageOps.autocontrast(image, cutoff=1)
    if ImageStat.Stat(image).mean[0] < 128:
        image = ImageOps.invert(image)
    # Pixel dialogue fonts benefit from moderate enlargement, but continuously
    # processing a 4x image is unnecessarily expensive for ordinary subtitles.
    if image.height < 80:
        # Windows can interpret the jagged edges of 3x antialiased letters as
        # extra punctuation. A 2x smooth line is also cheaper to recognize.
        if windows_ocr and _large_smooth_caption(image):
            image = image.resize((image.width * 2, image.height * 2), Image.Resampling.BICUBIC)
        else:
            image = image.resize((image.width * 3, image.height * 3), Image.Resampling.NEAREST)
    elif image.height < 180:
        image = image.resize((image.width * 2, image.height * 2), Image.Resampling.LANCZOS)
    image = ImageEnhance.Contrast(image).enhance(1.45)
    image = ImageEnhance.Sharpness(image).enhance(1.35)
    border = max(8, min(20, image.height // 14))
    image = ImageOps.expand(image, border=border, fill=255)
    return [("game", image)]


class GameRegionSelector(QtWidgets.QWidget):
    """One-time region and language selector for the continuous session."""

    @property
    def current_interface_language(self):
        return self._language

    @property
    def current_theme(self):
        return self._config.get('theme', 'Темная')

    def __init__(self, target_window=0):
        super().__init__()
        from ocr import (
            _cached_qt_icon,
            _capture_translation_choice,
            _translation_targets_for_source,
            get_cached_ocr_config,
            installed_ocr_language_codes,
            ocr_ui_text,
        )
        from languages import LANGUAGES, default_target_for_source, language_icon_path

        self._translation_targets_for_source = _translation_targets_for_source
        self._target_window = int(target_window or 0)
        self._start = None
        self._end = None
        self._regions = []
        self._selected_region = None
        self._moving_region = None
        self._move_offset = QtCore.QPoint()
        self._starting_session = False
        self._config = get_cached_ocr_config()
        self._language = str(self._config.get("interface_language", "en"))
        self._available_languages = LANGUAGES
        self._default_target = default_target_for_source
        self._icon = _cached_qt_icon
        self._language_icon_path = language_icon_path

        cursor = QtGui.QCursor.pos()
        self._screen = QtWidgets.QApplication.screenAt(cursor) or QtWidgets.QApplication.primaryScreen()
        QtWidgets.QApplication.instance().screenRemoved.connect(self._screen_removed)
        self.setGeometry(self._screen.geometry())
        self.setWindowFlags(
            QtCore.Qt.Tool
            | QtCore.Qt.FramelessWindowHint
            | QtCore.Qt.WindowStaysOnTopHint
        )
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground, True)
        self.setCursor(QtCore.Qt.CrossCursor)
        self.setMouseTracking(True)
        self.setFocusPolicy(QtCore.Qt.StrongFocus)

        from capture_widgets import CaptureLanguageCombo as DropDownCombo
        self.source_combo = DropDownCombo(self)
        self.target_combo = DropDownCombo(self)
        self.swap_button = LanguageSwapButton(self)
        self.undo_button = QtWidgets.QPushButton(game_text(self._language, "undo"), self)
        self.start_button = QtWidgets.QPushButton(self)
        for control, key in ((self.source_combo, "source_language"),
                             (self.target_combo, "target_language"),
                             (self.swap_button, "swap_languages")):
            hint = ocr_ui_text(self._language, key)
            control.setToolTip(hint)
            control.setAccessibleName(hint)
        self.undo_button.setToolTip(game_text(self._language, "undo_hint"))
        self.undo_button.setAccessibleName(game_text(self._language, "undo_hint"))
        self.start_button.setToolTip(game_text(self._language, "start"))
        self.start_button.setAccessibleName(game_text(self._language, "start"))
        source = str(self._config.get("game_translate_source_language")
                     or self._config.get("ocr_translate_source_language") or "en").lower()
        target = str(self._config.get("game_translate_target_language")
                     or self._config.get("ocr_translate_target_language") or default_target_for_source(source)).lower()
        installed = installed_ocr_language_codes(config=self._config)
        available, pair = _capture_translation_choice(self._config, installed, source, target)
        self._temporary_pair = pair if pair != (source, target) else None
        for language in LANGUAGES:
            if language.code not in available:
                continue
            self.source_combo.addItem(
                _cached_qt_icon(language_icon_path(language.code)),
                language.short_label,
                language.code,
            )
        if not available:
            missing_key = "no_installed_translation_pairs" if installed else "no_installed_languages"
            self.source_combo.set_unavailable_reason(ocr_ui_text(self._language, missing_key))
        self.source_combo.setCurrentIndex(self.source_combo.findData(pair[0]))
        self._fill_targets(pair[1])

        combo_qss = """
            QComboBox { background: rgba(20, 23, 30, 248); color: #eee7f5;
                border: 1px solid rgba(142, 116, 178, 210); border-radius: 11px;
                padding: 6px 9px; font: 700 14px 'Segoe UI'; }
            QComboBox:hover { border-color: #b596dd; background: rgba(31, 35, 45, 252); }
            QComboBox::drop-down { width: 0; border: none; }
            QComboBox::down-arrow { image: none; width: 0; }
            QComboBox QAbstractItemView { background: #15131a; color: #eee7f5;
                border: 1px solid #725b8d; selection-background-color: #5d4777;
                outline: none; padding: 5px; }
            QComboBox QAbstractItemView::item { min-height: 30px; padding: 3px 7px; }
        """
        for combo in (self.source_combo, self.target_combo):
            combo.setStyleSheet(combo_qss)
            combo.setIconSize(QtCore.QSize(28, 28))
            combo.setFixedSize(112, 44)
        self.swap_button.setFixedSize(34, 44)
        self.swap_button.setStyleSheet(
            button_qss(True, selector="QToolButton", icon=True)
        )
        selector_button_qss = (
            button_qss(True, compact=True)
        )
        self.undo_button.setStyleSheet(selector_button_qss)
        self.start_button.setStyleSheet(
            button_qss(True, "primary", compact=True)
        )
        self.undo_button.ensurePolished()
        self.undo_button.setFixedSize(max(92, self.undo_button.sizeHint().width()), 44)
        self.start_button.setFixedSize(142, 44)
        from window_appearance import style_capture_controls
        style_capture_controls(self, self._config,
                               (self.source_combo, self.swap_button, self.target_combo, self.undo_button, self.start_button))
        self._layout_controls()
        self.source_combo.currentIndexChanged.connect(self._source_changed)
        self.target_combo.currentIndexChanged.connect(self._update_swap_enabled)
        self.target_combo.currentIndexChanged.connect(self._persist_pair)
        self.swap_button.clicked.connect(self._swap)
        self.undo_button.clicked.connect(self._undo_last_region)
        self.start_button.clicked.connect(self._start_selected_regions)
        self._update_selection_controls()

        _show_dynamic_window(self, activate=True)

    def _layout_controls(self):
        if not hasattr(self, 'start_button'):
            return
        self.undo_button.ensurePolished()
        self.undo_button.setFixedWidth(max(self.undo_button.width(), self.undo_button.sizeHint().width()))
        languages = [self.source_combo, self.swap_button, self.target_combo]
        actions = [self.undo_button, self.start_button]
        controls = languages + actions
        rows = [controls] if sum(w.width() for w in controls) + 8 * 4 <= self.width() - 32 else [languages, actions]
        y = 48
        for row in rows:
            height = max(w.height() for w in row)
            total = sum(w.width() for w in row) + 8 * (len(row) - 1)
            x = max(12, (self.width() - total) // 2)
            for widget in row:
                widget.move(x, y + (height - widget.height()) // 2)
                x += widget.width() + 8
            y += height + 12
        self._caption_top = y

    def _update_selection_controls(self):
        count = len(self._regions)
        self.undo_button.setEnabled(count > 0)
        self.start_button.setEnabled(count > 0 and bool(self.source_combo.currentData() and self.target_combo.currentData()))
        label = game_text(self._language, "start")
        if count:
            label = f"{label} ({count})"
        self.start_button.setText(label)
        self.update()

    def _undo_last_region(self):
        if self._regions:
            self._remove_region(len(self._regions) - 1)

    def _remove_region(self, index):
        if index is not None and 0 <= index < len(self._regions):
            self._regions.pop(index)
        self._selected_region = None
        self._moving_region = None
        self._update_cursor(self.mapFromGlobal(QtGui.QCursor.pos()))
        self._update_selection_controls()

    @staticmethod
    def _remove_button_rect(rect):
        return QtCore.QRect(rect.right() - 30, rect.top() + 7, 24, 24)

    def _region_at(self, point):
        return next((index for index in range(len(self._regions) - 1, -1, -1)
                     if self._regions[index].contains(point)), None)

    def _update_cursor(self, point):
        index = self._region_at(point)
        if self._moving_region is not None:
            cursor = QtCore.Qt.ClosedHandCursor
        elif index is None:
            cursor = QtCore.Qt.CrossCursor
        elif self._remove_button_rect(self._regions[index]).contains(point):
            cursor = QtCore.Qt.PointingHandCursor
        else:
            cursor = QtCore.Qt.OpenHandCursor
        self.setCursor(cursor)

    def _start_selected_regions(self):
        if not self._regions or not self.source_combo.currentData() or not self.target_combo.currentData():
            return
        origin = self.geometry().topLeft()
        global_rects = [QtCore.QRect(rect).translated(origin) for rect in self._regions]
        source = str(self.source_combo.currentData() or "en")
        target = str(self.target_combo.currentData() or "ru")
        target_window = self._target_window
        if platform_support.IS_MAC:
            # The app/menu that launched selection need not own the area.
            # Bind to the actual window beneath it before dismissing selection.
            try:
                from macos_desktop import window_number_at_point
                center = global_rects[0].center()
                target_window = window_number_at_point(center.x(), center.y()) or target_window
            except Exception:
                logging.getLogger('clickntranslate.game').exception('Unable to bind selected window')
        self._persist_pair()
        self._starting_session = True
        self.close()
        # Replace selection with the live areas in this event-loop turn. The
        # first capture already waits for the windows to finish appearing.
        _begin_game_session(global_rects, source, target, target_window)

    def _fill_targets(self, selected=None):
        source = self.source_combo.currentData()
        self.target_combo.setProperty('previousSource', source)
        targets = set(self._translation_targets_for_source(str(source), self._config)) if source else set()
        self.target_combo.blockSignals(True)
        self.target_combo.clear()
        for language in self._available_languages:
            if language.code not in targets:
                continue
            self.target_combo.addItem(
                self._icon(self._language_icon_path(language.code)),
                language.short_label,
                language.code,
            )
        index = self.target_combo.findData(selected)
        if index < 0:
            index = self.target_combo.findData(self._default_target(str(source), selected))
        self.target_combo.setCurrentIndex(index if index >= 0 else 0)
        if self.target_combo.currentData() is None:
            from ocr import ocr_ui_text
            self.target_combo.set_unavailable_reason(ocr_ui_text(self._language, "no_installed_translation_pairs"))
        else:
            self.target_combo.set_unavailable_reason()
        self.target_combo.blockSignals(False)
        self._update_swap_enabled()
        self._update_selection_controls()

    def _source_changed(self):
        preferred = self.target_combo.currentData()
        if preferred == self.source_combo.currentData():
            preferred = self.target_combo.property('previousSource')
        self._fill_targets(preferred)
        self._persist_pair()

    def _persist_pair(self):
        source, target = self.source_combo.currentData(), self.target_combo.currentData()
        if not source or not target or source == target or (source, target) == self._temporary_pair:
            return
        self._temporary_pair = None
        from ocr import _write_ocr_config_updates
        _write_ocr_config_updates({
            "game_translate_source_language": str(source),
            "game_translate_target_language": str(target),
        })

    def _update_swap_enabled(self):
        source, target = self.source_combo.currentData(), self.target_combo.currentData()
        enabled = bool(source and target and self.source_combo.findData(target) >= 0 and
                       source in self._translation_targets_for_source(target, self._config))
        self.swap_button.setEnabled(enabled)
        return enabled

    def _swap(self):
        if not self._update_swap_enabled():
            return
        source, target = self.source_combo.currentData(), self.target_combo.currentData()
        target_index = self.source_combo.findData(target)
        self.source_combo.blockSignals(True)
        self.source_combo.setCurrentIndex(target_index)
        self.source_combo.blockSignals(False)
        self._fill_targets(source)
        self._persist_pair()

    def paintEvent(self, _event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.fillRect(self.rect(), QtGui.QColor(4, 7, 12, 112))
        active_rect = (
            QtCore.QRect(self._start, self._end).normalized()
            if self._start is not None and self._end is not None
            else None
        )
        for index, rect in enumerate((*self._regions, active_rect), start=1):
            if rect is None or rect.isNull():
                continue
            painter.setCompositionMode(QtGui.QPainter.CompositionMode_Clear)
            painter.fillRect(rect, QtCore.Qt.transparent)
            painter.setCompositionMode(QtGui.QPainter.CompositionMode_SourceOver)
            # A faint fill also makes the interior draggable on native
            # translucent windows, instead of relying only on their border.
            painter.fillRect(rect, QtGui.QColor(181, 150, 221, 12))
            selected = index - 1 == self._selected_region
            painter.setPen(QtGui.QPen(QtGui.QColor("#e4ceff" if selected else "#b596dd"), 2))
            painter.setBrush(QtCore.Qt.NoBrush)
            painter.drawRoundedRect(rect, 8, 8)
            if rect is not active_rect:
                badge = QtCore.QRect(rect.left() + 7, rect.top() + 7, 28, 24)
                painter.setPen(QtCore.Qt.NoPen)
                painter.setBrush(QtGui.QColor(77, 52, 103, 235))
                painter.drawRoundedRect(badge, 7, 7)
                painter.setPen(QtGui.QColor("#ffffff"))
                painter.setFont(QtGui.QFont("Segoe UI", 10, QtGui.QFont.Bold))
                painter.drawText(badge, QtCore.Qt.AlignCenter, str(index))
                remove = self._remove_button_rect(rect)
                painter.setPen(QtCore.Qt.NoPen)
                painter.setBrush(QtGui.QColor(32, 28, 40, 235))
                painter.drawRoundedRect(remove, 7, 7)
                painter.setPen(QtGui.QPen(QtGui.QColor("#ffffff"), 1.5))
                center = remove.center()
                painter.drawLine(center + QtCore.QPoint(-4, -4), center + QtCore.QPoint(4, 4))
                painter.drawLine(center + QtCore.QPoint(-4, 4), center + QtCore.QPoint(4, -4))

        title_font = QtGui.QFont("Segoe UI", 15, QtGui.QFont.Bold)
        hint_font = QtGui.QFont("Segoe UI", 10)
        painter.setFont(title_font)
        painter.setPen(QtGui.QColor("#ffffff"))
        text_flags = QtCore.Qt.AlignHCenter | QtCore.Qt.AlignVCenter | QtCore.Qt.TextWordWrap
        title_text = game_text(self._language, 'select')
        title_height = max(30, painter.fontMetrics().boundingRect(QtCore.QRect(0, 0, self.width() - 40, 200), text_flags, title_text).height())
        title_rect = QtCore.QRect(20, self._caption_top, self.width() - 40, title_height)
        painter.drawText(title_rect, text_flags, title_text)
        painter.setFont(hint_font)
        painter.setPen(QtGui.QColor("#d5c6e8"))
        hint_text = game_text(self._language, 'select_hint')
        hint_height = max(26, painter.fontMetrics().boundingRect(QtCore.QRect(0, 0, self.width() - 40, 200), text_flags, hint_text).height())
        hint_rect = QtCore.QRect(20, title_rect.bottom() + 2, self.width() - 40, hint_height)
        painter.drawText(hint_rect, text_flags, hint_text)
        if self._regions:
            count_text = game_text(self._language, "selected_count").format(
                count=len(self._regions)
            )
            painter.setFont(QtGui.QFont("Segoe UI", 10, QtGui.QFont.DemiBold))
            painter.setPen(QtGui.QColor("#ffffff"))
            painter.drawText(
                QtCore.QRect(20, hint_rect.bottom() + 4, self.width() - 40, 24),
                QtCore.Qt.AlignHCenter | QtCore.Qt.AlignVCenter,
                count_text,
            )
        painter.end()

    def mousePressEvent(self, event):
        index = self._region_at(event.pos())
        if event.button() == QtCore.Qt.RightButton:
            if index is not None:
                self._remove_region(index)
            else:
                self.close()
            return
        if event.button() == QtCore.Qt.LeftButton:
            self.setFocus(QtCore.Qt.MouseFocusReason)
            self._selected_region = index
            if index is not None:
                if self._remove_button_rect(self._regions[index]).contains(event.pos()):
                    self._remove_region(index)
                    return
                self._moving_region = index
                self._move_offset = event.pos() - self._regions[index].topLeft()
                self._update_cursor(event.pos())
                self.update()
                return
            self._start = event.pos()
            self._end = event.pos()
            self.update()

    def mouseMoveEvent(self, event):
        if self._moving_region is not None:
            rect = self._regions[self._moving_region]
            position = event.pos() - self._move_offset
            rect.moveTopLeft(QtCore.QPoint(
                max(0, min(position.x(), self.width() - rect.width())),
                max(0, min(position.y(), self.height() - rect.height())),
            ))
            self.update()
        elif self._start is not None:
            self._end = event.pos()
            self.update()
        self._update_cursor(event.pos())

    def mouseReleaseEvent(self, event):
        if event.button() != QtCore.Qt.LeftButton:
            return
        if self._moving_region is not None:
            self.mouseMoveEvent(event)
            self._moving_region = None
            self._update_cursor(event.pos())
            return
        if self._start is None:
            return
        self._end = event.pos()
        local = QtCore.QRect(self._start, self._end).normalized().intersected(self.rect())
        self._start = self._end = None
        if local.width() < 180 or local.height() < 70:
            self.update()
            return
        self._regions.append(local)
        self._selected_region = len(self._regions) - 1
        self._update_cursor(event.pos())
        self._update_selection_controls()

    def keyPressEvent(self, event):
        if event.key() == QtCore.Qt.Key_Escape:
            self.close()
            return
        if event.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
            self._start_selected_regions()
            return
        if event.key() in (QtCore.Qt.Key_Backspace, QtCore.Qt.Key_Delete):
            if self._selected_region is None:
                self._undo_last_region()
            else:
                self._remove_region(self._selected_region)
            return
        super().keyPressEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._layout_controls()

    def _screen_removed(self, screen):
        if screen is self._screen:
            self.close()

    def closeEvent(self, event):
        global _game_selector_ref
        if _game_selector_ref is self:
            _game_selector_ref = None
        if not self._starting_session:
            try:
                from mode_coordinator import release_mode
                release_mode("game")
            except Exception:
                pass
        super().closeEvent(event)
        self.deleteLater()


def _schedule_initial_scan(overlay, delay_ms, callback):
    # Closing a session and deleting its widgets are separate Qt events.
    # Keep a handle so closeEvent can cancel a pending first scan immediately.
    timer = QtCore.QTimer(overlay)
    timer.setSingleShot(True)
    timer.timeout.connect(callback)
    timer.start(delay_ms)
    return timer


class GameTranslationOverlay(QtWidgets.QWidget):
    """Click-through live translation painted over the selected source area."""

    caption_type = QtWidgets.QLabel
    translation_ready = QtCore.pyqtSignal(int, str, str, str)

    def __init__(
        self,
        region,
        source_language,
        target_language,
        target_window=0,
        start_delay_ms=0,
    ):
        super().__init__()
        from ocr import get_cached_ocr_config

        self.region = QtCore.QRect(region)
        self._source_screen = QtWidgets.QApplication.screenAt(self.region.center())
        self.source_language = str(source_language)
        self.target_language = str(target_language)
        self.target_window = int(target_window or 0)
        self.config = deepcopy(get_cached_ocr_config())
        self.language = str(self.config.get("interface_language", "en"))
        self.interval_ms = max(450, min(10000, int(self.config.get("game_capture_interval_ms", 850))))
        self.similarity = max(0.72, min(0.98, float(self.config.get("game_text_similarity", 0.90))))
        self.paused = False
        self._dragging = False
        self._position_locked = True
        self._session_handoff = False
        self._drag_offset = QtCore.QPoint()
        self._ocr_busy = False
        self._capture_busy = False
        self._ocr_generation = 0
        self._ocr_retry_at = 0
        self._active_ocr_worker = None
        self._active_capture_worker = None
        self._closed = False
        self._translation_busy = False
        self._workers = set()
        self._revision = 0
        self._last_frame = ()
        self._caption_sample = None
        self._pending_detail = None
        self._last_api_frame = self._last_api_request = None
        self._alternate_api_frame = None
        self._unchanged_ticks = 0
        self._last_source_text = ""
        self._similar_source_text = ""
        self._pending_source_text = ""
        self._translation_cancel = None
        self._queued_translation = None
        self._deferred_translation = None
        self._empty_ocr_frames = 0
        self._has_ocr_source = False
        self._has_shown_translation = False
        self._startup_frame_visible = True
        self._target_suspended = False
        # Bridge fast subtitle changes without exposing the original between
        # frames. Never extend the deadline for a stream of superseded jobs.
        self._caption_deadline = QtCore.QTimer(self)
        self._caption_deadline.setSingleShot(True)
        self._caption_deadline.setInterval(280)
        self._caption_deadline.timeout.connect(self._expire_caption)
        self._bound_window_rect = _window_rect(self.target_window)
        self._bound_offset = (
            self.region.topLeft() - self._bound_window_rect.topLeft()
            if not self._bound_window_rect.isNull()
            else QtCore.QPoint()
        )

        flags = (
            QtCore.Qt.Tool
            | QtCore.Qt.FramelessWindowHint
            | QtCore.Qt.WindowStaysOnTopHint
        )
        transparent_input = getattr(QtCore.Qt, "WindowTransparentForInput", None)
        if transparent_input is not None:
            flags |= transparent_input
        self.setWindowFlags(flags)
        _keep_overlay_visible_without_focus(self)
        from windows_overlay import configure_surface
        configure_surface(self, windows=platform_support.IS_WINDOWS)
        self.setAttribute(QtCore.Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents, True)
        self.setWindowIcon(QtGui.QIcon())
        self.setGeometry(self.region)

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        self.card = QtWidgets.QFrame()
        self.card.setObjectName("gameTranslationCard")
        root.addWidget(self.card)
        card_layout = QtWidgets.QVBoxLayout(self.card)
        card_layout.setContentsMargins(14, 9, 10, 11)
        card_layout.setSpacing(5)

        header = QtWidgets.QHBoxLayout()
        header.setSpacing(6)
        self.status_dot = QtWidgets.QLabel("●")
        self.status_dot.setObjectName("gameStatusDot")
        self.title_label = QtWidgets.QLabel(game_text(self.language, "title"))
        self.title_label.setObjectName("gameTitle")
        self.pair_label = QtWidgets.QLabel(
            f"{self.source_language.upper()} → {self.target_language.upper()}"
        )
        self.pair_label.setObjectName("gamePair")
        header.addWidget(self.status_dot)
        header.addWidget(self.title_label)
        header.addSpacing(5)
        header.addWidget(self.pair_label)
        header.addStretch()
        self.reselect_button = ScaledIconToolButton()
        self.reselect_button.setText("⌖")
        self.reselect_button.setToolTip(game_text(self.language, "reselect"))
        self.pause_button = ScaledIconToolButton()
        self.pause_button.setText("Ⅱ")
        self.pause_button.setToolTip(game_text(self.language, "pause"))
        self.close_button = ScaledIconToolButton()
        self.close_button.setText("×")
        self.close_button.setToolTip(game_text(self.language, "close"))
        for button in (self.reselect_button, self.pause_button, self.close_button):
            button.setAccessibleName(button.toolTip())
            button.setFixedSize(26, 26)
            header.addWidget(button)
        card_layout.addLayout(header)
        # The selected-area workflow replaces the source in place and must not
        # steal mouse input from the game. Ctrl+Alt+G stops it; selecting again
        # starts a fresh region, so no floating toolbar is needed here.
        for widget in (
            self.status_dot,
            self.title_label,
            self.pair_label,
            self.reselect_button,
            self.pause_button,
            self.close_button,
        ):
            widget.hide()

        self.original_label = QtWidgets.QLabel("")
        self.original_label.setObjectName("gameOriginal")
        self.original_label.setTextFormat(QtCore.Qt.PlainText)
        self.original_label.setWordWrap(True)
        self.original_label.hide()
        card_layout.addWidget(self.original_label)
        self.translation_label = self.caption_type("")
        self.translation_label.setObjectName("gameTranslation")
        self.translation_label.setTextFormat(QtCore.Qt.PlainText)
        self.translation_label.setWordWrap(True)
        self.translation_label.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        card_layout.addWidget(self.translation_label)
        self.status_label = QtWidgets.QLabel(game_text(self.language, "waiting"))
        self.status_label.setObjectName("gameStatus")
        self.status_label.hide()
        card_layout.addWidget(self.status_label)

        self.reselect_button.clicked.connect(self._reselect)
        self.pause_button.clicked.connect(self._toggle_pause)
        self.close_button.clicked.connect(self.close)
        self.translation_ready.connect(self._apply_translation)
        self._apply_style()
        self._place_near_region()
        # Keep a light outline while the first OCR/translation runs, so Start
        # does not make the chosen area disappear. The text card stays empty
        # and hidden until a result or an error is ready.
        self.card.hide()
        self._source_frame = QtGui.QImage()
        self._update_capture_shape()
        _show_dynamic_window(self)
        self._capture_excluded = _exclude_from_windows_capture(self)
        logging.getLogger('clickntranslate.game').info(
            'Region session started; window=%s, region=%s, OCR=%s, translator=%s',
            self.target_window, self.region.getRect(), self.config.get('ocr_engine'),
            self.config.get('translator_engine'))

        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(self.interval_ms)
        self._timer.timeout.connect(self._scan_once)
        QtWidgets.QApplication.instance().screenRemoved.connect(self._screen_removed)
        self._initial_scan_timer = _schedule_initial_scan(
            self, 180 + max(0, int(start_delay_ms)), self._start_scanning
        )

    def _start_scanning(self):
        if self._closed:
            return
        if not self.paused:
            from ocr_readiness import begin_activity
            begin_activity(f'game-region:{id(self)}', self.config.get('ocr_engine', ''))
        if not self._timer.isActive():
            self._timer.start()
        self._scan_once()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QtGui.QPainter(self)
        if platform_support.IS_WINDOWS and not self._source_frame.isNull():
            painter.drawImage(self.rect(), self._source_frame)
        if not self._startup_frame_visible:
            painter.end()
            return
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.setPen(QtGui.QPen(QtGui.QColor('#b596dd'), 2))
        painter.setBrush(QtCore.Qt.NoBrush)
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 8, 8)
        painter.end()

    def _update_capture_shape(self):
        if not platform_support.IS_WINDOWS or not hasattr(self, 'card'):
            return
        from windows_overlay import rounded_region, set_surface_region
        region = QtGui.QRegion()
        if not self.card.isHidden():
            region = rounded_region(self.rect(), 14)
        elif self._startup_frame_visible:
            region = rounded_region(self.rect().adjusted(1, 1, -1, -1), 8)
            region -= rounded_region(self.rect().adjusted(3, 3, -3, -3), 6)
        set_surface_region(self, region, windows=True)

    def _apply_style(self):
        dark = is_dark_theme(self.config.get("theme", "Темная"))
        opacity = max(45, min(100, int(self.config.get("game_overlay_opacity", 88))))
        alpha = round(255 * opacity / 100)
        background = (
            f"rgba(18, 16, 22, {alpha})"
            if dark else f"rgba(235, 230, 239, {alpha})"
        )
        border = "#6b587d" if dark else "#c5b2d7"
        text = SOFT_WHITE if dark else "#251f2b"
        muted = "#a79caf" if dark else "#716879"
        source = "#bba6ce" if dark else "#745b88"
        hover = "#352b40" if dark else "#e9dff0"
        self.setStyleSheet(f"""
            QFrame#gameTranslationCard {{ background: {background}; border: 1px solid {border}; border-radius: 14px; }}
            QLabel {{ background: transparent; border: none; }}
            QLabel#gameStatusDot {{ color: #8fd18b; font-size: 12px; }}
            QLabel#gameTitle {{ color: {text}; font: 800 13px 'Segoe UI'; }}
            QLabel#gamePair {{ color: #b895df; font: 800 12px 'Segoe UI'; }}
            QLabel#gameOriginal {{ color: {source}; font: 600 12px 'Segoe UI'; }}
            QLabel#gameTranslation {{ color: {text}; font: 700 18px 'Segoe UI'; padding: 2px 0; }}
            QLabel#gameStatus {{ color: {muted}; font: 600 11px 'Segoe UI'; }}

        """ + button_qss(dark, "quiet", selector="QToolButton", icon=True))

    def _set_status(self, key, active=True):
        if key != getattr(self, '_diagnostic_status', None):
            logging.getLogger('clickntranslate.game').debug(
                'Region state; window=%s, state=%s', self.target_window, key)
            self._diagnostic_status = key
        startup_visible = (not self._has_shown_translation
                           and key not in {'paused', 'paused_manual', 'capture_error', 'ocr_error', 'translation_error'})
        if startup_visible != self._startup_frame_visible:
            self._startup_frame_visible = startup_visible
            self.update()
        self.status_label.setText(game_text(self.language, key))
        self.status_dot.setStyleSheet(
            "color: #8fd18b;" if active else "color: #a597ac;"
        )
        # Fast-changing Reading/Translating/Waiting captions made a stable
        # subtitle look as if it was flickering. Keep the previous translation
        # untouched; only actual failures need a visible explanation.
        visible = key in {"capture_error", "ocr_error", "translation_error"}
        had_error = not self.status_label.isHidden()
        if had_error:
            self.status_label.setToolTip("")
        self.status_label.setVisible(visible)
        if visible:
            # A failed handoff must not resurrect the previous scene.
            if not self._last_source_text or self.original_label.text() != self._last_source_text:
                self.original_label.clear()
                self.original_label.hide()
                self.translation_label.clear()
                self.translation_label.hide()
            self.card.show()
        elif had_error and self.translation_label.isHidden():
            self.card.hide()
        self._update_capture_shape()

    def _place_near_region(self):
        # Keep the translated surface exactly on top of the selected source.
        # The old subtitle card sat outside the region, which made this mode a
        # second result window instead of an in-place game translation.
        self.setGeometry(self.region)
        self._update_capture_shape()

    def _update_bound_region(self):
        if not self.target_window or self._bound_window_rect.isNull():
            return
        current = _window_rect(self.target_window)
        if current.isNull():
            return
        self._bound_window_rect = current
        new_top_left = current.topLeft() + self._bound_offset
        moved = new_top_left != self.region.topLeft()
        self.region.moveTopLeft(new_top_left)
        if moved:
            self._source_screen = QtWidgets.QApplication.screenAt(self.region.center())
            self._place_near_region()

    def _screen_removed(self, screen):
        if not self._closed and screen is self._source_screen:
            self.close()

    def _target_is_active(self):
        if not bool(self.config.get("game_pause_when_inactive", True)):
            return True
        if not self.target_window or not (platform_support.IS_WINDOWS or platform_support.IS_MAC):
            return True
        if platform_support.IS_MAC:
            from macos_desktop import window_application_is_active
            return window_application_is_active(self.target_window)
        if _window_is_minimized(self.target_window):
            return False
        foreground = _foreground_window()
        return foreground in {self.target_window, int(self.winId())}

    def _expire_caption(self):
        self._caption_deadline.stop()
        self.card.hide()
        self.original_label.clear()
        self.translation_label.clear()
        self._update_capture_shape()

    def _discard_source(self):
        self._pending_detail = None
        self._last_api_frame = self._last_api_request = None
        self._alternate_api_frame = None
        self._empty_ocr_frames = 0
        self._caption_deadline.stop()
        self.card.hide()
        self._last_source_text = ''
        self._similar_source_text = ''
        self._pending_source_text = ''
        if self._translation_cancel is not None:
            self._translation_cancel.set()

    def _clear_inactive_scene(self):
        self._discard_source()
        self._source_frame = QtGui.QImage()
        self._set_status("paused", active=False)

    def _grab_region(self):
        screen = QtWidgets.QApplication.screenAt(self.region.center())
        if screen is None:
            return QtGui.QPixmap()
        local = self.region.translated(-screen.geometry().topLeft())
        return _grab_game_pixels(self, (self,), screen, local)

    def _scan_once(self):
        if (self._closed or self.paused or not _game_target_available(self)
                or self._capture_busy or self._ocr_busy
                or (self._ocr_retry_at and time.monotonic() < self._ocr_retry_at)):
            return
        try:
            self._update_bound_region()
            # Monitor layouts with different scales can contain gaps. Never
            # reinterpret an off-screen position relative to the primary.
            self._source_screen = QtWidgets.QApplication.screenAt(self.region.center())
            # ScreenCaptureKit takes a source rectangle local to one display.
            # A bound window may be in transit between two displays.
            invalid_region = self._source_screen is None or (
                platform_support.IS_MAC and not self._source_screen.geometry().contains(self.region))
            if invalid_region:
                self._last_frame = ()
                self._discard_source()
                self._source_frame = QtGui.QImage()
                self._set_status("capture_error", active=False)
                return
            if platform_support.IS_MAC:
                _start_macos_capture(self, self._source_screen, self.region)
                return
            pixmap = _grab_game_frame(self, self._grab_region)
            if pixmap is None:
                return
            if pixmap.isNull():
                self._set_status("capture_error", active=False)
                return
            self._process_frame(pixmap.toImage())
        except Exception:
            self._ocr_busy = False
            logging.getLogger("clickntranslate.game").exception("Game capture/OCR tick failed")
            self._set_status("ocr_error", active=False)

    @QtCore.pyqtSlot(object, str)
    def _on_macos_capture(self, image, error):
        if (self._closed or self.paused or _stop_on_lost_screen_access(self)
                or not _game_target_available(self)):
            return
        try:
            self._update_bound_region()
            screen = QtWidgets.QApplication.screenAt(self.region.center())
            if not _mac_capture_matches_display(self, screen, self.region):
                return
            if error:
                from styled_dialogs import tooltip_text
                self._set_status('capture_error', active=False)
                self.status_label.setToolTip(tooltip_text(error))
                return
            self._process_frame(image)
        except Exception:
            logging.getLogger('clickntranslate.game').exception('Game OCR frame failed')
            self._set_status('ocr_error', active=False)

    @QtCore.pyqtSlot()
    def _capture_finished(self):
        _finish_game_worker(self, self.sender(), 'capture')

    def _prepare_windows_background(self, image, *, scan):
        # The startup outline also needs its underlying pixels on Windows.
        if scan or self._empty_ocr_frames < 2 or not self._has_shown_translation:
            self._source_frame = image
        return True

    def _process_frame(self, qimage):
        fingerprint = game_frame_fingerprint(qimage)
        level = _region_change(self._last_frame, fingerprint)
        primary_level = level
        sample = None
        # The second signature is strictly local. It must not cause another
        # paid API call or spend resources on extra screen grabs.
        translator = str(self.config.get('translator_engine', '')).casefold()
        detailed = translator in ('argos', 'hymt') and _smart_live_enabled()
        if ((translator == 'argos' or (detailed and translator == 'hymt'))
                and str(self.config.get('ocr_engine', '')).casefold() in
                {'windows', 'rapidocr', 'tesseract', 'easyocr', 'apple vision'}
                and not qimage.isNull()):
            sample = _local_caption_sample(qimage)
            if level == _FRAME_SAME and self._caption_sample != sample:
                counter = bool(_caption_numbers(self._last_source_text))
                if _local_edit(self._caption_sample, sample, ignore_caret=detailed and not counter):
                    level = _FRAME_CHANGED if counter else _FRAME_DETAIL
        # Hy-MT's extra sample can request an earlier read, but must not
        # replace the reference used by the regular coarse detector. Otherwise
        # two small increments can each fall below its change threshold.
        supplemental = detailed and translator == 'hymt' and primary_level == _FRAME_SAME
        detail = sample if sample is not None else fingerprint
        if translator == 'hymt' and primary_level == _FRAME_DETAIL:
            detail = fingerprint
        # One more sample only for faint details. Never start a second
        # timer, defer a scene change or postpone the regular refresh.
        changed = level == _FRAME_CHANGED or (
            level == _FRAME_DETAIL and detail == self._pending_detail)
        # A second compositor read for a paired output may stop or move the
        # session. Decide whether OCR is due, but commit the tick only after it.
        due = (self._empty_ocr_frames == 1
               or self._unchanged_ticks + 1 >= max(2, round(10000 / self.interval_ms)))
        scan = changed or due
        if platform_support.IS_WINDOWS:
            if not self._prepare_windows_background(qimage, scan=scan):
                return
            if not self.card.isHidden():
                self.update()
        self._pending_detail = detail if level == _FRAME_DETAIL and not scan else None
        if not scan:
            self._unchanged_ticks += 1
            self._set_status('waiting')
            return
        if supplemental and not due:
            self._unchanged_ticks += 1
        else:
            self._unchanged_ticks = 0
            self._last_frame = fingerprint
        self._caption_sample = sample
        self._ocr_frame_changed = level != _FRAME_SAME
        self._ocr_is_detail = level == _FRAME_DETAIL
        self._set_status('scanning')
        self._start_ocr(qimage)

    def _start_ocr(self, qimage):
        from ocr import (
            AppleVisionOCRWorker,
            EasyOCRWorker,
            OCRWorker,
            RapidOCRWorker,
            ScreenCaptureOverlay,
            TesseractOCRWorker,
            _new_ocr_session_id,
            load_image_from_pil,
            usable_ocr_engine,
        )

        engine = usable_ocr_engine(self.config.get("ocr_engine", platform_support.default_ocr_engine()))
        session = _new_ocr_session_id("game")
        from api_providers import VISION_ENGINES, profile
        api_provider = {name.lower(): provider for name, provider in VISION_ENGINES.items()}.get(engine.lower())
        worker = None
        if api_provider:
            from api_ocr import ApiOCRWorker
            # Keep colour and the original image dimensions for vision models.
            # Separate OCR keeps the existing text-change deduplication and
            # translation pipeline; direct mode returns both in one request.
            direct_target = self.target_language if profile(api_provider, self.config)['direct'] else None
            worker = ApiOCRWorker(api_provider, _qimage_to_pil_rgb(qimage),
                                  self.source_language, direct_target, self.config)
            worker.live_region = True
            # Blink cycles can advance even at the periodic idle check.
            # Only pass two trusted results within a scene. The worker
            # verifies every RGB pixel and the full request identity.
            if not getattr(self, '_ocr_frame_changed', True) or getattr(self, '_ocr_is_detail', False):
                worker.previous_frame = self._last_api_frame
                if self._last_api_frame is not None and not self._empty_ocr_frames:
                    worker.alternate_frame = self._alternate_api_frame
            self._last_api_frame = self._alternate_api_frame = None
        elif engine.lower() == "windows":
            variants = _prepare_game_ocr_variants(qimage, windows_ocr=True)
        else:
            variants = _prepare_game_ocr_variants(qimage)
        if engine.lower() == "windows":
            bitmap = load_image_from_pil(variants[0][1])
            if bitmap is not None:
                worker = OCRWorker(
                    bitmap,
                    self.source_language,
                    use_universal=self.source_language in {"auto", "universal"},
                    attempts=[("game", bitmap)],
                    session_id=session,
                )
        elif engine.lower() == "tesseract":
            command = ScreenCaptureOverlay.get_tesseract_cmd()
            if command:
                worker = TesseractOCRWorker(
                    variants,
                    self.source_language,
                    command,
                    "game-continuous",
                    session,
                )
        elif engine.lower() == "rapidocr":
            worker = RapidOCRWorker(variants, "game-continuous", session)
            worker.language_code = self.source_language
        elif engine.lower() in {"easyocr", "apple vision"}:
            worker_class = AppleVisionOCRWorker if engine.lower() == "apple vision" else EasyOCRWorker
            worker = worker_class(
                variants,
                self.source_language,
                "game-continuous",
                session,
            )

        if worker is None:
            self._set_status("ocr_error", active=False)
            return
        self._ocr_busy = True
        self._active_ocr_worker = worker
        self._workers.add(worker)
        worker.join_paragraphs = self.config.get('ocr_join_paragraphs', True) is True
        if (engine.lower() == 'rapidocr' and self.source_language == 'en'
                and _smart_live_enabled()
                and _smart_live_size(qimage.width(), qimage.height())):
            from smart_ocr_live import ReviewBudget
            budget = getattr(self, '_smart_review_budget', None)
            if budget is None:
                self._smart_review_budget = budget = ReviewBudget()
            if budget.allow():
                worker.smart_budget = budget
                worker.smart_image = QtGui.QImage(qimage)
        if api_provider:
            _connect_game_worker_result(self, worker, worker.result_ready, '_on_api_ocr_result', 'ocr')
            _connect_game_worker_result(self, worker, worker.failed, '_on_api_ocr_error', 'ocr')
        else:
            _connect_game_worker_result(self, worker, worker.result_ready, '_on_ocr_result', 'ocr')
        worker.finished.connect(self._ocr_finished)
        worker.finished.connect(worker.deleteLater)
        _start_game_worker(self, worker, 'ocr')

    @QtCore.pyqtSlot(str)
    def _on_ocr_result(self, text):
        self._consume_ocr_result(text)

    @QtCore.pyqtSlot(object)
    def _on_api_ocr_result(self, result):
        worker = self._active_ocr_worker
        key = getattr(worker, 'frame_key', None)
        request = key[0] if key else None
        self._consume_ocr_result(result.source, result.translation,
                                 request_changed=request != self._last_api_request)
        if (key and worker is self._active_ocr_worker and not self._closed and not self.paused
                and not self._target_suspended and not self._similar_source_text):
            if not self._empty_ocr_frames and request == self._last_api_request:
                self._alternate_api_frame = getattr(worker, 'alternate_frame', None)
            self._last_api_request = request
            self._last_api_frame = _cloud_frame_for_reuse(worker, result, empty=self._empty_ocr_frames > 0)

    @QtCore.pyqtSlot(str)
    def _on_api_ocr_error(self, error):
        if self._closed or self.paused or not _game_target_available(self):
            return
        from styled_dialogs import tooltip_text
        self._alternate_api_frame = None
        if _back_off_cloud_ocr(self) or getattr(self, '_ocr_frame_changed', False):
            self._discard_source()
        elif self._empty_ocr_frames == 1:
            # The fast confirmation was spent. A failed request must not
            # resubmit the same image on every tick until the service recovers.
            self._empty_ocr_frames = 0
        self._set_status("ocr_error", active=False)
        self.status_label.setToolTip(tooltip_text(error))

    def _consume_ocr_result(self, text, translated=None, *, request_changed=False):
        if self._closed or self.paused or not _game_target_available(self):
            return
        self._has_ocr_source = True
        normalized = normalize_game_ocr_text(text, join_paragraphs=self.config.get('ocr_join_paragraphs', True) is True)
        if not normalized:
            self._empty_ocr_frames += 1
            # One dropped recognition is common between two identical reads.
            # Keep the identity of a *finished* caption too, so we don't pay
            # for the same translation again or duplicate its history entry.
            if (self._empty_ocr_frames >= 2 or self.card.isHidden()
                    or self.original_label.text() != self._last_source_text):
                self._last_source_text = ''
            self._similar_source_text = ''
            self._pending_source_text = ''
            if self._translation_cancel is not None:
                self._translation_cancel.set()
            if self._empty_ocr_frames >= 2:
                self._expire_caption()
                if self._has_shown_translation and not self._source_frame.isNull():
                    self._source_frame = QtGui.QImage()
            self._set_status("no_text", active=False)
            return
        after_gap = self._empty_ocr_frames != 0
        self._empty_ocr_frames = 0
        if normalized == self._last_source_text:
            # A vision model may translate the same label differently in a
            # new scene. Reuse its answer without requesting a second pass.
            # Ignore rephrasing on idle refreshes and keep duplicate history out.
            changed = request_changed or after_gap or getattr(self, '_ocr_frame_changed', False)
            answer = str(translated or '').strip()
            if not changed or not answer or answer == self.translation_label.text().strip():
                self._similar_source_text = ''
                self._set_status("waiting")
                return
        elif (not after_gap and not getattr(self, '_ocr_frame_changed', True)
                and game_texts_are_similar(self._last_source_text, normalized, self.similarity)
                and normalized != self._similar_source_text):
            # A small edit can stay below the pixel threshold forever. Keep
            # one-off OCR jitter out, but trust a second identical reading
            # from the already scheduled periodic scans.
            self._similar_source_text = normalized
            self._set_status("waiting")
            return
        self._similar_source_text = ''
        self._last_source_text = normalized
        if (self._has_shown_translation and not self.card.isHidden()
                and self.translation_label.text()):
            # Never keep a known obsolete score, price or countdown on screen
            # while waiting for the replacement. Compare with the displayed
            # caption, not an intermediate request that never became visible.
            if _caption_numbers(self.original_label.text()) != _caption_numbers(normalized):
                self._expire_caption()
            elif not self._caption_deadline.isActive():
                self._caption_deadline.start()
        if translated is None:
            self._start_translation(normalized)
        else:
            self._revision += 1
            self._apply_translation(self._revision, normalized, str(translated), "")

    @QtCore.pyqtSlot()
    def _ocr_finished(self):
        worker = self.sender()
        if not _finish_game_worker(self, worker, 'ocr'):
            return
        if self._deferred_translation is not None:
            result, self._deferred_translation = self._deferred_translation, None
            self._apply_translation(*result)

    def _start_translation(self, source_text):
        if self._translation_busy:
            # Only the newest OCR text survives a scroll while a request runs.
            self._pending_source_text = source_text
            if self._translation_cancel is not None:
                self._translation_cancel.set()
            return
        self._translation_busy = True
        notify_current_activity('busy', f'live:{id(self)}')
        cancelled = self._translation_cancel = threading.Event()
        request_config = self.config
        engine = request_config.get('translator_engine', 'Google')
        source, target = self.source_language, self.target_language
        owner_ref = weakref.ref(self)
        self._revision += 1
        revision = self._revision
        self._set_status("translating")

        def work():
            if cancelled.is_set():
                # The same session may be waiting to dispatch its latest text.
                _deliver_game_translation(owner_ref, revision, source_text, '', '')
                return
            try:
                from translater import translate_text
                translated = translate_text(
                    source_text,
                    source,
                    target,
                    engine=engine, request_config=request_config,
                    cancel_callback=cancelled.is_set,
                    **({'live_region': True} if str(engine).casefold() == 'argos' else {}),
                )
                _deliver_game_translation(owner_ref, revision, source_text, str(translated or ""), "")
            except Exception as exc:
                if not cancelled.is_set():
                    logging.getLogger("clickntranslate.game").exception("Game translation failed")
                _deliver_game_translation(owner_ref, revision, source_text, "", str(exc))

        from background_tasks import TRANSLATION_EXECUTOR
        self._queued_translation = work
        if not TRANSLATION_EXECUTOR.submit(work):
            self._apply_translation(revision, source_text, '', game_text(self.language, 'translation_error'))

    @QtCore.pyqtSlot(int, str, str, str)
    def _apply_translation(self, revision, source_text, translated, error):
        if self._closed or revision != self._revision or self.paused or not _game_target_available(self):
            return
        self._queued_translation = None
        if self._ocr_busy:
            # The newest capture may already contain another paragraph. Let
            # its OCR result replace the pending request before painting.
            self._deferred_translation = (revision, source_text, translated, error)
            return
        self._translation_busy = False
        pending = self._pending_source_text
        self._pending_source_text = ''
        was_cancelled = self._translation_cancel is not None and self._translation_cancel.is_set()
        self._translation_cancel = None
        if pending:
            self._start_translation(pending)
            return
        if was_cancelled or (self._has_ocr_source and source_text != self._last_source_text):
            notify_current_activity('idle', f'live:{id(self)}', only_if_busy=True)
            return
        if error or not translated:
            notify_current_activity('error', f'live:{id(self)}')
            self._expire_caption()
            self._last_source_text = ''
            self._similar_source_text = ''
            self._set_status("translation_error", active=False)
        else:
            notify_current_activity('success', f'live:{id(self)}')
            from ocr import save_translation_history
            self._caption_deadline.stop()
            self.original_label.setText(source_text)
            self.original_label.setVisible(
                bool(self.config.get("game_show_original_text", False))
            )
            self.translation_label.setText(translated)
            self.translation_label.show()
            self._has_shown_translation = True
            self.card.show()
            self._set_status("waiting")
            logging.getLogger('clickntranslate.game').debug(
                'Region translation displayed; window=%s, revision=%s', self.target_window, revision)
            if bool(self.config.get("history", True)):
                save_translation_history(source_text, translated, self.target_language)
            self._place_near_region()

    def _toggle_pause(self):
        self.paused = not self.paused
        self._ocr_retry_at = 0
        from ocr_readiness import begin_activity, end_activity
        owner = f'game-region:{id(self)}'
        if self.paused:
            if self._caption_deadline.isActive():
                self._expire_caption()
            _cancel_game_session(self)
            self._last_api_frame = self._last_api_request = None
            self._alternate_api_frame = None
            self._empty_ocr_frames = 0
            self._last_frame = ()
            self._pending_detail = None
            self._last_source_text = ''
            self._similar_source_text = ''
            self._pending_source_text = ''
            end_activity(owner)
        else:
            begin_activity(owner, self.config.get('ocr_engine', ''))
        if self.paused:
            notify_current_activity('idle', f'live:{id(self)}', only_if_busy=True)
        self.pause_button.setText("▶" if self.paused else "Ⅱ")
        self.pause_button.setToolTip(
            game_text(self.language, "resume" if self.paused else "pause")
        )
        self.pause_button.setAccessibleName(self.pause_button.toolTip())
        self._set_status("paused_manual" if self.paused else "waiting", active=not self.paused)

    def _reselect(self):
        target = self.target_window
        self._session_handoff = True
        self.close()
        QtCore.QTimer.singleShot(100, lambda: _show_game_selector(target))

    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton and event.pos().y() <= 38:
            self._dragging = True
            self._drag_offset = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self._dragging and event.buttons() & QtCore.Qt.LeftButton:
            self.move(event.globalPos() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton:
            if self._dragging:
                self._position_locked = True
            self._dragging = False
            event.accept()

    def closeEvent(self, event):
        self._initial_scan_timer.stop()
        self._timer.stop()
        self._caption_deadline.stop()
        self._closed = True
        self._last_frame = ()
        self._pending_detail = None
        self._last_api_frame = self._last_api_request = None
        self._alternate_api_frame = None
        self._source_frame = QtGui.QImage()
        from ocr_readiness import end_activity
        end_activity(f'game-region:{id(self)}')
        notify_current_activity('idle', f'live:{id(self)}', only_if_busy=True)
        self._revision += 1
        _discard_game_translation(self)
        _retire_game_workers(self)
        if self in _game_overlay_refs:
            _game_overlay_refs.remove(self)
        if not self._session_handoff and not _game_overlay_refs:
            try:
                from mode_coordinator import release_mode
                release_mode("game")
            except Exception:
                pass
        super().closeEvent(event)
        self.deleteLater()


def _qimage_to_pil_rgb(image):
    """Make an owned PIL RGB image from a QImage."""
    from PIL import Image

    converted = image.convertToFormat(QtGui.QImage.Format_RGBA8888)
    pointer = converted.constBits()
    pointer.setsize(converted.byteCount())
    return Image.frombuffer(
        "RGBA",
        (converted.width(), converted.height()),
        bytes(pointer),
        "raw",
        "RGBA",
        0,
        1,
    ).convert("RGB")


class GameTesseractPositionWorker(QtCore.QThread):
    """Tesseract fallback that preserves line rectangles for X11/Linux."""

    result_ready = QtCore.pyqtSignal(object)

    def __init__(self, image, language_code, executable, parent=None):
        super().__init__(parent)
        self.image = image.copy()
        self.language_code = str(language_code)
        self.executable = str(executable or "")

    def run(self):
        lines = []
        try:
            if self.isInterruptionRequested() or not self.executable:
                self.result_ready.emit([])
                return
            import pytesseract
            from languages import tesseract_language_code
            from pytesseract import Output

            pytesseract.pytesseract.tesseract_cmd = self.executable
            data = pytesseract.image_to_data(
                _qimage_to_pil_rgb(self.image),
                lang=tesseract_language_code(self.language_code),
                config="--psm 11",
                output_type=Output.DICT,
            )
            grouped = {}
            count = len(data.get("text", ()))
            for index in range(count):
                if self.isInterruptionRequested():
                    return
                text = str(data["text"][index] or "").strip()
                try:
                    confidence = float(data.get("conf", [-1] * count)[index])
                except (TypeError, ValueError):
                    confidence = -1
                if not text or confidence < 15:
                    continue
                key = (
                    data.get("block_num", [0] * count)[index],
                    data.get("par_num", [0] * count)[index],
                    data.get("line_num", [0] * count)[index],
                )
                grouped.setdefault(key, []).append((
                    int(data["left"][index]),
                    int(data["top"][index]),
                    int(data["width"][index]),
                    int(data["height"][index]),
                    text,
                ))
            for words in grouped.values():
                left = min(word[0] for word in words)
                top = min(word[1] for word in words)
                right = max(word[0] + word[2] for word in words)
                bottom = max(word[1] + word[3] for word in words)
                ordered = sorted(words, key=lambda word: word[0])
                lines.append((
                    left,
                    top,
                    right - left,
                    bottom - top,
                    " ".join(word[4] for word in ordered),
                ))
            lines.sort(key=lambda item: (item[1], item[0]))
        except Exception:
            logging.getLogger("clickntranslate.game").exception(
                "Full-screen Tesseract OCR failed"
            )
            lines = []
        if not self.isInterruptionRequested():
            self.result_ready.emit(lines)


def game_overlay_block_geometry(bounds, source_rect, desired_width, desired_height):
    """Fit a live card to its text while tolerating inaccurate OCR bounds.

    Windows OCR occasionally reports a very wide or tall rectangle for only a
    few glyphs (animated subtitles and outlined game fonts trigger this most
    often).  Treating that rectangle as the card's hard minimum made a two-word
    translation turn into a huge empty panel.  The source box may add a little
    coverage, but the measured source/translation text remains authoritative.
    """
    bounds = QtCore.QRectF(bounds).normalized()
    source = QtCore.QRectF(source_rect).normalized()
    width = max(48.0, float(desired_width))
    height = max(28.0, float(desired_height))
    # Let a believable OCR rectangle cover a little more of the source, while
    # capping a bad rectangle relative to the amount of text actually painted.
    source_width_cap = max(width * 1.35, width + 48.0)
    source_height_cap = max(height * 1.35, height + 16.0)
    width = max(width, min(source.width() + 8.0, source_width_cap))
    height = max(height, min(source.height() + 6.0, source_height_cap))
    width = min(width, bounds.width())
    height = min(height, bounds.height())
    left = min(max(source.left() - 4.0, bounds.left()), bounds.right() - width)
    top = min(max(source.top() - 3.0, bounds.top()), bounds.bottom() - height)
    return QtCore.QRectF(left, top, width, height)


class GameSessionControls(QtWidgets.QFrame):
    """Small, focus-free controls; the translated surface stays click-through."""

    def __init__(self, overlay):
        flags = QtCore.Qt.Tool | QtCore.Qt.FramelessWindowHint | QtCore.Qt.WindowStaysOnTopHint
        flags |= getattr(QtCore.Qt, 'WindowDoesNotAcceptFocus', QtCore.Qt.WindowFlags())
        super().__init__(None, flags)
        self.overlay = overlay
        self._drag_offset = None
        self.setObjectName('liveSessionControls')
        self.setAttribute(QtCore.Qt.WA_ShowWithoutActivating)
        from windows_overlay import configure_surface
        configure_surface(self, windows=platform_support.IS_WINDOWS)
        _keep_overlay_visible_without_focus(self)
        dark = is_dark_theme(overlay.config.get('theme', 'Темная'))
        background, foreground, border = ('#201d28', '#f5f0fa', '#746087') if dark else ('#f7f3fa', '#302837', '#a18bb9')
        self._surface = QtGui.QColor(background)
        self._border = QtGui.QColor(border)
        self.setStyleSheet(f'QFrame#liveSessionControls {{ background:{background}; border:1px solid {border}; border-radius:9px; }}'
                          f'QLabel {{ color:{foreground}; background:transparent; border:none; font:600 12px "Segoe UI"; }}')
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(12, 6, 6, 6)
        layout.setSpacing(8)
        self.label = QtWidgets.QLabel(f'{overlay.source_language.upper()} → {overlay.target_language.upper()}')
        layout.addWidget(self.label)
        self.pause_button = QtWidgets.QPushButton(game_text(overlay.language, 'pause'))
        self.stop_button = QtWidgets.QPushButton(game_text(overlay.language, 'stop'))
        self.pause_button.setToolTip(game_text(overlay.language, 'pause'))
        self.pause_button.setAccessibleName(game_text(overlay.language, 'pause'))
        for button in (self.pause_button, self.stop_button):
            button.setFocusPolicy(QtCore.Qt.NoFocus)
            button.setStyleSheet(button_qss(dark, compact=True))
            button.setFixedHeight(32)
            layout.addWidget(button)
        # Reserve both captions using Qt's styled size hint, including borders
        # and padding. Keep the control still when Pause changes to Resume.
        self.pause_button.ensurePolished()
        pause_widths = []
        for key in ('pause', 'resume'):
            self.pause_button.setText(game_text(overlay.language, key))
            pause_widths.append(self.pause_button.sizeHint().width())
        self.pause_button.setText(game_text(overlay.language, 'pause'))
        self.pause_button.setFixedWidth(max(pause_widths))
        self.pause_button.clicked.connect(overlay._toggle_pause)
        self.stop_button.clicked.connect(overlay.close)
        self.stop_button.setToolTip(game_text(overlay.language, 'close'))
        self.stop_button.setAccessibleName(game_text(overlay.language, 'close'))
        self.adjustSize()
        from windows_overlay import rounded_region, set_surface_region
        set_surface_region(self, rounded_region(self.rect(), 9), windows=platform_support.IS_WINDOWS)
        available = overlay._screen.availableGeometry()
        self.move(available.center().x() - self.width() // 2, available.top() + 12)
        _show_dynamic_window(self, raise_window=False)
        self._capture_excluded = _exclude_from_windows_capture(self)

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.setPen(QtGui.QPen(self._border, 1))
        painter.setBrush(self._surface)
        painter.drawRoundedRect(QtCore.QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 9, 9)
        painter.end()

    def closeEvent(self, event):
        if not self.overlay._closed:
            self.overlay.close()
        super().closeEvent(event)

    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton:
            self._drag_offset = event.globalPos() - self.pos()
            event.accept()

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & QtCore.Qt.LeftButton:
            point = event.globalPos() - self._drag_offset
            available = self.overlay._screen.availableGeometry()
            self.move(max(available.left(), min(point.x(), available.right() - self.width() + 1)),
                      max(available.top(), min(point.y(), available.bottom() - self.height() + 1)))

    def mouseReleaseEvent(self, event):
        self._drag_offset = None


def _set_fullscreen_frame(overlay, pixmap=None):
    """Keep palette samples only while the matching screenshot is current."""
    key = getattr(overlay, '_palette_frame_key', None)
    if pixmap is None or (key is not None and key[0] != pixmap.cacheKey()):
        # A QImage obtained from the previous QPixmap can keep a complete
        # second 4K frame alive until another paint, even after Alt+Tab.
        overlay._palette_frame_key = None
        overlay._palette_image = QtGui.QImage()
        overlay._palette_cache = {}
    if pixmap is None:
        overlay._render_plan_signature = None
        overlay._render_plan = []
        overlay.screenshot = QtGui.QPixmap()
    else:
        overlay.screenshot = pixmap


def _reset_fullscreen_scene(overlay):
    overlay._settle_timer.stop()
    overlay._live.reset_visible()
    overlay._last_api_frame = None
    overlay._blocks = []
    overlay._last_frame = ()
    overlay._last_layout_signature = ()
    overlay._pending_lines = None
    overlay._requested_texts = set()
    overlay._confirmation_due = False
    overlay._empty_ocr_frames = 0
    overlay._unchanged_ticks = 0
    _set_fullscreen_frame(overlay)


class GameFullscreenOverlay(QtWidgets.QWidget):
    """Continuous positional OCR over one monitor with a click-through overlay."""

    translation_ready = QtCore.pyqtSignal(int, object, str, bool)

    def __init__(self, source_language, target_language, target_window=0, screen=None):
        super().__init__()
        from ocr import get_cached_ocr_config

        self.config = deepcopy(get_cached_ocr_config())
        self.engine = self.config.get('translator_engine', 'Google')
        self.paused = False
        self._target_suspended = False
        self._live = LiveTextState()
        self._requested_texts = set()
        self.language = str(self.config.get("interface_language", "en"))
        self.source_language = str(source_language or "en")
        self.target_language = str(target_language or "ru")
        self.target_window = int(target_window or 0)
        if _window_belongs_to_this_process(self.target_window):
            self.target_window = 0
        self.interval_ms = max(
            650,
            min(10000, int(self.config.get("game_capture_interval_ms", 850))),
        )
        self.similarity = max(
            0.72,
            min(0.98, float(self.config.get("game_text_similarity", 0.90))),
        )
        self.opacity = max(
            45,
            min(100, int(self.config.get("game_overlay_opacity", 88))),
        )
        self._ocr_busy = False
        self._capture_busy = False
        self._ocr_generation = 0
        self._ocr_retry_at = 0
        self._active_ocr_worker = None
        self._active_capture_worker = None
        self._closed = False
        self._translation_busy = False
        self._workers = set()
        self._revision = 0
        self._last_frame = ()
        self._last_api_frame = None
        self._unchanged_ticks = 0
        self._last_layout_signature = ()
        self._pending_lines = None
        self._translation_cancel = None
        self._queued_translation = None
        self._deferred_translation = None
        self._confirmation_due = False
        self._empty_ocr_frames = 0
        self._blocks = []
        self._has_shown_translation = False
        self._status = game_text(self.language, "waiting")
        self._status_is_error = False
        self._ocr_scale_x = 1.0
        self._ocr_scale_y = 1.0
        self.screenshot = QtGui.QPixmap()

        cursor = QtGui.QCursor.pos()
        window_rect = _window_rect(self.target_window)
        anchor = window_rect.center() if not window_rect.isNull() else cursor
        self._screen = screen or (
            QtWidgets.QApplication.screenAt(anchor)
            or QtWidgets.QApplication.primaryScreen()
        )
        self._display_geometry = self._screen.geometry()
        self._display_ratio = self._screen.devicePixelRatio()
        self.setGeometry(self._display_geometry)
        flags = (
            QtCore.Qt.Tool
            | QtCore.Qt.FramelessWindowHint
            | QtCore.Qt.WindowStaysOnTopHint
        )
        transparent_input = getattr(QtCore.Qt, "WindowTransparentForInput", None)
        if transparent_input is not None:
            flags |= transparent_input
        self.setWindowFlags(flags)
        _keep_overlay_visible_without_focus(self)
        from windows_overlay import configure_surface
        configure_surface(self, windows=platform_support.IS_WINDOWS)
        self.setAttribute(QtCore.Qt.WA_NoSystemBackground, True)
        self.setAttribute(QtCore.Qt.WA_ShowWithoutActivating, True)
        self.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents, True)
        self.setWindowIcon(QtGui.QIcon())
        self.translation_ready.connect(self._apply_translation)

        self._update_capture_shape()
        _show_dynamic_window(self)
        self._capture_excluded = _exclude_from_windows_capture(self)
        self.controls = GameSessionControls(self)
        self._settle_timer = QtCore.QTimer(self)
        self._settle_timer.setSingleShot(True)
        self._settle_timer.setInterval(180)
        self._settle_timer.timeout.connect(self._scan_once)
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(self.interval_ms)
        self._timer.timeout.connect(self._scan_once)
        self._timer.start()
        QtWidgets.QApplication.instance().screenRemoved.connect(self._screen_removed)
        self._screen.geometryChanged.connect(self._display_changed)
        self._screen.logicalDotsPerInchChanged.connect(self._display_changed)
        self._screen.physicalDotsPerInchChanged.connect(self._display_changed)
        self._initial_scan_timer = _schedule_initial_scan(self, 220, self._scan_once)
        from ocr_readiness import begin_activity
        begin_activity(f'game-fullscreen:{id(self)}', self.config.get('ocr_engine', ''))

    def _target_is_active(self):
        if not bool(self.config.get("game_pause_when_inactive", True)):
            return True
        if not self.target_window or not (platform_support.IS_WINDOWS or platform_support.IS_MAC):
            return True
        if platform_support.IS_MAC:
            from macos_desktop import window_application_is_active
            return window_application_is_active(self.target_window)
        if _window_is_minimized(self.target_window):
            return False
        return _foreground_window() == self.target_window

    def _set_status(self, key, error=False):
        if hasattr(self, 'controls'):
            self.controls.label.setToolTip(game_text(self.language, key))
        if key in {'paused', 'paused_manual'}:
            self._status = ''
            self._status_is_error = False
            self.update()
            return
        # Normal scan phases can change several times per second. Painting all
        # of them made the empty full-screen overlay flash. Once translations
        # exist, keep them stable and repaint only for results or real states.
        if key in {"scanning", "translating", "waiting", "no_text"}:
            was_error = self._status_is_error
            if was_error or (not self._blocks and not self._status):
                self._status = game_text(self.language, "waiting")
            self._status_is_error = False
            if was_error:
                self.update()
            return
        self._status = game_text(self.language, key)
        self._status_is_error = bool(error)
        self.update()

    def _screen_removed(self, screen):
        if not self._closed and screen is self._screen:
            self.close()

    def _display_changed(self):
        if self._closed:
            return
        try:
            geometry = self._screen.geometry()
            density = self._screen.devicePixelRatio()
            available = self._screen.availableGeometry()
        except RuntimeError:
            self.close()
            return
        if geometry == self._display_geometry and density == self._display_ratio:
            return
        # OCR boxes are physical pixels of the previous monitor layout. Do
        # not paint an old worker's result using the new logical viewport.
        _cancel_game_session(self)
        self._display_geometry, self._display_ratio = geometry, density
        _reset_fullscreen_scene(self)
        self.setGeometry(geometry)
        if not available.contains(self.controls.geometry()):
            self.controls.move(available.center().x() - self.controls.width() // 2, available.top() + 12)
        self.update()
        notify_current_activity('idle', f'live:{id(self)}', only_if_busy=True)

    def _clear_inactive_scene(self):
        _reset_fullscreen_scene(self)
        self._set_status("paused")

    def _grab_screen(self):
        local = QtCore.QRect(QtCore.QPoint(), self._screen.geometry().size())
        return _grab_game_pixels(self, (self, self.controls), self._screen, local)

    def _scan_once(self):
        if (self._closed or self.paused or not _game_target_available(self)
                or self._capture_busy or self._ocr_busy
                or (self._ocr_retry_at and time.monotonic() < self._ocr_retry_at)):
            return
        if platform_support.IS_MAC:
            try:
                _start_macos_capture(self, self._screen, self._screen.geometry())
            except Exception:
                logging.getLogger('clickntranslate.game').exception('Unable to start macOS capture')
                self._set_status('capture_error', error=True)
            return
        try:
            pixmap = _grab_game_frame(self, self._grab_screen)
            if pixmap is None:
                return
            if pixmap.isNull():
                self._set_status("capture_error", error=True)
                return
            self._process_frame(pixmap.toImage())
        except Exception:
            logging.getLogger('clickntranslate.game').exception('Live screen capture failed')
            self._set_status('capture_error', error=True)

    @QtCore.pyqtSlot(object, str)
    def _on_macos_capture(self, image, error):
        if (self._closed or self.paused or _stop_on_lost_screen_access(self)
                or not _game_target_available(self)):
            return
        generation = self._ocr_generation
        self._display_changed()
        if (not _current_game_capture(self, generation)
                or not _mac_capture_matches_display(self, self._screen, self._display_geometry)):
            return
        if error:
            self._set_status('capture_error', error=True)
            self._status += ': ' + error
            return
        try:
            self._process_frame(image)
        except Exception:
            logging.getLogger('clickntranslate.game').exception('Full-screen OCR frame failed')
            self._set_status('ocr_error', error=True)

    @QtCore.pyqtSlot()
    def _capture_finished(self):
        _finish_game_worker(self, self.sender(), 'capture')

    def _needs_fullscreen_background(self):
        # On translucent surfaces, a status badge without translated labels
        # never samples desktop pixels. Windows composites the badge itself.
        return (self._empty_ocr_frames < 2
                or (platform_support.IS_WINDOWS and (not self._has_shown_translation or self._status_is_error)))

    def _process_frame(self, image):
        fingerprint = game_frame_fingerprint(image, width=192, height=108)
        scan = live_frame_changed(self._last_frame, fingerprint)
        if not scan:
            self._unchanged_ticks += 1
            # Honor a scheduled confirmation even if this tick is delayed
            # past the stability deadline. Recomputing settling(now) at this
            # point would skip the only scan capable of dispatching it.
            scan = (self._unchanged_ticks >= max(1, round(10000 / self.interval_ms))
                    or self._empty_ocr_frames == 1 or self._confirmation_due)
        # Background sampling needs the latest pixels even on skipped ticks,
        # unless two consecutive reads confirmed there is nothing to paint.
        if scan or self._needs_fullscreen_background():
            pixmap = QtGui.QPixmap.fromImage(image)
            _set_fullscreen_frame(self, pixmap)
            geometry = self._screen.geometry()
            self._ocr_scale_x = pixmap.width() / max(1, geometry.width())
            self._ocr_scale_y = pixmap.height() / max(1, geometry.height())
        elif not self.screenshot.isNull():
            _set_fullscreen_frame(self)
        if not scan:
            self._set_status("waiting")
            return
        self._unchanged_ticks = 0
        self._last_frame = fingerprint
        self._confirmation_due = False
        self._set_status("scanning")
        self._start_position_ocr(image)

    def _start_position_ocr(self, image):
        from ocr import create_position_ocr_worker
        worker = create_position_ocr_worker(image, self.source_language, self.config.get("ocr_engine"))
        if worker is None:
            self._set_status("ocr_error", error=True)
            return
        self._ocr_busy = True
        self._active_ocr_worker = worker
        self._workers.add(worker)
        worker.request_config = self.config
        worker.translation_target_code = self.target_language
        worker.live_region = True
        worker.previous_frame = self._last_api_frame
        self._last_api_frame = None
        _connect_game_worker_result(self, worker, worker.result_ready, '_on_position_ocr_result', 'ocr')
        worker.finished.connect(self._position_ocr_finished)
        worker.finished.connect(worker.deleteLater)
        _start_game_worker(self, worker, 'ocr')

    @QtCore.pyqtSlot(object)
    def _on_position_ocr_result(self, lines):
        from ocr import _group_screen_ocr_lines

        if self._closed or self.paused or not _game_target_available(self):
            return
        if _back_off_cloud_ocr(self):
            self._revision += 1
            _discard_game_translation(self)
            _reset_fullscreen_scene(self)
            self._set_status('ocr_error', error=True)
            from styled_dialogs import tooltip_text
            if hasattr(self, 'controls'):
                self.controls.label.setToolTip(tooltip_text(self._active_ocr_worker.error_message))
            return
        direct_values = getattr(lines, 'translations', None)
        # Vision providers already return paragraph bounds and matching
        # translations; regrouping would invalidate that correspondence.
        grouped = (lines if direct_values is not None else _group_screen_ocr_lines(
            lines, join_paragraphs=self.config.get('ocr_join_paragraphs', True) is True))
        viewport = QtCore.QRectF(0, 0, self.width() * self._ocr_scale_x, self.height() * self._ocr_scale_y)
        visible, visible_translations = [], None if direct_values is None else []
        for index, item in enumerate(grouped):
            text = normalize_game_ocr_text(item[4])
            if not _is_readable_game_text(text) or not viewport.intersects(QtCore.QRectF(*item[:4])):
                continue
            visible.append((*item[:4], text))
            if visible_translations is not None:
                visible_translations.append(direct_values[index] if index < len(direct_values) else '')
        grouped = visible
        now = time.monotonic()
        self._live.observe(grouped, now, translations=visible_translations)
        # Preserve the frame's individual boxes and their translations together.
        # A layout containing only filtered noise is also visually empty.
        self._last_api_frame = _cloud_frame_for_reuse(self._active_ocr_worker, lines, empty=not grouped)
        if not grouped:
            self._empty_ocr_frames += 1
            self._last_layout_signature = ()
            self._pending_lines = []
            if self._translation_cancel is not None:
                self._translation_cancel.set()
            if self._blocks and self._empty_ocr_frames >= 2:
                self._blocks = []
                self._last_layout_signature = ()
                self.update()
            if getattr(self._active_ocr_worker, 'error_message', ''):
                self._set_status('ocr_error', error=True)
            else:
                self._set_status("no_text")
            if not self._needs_fullscreen_background():
                _set_fullscreen_frame(self)
            if self._empty_ocr_frames == 1:
                self._settle_timer.start()
            return
        self._empty_ocr_frames = 0
        # A camera movement/scroll changes coordinates without requiring another
        # translation. Render only text that belongs to the newest OCR frame.
        blocks = self._live.blocks()
        if blocks != self._blocks:
            previous, self._blocks = self._blocks, blocks
            if direct_values is not None and blocks:
                self._has_shown_translation = True
                self._status_is_error = False
                self._save_completed_screen(previous)
            self.update()
        pending = set(self._live.pending(now))
        self._last_layout_signature = tuple(sorted(pending))
        # A newer frame supersedes even a previously confirmed batch. It may
        # already be translated, or contain only a transient new label.
        self._pending_lines = None
        if pending:
            self._start_block_translation([item for item in grouped if item[4] in pending])
        elif self._translation_busy and not self._live.needs_any(self._requested_texts):
            if self._translation_cancel is not None:
                self._translation_cancel.set()
        self._confirmation_due = self._live.settling(now)
        if self._confirmation_due:
            self._settle_timer.start()
        else:
            self._settle_timer.stop()
        self._set_status("waiting")

    @QtCore.pyqtSlot()
    def _position_ocr_finished(self):
        worker = self.sender()
        if not _finish_game_worker(self, worker, 'ocr'):
            return
        if self._deferred_translation is not None:
            result, self._deferred_translation = self._deferred_translation, None
            self._apply_translation(*result)

    def _start_block_translation(self, lines):
        if self._translation_busy:
            self._pending_lines = list(lines)
            if self._translation_cancel is not None and not self._live.needs_any(self._requested_texts):
                self._translation_cancel.set()
            return
        # Duplicate labels share one request, then expand to every current box.
        lines = list({normalize_game_ocr_text(item[4]): item for item in lines}.values())
        if not lines:
            return
        self._pending_lines = None
        self._requested_texts = {normalize_game_ocr_text(item[4]) for item in lines}
        self._translation_busy = True
        notify_current_activity('busy', f'live:{id(self)}')
        cancelled = self._translation_cancel = threading.Event()
        engine = self.engine
        request_config = self.config
        source_language, target_language = self.source_language, self.target_language
        language = self.language
        owner_ref = weakref.ref(self)
        self._revision += 1
        revision = self._revision
        self._set_status("translating")

        def work():
            if cancelled.is_set():
                _deliver_game_translation(owner_ref, revision, [], '', True)
                return
            error = ""
            try:
                from ocr import _translate_screen_with_engine

                ordered_texts = [normalize_game_ocr_text(item[4]) for item in lines]
                translated_values = _translate_screen_with_engine(
                    ordered_texts, source_language, target_language, engine, cancelled.is_set,
                    request_config=request_config)
                if len(translated_values) != len(lines) or any(not str(value or '').strip() for value in translated_values):
                    raise ValueError('The selected provider returned an incomplete live translation')
                blocks = []
                for item, source_text, translated in zip(
                    lines, ordered_texts, translated_values
                ):
                    translated = str(translated).strip()
                    blocks.append((
                        float(item[0]),
                        float(item[1]),
                        float(item[2]),
                        float(item[3]),
                        source_text,
                        translated,
                    ))
                # Publish a coherent translated screen in one update. Partial
                # batches made labels from different moments appear together.
                _deliver_game_translation(owner_ref, revision, blocks, "", True)
            except Exception as exc:
                if not cancelled.is_set():
                    logging.getLogger("clickntranslate.game").exception(
                        "Full-screen game translation failed"
                    )
                error = str(exc) or game_text(language, 'translation_error')
            if error:
                _deliver_game_translation(owner_ref, revision, [], error, True)

        from background_tasks import TRANSLATION_EXECUTOR
        self._queued_translation = work
        if not TRANSLATION_EXECUTOR.submit(work):
            self._apply_translation(revision, [], game_text(self.language, 'translation_error'))

    @QtCore.pyqtSlot(int, object, str, bool)
    def _apply_translation(self, revision, blocks, error, final=True):
        if self._closed or revision != self._revision or self.paused or not _game_target_available(self):
            return
        if final:
            self._queued_translation = None
        if self._ocr_busy:
            self._deferred_translation = (revision, blocks, error, final)
            return
        self._translation_busy = not bool(final)
        was_cancelled = self._translation_cancel is not None and self._translation_cancel.is_set()
        if final:
            self._translation_cancel = None
        queued, self._pending_lines = self._pending_lines, None
        if error and not was_cancelled:
            # A shared HUD label kept the previous request alive. Give the
            # newer confirmed screen its first attempt, without retrying an
            # identical failed batch on each completion.
            if final and queued and any(item[4] not in self._requested_texts for item in queued):
                self._start_block_translation(queued)
                return
            notify_current_activity('error', f'live:{id(self)}')
            self._last_layout_signature = ()
            self._set_status("translation_error", error=True)
            return
        if blocks:
            self._live.remember((item[4], item[5]) for item in blocks)
        if was_cancelled and self._empty_ocr_frames:
            # OCR owns both the two-blank confirmation and any capture error.
            if final:
                notify_current_activity('idle', f'live:{id(self)}', only_if_busy=True)
            return
        self._blocks = self._live.blocks()
        if self._blocks:
            self._has_shown_translation = True
            self._status_is_error = False
        self.update()
        self._set_status("waiting")
        if final and blocks and not was_cancelled:
            self._save_completed_screen()
        if final:
            notify_current_activity('idle' if was_cancelled else ('success' if blocks else 'error'),
                                    f'live:{id(self)}')
            pending = set(self._live.pending(time.monotonic()))
            if pending:
                self._start_block_translation([item for item in self._live.lines if item[4] in pending])

    def _save_completed_screen(self, previous=()):
        # Cached and direct labels may render before the rest of the dialogue.
        # Save one coherent frame, ignoring a change of position alone.
        blocks = self._blocks
        if (not blocks or len(blocks) != len(self._live.lines)
                or self.config.get('history', True) is not True):
            return
        if len(previous) == len(blocks) and all(
                old[4:] == current[4:] for old, current in zip(previous, blocks)):
            return
        from ocr import save_translation_history
        source = "\n".join(block[4] for block in blocks)
        translated = "\n".join(block[5] for block in blocks)
        save_translation_history(source, translated, self.target_language)

    def _toggle_pause(self):
        self.paused = not self.paused
        self._ocr_retry_at = 0
        from ocr_readiness import begin_activity, end_activity
        owner = f'game-fullscreen:{id(self)}'
        if self.paused:
            _cancel_game_session(self)
            end_activity(owner)
        else:
            begin_activity(owner, self.config.get('ocr_engine', ''))
        self.controls.pause_button.setText(game_text(self.language, 'resume' if self.paused else 'pause'))
        self.controls.pause_button.setToolTip(self.controls.pause_button.text())
        self.controls.pause_button.setAccessibleName(self.controls.pause_button.text())
        if self.paused:
            notify_current_activity('idle', f'live:{id(self)}', only_if_busy=True)
        _reset_fullscreen_scene(self)
        if self._translation_cancel is not None:
            self._translation_cancel.set()
        if self.paused:
            self._set_status('paused_manual')
        self.update()
        if not self.paused:
            self._scan_once()

    def _layout_translation_blocks(self):
        from ocr import FullScreenTranslateOverlay, _layout_screen_translation_blocks
        signature = (tuple(self._blocks), self.width(), self.height(), self._ocr_scale_x,
                     self._ocr_scale_y, self.logicalDpiX(), self.logicalDpiY(),
                     self.devicePixelRatioF(), self.config.get('game_show_original_text', False))
        if getattr(self, '_render_plan_signature', None) == signature:
            return self._render_plan
        rendered_blocks = []
        for x, y, width, height, source, translated in self._blocks:
            source_rect = QtCore.QRectF(
                x / self._ocr_scale_x,
                y / self._ocr_scale_y,
                width / self._ocr_scale_x,
                height / self._ocr_scale_y,
            )
            display = f'{source}  →  {translated}' if self.config.get('game_show_original_text', False) else translated
            rendered_blocks.append((source_rect, source, display))

        painted_blocks = _layout_screen_translation_blocks(
            rendered_blocks, self.height(), partial(FullScreenTranslateOverlay._translation_block_layout, self))
        self._render_plan_signature, self._render_plan = signature, painted_blocks
        return painted_blocks

    def _visible_status_rect(self):
        if not self._status or not ((not self._blocks and not self._has_shown_translation) or self._status_is_error):
            return QtCore.QRectF()
        font = QtGui.QFont('Segoe UI', 10, QtGui.QFont.DemiBold)
        width = min(self.width() - 24, QtGui.QFontMetrics(font).horizontalAdvance(self._status) + 24)
        return QtCore.QRectF(self.width() - width - 12, 12, width, 30)

    def _update_capture_shape(self):
        if not platform_support.IS_WINDOWS or not hasattr(self, '_blocks'):
            return
        from windows_overlay import rounded_region, set_surface_region
        region = QtGui.QRegion()
        for source_rect, _source, _translated, layout in self._layout_translation_blocks():
            if layout[0].isEmpty():
                continue
            region |= QtGui.QRegion(layout[0].toAlignedRect())
            region |= QtGui.QRegion(source_rect.adjusted(-2, -2, 2, 2).toAlignedRect())
        status_rect = self._visible_status_rect()
        if not status_rect.isEmpty():
            region |= rounded_region(status_rect, 9)
        set_surface_region(self, region, windows=True)

    def update(self, *args):
        self._update_capture_shape()
        super().update(*args)

    def paintEvent(self, _event):
        from ocr import FullScreenTranslateOverlay

        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.setRenderHint(QtGui.QPainter.TextAntialiasing)
        if platform_support.IS_WINDOWS and not self.screenshot.isNull():
            # The native mask exposes only translated rectangles. Repaint their
            # source first so adjustable backgrounds retain their appearance.
            painter.drawPixmap(self.rect(), self.screenshot)
        painted_blocks = self._layout_translation_blocks()

        # Exactly the same two-pass in-place renderer as ordinary full-screen
        # translation: local replacement backgrounds first, then every line.
        # Mask the source glyphs opaquely before applying the adjustable plate
        # opacity. Otherwise the original bleeds through the new text in games.
        for source_rect, source, translated, layout in painted_blocks:
            if layout[0].isEmpty():
                continue
            background, _ = self._replacement_palette(source_rect.adjusted(-2, -2, 2, 2))
            background.setAlpha(255)
            painter.fillRect(source_rect.adjusted(-2, -2, 2, 2).intersected(QtCore.QRectF(self.rect())), background)
        for source_rect, source, translated, layout in painted_blocks:
            FullScreenTranslateOverlay._paint_block(
                self,
                painter,
                source_rect,
                source,
                translated,
                layout=layout,
                draw_text=False,
            )
        for source_rect, source, translated, layout in painted_blocks:
            FullScreenTranslateOverlay._paint_block(
                self,
                painter,
                source_rect,
                source,
                translated,
                layout=layout,
                draw_background=False,
            )

        # A passive status appears until the first result or on errors. Normal
        # scan phases do not change the surface or resize the separate controls.
        status_rect = self._visible_status_rect()
        if not status_rect.isEmpty():
            status_font = QtGui.QFont("Segoe UI", 10, QtGui.QFont.DemiBold)
            painter.setFont(status_font)
            painter.setPen(QtGui.QPen(QtGui.QColor(126, 103, 153, 210), 1))
            painter.setBrush(
                QtGui.QColor(74, 25, 31, 232)
                if self._status_is_error
                else QtGui.QColor(14, 15, 21, 224)
            )
            painter.drawRoundedRect(status_rect, 9, 9)
            painter.setPen(QtGui.QColor(245, 240, 250))
            painter.drawText(status_rect, QtCore.Qt.AlignCenter, self._status)
        painter.end()

    def _replacement_palette(self, rect_f):
        """Use full-screen replacement colours with the Gaming opacity."""
        from ocr import FullScreenTranslateOverlay

        background, foreground = FullScreenTranslateOverlay._replacement_palette(
            self, rect_f
        )
        background.setAlpha(round(255 * self.opacity / 100))
        return background, foreground

    def closeEvent(self, event):
        global _game_fullscreen_ref
        from ocr_readiness import end_activity
        end_activity(f'game-fullscreen:{id(self)}')
        notify_current_activity('idle', f'live:{id(self)}', only_if_busy=True)
        self._initial_scan_timer.stop()
        self._timer.stop()
        _reset_fullscreen_scene(self)
        self._closed = True
        self.controls.close()
        self.controls.deleteLater()
        self._revision += 1
        _discard_game_translation(self)
        _retire_game_workers(self)
        if _game_fullscreen_ref is self:
            _game_fullscreen_ref = None
            from mode_coordinator import release_mode
            release_mode('game')
        super().closeEvent(event)
        self.deleteLater()


_game_selector_ref = None
_game_overlay_refs = []
_game_fullscreen_ref = None
_lingering_workers = set()


def _show_game_selector(target_window=0):
    global _game_selector_ref
    if _game_selector_ref is not None:
        try:
            _game_selector_ref.close()
        except RuntimeError:
            pass
    from dynamic_workspace import PairedRegionSelector
    _game_selector_ref = PairedRegionSelector(target_window)
    return _game_selector_ref


def _begin_game_session(regions, source_language, target_language, target_window=0, *, output_regions=None, output_styles=None, template_name=''):
    global _game_overlay_refs
    for overlay in list(_game_overlay_refs):
        try:
            overlay.close()
        except RuntimeError:
            pass
    _game_overlay_refs = []
    if isinstance(regions, QtCore.QRect):
        regions = [regions]
    for index, region in enumerate(regions or ()):
        if not isinstance(region, QtCore.QRect) or region.isNull():
            continue
        factory = GameTranslationOverlay
        options = {}
        if output_regions is not None:
            if index >= len(output_regions) or not isinstance(output_regions[index], QtCore.QRect) or output_regions[index].isEmpty():
                continue
            from dynamic_workspace import PairedTranslationOverlay
            factory = PairedTranslationOverlay
            options = {'output_region': output_regions[index],
                       'style': output_styles[index] if output_styles and index < len(output_styles) else None}
        overlay = factory(
            region,
            source_language,
            target_language,
            target_window,
            start_delay_ms=index * 160,
            **options,
        )
        _game_overlay_refs.append(overlay)
    if _game_overlay_refs:
        if output_regions is not None:
            from dynamic_workspace import OutputControls
            OutputControls(_game_overlay_refs, template_name)
        _schedule_game_focus_handoff(target_window, tuple(_game_overlay_refs))
    if not _game_overlay_refs:
        try:
            from mode_coordinator import release_mode
            release_mode("game")
        except Exception:
            pass
    return tuple(_game_overlay_refs)


def _schedule_game_focus_handoff(target_window, overlays):
    if not (platform_support.IS_MAC or platform_support.IS_WINDOWS) or not target_window:
        return

    def handoff():
        # Cocoa may activate our app while the new panels are being mapped.
        # Return focus after their creation, before the first capture, and
        # only for a session that has not been closed in the meantime.
        if not any((overlay in _game_overlay_refs or overlay is _game_fullscreen_ref)
                   and not overlay._closed and not overlay.paused
                   for overlay in overlays):
            return
        try:
            if platform_support.IS_MAC:
                from macos_desktop import return_focus_to_window_application
                restored = return_focus_to_window_application(target_window)
            else:
                api = ctypes.WinDLL('user32', use_last_error=True)
                api.SetForegroundWindow.argtypes = [wintypes.HWND]
                api.SetForegroundWindow.restype = wintypes.BOOL
                restored = bool(api.SetForegroundWindow(target_window))
            logging.getLogger('clickntranslate.game').debug(
                'Live overlay focus handoff; window=%s, restored=%s', target_window, restored)
        except Exception:
            logging.getLogger('clickntranslate.game').exception('Unable to return overlay focus')

    QtCore.QTimer.singleShot(80, handoff)


def _begin_fullscreen_game_session(source_language, target_language, target_window=0, screen=None):
    global _game_fullscreen_ref
    if _game_fullscreen_ref is not None:
        try:
            _game_fullscreen_ref.close()
        except RuntimeError:
            pass
    _game_fullscreen_ref = GameFullscreenOverlay(
        source_language,
        target_language,
        target_window,
        screen=screen,
    )
    _schedule_game_focus_handoff(target_window, (_game_fullscreen_ref,))
    return _game_fullscreen_ref


def game_mode_active():
    widgets = (_game_selector_ref, _game_fullscreen_ref, *_game_overlay_refs)
    for widget in widgets:
        try:
            if widget is not None and widget.isVisible():
                return True
        except RuntimeError:
            continue
    return False


def stop_game_mode():
    global _game_selector_ref, _game_overlay_refs, _game_fullscreen_ref
    widgets = (_game_selector_ref, _game_fullscreen_ref, *_game_overlay_refs)
    for widget in widgets:
        if widget is None:
            continue
        try:
            widget.close()
        except RuntimeError:
            pass
    _game_selector_ref = None
    _game_overlay_refs = []
    _game_fullscreen_ref = None
    try:
        from mode_coordinator import release_mode
        release_mode("game")
    except Exception:
        pass


def toggle_game_mode():
    """Choose source/output pairs for live translation; repeat to stop."""
    from mode_coordinator import release_mode, request_mode

    if not request_mode("game", stop_game_mode):
        return None
    if platform_support.IS_LINUX and platform_support.is_wayland():
        from ocr import get_cached_ocr_config
        language = get_cached_ocr_config().get("interface_language", "en")
        QtWidgets.QMessageBox.information(
            None,
            game_text(language, "title"),
            game_text(language, "wayland_error"),
        )
        release_mode("game")
        return None
    target_window = _foreground_window()
    if _window_belongs_to_this_process(target_window):
        target_window = 0
    return _show_game_selector(target_window)
