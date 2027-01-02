import re
from dataclasses import dataclass


LOCALIZED_LANGUAGE_NAMES = {
    "en": {
        "en": "English", "ru": "Russian", "de": "German", "fr": "French",
        "es": "Spanish", "it": "Italian", "pt": "Portuguese", "pl": "Polish",
        "uk": "Ukrainian", "tr": "Turkish", "nl": "Dutch", "zh": "Chinese",
        "ja": "Japanese", "ko": "Korean", "ar": "Arabic", "hi": "Hindi",
    },
    "ru": {
        "en": "Английский", "ru": "Русский", "de": "Немецкий", "fr": "Французский",
        "es": "Испанский", "it": "Итальянский", "pt": "Португальский", "pl": "Польский",
        "uk": "Украинский", "tr": "Турецкий", "nl": "Нидерландский", "zh": "Китайский",
        "ja": "Японский", "ko": "Корейский", "ar": "Арабский", "hi": "Хинди",
    },
    "es": {
        "en": "Inglés", "ru": "Ruso", "de": "Alemán", "fr": "Francés",
        "es": "Español", "it": "Italiano", "pt": "Portugués", "pl": "Polaco",
        "uk": "Ucraniano", "tr": "Turco", "nl": "Neerlandés", "zh": "Chino",
        "ja": "Japonés", "ko": "Coreano", "ar": "Árabe", "hi": "Hindi",
    },
    "de": {
        "en": "Englisch", "ru": "Russisch", "de": "Deutsch", "fr": "Französisch",
        "es": "Spanisch", "it": "Italienisch", "pt": "Portugiesisch", "pl": "Polnisch",
        "uk": "Ukrainisch", "tr": "Türkisch", "nl": "Niederländisch", "zh": "Chinesisch",
        "ja": "Japanisch", "ko": "Koreanisch", "ar": "Arabisch", "hi": "Hindi",
    },
    "fr": {
        "en": "Anglais", "ru": "Russe", "de": "Allemand", "fr": "Français",
        "es": "Espagnol", "it": "Italien", "pt": "Portugais", "pl": "Polonais",
        "uk": "Ukrainien", "tr": "Turc", "nl": "Néerlandais", "zh": "Chinois",
        "ja": "Japonais", "ko": "Coréen", "ar": "Arabe", "hi": "Hindi",
    },
    "zh": {
        "en": "英语", "ru": "俄语", "de": "德语", "fr": "法语",
        "es": "西班牙语", "it": "意大利语", "pt": "葡萄牙语", "pl": "波兰语",
        "uk": "乌克兰语", "tr": "土耳其语", "nl": "荷兰语", "zh": "中文",
        "ja": "日语", "ko": "韩语", "ar": "阿拉伯语", "hi": "印地语",
    },

    'pt': {'en': 'Inglês',
     'ru': 'Russo',
     'de': 'Alemão',
     'fr': 'Francês',
     'es': 'Espanhol',
     'it': 'Italiano',
     'pt': 'Português',
     'pl': 'Polonês',
     'uk': 'Ucraniano',
     'tr': 'Turco',
     'nl': 'Holandês',
     'zh': 'Chinês',
     'ja': 'Japonês',
     'ko': 'Coreano',
     'ar': 'Árabe',
     'hi': 'Híndi'},
    'it': {'en': 'Inglese',
     'ru': 'Russo',
     'de': 'Tedesco',
     'fr': 'Francese',
     'es': 'Spagnolo',
     'it': 'Italiano',
     'pt': 'Portoghese',
     'pl': 'Polacco',
     'uk': 'Ucraino',
     'tr': 'Turco',
     'nl': 'Olandese',
     'zh': 'Cinese',
     'ja': 'Giapponese',
     'ko': 'Coreano',
     'ar': 'Arabo',
     'hi': 'Hindi'},

    'ar': {'en': 'الإنجليزية',
     'ru': 'الروسية',
     'de': 'الألمانية',
     'fr': 'الفرنسية',
     'es': 'الإسبانية',
     'it': 'الإيطالية',
     'pt': 'البرتغالية',
     'pl': 'البولندية',
     'uk': 'الأوكرانية',
     'tr': 'التركية',
     'nl': 'الهولندية',
     'zh': 'الصينية',
     'ja': 'اليابانية',
     'ko': 'الكورية',
     'ar': 'العربية',
     'hi': 'الهندية'},
    'tr': {'en': 'İngilizce',
     'ru': 'Rusça',
     'de': 'Almanca',
     'fr': 'Fransızca',
     'es': 'İspanyolca',
     'it': 'İtalyanca',
     'pt': 'Portekizce',
     'pl': 'Lehçe',
     'uk': 'Ukraynaca',
     'tr': 'Türkçe',
     'nl': 'Felemenkçe',
     'zh': 'Çince',
     'ja': 'Japonca',
     'ko': 'Korece',
     'ar': 'Arapça',
     'hi': 'Hintçe'},
    'hi': {'en': 'अंग्रेज़ी',
     'ru': 'रूसी',
     'de': 'जर्मन',
     'fr': 'फ़्रेंच',
     'es': 'स्पेनिश',
     'it': 'इतालवी',
     'pt': 'पुर्तगाली',
     'pl': 'पोलिश',
     'uk': 'यूक्रेनी',
     'tr': 'तुर्की',
     'nl': 'डच',
     'zh': 'चीनी',
     'ja': 'जापानी',
     'ko': 'कोरियाई',
     'ar': 'अरबी',
     'hi': 'हिन्दी'},
    'id': {'en': 'Inggris',
     'ru': 'Rusia',
     'de': 'Jerman',
     'fr': 'Prancis',
     'es': 'Spanyol',
     'it': 'Italia',
     'pt': 'Portugis',
     'pl': 'Polandia',
     'uk': 'Ukraina',
     'tr': 'Turki',
     'nl': 'Belanda',
     'zh': 'Mandarin',
     'ja': 'Jepang',
     'ko': 'Korea',
     'ar': 'Arab',
     'hi': 'Hindi'},
}

