"""Lossless request planning shared by document and plain-text translation."""
import re
import unicodedata


_INVALID_PROVIDER_TEXT = re.compile(r'[\x00\ud800-\udfff]')


def valid_provider_text(value):
    """Reject NUL and lone surrogate escapes before caching or handing text to Qt."""
    return isinstance(value, str) and not _INVALID_PROVIDER_TEXT.search(value)


def completion_percent(done, total):
    """Progress by completed request parts, never an estimate of elapsed time."""
    return max(0, min(100, int(done * 100 // total))) if total > 0 else 0


# These are conservative client budgets, not claimed service-wide quotas.
# MyMemory's documented limit is specifically 500 UTF-8 bytes.
PROVIDER_BYTE_LIMITS = {
    'google': 1500, 'lingva': 1500, 'libretranslate': 1500,
    'mymemory': 500, 'hymt': 1000,
}
ARGOS_CHAR_LIMIT = 1800
_PARAGRAPH_END = re.compile(r'(?:\r?\n[ \t]*){2,}')
# All boundary rules need whitespace or standalone CJK punctuation inside
# the budget plus one lookahead character. OCR noise often has neither.
_POSSIBLE_BOUNDARY = re.compile(r'[\s。！？…]')
# Match punctuation before testing its predecessor, letting the regex engine
# skip ordinary letters. Only start at the first mark in a punctuation run so a
# missing terminator cannot trigger a quadratic retry on OCR noise.
_SENTENCE_END = re.compile(r'(?:[.!?؟](?<![.!?؟][.!?؟])[.!?؟]*["\'”’»)\]]*(?:\s+|$)|[。！？…]+["\'”’»)\]]*\s*)')
_ABBREVIATIONS = {
    'mr', 'mrs', 'ms', 'dr', 'prof', 'sr', 'jr', 'st', 'vs', 'etc',
    'e.g', 'i.e', 'т.д', 'т.п', 'т.е', 'т.к', 'г', 'ул', 'д', 'стр', 'рис',
}
_WORD_BEFORE_DOT = re.compile(r'[\w.]+$')
# One extra character distinguishes a longer word ending in an abbreviation.
# The second covers the optional terminal newline accepted by the $ anchor.
_TOKEN_SPAN = max(map(len, _ABBREVIATIONS)) + 2


def provider_chunks(text, engine, max_chars=None, *, check_cancel=None):
    engine = str(engine or 'google').lower()
    if engine == 'argos':
        return split_text(text, max_chars=ARGOS_CHAR_LIMIT if max_chars is None else max_chars, check_cancel=check_cancel)
    return split_text(text, max_bytes=PROVIDER_BYTE_LIMITS.get(engine, 1500), max_chars=max_chars,
                      check_cancel=check_cancel)


def _cut_at_boundary(window, limit):
    newline = window.rfind('\n', 0, limit)
    if newline >= 0:
        paragraphs = [m for m in _PARAGRAPH_END.finditer(window) if m.end() <= limit]
        if paragraphs:
            return paragraphs[-1].end()
    elif not _POSSIBLE_BOUNDARY.search(window):
        return limit
    sentence_end = 0
    for match in _SENTENCE_END.finditer(window):
        if match.end() > limit:
            continue
        if window[match.start()] == '.':
            end = match.start()
            token = _WORD_BEFORE_DOT.search(window, max(0, end - _TOKEN_SPAN), end)
            token = token.group().lower() if token else ''
            if token in _ABBREVIATIONS or len(token) == 1:
                continue
        sentence_end = match.end()
    if sentence_end:
        return sentence_end
    if newline >= 0:
        return newline + 1
    boundaries = [m.end() for m in re.finditer(r'\s+', window) if m.end() <= limit]
    return boundaries[-1] if boundaries else limit


def _hangul_type(char):
    """Hangul syllable types used by the Unicode grapheme rules GB6–GB8."""
    code = ord(char)
    if 0xAC00 <= code <= 0xD7A3:
        return 'LV' if (code - 0xAC00) % 28 == 0 else 'LVT'
    if 0x1100 <= code <= 0x115F or 0xA960 <= code <= 0xA97C:
        return 'L'
    if 0x1160 <= code <= 0x11A7 or 0xD7B0 <= code <= 0xD7C6:
        return 'V'
    if 0x11A8 <= code <= 0x11FF or 0xD7CB <= code <= 0xD7FB:
        return 'T'
    return None


def _joins_hangul(left, right):
    before = _hangul_type(left)
    if before == 'L':
        return _hangul_type(right) in ('L', 'V', 'LV', 'LVT')
    if before in ('LV', 'V'):
        return _hangul_type(right) in ('V', 'T')
    return before in ('LVT', 'T') and _hangul_type(right) == 'T'


def _avoid_split_cluster(window, limit):
    """Move a hard cut left across common marks, joined emoji and flag pairs."""
    if window[limit - 1] == '\n':
        return limit
    cut = limit
    while cut:
        left, right = window[cut - 1], window[cut]
        if left.isascii() and right.isascii():
            if left == '\r' and right == '\n':
                cut -= 1
            break
        if (unicodedata.category(right).startswith('M')
                or unicodedata.combining(left) == 9  # Indic virama
                or right in ('\u0e33', '\u0eb3')  # Thai and Lao vowel signs
                or right in ('\u200c', '\u200d') or left == '\u200d'
                or _joins_hangul(left, right)
                or '\U0001f3fb' <= right <= '\U0001f3ff'  # skin tones
                or '\U000e0020' <= right <= '\U000e007f'):  # emoji tags
            cut -= 1
            continue
        if '\U0001f1e6' <= right <= '\U0001f1ff':
            start = cut
            while start and '\U0001f1e6' <= window[start - 1] <= '\U0001f1ff':
                start -= 1
            cut -= (cut - start) % 2
        break
    # A single cluster can exceed the server budget. Preserve progress and
    # every code point even in malformed text with a long chain of accents.
    return cut or limit


def split_text(text, *, max_bytes=None, max_chars=None, check_cancel=None):
    """Pack whole paragraphs/sentences first; retain every input character.

    Oversized sentences fall back to line/word boundaries, then Unicode code
    points. Joining the returned pieces always recreates the input exactly.
    The optional callback may raise between windows to cancel the whole plan.
    """
    for limit in (max_bytes, max_chars):
        if limit is not None and (isinstance(limit, bool) or not isinstance(limit, int) or limit < 1):
            raise ValueError('Translation chunk limits must be positive integers')
    if max_bytes is None and max_chars is None:
        raise ValueError('A translation chunk limit is required')
    text = str(text or '')
    parts = []
    offset = 0
    while offset < len(text):
        if check_cancel is not None:
            check_cancel()
        length = min(x for x in (max_bytes, max_chars, len(text) - offset) if x is not None)
        window = text[offset:offset + length]
        if max_bytes is not None:
            window = window.encode('utf-8')[:max_bytes].decode('utf-8', errors='ignore')
        if not window:
            raise ValueError('The byte limit cannot fit one Unicode character')
        cut = len(window)
        if offset + cut < len(text):
            # Include one lookahead character so punctuation at the budget's
            # edge isn't mistaken for the end of a decimal or abbreviation.
            inspected = text[offset:offset + cut + 1]
            cut = _avoid_split_cluster(inspected, _cut_at_boundary(inspected, cut))
        parts.append(text[offset:offset + cut])
        offset += cut
    return parts


def restore_boundary_whitespace(source, translation):
    if not source.strip():
        return source
    leading = source[:len(source) - len(source.lstrip())]
    trailing = source[len(source.rstrip()):]
    return leading + translation.strip() + trailing
