"""A conservative geometry gate for horizontal line crops, using only Pillow.

True means "looks like a candidate single band". It is not proof of text or
legibility. False should route to the normal multi-line recognizer. Pass an
already decoded, opaque screenshot crop. The source pixels are never modified.
"""

from PIL import Image, ImageChops


def _profile(gradient):
    return gradient.resize((1, gradient.height), Image.Resampling.BOX).tobytes()


def _strength(diff):
    # Max absolute channel difference retains edges of iso-luminant colours.
    if diff.mode == "L":
        return diff
    red, green, blue = diff.split()
    return ImageChops.lighter(ImageChops.lighter(red, green), blue)


def _split(rows, peak, centre):
    # Detect a trough between two substantial peaks. Prefix/suffix maxima
    # preserve ties, important for two identical lines of text.
    suffix = rows[::-1]
    for i in range(1, len(rows)):
        if suffix[i - 1] > suffix[i]:
            suffix[i] = suffix[i - 1]
    left = 0
    for value, right in zip(rows, reversed(suffix)):
        smaller = min(left, right)
        if smaller > peak * 0.16 and smaller > 2.6 * value:
            return True
        if value > left:
            left = value

    # A subtitle / small label may carry much less energy than the body.
    # Require spatial separation, so nearby detached accents can stay.
    h = len(rows)
    for side, mid in ((rows, centre), (rows[::-1], h - 1 - centre)):
        outer = position = 0
        floor = peak * (0.045 if mid > (h - 1) * 0.52 else 0.10)
        for i, value in enumerate(side):
            if i >= mid:
                break
            if outer > floor and outer > 1.55 * value and mid - position > 0.34 * h:
                return True
            if value > outer:
                outer, position = value, i
    return False


def _gutter(dx):
    """Find a straight empty seam separating two bands, including shallow tilt."""
    w, h = dx.size
    if w < 40 or h < 17:
        return False
    if w > 136:
        dx = dx.resize((136, h), Image.Resampling.BOX)
    w = dx.width
    border = max(4, round(0.27 * h))
    # Nearest preserves the actual zero-valued gap, including one blank scanline.
    limit = min(int(0.38 * h), round(w * 0.16))
    offsets = [round(limit * k / 5) for k in range(1, 6)]
    for delta in [0] + [v for i in offsets for v in (i, -i)]:
        if delta:
            mask = dx.transform(
                (w, h),
                Image.Transform.AFFINE,
                (1, 0, 0, delta / w, 1, -0.5 * delta),
                Image.Resampling.NEAREST,
            )
        else:
            mask = dx
        rows = _profile(mask)
        inner = rows[border : h - border]
        peak = max(rows)
        if peak < 7 or min(inner) > peak * 0.31:
            continue
        y = border + inner.index(min(inner))
        weaker = min(max(rows[: y - 1]), max(rows[y + 2 :]))
        if (
            weaker >= peak * 0.09
            and rows[y] < 0.41 * weaker
            and min(sum(rows[:y]), sum(rows[y + 1 :])) > 0.055 * sum(rows)
        ):
            return True
    return False


