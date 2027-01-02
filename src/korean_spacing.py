"""Conservative extra spaces on a single, analyzed Hangul line."""
import re
from PIL import Image

_WIDTH = {**{c: .64 for c in '0123456789'}, ':': .27, '.': .27, ',': .27,
          '[': .45, ']': .45, '·': .29, '/': .46, '!': .32, '?': .53}
_HANGUL = re.compile('[가-힣]')


def add_korean_spaces(text, lang, features):
    """Match wide blank columns to glyph boundaries. Never remove spaces or alter glyphs."""
    if lang != 'ko' or not features or not text or len(text) > 48:
        return text
    cells = text.replace(' ', '')
    if not 3 <= len(cells) <= 32 or len(_HANGUL.findall(cells)) < 2:
        return text
    if text.strip() != text or '  ' in text:
        return text
    advances = [0.]
    for c in cells:
        width = 1. if _HANGUL.fullmatch(c) else _WIDTH.get(c)
        if not width:
            return text
        advances.append(advances[-1]+width)
    old = {m.start()-i for i, m in enumerate(re.finditer(' ', text))}
    plane, h, _ = features
    ink = plane.point([255 if v < 130 else 0 for v in range(256)])
    box = ink.getbbox()
    if not box:
        return text
    w = box[2]-box[0]
    cols = ink.crop(box).resize((w, 1), Image.Resampling.BOX).tobytes()
    gaps = [(m.start(), m.end()) for m in re.finditer(b'\0+', cols)]
    step = w / advances[-1]
    if not .48*h <= step <= 1.5*h or step < 8:
        return text
    anchored = _anchored(text, cells, advances, old, gaps, w, h)
    if anchored != text or ':' in cells:
        return anchored
    clear = [(a,b) for a,b in gaps if b-a >= max(4, .32*step, .34*h)]
    if (len(clear) <= len(old) or len(clear)*2 > len(cells)
            or any(b-a > .75*step for a,b in clear)):
        return text
    # A narrow syllable can mimic a word break in otherwise uniform Hangul.
    if all(_HANGUL.fullmatch(c) for c in cells) and (len(cells) < 4 or min(b-a for a,b in clear) < .44*h):
        return text
    # Reject borderline gaps when intra-glyph columns are similarly wide.
    typical = max((b-a for a,b in gaps if (a,b) not in clear), default=0)
    if min(b-a for a,b in clear) < max(2.5*typical, .67*max(b-a for a,b in clear)):
        return text
    # Recover a shared pitch after deducting spaces and side bearings.
    pitch = (w - sum(b-a for a,b in clear)) / (advances[-1] - .11*(len(clear)+1))
    breaks = set()
    offset = 0.
    for a,b in clear:
        mark = (a - offset)/pitch + .11
        n = min(range(1, len(cells)), key=lambda k: abs(advances[k]-mark))
        if n in breaks or abs(advances[n]-mark) > .195:
            return text
        if n not in old and (cells[n] in '].,!?' or cells[n-1] in '[' or
                cells[n].isdigit() and cells[n-1].isdigit()):
            return text
        breaks.add(n)
        offset += b-a-.11*pitch
    for index, char in enumerate(cells):
        if char in '/·' and (index in breaks or index+1 in breaks):
            if not (index in breaks and index+1 in breaks and 0 < index < len(cells)-1
                    and _HANGUL.fullmatch(cells[index-1]) and (char == '·' or _HANGUL.fullmatch(cells[index+1]))):
                return text
    if not old < breaks:
        return text
    return ''.join((' ' if n in breaks else '')+s for n,s in enumerate(cells))


def _anchored(text, cells, advances, old, gaps, w, h):
    """Use confirmed spaces as local scale references on mixed Hangul lines."""
    if not old and not any(c in cells for c in '/:'):
        return text
    # Match the blank intervals to the text, including all old boundaries.
    # An isolated wide bearing is not a second space.
    step = w / advances[-1]
    near = [(a, b) for a,b in gaps if b-a >= max(4, .25*step, .25*h)]
    if not 2 <= len(near) <= len(cells) // 2 + 1:
        return text
    biggest = max(b-a for a,b in near)
    if biggest > .72*step:
        return text
    clear = [(a,b) for a,b in near if b-a >= biggest*.66]
    if (len(clear) < 2 or len(clear) <= len(old)
            or min(b-a for a,b in clear) < 1.6*max((b-a for a,b in gaps if (a,b) not in clear), default=0)):
        return text
    pitch = (w - sum(b-a for a,b in clear)) / (advances[-1] - .11*(len(clear)+1))
    if not .65*h <= pitch <= 1.32*h:
        return text
    breaks = set()
    offset = 0.
    for a,b in clear:
        mark = (a - offset)/pitch + .11
        n = min(range(1, len(cells)), key=lambda k: abs(advances[k]-mark))
        if n in breaks or abs(advances[n]-mark) > .21:
            return text
        if n not in old:
            if (b-a < .39*h and cells[n-1] not in '.,:/' and cells[n] != '/'
                    and not cells[n].isdigit()):
                return text
            left, right = cells[n-1:n+1]
            if right in '].,!?·:' or left in '[·' or left.isdigit() and right.isdigit():
                return text
            if left in '.,:' and not _HANGUL.fullmatch(right):
                return text
        breaks.add(n)
        offset += b-a-.11*pitch
    if not old < breaks:
        return text
    if any(cells[n-1] in '.,:' for n in old) and not any(cells[n-1] in '.,:' for n in breaks-old):
        return text
    for j,c in enumerate(cells):
        if c=='/' and (j in breaks or j+1 in breaks):
            if (j not in breaks or j+1 not in breaks or not 0 < j < len(cells)-1
                    or not _HANGUL.fullmatch(cells[j-1]) or not _HANGUL.fullmatch(cells[j+1])):
                return text
    if not old and not any((c=='/' and j in breaks and j+1 in breaks) or
                           (c==':' and j+1 in breaks) for j,c in enumerate(cells)):
        return text
    return ''.join((' ' if n in breaks else '')+s for n,s in enumerate(cells))
