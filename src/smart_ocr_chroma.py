"""Conservative colour separation for ruled, single-colour numeric HUDs.

The hue comes from the edge rule in this frame, never from a game name,
sampled text, previous frame or known counter value.
"""
from __future__ import annotations

import re
from typing import NamedTuple

from PIL import Image, ImageChops, ImageOps


class ChromaCounter(NamedTuple):
    image: Image.Image
    letters: int
    digits: int


def _spans(projection):
    return [run.span() for run in re.finditer(b'\x01+', bytes(projection))]


def _projection(image):
    # A saturated rule at one edge supplies the colour direction. Subtract
    # the brightest low channel from the darkest high one: common-mode
    # changes in brightness cancel without a floating-point hue transform.
    w, h = image.size
    strongest = 0
    order = None
    for pos in ((0, 0), (w-1, 0), (0, h-1), (w-1, h-1)):
        colour = image.getpixel(pos)
        a, b, c = sorted(range(3), key=colour.__getitem__)
        low, high = colour[b] - colour[a], colour[c] - colour[b]
        if max(low, high) > strongest:
            strongest = max(low, high)
            order = a, b, c, low > high
    if strongest < 64:
        return None
    a, b, c, pair = order
    channels = image.split()
    lo = channels[a] if pair else ImageChops.lighter(channels[a], channels[b])
    hi = ImageChops.darker(channels[c], channels[b]) if pair else channels[c]
    return ImageChops.subtract(hi, lo)


def _line_band(ink, peak):
    """Remove only a solid horizontal rule attached to a corner."""
    w, h = ink.size
    solid = ink.point([255 if x > peak * .5 else 0 for x in range(256)])
    bands = _spans(solid.getprojection()[1])
    if len(bands) != 2:
        return None
    bar, line = bands if bands[0][0] == 0 else bands[::-1]
    y0, y1 = line
    height = y1 - y0
    thickness = bar[1] - bar[0]
    if (bar[0] != 0 and bar[1] != h or not 8 <= height <= 32 or
            y0 < 2 or h - y1 < 2 or bands[1][0] - bands[0][1] < 2 or
            thickness > height / 3):
        return None
    stripe = solid.crop((0, bar[0], w, bar[1]))
    a, _, b, _ = stripe.getbbox()
    if (a and b != w) or b - a < 3 * thickness:
        return None
    if stripe.crop((a, 0, b, thickness)).getextrema()[0] != 255:
        return None
    return (0, y0, w, y1)


def _connected(glyph):
    """Allow diagonal antialiasing but never treat detached dots as one digit."""
    w, h = glyph.size
    active = bytearray(glyph.tobytes())
    seed = active.find(b'\xff')
    if seed < 0:
        return False
    active[seed] = 0
    queue = [seed]
    while queue:
        y, x = divmod(queue.pop(), w)
        for row in range(max(y-1, 0), min(h, y+2)):
            for offset in range(row*w+max(x-1, 0), row*w+min(w, x+2)):
                if active[offset]:
                    active[offset] = 0
                    queue.append(offset)
    return not any(active)


def _layout(ink, peak, fraction):
    """Require a separated label, two colon dots and evenly spaced full digits."""
    h = ink.height
    mask = ink.point([255 if x > peak * fraction else 0 for x in range(256)])
    runs = _spans(mask.getprojection()[0])
    if not 7 <= len(runs) <= 29 or runs[0][0] < 2 or ink.width - runs[-1][1] < 2:
        return None
    for i, (a, b) in enumerate(runs[3:-3], 3):
        if b - a > h / 3 or runs[i+1][0] - b < h / 3:
            continue
        dots = _spans(mask.crop((a, 0, b, h)).getprojection()[1])
        if (len(dots) != 2 or dots[1][0] - dots[0][1] < h / 4
                or any(stop - start > h / 3 for start, stop in dots)):
            continue
        digits = runs[i+1:]
        if (i > 18 or len(digits) > 10 or digits[0][0] - b > h or
                any(right[0] - left[1] > h / 2 for j, (left, right) in
                    enumerate(zip(runs, runs[1:])) if j != i)):
            return None
        # A leading minus, decimal point, percent or second field is not a
        # full-height slot. A lower threshold retains antialiased thin strokes.
        soft = ink.point([255 if x > peak * .4 else 0 for x in range(256)])
        occupied = mask.getprojection()[0]
        if any(not any(occupied[x:y]) for x, y in _spans(soft.getprojection()[0])):
            return None
        for x, y in runs[:i] + digits:
            _, top, _, bottom = soft.crop((x, 0, y, h)).getbbox()
            if bottom - top < .6 * h or y - x > h:
                return None
        centres = [(x+y) / 2 for x, y in digits]
        pitch = [right-left for left, right in zip(centres, centres[1:])]
        if min(pitch) < .35*h or max(pitch) > h or max(pitch) - min(pitch) > .3*h:
            return None
        return i, tuple(digits), b
    return None


def chroma_counter(original):
    """Return one isolated RGB view or defer to the ordinary OCR route."""
    w, h = original.size
    if original.mode != 'RGB' or not (14 <= h <= 64 and 2*h <= w <= min(640, 16*h)):
        return None
    ink = _projection(original)
    if ink is None:
        return None
    peak = ink.getextrema()[1]
    band = _line_band(ink, peak)
    if band is None:
        return None
    ink = ink.crop(band)
    layout = _layout(ink, peak, .75)
    if not layout or layout != _layout(ink, peak, .8):
        return None
    letters, positions, split = layout
    strokes = ink.point([255 if x > peak * .5 else 0 for x in range(256)])
    if not all(_connected(strokes.crop((x, 0, y, ink.height))) for x, y in positions):
        return None
    # Strong off-axis ink in the numeric field might be a different-colour
    # sign or unit. Never silently remove it during colour separation.
    r, g, b = original.crop(band).split()
    other = ImageChops.subtract(ImageChops.lighter(r, ImageChops.lighter(g, b)), ink)
    if other.crop((split, 0, w, ink.height)).getextrema()[1] > peak * .85:
        return None
    gray = ink.point([round(255 * max(0, (x/peak-.4)/.6)) for x in range(256)])
    view = ImageOps.expand(gray, (0, ink.height//3), fill=0)
    return ChromaCounter(view.convert('RGB'), letters, len(positions))


def chroma_reading(candidate, text, confidence):
    """A full untouched OCR line must match the independent pixel layout."""
    if not isinstance(text, str) or not .97 <= confidence <= 1:
        return None
    match = re.fullmatch(r'([A-Za-z]{3,18}): ([0-9]{3,10})', text)
    if match and len(match[1]) == candidate.letters and len(match[2]) == candidate.digits:
        return text
    return None
