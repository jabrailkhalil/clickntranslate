"""Verify isolated Arabic OCR against the same crop.

All rasters and candidate text live for one call. No model, dictionary, disk,
network, application widgets or paired reference strings are used here.
"""
from functools import lru_cache
import re
import sys
import unicodedata

from PIL import Image, ImageChops, ImageFilter
from PyQt5 import QtCore, QtGui

_FACES = ('Arial', 'Tahoma', 'Amiri', 'Dubai', 'Times New Roman', 'Segoe UI')
_VOWELS = '\u064e\u064f\u0650\u0652'
_SHADDA = '\u0651'
_UNITS = re.compile(r'([\u0621-\u063a\u0641-\u064a])([\u064b-\u0652]*)')
_LEVELS = tuple(range(256))
_CUTOFF = [i if i >= 36 else 0 for i in _LEVELS]
_BYTE_CUTOFF = bytes(_CUTOFF)
_NEAR = [0] + [255] * 255
_COLOUR = [min(255, v * 2 + 5) for v in _LEVELS]

try:
    from math import sumprod as _dot
except ImportError:  # Python < 3.12
    def _dot(a, b):
        return sum(i * j for i, j in zip(a, b))


def _mass(im):
    return _dot(_LEVELS, im.histogram())


@lru_cache(maxsize=256)
def _ink_levels(peak):
    # Only the intensity transfer curve is shared. No images or text.
    return bytes(min(255, round(v * 255 / peak)) if v * 7 >= peak else 0 for v in _LEVELS)


def _normalize(im):
    curve = _ink_levels(max(1, im.getextrema()[1]))
    pixels = im.tobytes().translate(curve)
    return Image.frombuffer('L', im.size, pixels, 'raw', 'L', 0, 1)


def _word(text, *, allow_plain=False):
    units = _UNITS.findall(text)
    if not 2 <= len(units) <= 10 or ''.join(a + b for a, b in units) != text:
        return None
    if not allow_plain and not any(z in text for z in _VOWELS):
        return None
    if any(m.count(_SHADDA) > 1 or len(m.replace(_SHADDA, '')) > 1 for _, m in units):
        return None
    return units


def _ink(image):
    if image.mode not in ('L', 'RGB', 'RGBA'):
        return None
    if image.mode == 'RGBA' and image.getextrema()[3][0] != 255:
        return None
    rgb = image if image.mode == 'RGB' else image.convert('RGB')
    w, h = rgb.size
    diff = ImageChops.difference(rgb, Image.new('RGB', rgb.size, rgb.getpixel((0, 0))))
    # Restrict colour checks to the non-background rectangle plus padding.
    # Preserve the original background sample and account for omitted zeros.
    raw_box = diff.getbbox()
    if not raw_box:
        return None
    l, t, r, b = raw_box
    if min(l, t, w-r, h-b) < 3:
        border = diff.copy()
        border.paste((0, 0, 0), (3, 3, w - 3, h - 3))
        if max(v for _, v in border.getextrema()) > 4:
            return None
    roi = max(0, l-3), max(0, t-3), min(w, r+3), min(h, b+3)
    diff = diff.crop(roi)
    gray = rgb.crop(roi).convert('L')
    lo, hi = gray.getextrema()
    bg = rgb.crop((0, 0, 1, 1)).convert('L').getpixel((0, 0))
    lo, hi = min(lo, bg), max(hi, bg)
    if max(bg - lo, hi - bg) < 90 or min(bg - lo, hi - bg) > 5:
        return None
    r, g, b = diff.split()
    mx = ImageChops.lighter(ImageChops.lighter(r, g), b)
    if (sum(mx.histogram()[:5]) + w*h - mx.width*mx.height) * 2 < w * h:
        return None
    # Never discard isolated faint strokes as background noise.
    delta = ImageChops.difference(gray, Image.new('L', gray.size, bg))
    peak = max(bg - lo, hi - bg)
    strong = delta.point([255 if v * 7 >= peak else 0 for v in _LEVELS])
    near = strong.filter(ImageFilter.BoxBlur(2)).point(_NEAR)
    if ImageChops.subtract(mx, near).getextrema()[1] > 2:
        return None
    if ImageChops.subtract(mx, diff.convert('L').point(_COLOUR)).getbbox():
        return None
    normalized = _normalize(delta)
    ink = Image.new('L', (w, h))
    ink.paste(normalized, roi)
    return ink