AUTO_LANGUAGE_NAMES = {
    'en': 'Detect language', 'ru': 'Определить язык', 'de': 'Sprache erkennen',
    'es': 'Detectar idioma', 'fr': 'Détecter la langue', 'zh': '自动检测语言',

    'pt': 'Detectar idioma',
    'it': 'Rileva la lingua',

    'ar': 'اكتشاف اللغة',

    'tr': 'Dili algıla',
    'hi': 'भाषा पहचानें',
    'id': 'Deteksi bahasa',
}


def supports_auto_source(engine):
    """Text detection is a provider capability, not an OCR language."""
    from provider_catalog import API_TRANSLATORS
    key = str(engine or '').lower()
    return key == 'google' or key in API_TRANSLATORS


def valid_translation_source(code, engine):
    return get_language(code) is not None or (code == 'auto' and supports_auto_source(engine))


@dataclass(frozen=True)
class LanguageInfo:
    code: str
    english_name: str
    russian_name: str
    short_label: str
    flag_icon: str
    windows_ocr_tag: str
    tesseract_code: str
    easyocr_code: str = ""
    google_code: str = ""
    lingva_code: str = ""
    libre_code: str = ""
    mymemory_code: str = ""

    def display_name(self, interface_language="en"):
        language_names = LOCALIZED_LANGUAGE_NAMES.get(
            interface_language,
            LOCALIZED_LANGUAGE_NAMES["en"],
        )
        return language_names.get(self.code, self.russian_name if interface_language == "ru" else self.english_name)


