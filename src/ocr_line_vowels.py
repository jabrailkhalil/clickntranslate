"""Conservative pixel proof of short Arabic phrases in a flat, opaque crop.

Inputs are a single PIL image and its OCR hypothesis. The renderer never sees
the filename, phrase ID, annotations or a second image. No lexical resources
or engine calls. Keep the input string on ambiguity. A QGuiApplication and
installed Arabic fonts must already exist. Caller can cancel between probes.
"""
import re
from contextlib import contextmanager
from math import ceil, floor

from PIL import Image, ImageChops, ImageFilter
from PyQt5.QtCore import QPointF, Qt
from PyQt5.QtGui import QFont, QFontInfo, QGuiApplication, QImage, QPainter, QTextLayout

from arabic_pixel_check import _BYTE_CUTOFF, _ink

try:
    from math import sumprod
except ImportError:  # Python prior to 3.12
    def sumprod(a, b):
        return sum(x * y for x, y in zip(a, b))


_FACES = ("Arial", "Tahoma", "Dubai", "Segoe UI", "Times New Roman", "Amiri", "Noto Naskh Arabic")
_VOWELS = "\u064b\u064c\u064d\u064e\u064f\u0650\u0652"
_SHADDA = "\u0651"
_MARKS = ("", *_VOWELS, _SHADDA, *(v + _SHADDA for v in _VOWELS[:-1]))
_UNIT = re.compile(r"([\u0621-\u063a\u0641-\u064a])([\u064b-\u0652]*)")
_ALPHABET = re.compile(r"[\u0621-\u063a\u0641-\u064a\u064b-\u0652 ]+[،؟!.…]?")
_SQUARES = tuple(i * i for i in range(256))
_PIXEL = 255 ** 2


def skeleton(text):
    """Strip only the eight supported combining marks, leaving all else intact."""
    return re.sub(r"[\u064b-\u0652]", "", text)


def _positions(text):
    if (not isinstance(text, str) or not 5 <= len(text) <= 58
            or not _ALPHABET.fullmatch(text) or not 1 <= text.count(" ") <= 6
            or text != " ".join(text.split())):
        return None
    positions = [m.span(2) for m in _UNIT.finditer(text)]
    if not 4 <= len(positions) <= 22 or not re.fullmatch(r"[ ،؟!.…]*", _UNIT.sub("", text)):
        return None
    return positions


def _energy(img):
    return sumprod(_SQUARES, img.histogram())


def _error(a, b):
    return _energy(ImageChops.difference(a, b))


def _font(face, size, native=False):
    font = QFont(face)
    font.setPixelSize(size)
    # Resolve both values explicitly. Otherwise QPainter inherits the UI's
    # vertical hinting, so the same crop scores differently after a theme change.
    font.setHintingPreference(QFont.PreferDefaultHinting if native else QFont.PreferNoHinting)
    return font


def _cut(img):
    # Return independent storage before the painter reuses the buffer.
    return Image.frombytes("L", img.size, img.tobytes().translate(_BYTE_CUTOFF))


@contextmanager
def _canvas(width, height, measurements):
    surface = QImage(width, height, QImage.Format_Grayscale8)
    surface.fill(0)
    painter = QPainter(surface)
    count = 0

    def draw(text, origin, font=None):
        """Temporary L view, valid until the next draw call."""
        nonlocal count
        painter.fillRect(surface.rect(), Qt.black)
        if font is not None:
            painter.setFont(font)
        painter.drawText(origin, text)
        count += 1
        ptr = surface.constBits()
        ptr.setsize(surface.byteCount())
        return Image.frombuffer("L", (width, height), ptr, "raw", "L", surface.bytesPerLine(), 1)

    try:
        painter.setPen(Qt.white)
        yield draw, painter
    finally:
        painter.end()
        measurements["draws"] = measurements.get("draws", 0) + count


def _axis(target, ink, low, high):
    """Maximal correlation of two one-dimensional ink projections."""
    pad = max(0, -low, high + len(ink) - len(target))
    padded = bytes(pad) + target + bytes(pad)
    return max(range(low, high + 1), key=lambda j: sumprod(
        padded[j + pad:j + pad + len(ink)], ink))


def _axes(image):
    return (
        image.resize((image.width, 1), Image.Resampling.BOX).tobytes(),
        image.resize((1, image.height), Image.Resampling.BOX).tobytes(),
    )


