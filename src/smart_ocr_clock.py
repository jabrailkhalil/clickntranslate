"""Verify short Arabic time fields returned as ASCII by Tesseract.

Clock proposals come only from the original pixels. Preserve the selected
reader's result for other fields and when the numeral system is unclear.
"""
import re
from functools import lru_cache

from PIL import ImageChops, ImageOps

import smart_ocr_indic as raster


_LABEL = re.compile(r'(?P<label>[\u0621-\u064a\u064b-\u065f ]+ )(?P<value>[0-9]{1,2}:[0-9]{2}|[0-9]{5})')
_CLOCK = re.compile(r'(?:[٠-٩]|[٠-١][٠-٩]|٢[٠-٣]):[٠-٥][٠-٩]')
_LATIN = '0123456789'
_PERSIAN = '۰۱۲۳۴۵۶۷۸۹'


@lru_cache(maxsize=1)
def _banks():
    # Keep periods as competitors for the small circular zero.
    candidates = raster._DIGITS + ':.'
    alphabet = candidates + _PERSIAN + _LATIN + '•·'
    return tuple(
        ({key: table[key] for key in candidates}, table)
        for table in raster._templates(alphabet) if len(table) == len(alphabet)
    )


def _distance(glyph, ref):
    return sum(ImageChops.difference(glyph, ref).tobytes()) / (sum(glyph.tobytes()) + sum(ref.tobytes()))


def _script_evidence(word, patches, bank):
    # Some numerals look identical. Require a clear, discriminative numeral
    # and no contradictory evidence from another position in the field.
    distinctive = False
    for ch, (actual, _, dims) in zip(word, patches):
        if not ch.isdecimal():
            continue
        printed = bank[ch][-1]
        loss = _distance(actual, printed)
        if loss > .24:
            return False
        if ch == '٠':
            def fit(c):
                width, height, *_, template = bank[c]
                cap = bank['١'][1]
                delta = abs(width / cap - dims[0]) + abs(height / cap - dims[1])
                return _distance(actual, template) + delta
            if min(fit(c) for c in '•·') < fit(ch) + .045:
                return False
        if min(_distance(actual, bank[c][-1]) for c in _LATIN) < loss + .045:
            return False
        persian = min(_distance(actual, bank[c][-1]) for c in _PERSIAN)
        rival = bank[_PERSIAN[int(ch)]][-1]
        different = printed.tobytes() != rival.tobytes()
        if persian < loss - .035 or (different and _distance(actual, rival) <= loss + .035):
            return False
        if persian > loss + .10 and _distance(printed, rival) > .16:
            distinctive = True
    return distinctive


def _read(ink, length, threshold, cancel):
    proposals = []
    for boxes, height, top in raster._windows(ink, False, threshold):
        if len(boxes) != length:
            continue
        glyphs = [raster._normal(ink.crop(box)) for box in boxes]
        patches = [(g, sum(g.tobytes())) for g in glyphs]
        detailed = [(*pair, ((u-x)/height, (v-y)/height))
                    for pair, (x, y, u, v) in zip(patches, boxes)]
        for index, (positive, _) in enumerate(_banks()):
            if cancel():
                return {}
            guess = raster._recognize(boxes, height, top, patches, positive)
            if guess and guess[0] <= .21 and _CLOCK.fullmatch(guess[1]):
                proposals.append((*guess, index, detailed))
    if not proposals:
        return {}
    best = min(proposals, key=lambda x: x[0])
    if any(p[1] != best[1] and p[0] <= best[0] + .055 for p in proposals):
        return {}
    return {i: word for loss, word, i, patches in proposals
            if word == best[1] and loss <= best[0] + .045
            and not cancel() and _script_evidence(word, patches, _banks()[i][1])}


def inspect_clock(image, text, cancel):
    if not isinstance(text, str) or len(text) > 120 or cancel():
        return text
    match = _LABEL.fullmatch(text)
    if not match or not any(c.isalpha() for c in match['label']):
        return text
    if (image is None or not 20 <= image.width <= 800 or not 12 <= image.height <= 170
            or image.mode not in ('L', 'RGB', 'RGBA')
            or (image.mode == 'RGBA' and image.getextrema()[3][0] < 255)):
        return text
    gray = image.convert('L')
    lo, hi = gray.getextrema()
    corners = [gray.getpixel((x, y)) for x in (0, gray.width - 1) for y in (0, gray.height - 1)]
    if hi - lo < 65 or max(corners) - min(corners) > .12 * (hi - lo):
        return text
    ink = ImageOps.autocontrast(ImageOps.invert(gray) if corners[0] > (lo+hi)/2 else gray)
    length = len(match['value'])
    first = _read(ink, length, 84, cancel)
    if not first or cancel():
        return text
    second = _read(ink, length, 135, cancel)
    common = {s for i, s in first.items() if second.get(i) == s}
    if len(common) != 1 or cancel():
        return text
    return match['label'] + common.pop()