def _classify(image):
    if image.mode not in ("L", "RGB", "RGBA") or "transparency" in image.info:
        return "mode"
    w, h = image.size
    if not (48 <= w <= 1408 and 15 <= h <= 220 and 1.1 * h <= w <= 22 * h):
        return "size"
    if image.mode == "RGBA":
        if image.getchannel("A").getextrema()[0] != 255:
            return "alpha"
        image = image.convert("RGB")
    if h > 60 or w > 520:
        image = image.resize((min(520, w), min(60, h)), Image.Resampling.BILINEAR)
        w, h = image.size

    # Horizontal contrast identifies repeated strokes. Cropping instead of
    # rolling prevents a fictitious edge between opposite image boundaries.
    step = max(1, round(h / 28))
    dx = _strength(ImageChops.difference(image.crop((0, 0, w - step, h)), image.crop((step, 0, w, h))))
    raw = _profile(dx)
    rows = [a + 2 * b + c for a, b, c in zip(raw[:1] + raw[:-1], raw, raw[1:] + raw[-1:])]
    peak, total = max(rows), sum(rows)
    if peak < 36 or dx.getextrema()[1] < 22:
        return "weak"
    if not 0.17 * peak * h <= total <= 0.77 * peak * h:
        return "density"
    rim = min(h // 8, 3)
    if max(sum(rows[:rim]), sum(rows[-rim:])) > 0.27 * peak * rim:
        return "margin"
    centre = sum(i * value for i, value in enumerate(rows)) / total
    distance = abs(centre - (h - 1) / 2)
    if distance > 0.155 * h:
        return "off-centre"
    if distance > 0.07 * h:
        spread = sum((i - centre) ** 2 * value for i, value in enumerate(rows))
        if spread > total * (0.225 * h) ** 2:
            return "dispersed"
    if _split(rows, peak, centre) or _gutter(dx):
        return "multiple"
    if sum(2 * value >= peak for value in rows) < 0.12 * h:
        return "spike"

    # Reject isolated icons, vertical stripes and simple boundaries.
    columns = dx.resize((dx.width, 1), Image.Resampling.BOX).tobytes()
    threshold = peak / 32
    if sum(value > threshold for value in columns) < 0.25 * w:
        return "narrow"
    dy = _strength(ImageChops.difference(image.crop((0, 0, w, h - step)), image.crop((0, step, w, h))))
    if sum(_profile(dy)) < 0.055 * total:
        return "stripes"
    return "yes"


def is_line(image: Image.Image) -> bool:
    """Return whether an opaque PIL crop qualifies for the one-band path."""
    if not isinstance(image, Image.Image):
        return False
    try:
        return _classify(image) == "yes"
    except (ValueError, OSError):
        # A closed or unreadable image cannot authorize the fast path.
        return False


EDGE_LUT = [0] * 8 + [255] * 248


def include_ink(ink, y, end, rect):
    """Expand to the full inter-cut edge envelope, including isolated dots."""
    box = ink.crop((0, y, ink.width, end)).getbbox()
    if not box:
        return None
    x0, top, x1, bottom = box
    top += y
    bottom += y
    if (y and top == y) or (end < ink.height and bottom == end):
        # A proposed cut touches ink. Leave ambiguous ownership to page OCR.
        return None
    left, t, r, b = rect
    # dx column x compares pixels x and x+1. Rectangles are half-open.
    return (
        min(left, max(0, x0 - 2)),
        min(t, max(y, top - 2)),
        max(r, min(ink.width + 1, x1 + 3)),
        max(b, min(end, bottom + 2)),
    )


def quiet_cut(dx, start, end):
    """Prefer a pair of rows with no visible horizontal edge between projections."""
    if end - start < 3:
        return (start + end) // 2
    middle = (start + end) // 2
    best, cost = middle, (256, 0)
    for cut in range(start + 1, end):
        peak = dx.crop((0, cut - 1, dx.width, cut + 1)).getextrema()[1]
        if (peak, abs(middle - cut)) < cost:
            cost = peak, abs(middle - cut)
            best = cut
    return best if cost[0] < 8 else middle


def bands(image, *, shift=False):
    """Return one or several unambiguous horizontal regions, top to bottom.

    Keep rows separate only where there is a continuous strip of low edge
    activity. Never drop a fragment to rescue another row.
    """
    if is_line(image):
        return [(0, 0, *image.size)]
    if not isinstance(image, Image.Image) or image.mode not in ("L", "RGB", "RGBA"):
        return []
    w, h = image.size
    if not (64 <= w <= 1200 and 39 <= h <= 220 and w >= h):
        return []
    if "transparency" in image.info or (image.mode == "RGBA" and image.getextrema()[3][0] != 255):
        return []
    if image.mode == "RGBA":
        image = image.convert("RGB")
    dx = _strength(ImageChops.difference(image.crop((0, 0, w - 1, h)), image.crop((1, 0, w, h))))
    rows = _profile(dx)
    peak = max(rows)
    if peak < 10:
        return []
    valley = max(1, round(peak * 0.055))
    # Do not silently crop even a weak line against an outer edge.
    if max(rows[0], rows[-1]) > valley:
        return []
    runs = []
    first = None
    for i, v in enumerate(rows):
        if v > valley:
            if first is None:
                first = i
        elif first is not None:
            if runs and first - runs[-1][1] <= max(2, round(0.045 * h)):
                first = runs.pop()[0]
            runs.append((first, i))
            first = None
    if not 2 <= len(runs) <= 4:
        return []
    heights = [b - a for a, b in runs]
    if min(heights) < max(9, 0.65 * max(heights)):
        return []
    cuts = [0]
    for (_, bottom), (top, _) in zip(runs, runs[1:]):
        if not 0.16 * min(heights) <= top - bottom <= 1.22 * max(heights):
            return []
        cuts.append(quiet_cut(dx, bottom, top) if shift else (top + bottom) // 2)
    cuts.append(h)
    result = []
    ink = dx.point(EDGE_LUT)
    for (a, b), y, end in zip(runs, cuts, cuts[1:]):
        contrast = dx.crop((0, a, w - 1, b))
        columns = contrast.resize((w - 1, 1), Image.Resampling.BOX).tobytes()
        cutoff = max(2, 0.08 * max(columns))
        active = [x for x, v in enumerate(columns) if v >= cutoff]
        if not active:
            return []
        left, right = active[0], active[-1] + 2
        # A gap wider than a glyph could divide table cells.
        if right - left < 0.28 * w or max(
            (j - i for i, j in zip(active, active[1:])), default=0
        ) > 1.12 * (b - a):
            return []
        pad = max(2, round(0.23 * (b - a)))
        rect = (max(0, left - pad), max(y, a - pad), min(w, right + pad), min(end, b + pad))
        rect = include_ink(ink, y, end, rect)
        if rect is None or not is_line(image.crop(rect)):
            return []
        result.append(rect)
    return result