def _center(im, box, offset=0):
    rows = im.crop(box).resize((1, box[3] - box[1]), Image.Resampling.BOX).tobytes()
    cut = max(rows) * .48
    ys = [i for i, v in enumerate(rows) if v >= cut]
    mass = sum(rows[i] for i in ys)
    if not mass:
        return offset + (box[1] + box[3]) // 2
    return round(offset + box[1] + sum(i * rows[i] for i in ys) / mass)


def _draw_unhinted(painter, text, face, size, offset=0):
    font = QtGui.QFont(face)
    font.setPixelSize(size)
    font.setHintingPreference(QtGui.QFont.PreferNoHinting)
    layout = QtGui.QTextLayout(text, font)
    layout.beginLayout()
    line = layout.createLine()
    if not line.isValid():
        layout.endLayout()
        return False
    line.setLineWidth(600)
    layout.endLayout()
    # Snap absolute glyph positions relative to a shared baseline. Rounding
    # individual advances would accumulate position errors along the word.
    baseline = line.ascent()
    origin = QtCore.QPointF(16 - offset, 74)
    runs = layout.glyphRuns()
    if not runs or line.textLength() != len(text):
        return False
    for run in runs:
        if run.rawFont().familyName().casefold() != face.casefold() or 0 in run.glyphIndexes():
            return False
        run.setPositions([QtCore.QPointF(round(pt.x()), round(pt.y() - baseline)) for pt in run.positions()])
        painter.drawGlyphRun(origin, run)
    return True


def _render(text, face, size, width=640, offset=0, rounded=False):
    image = QtGui.QImage(width, 128, QtGui.QImage.Format_Grayscale8)
    image.fill(0)
    painter = QtGui.QPainter(image)
    try:
        painter.setPen(QtCore.Qt.white)
        if rounded:
            if not _draw_unhinted(painter, text, face, size, offset):
                return None
        else:
            font = QtGui.QFont(face)
            font.setPixelSize(size)
            painter.setFont(font)
            if painter.fontInfo().family().casefold() != face.casefold():
                return None
            painter.drawText(QtCore.QRect(-offset, 0, 640, 128), int(QtCore.Qt.AlignCenter), text)
    finally:
        painter.end()
    pixels = image.constBits().asstring(image.byteCount())
    if width <= 256:
        return Image.frombuffer('L', (width, 128), pixels.translate(_BYTE_CUTOFF),
                                'raw', 'L', image.bytesPerLine(), 1)
    return Image.frombuffer('L', (width, 128), pixels, 'raw', 'L', image.bytesPerLine(), 1).point(_CUTOFF)


def _prepare(painter, image, text, face, size, rounded=False):
    # Reuse the Qt surface for this word. Copy out only non-empty rows into
    # owned memory before the next painter operation.
    painter.fillRect(image.rect(), QtCore.Qt.black)
    if rounded:
        if not _draw_unhinted(painter, text, face, size):
            return None
    else:
        font = QtGui.QFont(face)
        font.setPixelSize(size)
        painter.setFont(font)
        if painter.fontInfo().family().casefold() != face.casefold():
            return None
        painter.drawText(image.rect(), int(QtCore.Qt.AlignCenter), text)
    ptr = image.constBits()
    ptr.setsize(image.byteCount())
    pix = Image.frombuffer('L', (640, 128), ptr, 'raw', 'L', 640, 1)
    raw = pix.getbbox()
    if not raw or (rounded and min(*raw[:2], 640-raw[2], 128-raw[3]) < 2):
        return None
    cut = pix.crop(raw)
    glyph = Image.frombuffer('L', cut.size, cut.tobytes().translate(_BYTE_CUTOFF), 'raw', 'L', 0, 1)
    box = glyph.getbbox()
    if not box:
        return None
    return glyph, box, raw[0], raw[1]


def _place(target, text, w, cancel, rounded=False, prior=None):
    image = QtGui.QImage(640, 128, QtGui.QImage.Format_Grayscale8)
    painter = QtGui.QPainter(image)
    try:
        painter.setPen(QtCore.Qt.white)
        return _match(painter, image, target, text, w, cancel, rounded, prior)
    finally:
        painter.end()


