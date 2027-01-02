"""Verify one isolated Arabic combining sign without matching a screen font.

Use the projected gaps between connected groups, not distances from one
particular typeface. Only consider unmarked boundary letters with a visible
anchor. The same candidate must survive a change of ink threshold.
"""
import re

from PIL import Image

_LINE = re.compile(r"[ء-غف-يً-ْ]+(?: [ء-غف-يً-ْ]+){1,6}؟?")
_GLYPH = re.compile(r"[ء-غف-ي][ً-ْ]{0,2}|؟")
_NONJOINING = "ءآأؤإادةذرزوى"
_RUN = re.compile(b"\x01+")
_SHADDA, _DAMMA, _KASRA = "\u0651", "\u064f", "\u0650"
# Preserve the engine's original order on already-marked letters.
_VOWELS = tuple(map(chr, range(0x64B, 0x651)))
_MARKS = frozenset((*_VOWELS, _SHADDA, "\u0652")) | {
    pair for v in _VOWELS for pair in (v + _SHADDA, _SHADDA + v)
}


def _groups(text):
    """Logical right-to-left sequence of connected runs and optical gaps."""
    groups = []
    spaces = set()
    for word in text.split(" "):
        spaces.add(len(groups))
        last = ""
        for match in _GLYPH.finditer(word):
            unit = match.group()
            if unit[0] in "ء؟" or not last or last in _NONJOINING:
                groups.append([])
            groups[-1].append(unit)
            last = unit[0]
    return groups, spaces


def _spans(projection):
    return [m.span() for m in _RUN.finditer(bytes(projection))]


def _connected(rows):
    # Reject clusters of separate points with a similar bounding shape.
    ink = {(x, y) for y, line in enumerate(rows) for x, bit in enumerate(line) if bit}
    if not ink:
        return False
    todo = [ink.pop()]
    while todo:
        x, y = todo.pop()
        for i in range(x-1, x+2):
            for j in range(y-1, y+2):
                if (i, j) in ink:
                    ink.remove((i, j))
                    todo.append((i, j))
    return not ink


