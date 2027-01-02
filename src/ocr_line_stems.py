"""Experimental recovery of Arabic joining boundaries on flat Qt captures.

This changes the character skeleton, unlike ocr_line_vowels. Keep behind a
separate experimental flag and use only with explicit source language 'ar'.
The only inputs for a choice are the crop and its existing vocalized reading.
"""

import re

from PIL import Image, ImageChops, ImageFilter

import ocr_line_vowels as raster


_RIGHT_ONLY = "أإآادذرزوىةؤء"
_ASCENDERS = "آأإالطظك"
_STEM_FORMS = "لكطظا"
_SIBLINGS = ("بتثني", "جحخ", "دذ", "رز", "سش", "صض", "طظ", "عغ", "فق", "هة", "ؤو", "أإاآ")
_MARK = re.compile(r"[\u064b-\u0652]")
_MAX_TRIALS = 6


def _segments(ink):
    """Estimate word boundaries and tall stems from the horizontal projection."""
    left, top, right, bottom = ink.getbbox()
    p = ink.crop((left, top, right, bottom)).point([255 if i > 42 else 0 for i in range(256)])
    cols = p.resize((p.width, 1), Image.Resampling.BOX).tobytes()
    gaps = [(m.end() - m.start(), m.start()) for m in re.finditer(rb"\x00+", cols)]
    largest = max((w for w, _ in gaps), default=0)
    if largest < 4:
        return ()
    xs = [x + w // 2 for w, x in gaps if w >= max(4, 0.51 * largest)]
    if not 1 <= len(xs) <= 6:
        return ()
    threshold = max(cols) * 0.70
    words = []
    for a, z in zip([0] + xs, xs + [p.width]):
        high = bytes(int(q >= threshold) for q in cols[a:z])
        peaks = [1 - 0.5 * (m.start() + m.end()) / (z - a) for m in re.finditer(rb"\x01+", high)]
        words.append(peaks)
    return words[::-1]


def _splits(text, count):
    """Only try a lost space where the preceding letter already ends a join."""
    observed = text.count(" ") + 1
    if observed == count:
        yield text
    elif observed + 1 == count:
        for unit in raster._UNIT.finditer(text):
            end = unit.end()
            if unit.group(1) in _RIGHT_ONLY and end < len(text) and text[end] != " ":
                yield text[:end] + " " + text[end:]


def _forms(text, ink, initial_fit):
    """One optional word gap and at most one change of a base letter."""
    if initial_fit > 0.86:
        # A nearby alternative differing in points is only plausible when
        # the initial line could already be registered to the source.
        for unit in raster._UNIT.finditer(text):
            c = unit.group(1)
            if unit.group(2):
                for family in _SIBLINGS:
                    if c in family:
                        for alt in family.replace(c, ""):
                            yield text[: unit.start()] + alt + text[unit.start() + 1 :]
    boxes = _segments(ink)
    groups = list(_splits(text, len(boxes)))
    for guess in groups:
        if guess != text:
            yield guess
    ranked = []
    for guess in groups:
        cursor = 0
        for word, peaks in zip(guess.split(), boxes):
            units = list(raster._UNIT.finditer(word))
            # A split glyph can produce an adjacent duplicate.
            for a, b in zip(units, units[1:]):
                if a.group(1) == b.group(1):
                    yield guess[: cursor + a.start()] + guess[cursor + b.start() :]
            num = sum(unit.group(1) in _ASCENDERS for unit in units)
            if len(peaks) > num and _MARK.search(word):
                for i, unit in enumerate(units):
                    if unit.group(1) in _RIGHT_ONLY:
                        continue
                    k = cursor + unit.end()
                    offset = min(abs((i + 1.5) / (len(units) + 1) - pos) for pos in peaks)
                    if offset <= 0.35:
                        for c in _STEM_FORMS:
                            ranked.append((offset, guess[:k] + c + guess[k:]))
            cursor += len(word) + 1
    for _, candidate in sorted(ranked, key=lambda p: p[0]):
        yield candidate


def _fit(ink, text, cancel, native=False):
    x, y, right, bottom = ink.getbbox()
    target = ink.crop((x - 10, y - 18, right + 10, bottom + 18))
    with raster._canvas(max(720, target.width + 28), target.height, {}) as (draw, _):
        place = raster._place(draw, target, text, cancel, native)
    if not place:
        return 0, 255
    diff = ImageChops.difference(target, place[-1])
    return place[3], diff.filter(ImageFilter.BoxBlur(1)).getextrema()[1]


def recover(image, text, cancel=None, info=None, *, native=False, initial=None):
    """Check a previous OCR reading. Abstain on an unsupported or unmarked crop."""
    if (
        not raster._positions(text)
        or len(_MARK.findall(text)) < 2
        or not isinstance(image, Image.Image)
        or not 19 <= image.height <= 115
        or not 35 <= image.width <= 720
        or "transparency" in image.info
        or not isinstance(raster.QGuiApplication.instance(), raster.QGuiApplication)
        or raster.QGuiApplication.closingDown()
        or (cancel and cancel())
    ):
        return text
    ink = raster._ink(image)
    if ink is None or not ink.getbbox():
        return text
    pre = initial if initial is not None else _fit(ink, text, cancel, native)[0]
    if pre >= 0.973:
        return text
    if info is None:
        info = {}
    info["pre"] = round(pre, 4)
    seen = set()
    for c in _forms(text, ink, pre):
        if c in seen or c == text:
            continue
        if (cancel and cancel()) or len(seen) >= _MAX_TRIALS:
            return text
        seen.add(c)
        info["attempts"] = len(seen)
        meta = {}
        candidate = raster.verify(image, c, meta, cancel=cancel, native=native)
        if candidate != c:
            if meta.get("support", 0) < 0.70 or meta.get("fit", 0) < 0.989 or meta.get("peak", 255) > 52:
                continue
        elif meta.get("pre", 0) < 0.989:
            continue
        # Re-register the final complete phrase independently, including any
        # changed marks. An unmatched source has score 0, not a measured gain.
        fit, worst = _fit(ink, candidate, cancel, native)
        if fit >= 0.989 and worst <= 52 and fit - pre > 0.025 and not (cancel and cancel()):
            info.update(fit=round(fit, 4), peak=worst)
            return candidate
    return text