def _match(painter, image, target, text, w, cancel, rounded, prior=None):
    box = target.getbbox()
    body = target.crop(box)
    total = _mass(body)
    best = None
    score = 0.
    proj = target.resize((w + 20, 1), Image.Resampling.BOX).crop((10, 0, w+10, 1))
    for face in ((prior[0],) if prior else _FACES):
        if cancel and cancel():
            return None
        ref = _prepare(painter, image, text, face, 36, rounded)
        if not ref:
            continue
        rb = ref[1]
        estimate = round(36 * w / (rb[2] - rb[0]))
        span = 1 if w >= 70 else 2
        for size in range(max(22, estimate - span), min(55, estimate + span) + 1):
            item = ref if size == 36 else _prepare(painter, image, text, face, size, rounded)
            if not item:
                continue
            glyph, cb, dx, dy = item
            if abs(w - (cb[2] - cb[0])) > 5:
                continue
            left = cb[0] - 10
            v = _center(glyph, cb, dy) - dy
            if cb[1] < v - 61 or cb[3] > v + 61:
                continue
            amount = _mass(glyph.crop(cb))
            denominator = total + amount
            if 1 - abs(total - amount) / denominator <= score:
                continue
            # The vertical average of each column bounds ink overlap at
            # every shift. A 128-row BOX sum has exactly representable weights
            # and round-to-nearest adds an uncertainty of 64 intensity units.
            if 2 * min(total, amount) / denominator < .72:
                continue
            vertical = glyph.crop((cb[0], cb[1], cb[0]+w, cb[1]+128))
            columns = vertical.resize((w, 1), Image.Resampling.BOX)
            upper = _mass(ImageChops.darker(proj, columns)) * 128 + w * 64
            if 2 * upper / denominator < max(.72, score):
                continue
            x0, y0, x1, y1 = box
            for top in range(v - 67, v - 60):
                region = glyph.crop((left + x0, top + y0, left + x1, top + y1))
                overlap = _mass(ImageChops.darker(body, region))
                fit = 2 * overlap / denominator
                if fit > score:
                    score = fit
                    best = face, size, left+dx, top+dy, fit, rounded
            if score >= .99:
                return best
    # Preserve the font estimate for a possible second pass. Both passes
    # must independently meet the original .79 threshold before verification.
    return best


def _alternatives(units, i, *, endings=False):
    letter, old = units[i]
    fixed = _SHADDA if _SHADDA in old else ''
    # A final doubled vowel can differ from a simple vowel by one stroke.
    # Fathatan may be attached to the letter preceding a supporting alif.
    vowels = _VOWELS
    if endings:
        if i == len(units) - 1:
            vowels += '\u064b\u064c\u064d'
        elif i == len(units) - 2 and units[-1][0] in 'اى':
            vowels += '\u064b'
    for vowel in ('', *vowels):
        mark = unicodedata.normalize('NFC', fixed + vowel)
        if old != mark:
            variant = units.copy()
            variant[i] = letter, mark
            yield variant, ''.join(a + b for a, b in variant)


def _search(units, initial, target, render, cancel, *, endings=False):
    total = _mass(target)
    chosen = units
    fit = initial
    for i, (_, mark) in enumerate(units):
        if cancel and cancel():
            return None
        if any(ch in mark for ch in '\u064b\u064c\u064d'):
            continue
        best, change = fit, chosen
        for variant, text in _alternatives(chosen, i, endings=endings):
            candidate = render(text)
            if candidate is None:
                return None
            delta = _mass(ImageChops.difference(target, candidate))
            score = 1 - delta / (total + _mass(candidate))
            if score > best:
                best, change = score, variant
        if (best - fit) * total >= 255 * 2.5:
            fit, chosen = best, change
        if (1 - fit) * total < 255 * 2.5:
            break
    if fit >= .80 and fit - initial >= .003:
        return ''.join(a + b for a, b in chosen)
    return None


def _smooth(im):
    return _normalize(im.filter(ImageFilter.GaussianBlur(radius=.6)))


