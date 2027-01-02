"""Prove a single word-final tanwin from an isolated projected word.

Use only when the ordinary vowel review abstains. Never remove a unique
sign: the only accepted deletion is a redundant matching short vowel when
its doubled counterpart is also present and both strokes are visible.
"""
import re

from PIL import Image, ImageStat

_LINE = re.compile(r"[ء-غف-يً-ْ]+(?: [ء-غف-يً-ْ]+){1,6}")
_END = re.compile(r"([ء-غف-ي])([ً-ْ]*)$")
_RUN = re.compile(b"\x01+")
_KASRATAN, _DAMMATAN = "\u064d", "\u064c"
_REDUNDANT = {"\u064d\u0650": _KASRATAN, "\u0650\u064d": _KASRATAN,
              "\u064c\u064f": _DAMMATAN, "\u064f\u064c": _DAMMATAN}


def _runs(values):
    return [m.span() for m in _RUN.finditer(bytes(values))]


def _paired_strokes(ink):
    """Two parallel bars in almost every column, rising or level."""
    w, h = ink.size
    if w < 9 or not .42*w <= h <= 1.25*w:
        return False
    pixels = ink.tobytes()
    columns = [_runs(pixels[i::w]) for i in range(w)]
    pairs = columns[1:-1]
    if any(len(r) != 2 for r in pairs):
        return False
    separation = []
    for (a, b), (c, d) in pairs:
        if min(b-a, c-b, d-c) < 2 or abs((b-a)-(d-c)) > 2:
            return False
        separation.append(c+d-a-b)
    return (max(separation)-min(separation) <= 4 and
            all(-2 <= sum(q[0])-sum(p[0]) <= 1 and -2 <= sum(q[1])-sum(p[1]) <= 1
                for p, q in zip(pairs, pairs[1:])))


def _double_curl(ink):
    """A right-hand closed loop and second bent stroke above two dots."""
    w, h = ink.size
    if h < 10 or not .95*h <= w <= 1.6*h:
        return False
    data = ink.tobytes()
    lines = [_runs(data[i:i+w]) for i in range(0, len(data), w)]
    return (lines[0][0][0] > .45*w and lines[-1][-1][1] <= .5*w
            and sum(len(r) == 2 and r[0][1] <= .46*w and r[1][0] >= .38*w
                    for r in lines[:h//3]) >= 2
            and any(len(r) == 3 and r[1][1] > .5*w for r in lines[h//4:2*h//3])
            and sum(len(r) >= 2 and r[-2][1] > .5*w and r[-1][0]-r[-2][1] >= 2
                    for r in lines[h//4:2*h//3]) >= 2
            and sum(len(r) == 1 and r[0][1]-r[0][0] >= .65*w
                    for r in lines[h//2:]) >= 3)


def _sign(band, base, height):
    rows = _runs(band.getprojection()[1])
    body = next(((a, b) for a, b in rows if a <= base < b), None)
    if body is None or body[1]-body[0] < .25*height:
        return None
    below = [(a, b) for a, b in rows if a > base]
    if 1 <= len(below) <= 2 and .025*height <= below[0][0]-body[1] <= .16*height:
        ink = band.crop((0, below[0][0], band.width, below[-1][1]))
        left, _, right, _ = ink.getbbox()
        if (.12*height <= right-left <= .31*height and .10*height <= ink.height <= .26*height
                and 0 < left and right < band.width and .25 <= (left+right)/(2*band.width) <= .8
                and _paired_strokes(ink.crop(ink.getbbox()))):
            return _KASRATAN
    if len(rows) == 3 and body == rows[-1]:
        (a, b), (c, d), _ = rows
        top = band.crop((0, a, band.width, b))
        dots = band.crop((0, c, band.width, d))
        l, _, r, _ = top.getbbox()
        x, _, y, _ = dots.getbbox()
        # Two dot peaks must sit between the upper curl and the main letter.
        heads = dots.crop((x, 0, y, max(1, dots.height//4)))
        if (len(_runs(heads.getprojection()[0])) == 2
                and .12*height <= b-a <= .29*height and .07*height <= d-c <= .2*height
                and 0 < l < r < band.width and .16*height <= y-x <= .36*height
                and abs(l+r-x-y) <= .22*height and _double_curl(top.crop(top.getbbox()))):
            return _DAMMATAN
    return None


def _scan(ink, words, check):
    bounds = ink.getbbox()
    if not bounds:
        return None
    l, top, r, bottom = bounds
    height = bottom-top
    if min(l, ink.width-r, top, ink.height-bottom) < 2 or height < 36 or r-l < 3*height:
        return None
    spans = _runs(ink.getprojection()[0])
    gaps = sorted(((c-b, b, c) for (_, b), (c, _) in zip(spans, spans[1:])), reverse=True)
    n = len(words)-1
    if (len(gaps) < n or gaps[n-1][0] < .13*height or
            (len(gaps) > n and gaps[n-1][0] < 1.4*gaps[n][0])):
        return None
    splits = sorted(gaps[:n], key=lambda q:q[1])
    boxes = list(zip([l]+[x[2] for x in splits], [x[1] for x in splits]+[r]))[::-1]
    profile = ink.point([0,255]+[0]*254).resize((1, ink.height), Image.Resampling.BOX).tobytes()
    base = profile.index(max(profile))
    if not .40*height < base-top < .83*height:
        return None
    for a, b in boxes:
        if b-a < .2*height or not ink.crop((a,base-2,b,base+3)).getbbox():
            return None
    found = []
    for i, match in check:
        a, b = boxes[i]
        pitch = (b-a)/len(re.sub("[ً-ْ]", "", words[i]))
        width = min(b-a, round(1.55*pitch))
        if not .15*height < pitch < .9*height:
            continue
        band = ink.crop((a, 0, a+width, ink.height))
        mark = _sign(band, base, height)
        if mark and (not match[2] or _REDUNDANT.get(match[2]) == mark):
            found.append((i, mark, len(match[2])))
    return found[0] if len(found) == 1 else None


def inspect_tanwin(image, text, cancel=None):
    if (not isinstance(text, str) or not 5 <= len(text) <= 58 or not _LINE.fullmatch(text)
            or not isinstance(image, Image.Image) or image.mode not in ("L", "RGB", "RGBA")
            or not 100 <= image.width <= 900 or not 42 <= image.height <= 200
            or (cancel and cancel())):
        return text
    words = text.split()
    check = [(i, m) for i, word in enumerate(words) if (m := _END.search(word))
             and m.start() >= 1 and (not m[2] or m[2] in _REDUNDANT)]
    if not check or (image.mode == "RGBA" and image.getextrema()[3][0] != 255):
        return text
    gray = image.convert("L")
    bg = ImageStat.Stat(gray).median[0]
    fg = max(gray.getextrema(), key=lambda value: abs(value-bg))
    if abs(fg-bg) < 100:
        return text
    candidate = None
    for threshold in (.42, .58):
        if cancel and cancel():
            return text
        ink = gray.point([int((i-bg)/(fg-bg) >= threshold) for i in range(256)])
        result = _scan(ink.crop((2, 2, ink.width-2, ink.height-2)), words, check)
        if not result or (candidate and result != candidate):
            return text
        candidate = result
    index, sign, count = candidate
    words[index] = words[index][:len(words[index])-count]+sign
    return text if cancel and cancel() else " ".join(words)
