"""Opt-in local OCR for a known horizontal band.

No model imports, global state, reference text or network. A reader maps a
preprocessed crop and language to (text, confidence in [0,1]). Text is never
spliced between engines. Selection is bounded to one call per engine.
"""
from dataclasses import dataclass
import math
import re
import unicodedata

RAPID = 'rapid'
TESS = 'tess'
LANGUAGES = frozenset('en de es fr it pt pl id tr vi ar fa ru uk ja zh ko'.split())


@dataclass(frozen=True)
class Reading:
    engine: str
    text: str
    confidence: float
    quality: float


@dataclass(frozen=True)
class Decision:
    result: Reading
    first: Reading
    checked: bool
    reason: str


def _script(language):
    if language in ('ar', 'fa'):
        return 'ARABIC'
    if language in ('ru', 'uk'):
        return 'CYRILLIC'
    if language in ('zh', 'ja', 'ko'):
        return 'CJK'
    return 'LATIN'


def prior_features(image, language, height):
    """Fixed-cost probe, blind to the source product, filename and transcript."""
    from PIL import Image
    script = _script(language)
    sample = image.resize((48, 12), Image.Resampling.BOX).convert('L').tobytes()
    ink = sum(x < 160 for x in sample) / len(sample)
    edges = sum(abs(a-b) > 36 for a, b in zip(sample, sample[1:])) / len(sample)
    w, h = image.size
    return (1., float(script == 'CJK'), float(script == 'ARABIC'),
            float(script == 'CYRILLIC'), float(language == 'en'), float(language == 'ko'),
            min(2., max(-2., math.log2(max(1, height) / 40))),
            min(2., max(-2., math.log2(w / max(1, h) / 6))),
            min(2., 6 * ink), min(2., 5 * edges))


def quality_features(base, language, text, confidence):
    letters = [c for c in text if c.isalpha()]
    script = _script(language)
    targets = ('CJK', 'HIRAGANA', 'KATAKANA', 'HANGUL') if script == 'CJK' else (script,)
    unexpected = sum(not unicodedata.name(c, '').startswith(targets) for c in letters)
    length = max(1, len(text))
    # Scores are engine-specific. The floor keeps the log term finite.
    penalty = -math.log(max(.001, 1. - confidence))
    return (*base, (confidence - .8)*5, penalty - 2.,
            min(2., math.log2(length+1) / 2.5), unexpected / max(1, len(letters)),
            sum(c.isdigit() for c in text) / length,
            sum(not c.isalnum() and not c.isspace() for c in text) / length,
            float('\ufffd' in text or any(unicodedata.category(c) == 'Cc' for c in text)))


def _estimate(weights, features):
    z = sum(w * f for w, f in zip(weights, features, strict=True))
    return 1 / (1 + math.exp(-min(40., max(-40., z))))


def primary(base):
    from smart_ocr_weights import ROUTE
    return TESS if _estimate(ROUTE, base) > .5 else RAPID


def reading(engine, raw, base, language):
    from smart_ocr_weights import QUALITY
    value, score = raw
    text = (value or '').strip()
    c = float(score or 0.)
    c = c if math.isfinite(c) and 0 <= c <= 1 else 0.
    q = _estimate(QUALITY[engine], quality_features(base, language, text, c)) if text else 0.
    return Reading(engine, text, c, q)


def _numbers(text):
    return tuple(re.findall(r'[+\-−]?\d+(?:[.,:/٫٬]\d+)*(?:[%٪])?', text))


def conflicts(first, other, language):
    """Do not silently rewrite an existing numeric field or vocalized phrase."""
    a, b = unicodedata.normalize('NFC', first), unicodedata.normalize('NFC', other)
    if _numbers(a) and _numbers(a) != _numbers(b):
        return True
    if language in ('ar', 'fa') and any(unicodedata.combining(ch) for ch in a) and a != b:
        return True
    return False


def decide(base, language, read, *, preferred=None, cancelled=lambda: False,
           strategy='smart', can_retry=None):
    """Evaluate lazily. Exceptions are handled by the adapter, never interpreted as text."""
    if language not in LANGUAGES:
        raise ValueError('A known source language is required')
    if cancelled():
        return None
    engine = preferred or primary(base)
    other = TESS if engine == RAPID else RAPID
    first = reading(engine, read(engine), base, language)
    if cancelled():
        return None
    if strategy == 'single' or (first.text and (strategy == 'empty' or
                                               (strategy == 'smart' and first.quality >= .58))):
        return Decision(first, first, False, 'accepted')
    if can_retry is not None and not can_retry(other, first):
        return Decision(first, first, False, 'budget')
    second = reading(other, read(other), base, language)
    if cancelled():
        return None
    if not first.text:
        return Decision(second if second.text else first, first, True, 'empty')
    if not second.text or first.text == second.text:
        return Decision(first, first, True, 'confirmed' if second.text else 'no_second')
    if conflicts(first.text, second.text, language):
        return Decision(first, first, True, 'protected')
    if second.quality >= first.quality + .13:
        return Decision(second, first, True, 'stronger')
    return Decision(first, first, True, 'unresolved')