def _supported(original, new, target, render, cancel, *, verify_all=False):
    # Recheck each changed position with all the other proposed marks fixed.
    # A high global score alone can hide a missing dot or nearby vowel.
    units = _word(new, allow_plain=True)
    before_units = _UNITS.findall(original)
    if not units or len(units) != len(before_units):
        return False
    # Substituting a short vowel is permitted. Erasing a mark is not.
    if any(x != y or len(v) < len(u) for (x, u), (y, v) in zip(before_units, units)):
        return False
    old, ref = render(original), render(new)
    if old is None or ref is None:
        return False
    softened = _smooth(ref)
    raw_diff = ImageChops.difference(target, ref)
    soft_diff = ImageChops.difference(target, softened)
    raw_loss, soft_loss = _mass(raw_diff), _mass(soft_diff)
    soft = soft_loss < raw_loss
    if soft:
        ref, diff, loss = softened, soft_diff, soft_loss
    else:
        diff, loss = raw_diff, raw_loss
    total = _mass(target)
    fit = 1 - loss / (total + _mass(ref))
    if fit < (.97 if original == new else .95) or diff.filter(ImageFilter.BoxBlur(2)).getextrema()[1] > 45:
        return False
    if verify_all and loss:
        # A strong terminal stroke outside the observed ink can indicate
        # a cropped word padded back to its original image dimensions.
        visible, predicted = target.getbbox(), ref.getbbox()
        if not visible or not predicted or any(abs(a - b) > 1 for a, b in zip(visible, predicted)):
            return False
    if soft:
        old = _smooth(old)
    before = 1 - _mass(ImageChops.difference(target, old)) / (total + _mass(old))
    if original != new and fit - before < .003:
        return False
    # Outside the two ink boxes the residual is zero. Padding exceeds
    # the radius of both the maximum and the subsequent box blur.
    l, t, r, b = ImageChops.lighter(target, ref).getbbox()
    box = max(0, l-4), max(0, t-4), min(target.width, r+4), min(target.height, b+4)
    seen, predicted = target.crop(box), ref.crop(box)
    missing = ImageChops.subtract(seen, predicted.filter(ImageFilter.MaxFilter(3)))
    if missing.getextrema()[1] >= 36:
        return False
    extra = ImageChops.subtract(predicted, seen.filter(ImageFilter.MaxFilter(3)))
    if ImageChops.lighter(missing, extra).filter(ImageFilter.BoxBlur(2)).getextrema()[1] > 12:
        return False
    for i, (pre, post) in enumerate(zip(before_units, units)):
        # A local hypothesis may already contain the wrong vowel. A change
        # elsewhere does not validate unchanged positions in a blurred word.
        if pre == post and (not verify_all or not loss):
            continue
        if cancel and cancel():
            return False
        for _, other in _alternatives(units, i, endings=verify_all):
            rival = render(other)
            if rival is None:
                return False
            if soft:
                rival = _smooth(rival)
            margin = _mass(ImageChops.difference(target, rival)) - loss
            if margin < 1.5 * 255 or margin < .60 * _mass(ImageChops.difference(ref, rival)):
                return False
    return True


def _match_gdi(draw, text, body, cancel):
    # Try nearby pixel sizes. Rank by ink overlap at the same left edge.
    total = _mass(body)
    w, h = body.size
    best, high = None, .79
    mid_body = _center(body, (0, 0, w, h))
    for face in ('Arial', 'Tahoma', 'Times New Roman', 'Segoe UI'):
        if cancel and cancel():
            return None
        ref = draw(text, face, 36)
        rb = ref.getbbox() if ref is not None else None
        if not rb:
            continue
        estimate = round(36 * w / (rb[2] - rb[0]))
        for dp in (0, -1, 1, -2, 2):
            size = estimate + dp
            if not 22 <= size <= 55 or (abs(dp) == 2 and w >= 70):
                continue
            ink = ref if size == 36 else draw(text, face, size)
            box = ink.getbbox() if ink is not None else None
            if not box or abs((box[2] - box[0]) - w) > 4:
                continue
            left = box[0]
            denominator = total + _mass(ink.crop(box))
            mid = _center(ink, box) - mid_body
            for top in range(mid-3, mid+4):
                roi = ink.crop((left, top, left+w, top+h))
                score = 2 * _mass(ImageChops.darker(body, roi)) / denominator
                if score > high:
                    best, high = (face, size, left, top, score), score
            if high >= .99:
                return best
    return best


def _native(image, text, units, palette, cancel, local):
    # Sparse palettes can be Windows antialiased or subpixel text. We
    # require the final RGB raster itself, not just a plausible ink mask.
    bg = image.getpixel((0, 0))
    fg = max((c for _, c in palette), key=lambda c: sum(abs(x-y) for x, y in zip(bg, c)))
    if min(abs(x-y) for x, y in zip(bg, fg)) < 90:
        return None
    if len({x > y for x, y in zip(fg, bg)}) != 1:
        return None
    background = Image.new('RGB', image.size, bg)
    diff = ImageChops.difference(image, background)
    box = diff.getbbox()
    if not box:
        return None
    l, t, r, b = box
    if min(l, t, image.width-r, image.height-b) < 3 or not (16 <= r-l <= 400 and 12 <= b-t <= 105):
        return None
    if sum(count for count, color in palette if color == bg) < image.width * image.height // 2:
        return None
    from gdi_surface import Surface
    # Match the green coverage plane. Check all three channels at the end.
    lut = [min(255, round(abs(v - bg[1]) * 255 / abs(fg[1] - bg[1]))) for v in _LEVELS]
    body = image.crop(box).getchannel(1).point(lut)
    bound = body.getbbox()
    if not bound:
        return None
    body = body.crop(bound)
    quality = 4 if len(palette) <= 16 else 5
    with Surface(bg, fg, quality) as buf:
        def draw(token, face, size):
            pic = buf.draw(token, face, size)
            return pic.getchannel(1).point(lut) if pic is not None else None

        match = _match_gdi(draw, text, body, cancel)
        if not match:
            return None
        face, size, left, top, fit = match
        w, h = body.size
        target = body.crop((-8, -20, w+8, h+20))
        cache = {}

        def render(token):
            if token not in cache:
                ink = draw(token, face, size)
                if ink is None:
                    return None
                cache[token] = ink.crop((left-8, top-20, left+w+8, top+h+20))
            return cache[token]

        new = _search(units, fit, target, render, cancel, endings=local) if fit < .9971 else None
        if local and new is None and fit >= .98:
            new = text
        if not new or not _supported(text, new, target, render, cancel):
            return None
        pic = buf.draw(new, face, size)
        if pic is None or (cancel and cancel()):
            return None
        native_box = ImageChops.difference(pic, Image.new('RGB', pic.size, bg)).getbbox()
        if not native_box or min(*native_box[:2], pic.width-native_box[2], pic.height-native_box[3]) < 2:
            return None
        aligned = pic.crop(native_box)
        if aligned.size != (r-l, b-t):
            return None
        delta = ImageChops.difference(aligned, image.crop(box))
        return new if max(high for _, high in delta.getextrema()) <= 2 else None