def _shadda(rows):
    # Three upright strokes connected at the bottom. Three separate
    # letter dots, two dots above a bowl and a hamza are not shadda.
    w, h = len(rows[0]), len(rows)
    if not (4 <= h <= 20 and 1.1*h <= w <= 2.3*h):
        return False
    tops = [_spans(line) for line in rows[:(2*h+2)//3]]
    arms = [runs for runs in tops if len(runs) == 3]
    bridge = [line.count(1) for line in rows[h//2:]]
    return (len(arms) >= max(2, h//3)
            and all(a[0] <= .2*w and b[0] < .63*w and b[1] > .37*w
                    and c[1] >= .8*w for a, b, c in arms)
            and max(bridge) >= .78*w and sum(bridge) >= .52*w*len(bridge))


def _damma(rows):
    # A closed loop offset above a leftward descending tail.
    w, h = len(rows[0]), len(rows)
    if not (6 <= h <= 20 and 1.05*h <= w <= 1.8*h):
        return False
    runs = [_spans(line) for line in rows]
    return (len(runs[0]) == len(runs[-1]) == 1
            and runs[0][0][0] >= .35*w and runs[-1][0][0] <= .12*w
            and runs[-1][0][1] >= .85*w and rows[-1].count(1) >= .7*w
            and sum(len(r) == 2 and r[0][0] >= .2*w and r[1][1] >= .85*w
                    and r[1][0] - r[0][1] >= .15*w for r in runs[1:-1]) >= max(2, h//4))


def _kasra(rows):
    # A single rising stroke below a separate, lower hamza.
    w, h = len(rows[0]), len(rows)
    if not (3 <= h <= 12 and 2*h <= w <= 4*h):
        return False
    spans = [_spans(line) for line in rows]
    if any(len(r) != 1 for r in spans):
        return False
    centers = [sum(r[0])/2 for r in spans]
    return (centers[0] - centers[-1] > .45*w and
            all(a >= b for a, b in zip(centers, centers[1:])))


def _mark(mask, group, span, baseline, h):
    # A connected group has no reliable internal letter boundaries. Only
    # consider its exposed edges, where an attachment is unambiguous.
    left, right = span
    cell = (right-left)/len(group)
    anchors = []
    if group[-1] == "و" and len(group) > 1:
        anchors.append((-1, _SHADDA, left, min(right, left+round(1.25*cell)), _shadda))
    if group == ["ل", "ا"]:
        anchors.append((0, _SHADDA, left+round(.7*cell), right, _shadda))
    if group[0] == "ك" and len(group) > 1:
        anchors.append((0, _DAMMA, max(left, right-round(1.25*cell)), right, _damma))
    if group[-1] == "إ" and len(group) <= 2:
        anchors.append((-1, _KASRA, left, right, _kasra))
    for pos, sign, x, end, verify in anchors:
        if end-x < 7:
            continue
        band = mask.crop((x, 0, end, mask.height))
        runs = _spans(band.getprojection()[1])
        if verify is _kasra:
            if len(runs) != 3 or not (runs[0][0] <= baseline < runs[0][1]):
                continue
            mid, stop = runs[1]
            if not (3 <= stop-mid <= .27*h and stop < runs[-1][0] <= stop+.13*h):
                continue
            top, bottom = runs[-1]
        else:
            if len(runs) < 2 or not (runs[1][0] <= baseline < runs[1][1]):
                continue
            top, bottom = runs[0]
            if not (2 <= runs[1][0]-bottom <= .24*h and bottom <= baseline-.28*h):
                continue
        if not .07*h <= bottom-top <= .25*h:
            continue
        patch = band.crop((0, top, band.width, bottom))
        bounds = patch.getbbox()
        a, _, b, _ = bounds
        if b-a < 6 or b-a > .55*h:
            continue
        middle = x + (a+b)/2
        if verify is not _kasra:
            offset = middle-left if pos == -1 else right-middle
            if not .15*cell <= offset <= .93*cell:
                continue
        data = patch.crop(bounds).tobytes()
        rows = [data[i:i+b-a] for i in range(0, len(data), b-a)]
        if verify is _kasra:
            # The lower hamza should share an axis with the kasra.
            hamza = band.crop((0, mid, band.width, stop))
            x1, _, x2, _ = hamza.getbbox()
            if abs(x1+x2-a-b) > b-a or not 3 <= x2-x1 <= 1.5*(stop-mid):
                continue
            center = hamza.height // 2
            if hamza.crop((x1, center, x2, center+1)).tobytes().count(1) >= x2-x1:
                continue
        if verify(rows) and _connected(rows):
            yield pos % len(group), sign


def _detect(mask, groups, spaces):
    bounds = mask.getbbox()
    if not bounds:
        return None
    l, t, right, bottom = bounds
    h = bottom-t
    if h < 20 or right-l < 3*h or min(l, t, mask.width-right, mask.height-bottom) < 3:
        return None
    spans = _spans(mask.getprojection()[0])[::-1]
    if len(spans) != len(groups):
        return None
    # A projection of 0/1 quantizes too early for sparse lines.
    profile = mask.point([0, 255] + [0]*254).resize((1, mask.height), Image.Resampling.BOX).tobytes()
    baseline = profile.index(max(profile))
    if not .42*h <= baseline-t <= .86*h:
        return None
    answer = []
    for i, (span, group) in enumerate(zip(spans, groups)):
        a, b = span
        if b-a < 2 or (i in spaces and i and spans[i-1][0]-b < .15*h):
            return None
        if group != ["؟"] and not mask.crop((a, baseline-2, b, baseline+3)).getbbox():
            return None
        for pos, mark in _mark(mask, group, span, baseline, h):
            answer.append((i, pos, mark))
    return answer[0] if len(answer) == 1 else None


def inspect_detached(image, text, cancel=None):
    """Keep the original unless both segmentations agree on one insertion."""
    if (not isinstance(text, str) or not 5 <= len(text) <= 58 or not _LINE.fullmatch(text)
            or not any(c in text for c in ("و", "لا", "ك", "إ"))
            or not isinstance(image, Image.Image) or image.mode not in ("L", "RGB", "RGBA")
            or not 80 <= image.width <= 720 or not 30 <= image.height <= 115
            or (cancel and cancel())):
        return text
    groups, spaces = _groups(text)
    if ("".join("".join(g) for g in groups) != text.replace(" ", "")
            or any(len(unit) > 1 and unit[1:] not in _MARKS for g in groups for unit in g)
            or not 3 <= len(groups) <= 20):
        return text
    if image.mode == "RGBA" and image.getextrema()[3][0] != 255:
        return text
    gray = image.convert("L")
    lo, hi = gray.getextrema()
    bg = gray.getpixel((0, 0))
    fg = hi if hi-bg > bg-lo else lo
    if abs(fg-bg) < 100:
        return text
    candidate = None
    for cutoff in (.36, .44):
        if cancel and cancel():
            return text
        ink = gray.point([int((i-bg)/(fg-bg) >= cutoff) for i in range(256)])
        # Discard thin screenshot separators. The remaining ink still has
        # to clear every edge by three pixels before any edits are possible.
        result = _detect(ink.crop((0, 2, image.width, image.height-2)), groups, spaces)
        if not result or (candidate and result != candidate):
            return text
        candidate = result
    group, pos, mark = candidate
    start = sum(len("".join(g)) for g in groups[:group]) + sum(0 < i <= group for i in spaces)
    insert = start + len("".join(groups[group][:pos+1]))
    return text if cancel and cancel() else text[:insert]+mark+text[insert:]