LANGUAGES = [
    LanguageInfo("en", "English", "Английский", "EN", "flags/us.svg", "en-US", "eng"),
    LanguageInfo("ru", "Russian", "Русский", "RU", "flags/ru.svg", "ru-RU", "rus"),
    LanguageInfo("de", "German", "Немецкий", "DE", "flags/de.svg", "de-DE", "deu"),
    LanguageInfo("fr", "French", "Французский", "FR", "flags/fr.svg", "fr-FR", "fra"),
    LanguageInfo("es", "Spanish", "Испанский", "ES", "flags/es.svg", "es-ES", "spa"),
    LanguageInfo("it", "Italian", "Итальянский", "IT", "flags/it.svg", "it-IT", "ita"),
    LanguageInfo("pt", "Portuguese", "Португальский", "PT", "flags/pt.svg", "pt-BR", "por"),
    LanguageInfo("pl", "Polish", "Польский", "PL", "flags/pl.svg", "pl-PL", "pol"),
    LanguageInfo("uk", "Ukrainian", "Украинский", "UK", "flags/ua.svg", "uk-UA", "ukr"),
    LanguageInfo("tr", "Turkish", "Турецкий", "TR", "flags/tr.svg", "tr-TR", "tur"),
    LanguageInfo("nl", "Dutch", "Нидерландский", "NL", "flags/nl.svg", "nl-NL", "nld"),
    LanguageInfo("zh", "Chinese", "Китайский", "ZH", "flags/cn.svg", "zh-CN", "chi_sim", google_code="zh-CN", libre_code="zh", mymemory_code="zh-CN"),
    LanguageInfo("ja", "Japanese", "Японский", "JA", "flags/jp.svg", "ja-JP", "jpn"),
    LanguageInfo("ko", "Korean", "Корейский", "KO", "flags/kr.svg", "ko-KR", "kor"),
    LanguageInfo("ar", "Arabic", "Арабский", "AR", "flags/sa.svg", "ar-SA", "ara"),
    LanguageInfo("hi", "Hindi", "Хинди", "HI", "flags/in.svg", "hi-IN", "hin"),
]

from extended_languages import EXTRA_NAMES, EXTRA_OCR_CODES, EXTRA_WINDOWS_TAGS, EXTRA_FLAG_COUNTRIES

for _locale, _names in EXTRA_NAMES.items():
    LOCALIZED_LANGUAGE_NAMES[_locale].update(_names)
for _code, _tesseract in EXTRA_OCR_CODES.items():
    LANGUAGES.append(LanguageInfo(_code, EXTRA_NAMES['en'][_code], EXTRA_NAMES['ru'][_code],
                                  _code.upper(), f'flags/{EXTRA_FLAG_COUNTRIES[_code]}.svg',
                                  EXTRA_WINDOWS_TAGS[_code], _tesseract,
                                  easyocr_code='no' if _code == 'nb' else ''))

LANGUAGE_BY_CODE = {language.code: language for language in LANGUAGES}


def get_language(code):
    return LANGUAGE_BY_CODE.get((code or "").lower())


def language_display_name(code, interface_language="en"):
    if code == 'auto':
        return AUTO_LANGUAGE_NAMES.get(interface_language, AUTO_LANGUAGE_NAMES['en'])
    language = get_language(code)
    return language.display_name(interface_language) if language else str(code or "").upper()


def language_pair_name(source, target, interface_language="en"):
    """Localize the displayed route without changing the source/target codes."""
    src = language_display_name(source, interface_language)
    dst = language_display_name(target, interface_language)
    arrow = "←" if interface_language == "ar" else "→"
    return f"{src} {arrow} {dst}"


def language_english_name(code):
    language = get_language(code)
    return language.english_name if language else str(code or "")


def language_short_label(code):
    language = get_language(code)
    return language.short_label if language else str(code or "").upper()


def language_icon_path(code):
    language = get_language(code)
    if not language:
        return ""
    return "icons/" + language.flag_icon if language.flag_icon else ''


def locale_icon_path(tag):
    """Use the named region for an OS locale and the language flag for a script."""
    from project_paths import resource_root

    language, *subtags = tag.split('-')
    for part in subtags:
        if len(part) == 1:
            break  # Extensions and private subtags do not identify a country.
        if len(part) == 3 and part.isdigit():
            return ''  # UN regions like Latin America span multiple countries.
        if len(part) == 2 and part.isascii() and part.isalpha():
            icon = f'icons/flags/{part.lower()}.svg'
            return icon if (resource_root() / icon).is_file() else ''
    return language_icon_path('zh' if language.lower() == 'yue' else language)


def language_names(interface_language="en"):
    return [language.display_name(interface_language) for language in LANGUAGES]


