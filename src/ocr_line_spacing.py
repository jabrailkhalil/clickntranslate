"""Supplement CJK gap recovery without dictionary guesses or extra OCR.

Call once, on a single recognized line and its own normalized, ink-dark plane.
This optional prototype adds only ASCII spaces to the input. It never removes
or replaces characters. The caller must pass the original plane of each line,
never the enclosing multiline screenshot. No network, model or mutable state.
"""

import re
from PIL import Image

# Blank columns must survive a stricter, faint-stroke-preserving threshold for
# Han, whose sparse radicals can otherwise resemble actual inter-word gaps.
_KO_INK = [255 if v < 145 else 0 for v in range(256)]
_ZH_INK = [255 if v < 190 else 0 for v in range(256)]
_HANGUL = re.compile(r"[가-힣]").fullmatch
_HAN = re.compile(r"[\u3400-\u9fff]").fullmatch
_ADVANCES = {
    c: width
    for alphabet, width in (
        ("·.!:;,'", 0.29),
        ("()[]", 0.39),
        ("0123456789", 0.62),
        ("+#/", 0.71),
        ("？！，。：；、", 1.0),
        ("ABCDEFGHIJKLMNOPQRSTUVWXYZ", 0.75),
        ("abcdefghijklmnopqrstuvwxyz", 0.55),
    )
    for c in alphabet
}


def _korean(chars, old, patch, gaps, pitch, expected, scale):
    additions = set()
    height = patch.height
    # A centered dot can be internal punctuation. Require independent wide
    # margins and a compact, vertically centered island before spacing it.
    if "·" in chars:
        for i, char in enumerate(chars):
            if char != "·" or not 0 < i < len(chars) - 1 or {i, i + 1} <= old:
                continue
            for (a, b), (c, d) in zip(gaps, gaps[1:]):
                if min(b - a, d - c) < 0.36 * pitch * scale or not 0 < c - b < 0.24 * pitch:
                    continue
                if abs(expected(i, 1, 2) - (b + c) / 2) > 0.45 * pitch:
                    continue
                ink = patch.crop((b, 0, c, height)).getbbox()
                if (
                    ink
                    and ink[1] >= 0.20 * height
                    and ink[3] <= 0.80 * height
                    and ink[3] - ink[1] <= 0.28 * height
                ):
                    additions.update((i, i + 1))

    for i, (left, right) in enumerate(zip(chars, chars[1:]), 1):
        if i in old or i in additions:
            continue
        if left in ".," and _HANGUL(right) and i >= 2 and _HANGUL(chars[i - 2]):
            minimum = 0.33
        elif left in ")]" and _HANGUL(right):
            minimum = 0.34
        elif left in ")]" and right.isdigit():
            minimum = 0.43
        elif _HANGUL(left) and right.isdigit():
            minimum = 0.33 if additions else 0.35
        elif right == "#" and (left == "," or _HANGUL(left)):
            minimum = 0.30
        else:
            # Do not split Hangul runs based only on blank widths. Spacing
            # between individual syllables varies too much across fonts.
            continue
        center = expected(i)
        if any(
            minimum * scale * pitch <= b - a <= 0.69 * pitch and abs((a + b) / 2 - center) < 0.21 * pitch
            for a, b in gaps
        ):
            additions.add(i)
    return additions


def _chinese(chars, gaps, pitch, expected, scale):
    ranked = sorted(((b - a, (a + b) / 2) for a, b in gaps), reverse=True)
    size, center = ranked[0]
    if len(ranked) > 1 and size < 1.40 * ranked[1][0]:
        return set()
    if not 0.32 * scale * pitch <= size <= 0.78 * pitch:
        return set()
    for i in range(2, len(chars) - 1):
        if abs(expected(i) - center) > 0.21 * pitch:
            continue
        left, right = chars[i - 1 : i + 1]
        if _HAN(left) and right.isdigit() and size > 0.48 * scale * pitch:
            return {i}
        if left == "]" and _HAN(right) and size > 0.45 * scale * pitch:
            return {i}
    return set()


def reinforce(text, plane, language, threshold=1.0):
    """Add visible, aligned gaps. The optional threshold is for sensitivity tests."""
    if (
        language not in ("zh", "ko")
        or not isinstance(text, str)
        or not 4 <= len(text) <= 58
        or text != " ".join(text.split())
        or not isinstance(plane, Image.Image)
        or plane.mode != "L"
        or plane.height > 200
        or plane.width > 2048
    ):
        return text
    ko = language == "ko"
    chars = text.replace(" ", "")
    old = {m.start() - i for i, m in enumerate(re.finditer(" ", text))}
    if not ko and (old or len(chars) > 18 or not any(c == "]" or c.isdigit() for c in chars)):
        return text
    if ko and not any(c in "·.,)]#" or c.isdigit() for c in chars[:-1]):
        return text

    match = _HANGUL if ko else _HAN
    count = 0
    marks = [0.0]
    for c in chars:
        if match(c):
            count += 1
            width = 1.0
        elif c in _ADVANCES:
            width = _ADVANCES[c]
        else:
            return text
        marks.append(marks[-1] + width)
    if count < 2:
        return text

    mask = plane.point(_KO_INK if ko else _ZH_INK)
    box = mask.getbbox()
    if not box:
        return text
    w, h = box[2] - box[0], box[3] - box[1]
    units = marks[-1] - 0.10 + 0.27 * len(old)
    pitch = w / units
    if h < 11 or pitch < 10 or not 0.72 * h <= pitch <= (1.42 if ko else 1.20) * h:
        return text
    patch = mask.crop(box)
    projection = patch.resize((w, 1), Image.Resampling.BOX).tobytes()
    gaps = [m.span() for m in re.finditer(rb"\0+", projection) if len(m[0]) >= max(3, 0.14 * pitch)]
    if not gaps:
        return text

    def expected(i, part=0.5, extras=1):
        # Tentative space advance .27 em, endpoint bearings .05 em per side.
        pos = marks[i] - 0.05 + 0.27 * (sum(j < i for j in old) + part)
        return w * pos / (units + 0.27 * extras)

    if ko:
        extra = _korean(chars, old, patch, gaps, pitch, expected, threshold)
    else:
        extra = _chinese(chars, gaps, pitch, expected, threshold)
    if not extra:
        return text
    boundaries = old | extra
    return "".join((" " if i in boundaries else "") + ch for i, ch in enumerate(chars))