def _place(draw, target, text, cancel, native=False):
    """Fit font, pixel size and subpixel origin using this same phrase."""
    norm = _energy(target)
    box = target.getbbox()
    width = box[2] - box[0]
    best = None
    threshold = .82
    origin = QPointF(15.5, round(target.height * .64))
    tx, ty = _axes(target)
    for face in _FACES:
        if cancel and cancel():
            return None
        font = _font(face, 36, native)
        if QFontInfo(font).family().casefold() != face.casefold():
            continue
        reference = draw(text, origin, font)
        bounds = reference.getbbox()
        if not bounds or bounds[2] >= reference.width:
            continue
        estimate = 36 * width / (bounds[2] - bounds[0])
        base = round(estimate)
        for size in (base, base - 1, base + 1):
            if not 22 <= size <= 55:
                continue
            if size != base and abs(size - estimate) * width / estimate > 6:
                continue
            glyph = draw(text, origin, _font(face, size, native))
            bb = glyph.getbbox()
            if (not bb or abs(bb[2] - bb[0] - width) > 5
                    or bb[3] - bb[1] >= target.height):
                continue
            cut = _cut(glyph.crop(bb))
            gx, gy = _axes(cut)
            x = _axis(tx, gx, box[0] - 4, box[0] + 4)
            mid = (box[1] + box[3] - cut.height) // 2
            y = _axis(ty, gy, mid - 15, mid + 15)
            view = cut.crop((-x, -y, target.width - x, target.height - y))
            score = 1 - _error(target, view) / (_energy(cut) + norm)
            ox = x - bb[0] + origin.x()
            oy = y - bb[1] + origin.y()
            best_x = ox
            if score >= .84:
                for offset in (.25, -.25, .5, -.5):
                    if score >= .9999:
                        break
                    loc = QPointF(ox + offset, oy)
                    shifted = _cut(draw(text, loc).crop((0, 0, *target.size)))
                    fine = 1 - _error(target, shifted) / (_energy(shifted) + norm)
                    if fine > score:
                        score, best_x, view = fine, loc.x(), shifted
            if score > threshold:
                threshold = score
                best = (face, size, QPointF(best_x, oy), score, view)
            if score >= .845:
                break
        if threshold >= .944:
            break
    return best


def _active(text, positions, delta, face, size, origin, native=False):
    """Localize mismatch on shaped letters, accounting for right-to-left advances."""
    layout = QTextLayout(skeleton(text), _font(face, size, native))
    layout.beginLayout()
    line = layout.createLine()
    if line.isValid():
        line.setLineWidth(delta.width)
    layout.endLayout()
    if not line.isValid():
        return []
    active = []
    skipped = 0
    for a, b in positions:
        index = a - 1 - skipped
        skipped += b - a
        start, stop = sorted((line.cursorToX(index)[0], line.cursorToX(index + 1)[0]))
        left = max(0, floor(origin.x() + start - .06 * size))
        right = min(delta.width, ceil(origin.x() + stop + .06 * size))
        cell = (left, 0, right, delta.height)
        if right > left and delta.crop(cell).getextrema()[1] > 45:
            active.append((a, b, cell))
    return active


def _propose(text, active, original, target, render, cancel):
    # One full-line render per diacritic instead of one per letter and mark.
    choices = [[(_energy(original.crop(box)), text[a:b])] for a, b, box in active]
    for mark in _MARKS:
        if cancel and cancel():
            return None
        trial = text
        for a, b, _ in reversed(active):
            trial = trial[:a] + mark + trial[b:]
        err = ImageChops.difference(target, render(trial))
        for j, (a, b, box) in enumerate(active):
            if mark != text[a:b]:
                choices[j].append((_energy(err.crop(box)), mark))
    chars = text
    edits, rivals = [], {}
    for (a, b, _), rank in reversed(list(zip(active, choices))):
        initial = rank[0][0]
        rank.sort()
        minimum, choice = rank[0]
        if initial - minimum < .65 * _PIXEL:
            continue
        rivals[a] = [mark for _, mark in rank[1:4]]
        edits.append((a, text[a:b], choice, (rank[1][0] - minimum) / _PIXEL))
        chars = chars[:a] + choice + chars[b:]
    if not edits:
        return None
    # Undo changes that do not help in the full context. Adjacent diacritics
    # can extend beyond individual cells, especially in ligatures.
    loss = _error(target, render(chars))
    accepted = []
    for a, old, new, margin in reversed(edits):
        if cancel and cancel():
            return None
        at = a + sum(len(n) - len(o) for _, o, n, _ in accepted)
        competitor = chars[:at] + old + chars[at + len(new):]
        cost = _error(target, render(competitor))
        if cost <= loss:
            chars, loss = competitor, cost
        else:
            accepted.append((a, old, new, min(margin, (cost - loss) / _PIXEL)))
    return (chars, accepted, rivals) if accepted else None


