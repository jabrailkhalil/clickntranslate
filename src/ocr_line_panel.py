"""Second view for flat UI panels with stray edges in the selected margin.
No vocabulary or reference text. Preserve the entire central stroke envelope.
"""

import re
from PIL import Image, ImageChops


def inner_panel(image):
    w, h = image.size
    if not (20 <= h <= 168 and 2.2 * h <= w <= min(24 * h, 1450)):
        return None
    gray = image.convert("L")
    step = max(1, round(h / 34))
    dx = ImageChops.difference(gray.crop((step, 0, w, h)), gray.crop((0, 0, w - step, h)))
    profile = dx.resize((1, h), Image.Resampling.BOX).tobytes()
    peak = max(profile)
    if peak < 14:
        return None
    # Taper corner and border activity with the interior of the frame.
    strip = max(2, round(min(0.15 * w, 0.50 * h)))
    profile = dx.crop((strip, 0, dx.width - strip, h)).resize((1, h), Image.Resampling.BOX).tobytes()
    peak = max(profile)
    active = [y for y, v in enumerate(profile) if v >= max(2, 0.11 * peak)]
    if not active or peak < 14:
        return None
    a, b = active[0], active[-1] + 1
    height = b - a
    if not max(7, 0.20 * h) <= height <= 0.66 * h or min(a, h - b) < 0.08 * h:
        return None
    # Leave enough space for dots, without exposing full-width rules and frames.
    pad = max(2, round(0.22 * height))
    top, bottom = max(0, a - pad), min(h, b + pad)
    if bottom - top > 0.88 * h:
        return None
    inside = gray.crop((0, a, w, b))
    dy = ImageChops.difference(inside.crop((0, 1, w, height)), inside.crop((0, 0, w, height - 1)))
    columns = dy.resize((w, 1), Image.Resampling.BOX).tobytes()
    edge = max(columns)
    if edge < 12:
        return None
    boundary = max(3, round(0.63 * h))

    # Search for a quiet vertical gutter on each side. Never cut touching strokes.
    def side(seq):
        limit = min(w // 4, boundary)
        best = None
        for match in re.finditer(
            b"\x00+", bytes(0 if x <= max(2, edge // 24) else 1 for x in seq[:limit])
        ):
            x, z = match.span()
            if z - x < max(3, 0.23 * height):
                continue
            if x > 0 and sum(seq[:x]) > 0.06 * sum(seq):
                continue
            if best is None or z - x > best[0]:
                best = z - x, max(x, z - pad)
        return best[1] if best else 0

    left, right = side(columns), side(columns[::-1])
    if w - left - right < 0.55 * w:
        return None
    return image.crop((left, top, w - right, bottom))
