"""English live counters and status lines. Always return a whole OCR reading."""
import re
from typing import NamedTuple


# A line reader can mistake part of the background for a mark after a
# counter. Restrict a second look to a label and one unsigned integer.
# Preserve expressions, signed or fractional values, units and ranges.
_TRAILING_SIGN = re.compile(r'(?P<counter>[A-Za-z]+(?: [A-Za-z]+)*: ?[0-9]{1,9})[−-]')


def needs_sign_check(text: str) -> bool:
    return _TRAILING_SIGN.fullmatch(text) is not None


def confirms_unsigned_counter(text: str, candidate: str, confidence: float) -> bool:
    """Require independent detection of the entire label, spacing and digits."""
    match = _TRAILING_SIGN.fullmatch(text)
    return (match is not None and candidate == match['counter']
            and .94 <= confidence <= 1.)


# Whitespace within a timestamp, or a merged long counter, can indicate
# lost separators. Preserve the detector's entire reading in such cases.
_FRAGMENT = re.compile(r'\d:\s+\d|^[A-Za-z ]+: *\d+(?:[/.:]+\d+|\d{4,})$')


def needs_full_read(text: str, original: str) -> bool:
    """Defer possible terminal cursors and merged fields to the full layout."""
    for line in (text, original):
        if line.startswith('/') or '|' in line or _FRAGMENT.search(line):
            return True
    return False