def language_code_from_name(name, interface_language="en"):
    name = str(name or "")
    if name == 'auto' or name in AUTO_LANGUAGE_NAMES.values():
        return 'auto'
    for language in LANGUAGES:
        if name in (language.english_name, language.russian_name):
            return language.code
    normalized = name.strip().lower()
    localized_names = LOCALIZED_LANGUAGE_NAMES.get(interface_language, {})
    for code, localized_name in localized_names.items():
        if normalized == localized_name.lower():
            return code
    for language in LANGUAGES:
        if normalized == language.code:
            return language.code
    return "en" if interface_language == "en" else "ru"


def windows_ocr_tag(code):
    language = get_language(code)
    return language.windows_ocr_tag if language else str(code or "en-US")


def tesseract_language_code(code):
    if code == "universal":
        return "eng+rus"
    language = get_language(code)
    return language.tesseract_code if language else "eng"


def easyocr_language_code(code):
    language = get_language(code)
    if not language:
        return "en"
    if language.easyocr_code:
        return language.easyocr_code
    from easyocr_models import SDK_ALIASES
    return SDK_ALIASES.get(language.code, language.code)


def easyocr_language_codes(code, include_english=True):
    easy_code = easyocr_language_code(code)
    codes = [easy_code]
    if include_english and easy_code != "en":
        codes.append("en")
    return codes


def translator_api_code(code, engine):
    language = get_language(code)
    if not language:
        return str(code or "")
    engine = (engine or "").lower()
    if engine == "google":
        return language.google_code or language.code
    if engine == "lingva":
        return language.lingva_code or language.google_code or language.code
    if engine == "libretranslate":
        return language.libre_code or language.google_code or language.code
    if engine == "mymemory":
        return language.mymemory_code or language.google_code or language.code
    return language.code


def default_target_for_source(source_code, preferred_target=None, *, previous_source=None):
    """Keep the target or reverse the pair if the user picked that target as source."""
    source_code = (source_code or "en").lower()
    preferred_target = (preferred_target or "").lower()
    if source_code == preferred_target and previous_source:
        preferred_target = previous_source.lower()
    if preferred_target and preferred_target != source_code and preferred_target in LANGUAGE_BY_CODE:
        return preferred_target
    if source_code in {"auto", "universal"}:
        return "ru"
    if source_code != "ru":
        return "ru"
    return "en"


def available_translation_pair(source, target, sources, pairs=None):
    """Resolve a saved pair against ordered sources, keeping its destination.

    An unrestricted translator supports all distinct languages. Offline routes
    are explicit, and the caller has already excluded sources with no routes.
    """
    if not sources:
        return source, target

    def supports(src, dst):
        return src != dst and dst in LANGUAGE_BY_CODE and (pairs is None or (src, dst) in pairs)

    if source in sources and supports(source, target):
        return source, target
    for candidate in sources:
        if supports(candidate, target):
            return candidate, target
    fallback = source if source in sources else sources[0]
    return next((fallback, item.code) for item in LANGUAGES if supports(fallback, item.code))


_LATIN_STOPWORDS = {
    "en": {
        "the", "and", "that", "this", "with", "for", "you", "your", "are", "is", "was", "were",
        "have", "has", "not", "from", "to", "of", "in", "on", "settings", "translate", "translation",
        "file", "open", "save", "cancel", "close", "hello", "world",
    },
    "de": {
        "der", "die", "das", "und", "ist", "nicht", "mit", "fur", "für", "ein", "eine", "ich",
        "sie", "auf", "zu", "von", "den", "dem", "werden", "ubersetzen", "übersetzen", "datei",
        "speichern", "offnen", "öffnen",
    },
    "fr": {
        "le", "la", "les", "des", "du", "un", "une", "et", "est", "pas", "pour", "dans", "que",
        "avec", "vous", "nous", "traduire", "traduction", "fichier", "ouvrir", "enregistrer",
        "fermer",
    },
    "es": {
        "el", "la", "los", "las", "de", "del", "que", "con", "para", "por", "una", "uno", "está",
        "esta", "este", "traducir", "traduccion", "traducción", "archivo", "abrir", "guardar",
        "cerrar",
    },
    "it": {
        "il", "lo", "la", "gli", "le", "di", "che", "con", "per", "una", "uno", "sono", "non",
        "tradurre", "traduzione", "file", "aprire", "salvare", "chiudere",
    },
    "pt": {
        "o", "a", "os", "as", "de", "do", "da", "que", "com", "para", "por", "uma", "um", "não",
        "nao", "traduzir", "traducao", "tradução", "arquivo", "abrir", "salvar", "fechar",
    },
    "pl": {
        "i", "oraz", "jest", "nie", "dla", "się", "sie", "ten", "ta", "to", "plik", "otwórz",
        "otworz", "zapisz", "zamknij", "tlumacz", "tłumacz", "tłumaczenie", "tlumaczenie",
    },
    "tr": {
        "ve", "bir", "bu", "için", "icin", "degil", "değil", "ile", "dosya", "aç", "ac", "kaydet",
        "kapat", "çevir", "cevir", "çeviri", "ceviri",
    },
    "nl": {
        "de", "het", "een", "en", "is", "niet", "voor", "met", "van", "op", "bestand", "openen",
        "opslaan", "sluiten", "vertalen", "vertaling",
    },
}