def _resolve(image, source, cancel=None, *, local=False):
    """Return None on abstention. Never start a Qt application here."""
    if not 2 <= len(source) <= 30 or not 16 <= image.width <= 800 or not 12 <= image.height <= 220:
        return None
    text = unicodedata.normalize('NFC', source)
    units = _word(text, allow_plain=local)
    if not units or not isinstance(QtGui.QGuiApplication.instance(), QtGui.QGuiApplication):
        return None
    if QtCore.QCoreApplication.closingDown() or (cancel and cancel()):
        return None
    # A desktop capture arrives as RGBA even when all pixels are opaque.
    if image.mode == 'RGBA':
        if image.getextrema()[3][0] != 255:
            return None
        image = image.convert('RGB')
    if sys.platform == 'win32' and image.mode == 'RGB':
        palette = image.getcolors(96)
        if palette:
            fixed = _native(image, text, units, palette, cancel, local)
            return _accept(fixed, text, source, cancel)
    ink = _ink(image)
    box = ink.getbbox() if ink is not None else None
    if not box:
        return None
    x, y, right, bottom = box
    w, h = right - x, bottom - y
    if w < 16 or w > 400 or h < 12 or h > 105 or min(x, y, image.width-right, image.height-bottom) < 3:
        return None
    mid = _center(ink, box)
    if y < mid-64 or bottom > mid+64:
        return None
    target = ink.crop((x-10, mid-64, right+10, mid+64))
    # First preserve the usual Qt result verbatim. An alternate renderer
    # is tried only on local abstention, using the best font as a prior.
    first = _place(target, text, w, cancel)
    if first and first[4] >= .79:
        result = _verify_match(first, target, text, source, units, w, cancel, local)
        if result is not None:
            return result
    if local and first and not (cancel and cancel()):
        alt = _place(target, text, w, cancel, True, first)
        if alt and alt[4] >= .79:
            return _verify_match(alt, target, text, source, units, w, cancel, local)
    return None


def _verify_match(match, target, text, source, units, w, cancel, local):
    face, size, left, top, fit, rounded = match
    # A per-crop cache only, bounded by the maximum ten-letter word length.
    cache = {}

    def render(token):
        if token not in cache:
            raw = _render(token, face, size, w+20, left, rounded)
            cache[token] = raw.crop((0, top, w+20, top+128)) if raw is not None else None
        return cache[token]

    if not local and fit >= .9971:
        return None
    result = _search(units, fit, target, render, cancel, endings=local) if fit < .9971 else None
    if local and result is None and fit >= .87:
        result = text
    if result and _supported(text, result, target, render, cancel, verify_all=local):
        return _accept(result, text, source, cancel)
    return None


def _accept(result, text, source, cancel):
    if not result or (cancel and cancel()):
        return None
    if result == text:
        return source
    # A completely unmarked response needs evidence at multiple letters.
    if not any(z in text for z in _VOWELS) and sum(z in _VOWELS for z in result) < 2:
        return None
    return result


def confirmed_word(image, source, cancel=None):
    """Accept an independent local OCR hypothesis only if its raster agrees."""
    return _resolve(image, source, cancel, local=True)


def verified_word(image, source, cancel=None):
    """Keep the original OCR result, byte for byte, on abstention."""
    return _resolve(image, source, cancel) or source
