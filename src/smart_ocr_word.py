"""A narrow fallback after an empty or garbled Arabic read. No lexicon or models."""
import re
import unicodedata

# Do not run this on ordinary unmarked words, punctuation-only fields or counters.
_WORD = re.compile(r'[\u0621-\u063a\u0641-\u064a\u064b-\u0652]{3,18}')
_VOWEL = re.compile(r'[\u064b-\u0650\u0652]')


def _confirmed(image, proposal, cancel):
    """Match the entire candidate to the original, including every proposed mark."""
    from smart_ocr_vowels import _verify, _positions, raster
    from PyQt5.QtGui import QGuiApplication
    if not isinstance(QGuiApplication.instance(), QGuiApplication) or QGuiApplication.closingDown():
        return None
    plain = raster.skeleton(proposal)
    if not 3 <= len(plain) <= 7 or not _positions(proposal):
        return None
    ink = raster._ink(image)
    box = ink.getbbox() if ink is not None else None
    if not box:
        return None
    x, y, right, bottom = box
    target = ink.crop((x - 10, y - 18, right + 10, bottom + 18))
    for native in (False, True):
        if cancel():
            return None
        with raster._canvas(max(400, target.width + 28), target.height, {}) as (draw, _):
            match = raster._place(draw, target, proposal, cancel, native)
        if not match or match[3] < .97:
            continue
        face, size, origin, _, _ = match
        font = raster._font(face, size, native)
        with raster._canvas(*target.size, {}) as (draw, painter):
            painter.setFont(font)
            if _verify(target, plain, proposal, font, draw, origin, cancel) == proposal:
                return proposal
    return None


def recover(image, text, read, cancel):
    """Use one existing Rapid session or a leading-stroke hypothesis, never both."""
    if (image is None or not isinstance(text, str) or len(text) > 14
            or not 34 <= image.width <= 235 or not 26 <= image.height <= 104
            or image.width > 3.1 * image.height or cancel()
            or any(ch.isdecimal() for ch in text) or len(_VOWEL.findall(text)) >= 2):
        return text
    # A spurious initial alif may come from the selection edge. Only remove it
    # if at least two marks and every remaining stroke match the source raster.
    if _WORD.fullmatch(text):
        if not text.startswith("ا") or not 4 <= len(text) <= 8:
            return text
        from smart_ocr_vowels import inspect_vowels
        candidate = inspect_vowels(image, text[1:], cancel)
    elif read is not None and not re.search(r'[\u0621-\u064a]{3}', text):
        from arabic_word import word_crop
        patch = word_crop(image, rapid=True)
        if patch is None or cancel():
            return text
        candidate = unicodedata.normalize("NFC", read(patch, cancel) or '')
    else:
        return text
    if (not _WORD.fullmatch(candidate) or len(_VOWEL.findall(candidate)) < 2
            or candidate == text or cancel()):
        return text
    verified = _confirmed(image, candidate, cancel)
    return (verified or text) if not cancel() else text