_CYRILLIC_STOPWORDS = {
    "ru": {
        "и", "в", "во", "не", "что", "он", "на", "я", "с", "со", "как", "а", "то", "все",
        "она", "так", "его", "но", "да", "ты", "к", "у", "же", "вы", "за", "бы", "по", "только",
        "перевод", "перевести", "файл", "открыть", "сохранить", "закрыть", "настройки",
    },
    "uk": {
        "і", "й", "в", "не", "що", "він", "на", "я", "з", "як", "а", "то", "все", "вона",
        "так", "його", "але", "ти", "до", "у", "за", "по", "тільки", "переклад",
        "перекласти", "файл", "відкрити", "зберегти", "закрити", "налаштування",
    },
}

_LATIN_CHAR_HINTS = {
    "de": "äöüß",
    "fr": "àâæçéèêëîïôœùûÿ",
    "es": "áéíñóú¿¡",
    "it": "àèéìíîòóù",
    "pt": "áâãàçéêíóôõú",
    "pl": "ąćęłńóśźż",
    "tr": "çğıöşü",
    "nl": "ĳ",
}

_LATIN_PATTERNS = {
    "en": (" th", "ing", "tion", "you", "ver", "wh"),
    "de": ("sch", "ich", "ein", "ung", "nicht", "der "),
    "fr": ("tion", "ment", "qu", "est ", "les ", "des "),
    "es": ("ción", "que", " los ", " las ", " del ", "para"),
    "it": ("zione", "gli", "che", " per ", " della"),
    "pt": ("ção", "ões", " que ", " para", " dos ", " das "),
    "pl": ("sz", "cz", "rz", "prz", "nie", " się"),
    "tr": ("lar", "ler", "yor", "bir", " için", " değil"),
    "nl": ("ij", "sch", "een", "het", "van ", "voor"),
}


def _letter_tokens(text):
    return re.findall(r"[^\W\d_]+", text.lower(), flags=re.UNICODE)


def _count_range(text, start, end):
    return sum(1 for ch in text if start <= ch <= end)


def _dominant_script_language(text):
    counts = {
        "ja": _count_range(text, "\u3040", "\u30ff"),
        "ko": _count_range(text, "\uac00", "\ud7af"),
        "zh": _count_range(text, "\u4e00", "\u9fff"),
        "ar": _count_range(text, "\u0600", "\u06ff"),
        "hi": _count_range(text, "\u0900", "\u097f"),
        "cyrillic": _count_range(text, "\u0400", "\u04ff"),
    }
    if counts["ja"]:
        return "ja"
    for code in ("ko", "zh", "ar", "hi"):
        if counts[code] >= 2:
            return code
    if counts["cyrillic"] >= max(2, int(len(text) * 0.12)):
        return _detect_cyrillic_language(text)
    return ""


def _detect_cyrillic_language(text):
    lowered = text.lower()
    ukrainian_unique = sum(lowered.count(ch) for ch in "іїєґ")
    russian_unique = sum(lowered.count(ch) for ch in "ыэёъ")
    if ukrainian_unique and ukrainian_unique >= russian_unique:
        return "uk"
    if russian_unique:
        return "ru"

    tokens = _letter_tokens(lowered)
    scores = {"ru": 0, "uk": 0}
    for token in tokens:
        for code, words in _CYRILLIC_STOPWORDS.items():
            if token in words:
                scores[code] += 3 if len(token) > 2 else 1
    if scores["uk"] > scores["ru"]:
        return "uk"
    return "ru"