def _proof(target, proposal, original_error, render, plain, cancel, measurements):
    chars, edits, rivals = proposal
    final = render(chars)
    diff = ImageChops.difference(target, final)
    loss = _energy(diff)
    fit = 1 - loss / (_energy(final) + _energy(target))
    peak = diff.filter(ImageFilter.BoxBlur(1)).getextrema()[1]
    margin = min(item[3] for item in edits)
    measurements.update(fit=round(fit, 5), peak=peak, margin=round(margin, 3), nedit=len(edits))
    if plain and (fit < .99 or len(edits) < 2):
        return None
    if fit < .98 or peak > 60 or margin < .7 or original_error <= loss:
        return None
    # The observed residual must explain most of each changed shape,
    # including when the old and competing marks are rendered in context.
    support = 1.
    for j, (a, old, new, _) in enumerate(edits):
        if cancel and cancel():
            return None
        at = a + sum(len(n) - len(o) for _, o, n, _ in edits[:j])
        for mark in sorted({old, *rivals[a]} - {new}):
            alternative = render(chars[:at] + mark + chars[at + len(new):])
            cost = _error(target, alternative)
            gap = _error(final, alternative)
            if not gap:
                return None
            support = min(support, (cost - loss) / gap)
            if cost - loss < .65 * _PIXEL or support < .58:
                measurements["support"] = round(support, 3)
                return None
    measurements["support"] = round(support, 3)
    return chars


def verify(image, text, measures=None, cancel=None, *, native=False):
    """Return original hypothesis on abstention. Never replace a base character."""
    if (not isinstance(image, Image.Image) or not 35 <= image.width <= 720
            or not 19 <= image.height <= 115 or (cancel and cancel())
            or not isinstance(QGuiApplication.instance(), QGuiApplication)):
        return text
    positions = _positions(text)
    if not positions:
        return text
    measurements = measures if measures is not None else {}
    target = _ink(image)
    bounds = target.getbbox() if target is not None else None
    if not bounds:
        return text
    x, y, right, bottom = bounds
    target = target.crop((x - 10, y - 18, right + 10, bottom + 18))
    with _canvas(max(720, target.width + 28), target.height, measurements) as (draw, _):
        measurements["ink"] = True
        match = _place(draw, target, text, cancel, native)
    if not match:
        return text
    face, size, origin, score, before = match
    measurements.update(face=face, size=size, pre=round(score, 4))
    original = ImageChops.difference(target, before)
    delta = original.filter(ImageFilter.BoxBlur(1))
    if delta.getextrema()[1] <= 45:
        return text
    active = _active(text, positions, delta, face, size, origin, native)
    plain = skeleton(text) == text
    if not active or plain and len(active) < 2:
        return text
    measurements["active"] = len(active)
    with _canvas(*target.size, measurements) as (draw, painter):
        painter.setFont(_font(face, size, native))

        def render(s):
            return _cut(draw(s, origin))

        proposal = _propose(text, active, original, target, render, cancel)
        if not proposal:
            return text
        new = _proof(target, proposal, _energy(original), render, plain, cancel, measurements)
    if not new or skeleton(new) != skeleton(text) or (cancel and cancel()):
        return text
    return new

def verify_display(image, text, cancel=None, *, allow_stems=False):
    """Match the display rasterizer, keeping the original reading on uncertainty."""
    if QGuiApplication.closingDown():
        return text
    evidence = {}
    checked = verify(image, text, evidence, cancel=cancel)
    if checked != text or not evidence.get("ink") or (cancel and cancel()):
        return checked
    best = evidence.get("pre", 0)
    native = False
    if best < .95:
        # Windows can align thin strokes to whole pixels. Use the same
        # rendering mode for registration, shaping and the final proof.
        other = {}
        checked = verify(image, text, other, cancel=cancel, native=True)
        if checked != text or (cancel and cancel()):
            return checked
        if other.get("pre", 0) > best:
            native, best = True, other["pre"]
    if allow_stems and best < .973:
        from ocr_line_stems import recover
        return recover(image, text, cancel, native=native, initial=best)
    return text