def status_strip(image) -> bool:
    """Admit one row of aligned fields even when their background or gaps vary.

    Horizontal changes within glyphs survive a ruled background. Require a
    continuous band, quiet margins and visible ink spanning most of the strip.
    A small fraction of trailing descenders may reach the bottom edge.
    """
    from PIL import Image, ImageChops
    w, h = image.size
    if not (12 <= h <= 170 and 16 <= w <= min(800, 20 * h)
            and w >= (3 if h <= 16 else 6) * h):
        return False
    gray = image.convert('L')
    delta = ImageChops.difference(gray.crop((0, 0, w - 1, h)), gray.crop((1, 0, w, h)))
    edges = delta.point([0] * 26 + [255] * 230)
    box = edges.getbbox()
    if not box or box[0] == 0 or box[2] - box[0] < .55 * w:
        return False
    rows = edges.resize((1, h), Image.Resampling.BOX).tobytes()
    peak = max(rows)
    if peak < 24 or rows[0] or rows[-1] > peak * .10:
        return False
    active = [y for y, v in enumerate(rows) if v >= max(4, peak * .12)]
    if len(active) < max(5, h // 3) or active[-1] - active[0] + 1 != len(active):
        return False
    if any(v > 1 for v in rows[:max(0, active[0] - 2)]):
        return False
    return not any(v > 1 for v in rows[active[-1] + 1 + max(3, h // 4):])


def compact_status_strip(image):
    """Reduce only very large, nearly white gaps in a prepared game image."""
    from PIL import Image
    gray = image.convert('L')
    mask = gray.point([255] * 245 + [0] * 11)
    box = mask.getbbox()
    if not box:
        return image
    height = box[3] - box[1]
    columns = bytes(mask.crop(box).getprojection()[0])
    gaps = [m for m in re.finditer(b'\x00+', columns) if len(m.group()) >= 3 * height]
    if len(gaps) != 1:
        return image
    gap = gaps[0]
    margin = max(1, round(.30 * height))
    left = box[0] + gap.start() + margin
    right = box[0] + gap.end() - margin
    if right <= left:
        return image
    w, h = image.size
    result = Image.new(image.mode, (w - right + left, h))
    result.paste(image.crop((0, 0, left, h)))
    result.paste(image.crop((right, 0, w, h)), (left, 0))
    return result


_WORD = re.compile(r'[A-Za-z]+:?')
_VALUE = re.compile(r'[+−-]?[0-9]+(?:[.,][0-9]+)?(?:%|[A-Za-z]{1,4})?')
_TIME = re.compile(r'[0-9]{1,2}:[0-5][0-9](?::[0-5][0-9])?')


def status_reading(text: str, confidence: float) -> bool:
    """Do not interpret a merged value, a cursor, a range, or incomplete input."""
    if (not .94 <= confidence <= 1 or not 4 <= len(text) <= 80
            or needs_full_read(text, text)):
        return False
    parts = text.split(' ')
    if not _WORD.fullmatch(parts[0]) or len(parts[0].rstrip(':')) < 2:
        return False
    values = 0
    for i, part in enumerate(parts[1:], 1):
        if _VALUE.fullmatch(part) or _TIME.fullmatch(part):
            if _VALUE.fullmatch(parts[i - 1]) or _TIME.fullmatch(parts[i - 1]):
                return False
            values += 1
        elif part in ('-', ':'):
            if (i + 1 == len(parts) or not parts[i - 1].isalpha()
                    or not (_VALUE.fullmatch(parts[i + 1]) or _TIME.fullmatch(parts[i + 1]))):
                return False
        elif not _WORD.fullmatch(part) or (part.endswith(':') and i + 1 == len(parts)):
            return False
    return values > 0


def try_status_strip(worker, read) -> bool:
    """Use one local line attempt. Any veto leaves the full reader available."""
    if worker._is_cancelled():
        return True
    from smart_ocr import RAPID
    text, confidence = read(RAPID)
    if worker._is_cancelled():
        return True
    accepted = status_reading(text, confidence)
    budget = getattr(worker, 'smart_budget', None)
    if budget is not None:
        budget.status.record(not accepted)
    if accepted and not worker._is_cancelled():
        worker.result_ready.emit(text)
    return accepted


class _RetryDelay:
    """Back off after repeated expensive layout vetoes.

    The regular OCR request always runs. Simple geometry declines are cheap
    and carry no evidence of a failing engine. Never store text or pixels.
    """
    def __init__(self):
        self._vetoes = self._rest = 0
        self._delay = 4

    def allow(self):
        if self._rest:
            self._rest -= 1
            return False
        return True

    def record(self, layout_veto):
        if not layout_veto:
            self._delay = 4
        self._vetoes = self._vetoes + 1 if layout_veto else 0
        if self._vetoes >= 2:
            self._vetoes, self._rest = 0, self._delay
            self._delay = min(16, 2 * self._delay)


class ReviewBudget(_RetryDelay):
    """A rejected status probe must never suppress a regular single-line read."""
    def __init__(self):
        super().__init__()
        self.status = _RetryDelay()


class LiveFields(NamedTuple):
    """Visual constraints for one line. No OCR string survives the request."""
    kind: str
    letters: int = 0
    digits: int = 0
    split: tuple = ()
    decimal: bool = False
    interior: tuple = ()


def _track(image):
    """Look for a horizontal progress track between two text fields."""
    from PIL import Image, ImageOps
    w, h = image.size
    contrast = ImageOps.autocontrast(image)
    active = contrast.point([0] * 90 + [255] * 166)
    columns = bytes(active.getprojection()[0])
    gaps = [m for m in re.finditer(b'\x00+', columns) if len(m.group()) >= 4 * h]
    if len(gaps) != 1:
        return None
    left, right = gaps[0].span()
    if left < 4 * h or not h <= w - right <= 4 * h:
        return None
    # The track must be thin, near the midline, and visible even over the
    # unfilled part. Do not cut through words or ordinary empty spacing.
    row = image.crop((left, 0, right, h)).resize((1, h), Image.Resampling.BOX).tobytes()
    baseline = sorted(row)[h // 2]
    highlight = [i for i, v in enumerate(row) if v >= baseline + 7]
    if not (1 <= len(highlight) <= h // 5 and min(highlight) >= h // 3
            and max(highlight) <= 2 * h // 3):
        return None
    # The filled part is brighter and could resemble a trailing minus sign.
    # Require it to be detached, continuous and aligned with the rest of the bar.
    base = columns[:left].rfind(b'\x00') + 1
    if base < 4 * h or left - base < h // 2:
        return None
    ink = active.crop((base, 0, left, h)).getbbox()
    if not ink or ink[1] < min(highlight) - 2 or ink[3] > max(highlight) + 3:
        return None
    blank = base - len(columns[:base].rstrip(b'\x00'))
    if blank < h // 4:
        return None
    left = base - blank
    active = contrast.point([0] * 140 + [255] * 116)
    for part in (active.crop((0, 0, left, h)), active.crop((right, 0, w, h))):
        box = part.getbbox()
        rows = bytes(part.getprojection()[1])
        if (not box or box[1] == 0 or box[3] == h or box[3] - box[1] < h // 3
                or len(re.findall(b'\x01+', rows)) != 1):
            return None
    # Retain evidence of the decimal point. A line reader can silently turn
    # e.g. 4.5% into 45% without losing confidence.
    value = active.crop((right, 0, w, h))
    dots = 0
    for run in re.finditer(b'\x01+', bytes(value.getprojection()[0])):
        glyph = value.crop((run.start(), 0, run.end(), h)).getbbox()
        if glyph[3] - glyph[1] <= h // 4:
            if glyph[1] < h // 2 or dots:
                return None
            dots += 1
    pad = max(1, round(h / 4))
    return LiveFields('track', decimal=bool(dots), split=(left + min(pad, blank // 2), right - pad))


def live_fields(image):
    """Check original pixels before enlarging a short, bright-on-dark HUD."""
    from PIL import Image, ImageOps
    w, h = image.size
    if not ((18 <= h <= 64 and 2 * h <= w <= 9 * h) or
            (18 <= h <= 48 and 800 < w <= 1200 and w >= 18 * h)):
        return None
    gray = image.convert('L')
    lo, hi = gray.getextrema()
    if hi - lo < 60 or gray.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0)) > 130:
        return None
    if w > 800:
        return _track(gray)
    mask = ImageOps.autocontrast(gray, cutoff=1).point([0] * 140 + [255] * 116)
    # A thin rectangular HUD border would connect all projected columns.
    rows = mask.resize((1, h), Image.Resampling.BOX).tobytes()
    rules = [y for y, v in enumerate(rows) if v >= 200]
    interior = ()
    if rules:
        top = [y for y in rules if y < h // 3]
        bottom = [y for y in rules if y >= 2 * h // 3]
        if not top or not bottom or len(top) + len(bottom) != len(rules):
            return None
        # Only trim a border when the discarded bands contain no detached
        # symbols. In particular, do not erase a sign beside a thin rule.
        y0, y1 = top[-1] + 1, bottom[0]
        margin = w // 16
        if y1 - y0 < 9:
            return None
        # A rounded corner may project one pixel past the horizontal rule.
        # Reject outside ink unless confined to the corners next to that rule.
        for start, stop, adjacent in ((0, top[0], top[0] - 1),
                                     (bottom[-1] + 1, h, bottom[-1] + 1)):
            for y in range(start, stop):
                if rows[y] and (y != adjacent or
                                mask.crop((margin, y, w - margin, y + 1)).getbbox()):
                    return None
        panel = mask.crop((0, y0, w, y1))
        cols = panel.resize((w, 1), Image.Resampling.BOX).tobytes()
        for edge in (cols[:margin], cols[w - margin:]):
            stroke = edge.strip(b'\x00')
            if stroke and (min(stroke[0], stroke[-1]) < 200 or 0 in stroke):
                return None
        interior = (margin, y0, w - margin, y1)
        mask = mask.crop(interior)
    box = mask.getbbox()
    if not box or 0 in box[:2] or box[2] == mask.width or box[3] == mask.height:
        return None
    height = box[3] - box[1]
    cols, rows = map(bytes, mask.getprojection())
    runs = [m.span() for m in re.finditer(b'\x01+', cols)]
    if not (9 <= height <= .85 * h and 5 <= len(runs) <= 26
            and len(re.findall(b'\x01+', rows)) == 1):
        return None
    # Require a diagonal slash in a separated, three-glyph fraction.
    if runs[-3][0] - runs[-4][1] >= 2 * height:
        a, b = runs[-2]
        slash = mask.crop((a, box[1], b, box[3]))
        upper = slash.crop((0, 0, b - a, height // 2)).getbbox()
        lower = slash.crop((0, height // 2, b - a, height)).getbbox()
        if upper and lower and upper[0] > lower[0] and upper[2] > lower[2]:
            return LiveFields('fraction', len(runs) - 3, 2)
        return None
    # Already tightly framed counters retain the existing enlarged path.
    # Preserve the raw view only if enlargement would magnify a panel border
    # or a long empty tail alongside a small label.
    if not rules and (height > 16 or w - box[2] < 1.5 * h):
        return None
    # Verify a colon by its two distinct dots. Count all glyphs after it,
    # including a potential sign, so a dropped digit or sign vetoes the line.
    for i, (a, b) in enumerate(runs[3:-1], 3):
        if b - a > height / 3:
            continue
        dots = bytes(mask.crop((a, 0, b, mask.height)).getprojection()[1])
        spans = [m.span() for m in re.finditer(b'\x01+', dots)]
        if (len(spans) == 2 and spans[1][0] - spans[0][1] >= height / 4
                and all(y - x <= height / 3 for x, y in spans)):
            return LiveFields('counter', i, len(runs) - i - 1, interior=interior)
    return None


def field_reading(fields, readings):
    """Validate whole field readings. Never guess a missing digit or sign."""
    if len(readings) != (2 if fields.kind == 'track' else 1):
        return None
    minimum = .97 if fields.kind == 'track' else .94
    if not all(minimum <= confidence <= 1 for _, confidence in readings):
        return None
    text = readings[0][0]
    if fields.kind == 'track':
        value = readings[1][0]
        if (re.fullmatch(r'[\w.-]{2,64}\.[a-zA-Z]{2,6}', text, re.ASCII)
                and re.fullmatch(r'[0-9]{1,3}(?:[.,][0-9]{1,2})?%', value)
                and ('.' in value or ',' in value) == fields.decimal
                and float(value[:-1].replace(',', '.')) <= 100):
            return text + ' ' + value
    elif fields.kind == 'fraction':
        m = re.fullmatch(r'([A-Za-z]{3,18}) ?([0-9]/[0-9])', text)
        if m and len(m[1]) == fields.letters:
            return m[1] + ' ' + m[2]
    elif fields.kind == 'counter':
        m = re.fullmatch(r'([A-Za-z]{3,18}) ?: ?([0-9]{1,8})', text)
        if m and len(m[1]) == fields.letters and len(m[2]) == fields.digits:
            return text
    return None


_COMPACT_COUNT = re.compile(r'([A-Za-z]{3,18})(?::([0-9]{1,4})| ([0-9])\3{3,9})')


def repeated_count_disagrees(text, candidate):
    """Same unsigned label and repeated digit, one missing or extra slot."""
    before = _COMPACT_COUNT.fullmatch(text)
    after = _COMPACT_COUNT.fullmatch(candidate)
    return bool(before and after and before[3] and before[3] == after[3]
                and before[1] == after[1] and abs(len(text) - len(candidate)) == 1)


def _repetition_pattern(mask, slots, box):
    """Distinguish a uniform run from one different, surrounded glyph."""
    # Masks have unit gaps and widths vary by at most one column. Align by
    # their left edge; Jaccard distance ignores all shared background pixels.
    width = max(b - a for a, b in slots)

    def bits(a):
        part = mask.crop((a, box[1], a + width, box[3]))
        return int.from_bytes(part.tobytes(), 'big')

    anchor = bits(slots[0][0])
    outlier = None
    for i, (a, _) in enumerate(slots[1:], 1):
        glyph = bits(a)
        distance = (anchor ^ glyph).bit_count() / (anchor | glyph).bit_count()
        if distance <= .20:
            continue
        if distance < .40 or i == len(slots) - 1 or outlier is not None:
            return None
        outlier = i
    return len(slots), outlier


def _counter_slots(ink, threshold, letters, spaced):
    """Count separate glyphs only when the label and number are clearly apart."""
    mask = ink.point([0] * threshold + [255] * (256 - threshold))
    box = mask.getbbox()
    if not box or 0 in box[:2] or box[2] == ink.width or box[3] == ink.height:
        return None
    h = box[3] - box[1]
    cols, rows = map(bytes, mask.getprojection())
    runs = [m.span() for m in re.finditer(b'\x01+', cols)]
    if not (6 <= h <= 24 and len(re.findall(b'\x01+', rows)) == 1 and len(runs) > letters):
        return None
    split = letters + int(spaced)
    if split >= len(runs) or runs[split][0] - runs[split-1][1] < h / 2:
        return None
    if spaced:
        start, stop = runs[letters]
        dots = mask.crop((start, 0, stop, mask.height))
        if stop - start > h / 3 or len(re.findall(b'\x01+', bytes(dots.getprojection()[1]))) != 2:
            return None
    suffix = runs[split:]
    for start, stop in suffix:
        glyph = mask.crop((start, 0, stop, mask.height)).getbbox()
        if not glyph or glyph[3] - glyph[1] < .7 * h or stop - start > h:
            return None
    if not spaced:
        widths = [b - a for a, b in suffix]
        pitches = [r[0] - l[0] for l, r in zip(suffix, suffix[1:])]
        if (len(suffix) < 4 or max(widths) - min(widths) > 1
                or max(pitches) - min(pitches) > 1):
            return None
        return _repetition_pattern(mask, suffix, box)
    return len(suffix), None


def review_compact_counter(text, confidence, original, reread):
    """Use a second full line, never synthesize or truncate a number."""
    match = _COMPACT_COUNT.fullmatch(text)
    if match is None:
        return text
    from PIL import Image, ImageChops
    image = original()
    w, h = image.size
    if not (16 <= h <= 64 and 2*h <= w <= 9*h):
        return text
    r, g, b = image.convert('RGB').split()
    ink = ImageChops.lighter(ImageChops.lighter(r, g), b)
    if ink.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0)) > 120:
        return text
    spaced = bool(match[2])
    layout = _counter_slots(ink, 140, len(match[1]), spaced)
    if not layout or layout != _counter_slots(ink, 170, len(match[1]), spaced):
        return text
    n, outlier = layout
    if spaced:
        if n != len(match[2]):
            return text
        candidate, score = reread(image)
        return candidate if .94 <= score <= 1 and candidate == text.replace(':', ': ') else text

    difference = n - (len(text) - len(match[1]) - 1)
    if outlier is None:
        if abs(difference) != 1 or confidence >= .94:
            return text
    elif difference not in (0, 1, 2):
        return text

    # A wider input separates repeated strokes on a CTC time axis.
    wide = image.resize((round(1.5*w), h), Image.Resampling.BICUBIC)
    candidate, score = reread(wide)
    label, _, digits = candidate.partition(' ')
    if (not .97 <= score <= 1 or label != match[1] or len(digits) != n
            or not digits.isascii() or not digits.isdecimal()):
        return None
    if any((digit != match[3]) != (i == outlier) for i, digit in enumerate(digits)):
        return None
    if outlier is not None:
        # A shape mismatch can locate an outlier but cannot name it. Require
        # two complete readings to agree before accepting a new digit.
        from PIL import ImageOps
        reverse = ImageOps.invert(ImageOps.autocontrast(image.convert('L'), cutoff=1))
        confirmed, score = reread(reverse.convert('RGB'))
        if not .97 <= score <= 1 or confirmed != candidate:
            return None
    return candidate