def _detect_latin_language(text):
    lowered = " " + text.lower() + " "
    tokens = _letter_tokens(lowered)
    if not tokens:
        return "en"

    scores = {code: 0 for code in _LATIN_STOPWORDS}
    for code, chars in _LATIN_CHAR_HINTS.items():
        scores[code] += sum(lowered.count(ch) for ch in chars) * 5
    for code, words in _LATIN_STOPWORDS.items():
        for token in tokens:
            if token in words:
                scores[code] += 3 if len(token) > 2 else 1
    for code, patterns in _LATIN_PATTERNS.items():
        for pattern in patterns:
            scores[code] += lowered.count(pattern) * 2

    best_code, best_score = max(scores.items(), key=lambda item: item[1])
    second_score = sorted(scores.values(), reverse=True)[1]
    if best_score <= 2:
        return "en"
    if len(tokens) <= 3 and best_score - second_score < 3:
        return "en"
    return best_code


def language_likelihood_score(text, language_code):
    """Returns lightweight lexical evidence that text belongs to a language.

    Windows OCR can render the same pixels as plausible characters in every
    installed alphabet. Script matching alone therefore ties (for example,
    Cyrillic text read as Latin). Reuse the detector's stopwords and patterns as
    a tie-breaker without adding a language-detection dependency.
    """
    code = str(language_code or "").lower()
    lowered = " " + str(text or "").lower() + " "
    tokens = _letter_tokens(lowered)
    if not tokens:
        return 0.0

    if code in _LATIN_STOPWORDS:
        score = 0.0
        for ch in _LATIN_CHAR_HINTS.get(code, ""):
            score += lowered.count(ch) * 5.0
        for token in tokens:
            if token in _LATIN_STOPWORDS[code]:
                score += 3.0 if len(token) > 2 else 1.0
        for pattern in _LATIN_PATTERNS.get(code, ()):
            score += lowered.count(pattern) * 2.0
        return score

    if code in _CYRILLIC_STOPWORDS:
        score = 0.0
        for token in tokens:
            if token in _CYRILLIC_STOPWORDS[code]:
                score += 3.0 if len(token) > 2 else 1.0
        if code == "uk":
            score += sum(lowered.count(ch) for ch in "іїєґ") * 4.0
        elif code == "ru":
            score += sum(lowered.count(ch) for ch in "ыэёъ") * 3.0
        return score

    return 0.0


def detect_language_code(text):
    text = str(text or "").strip()
    if not text:
        return "en"
    sample = text[:8000]
    script_language = _dominant_script_language(sample)
    if script_language:
        return script_language
    return _detect_latin_language(sample)

    text = text or ""
    if any("\u4e00" <= ch <= "\u9fff" for ch in text):
        return "zh"
    if any("\u3040" <= ch <= "\u30ff" for ch in text):
        return "ja"
    if any("\uac00" <= ch <= "\ud7af" for ch in text):
        return "ko"
    if any("\u0600" <= ch <= "\u06ff" for ch in text):
        return "ar"
    if any("\u0900" <= ch <= "\u097f" for ch in text):
        return "hi"
    cyrillic_count = sum(1 for ch in text if "\u0400" <= ch <= "\u04ff")
    if cyrillic_count >= max(2, len(text) * 0.2):
        uk_chars = set("іїєґІЇЄҐ")
        if any(ch in uk_chars for ch in text):
            return "uk"
        return "ru"
    lowered = text.lower()
    if any(ch in lowered for ch in "ąćęłńóśźż"):
        return "pl"
    if any(ch in lowered for ch in "ğışİöüç"):
        return "tr"
    if any(ch in lowered for ch in "äöüß"):
        return "de"
    if any(ch in lowered for ch in "àâæçéèêëîïôœùûüÿ"):
        return "fr"
    if any(ch in lowered for ch in "áéíñóúü¿¡"):
        return "es"
    return "en"


def ocr_translate_options(preferred_target=None):
    return [
        (language.code, default_target_for_source(language.code, preferred_target))
        for language in LANGUAGES
    ]
