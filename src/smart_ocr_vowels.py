"""Verify Arabic diacritics on short, high-contrast, single-line OCR crops.

Use the original pixels and the selected engine's reading. Only the eight
Arabic combining marks U+064B..U+0652 may differ. The renderer runs in the
existing Qt application without a lexicon, screen access or another OCR call.
"""
from PIL import Image, ImageChops, ImageFilter
from PyQt5.QtCore import QPointF
from PyQt5.QtGui import QFontInfo, QFontMetricsF, QGuiApplication

import ocr_line_vowels as raster
from smart_ocr_detached import inspect_detached
from smart_ocr_tanwin import inspect_tanwin


def _positions(text):
    if not isinstance(text, str) or not 3 <= len(text) <= 58:
        return None
    if " " in text:
        positions = raster._positions(text)
    else:
        units = list(raster._UNIT.finditer(text))
        if not 3 <= len(units) <= 12 or "".join(m[0] for m in units) != text:
            return None
        positions = [m.span(2) for m in units]
    if positions and all(text[a:b] in raster._MARKS for a, b in positions):
        return positions


def _rivals(text, positions, index):
    a, b = positions[index]
    for mark in raster._MARKS:
        if mark != text[a:b]:
            yield text[:a] + mark + text[b:]
    # In a ligature the same visible mark may belong to either letter.
    # A tie for its attachment point is also reason to keep the OCR.
    if index and positions[index - 1] == (a - 1, a - 1):
        yield text[:a - 1] + text[a:b] + text[a - 1] + text[b:]
    if index + 1 < len(positions) and positions[index + 1] == (b + 1, b + 1):
        yield text[:a] + text[b] + text[a:b] + text[b + 1:]


def _verify(target, original, proposed, font, draw, origin, cancel):
    """Compare the whole line and every competing mark in its actual context."""
    if raster.skeleton(original) != raster.skeleton(proposed):
        return original
    old, new = _positions(original), _positions(proposed)
    if not old or not new or len(old) != len(new):
        return original
    edits = [k for k, ((a, b), (i, j)) in enumerate(zip(old, new))
             if original[a:b] != proposed[i:j]]
    # Never strip marks from a letter. Limit work on heavily corrupted input.
    if not 1 <= len(edits) <= 4 or any(new[k][0] == new[k][1] for k in edits):
        return original

    # A right-aligned RTL run can start at a fractional pixel, even though its
    # right edge lies on a whole pixel. Check both anchors before judging ink.
    width = QFontMetricsF(font).horizontalAdvance(proposed)
    x = origin.x()
    best = None
    for start in dict.fromkeys((x, round(x + width) - width, round(x))):
        point = QPointF(start, origin.y())
        rendered = raster._cut(draw(proposed, point))
        diff = ImageChops.difference(target, rendered)
        loss = raster._energy(diff)
        if best is None or loss < best[0]:
            best = (loss, point, diff)
    loss, point, diff = best
    # Ignore tiny quantization differences from foreground/background blending
    # but never allow a strong unexplained pixel, even on a very long line.
    if (loss > 2 * raster._PIXEL or diff.getextrema()[1] > 48
            or diff.filter(ImageFilter.BoxBlur(1)).getextrema()[1] > 18):
        return original
    for k in edits:
        for trial in _rivals(proposed, new, k):
            if cancel and cancel():
                return original
            other = raster._cut(draw(trial, point))
            if raster._error(target, other) < loss + raster._PIXEL:
                return original
    return proposed


def inspect_vowels(image, text, cancel=None):
    """Return the input verbatim unless every changed mark is visible.

    The caller must pass the original PIL crop and have a live Qt GUI runtime
    with matching fonts. A QCoreApplication alone is insufficient and skipped.
    """
    if (not isinstance(image, Image.Image) or not 35 <= image.width <= 900
            or not 19 <= image.height <= 200 or (cancel and cancel())):
        return text
    if (not isinstance(QGuiApplication.instance(), QGuiApplication)
            or QGuiApplication.closingDown()):
        return text
    if image.width <= 720 and image.height <= 115:
        checked = _inspect_short_line(image, text, cancel)
        if checked != text or (cancel and cancel()):
            return checked
    # Never chain corrections. The final-word verifier compares projected
    # strokes at native resolution, including on larger text captures.
    return inspect_tanwin(image, text, cancel)


def _inspect_short_line(image, text, cancel):
    positions = _positions(text)
    if not positions:
        # Long captions exceed the font search budget. The geometric pass
        # validates its own alphabet, joins, marks, and line bounds.
        return inspect_detached(image, text, cancel)
    ink = raster._ink(image)
    bounds = ink.getbbox() if ink is not None else None
    if not bounds:
        return inspect_detached(image, text, cancel)
    x, y, right, bottom = bounds
    target = ink.crop((x - 10, y - 18, right + 10, bottom + 18))
    for native in (False, True):
        if cancel and cancel():
            return text
        result = _review(target, text, positions, cancel, native)
        if result is not None:
            return text if cancel and cancel() else result
    return inspect_detached(image, text, cancel)


def _review(target, text, positions, cancel, native):
    """Keep the same font hinting for registration, shaping and all rivals."""
    with raster._canvas(max(720, target.width + 28), target.height, {}) as (draw, _):
        match = raster._place(draw, target, text, cancel, native)
    if not match or (cancel and cancel()):
        return None
    face, size, origin, score, before = match
    residual = ImageChops.difference(target, before)
    delta = residual.filter(ImageFilter.BoxBlur(1))
    if delta.getextrema()[1] <= 45:
        return text
    active = raster._active(text, positions, delta, face, size, origin, native)
    if not active:
        return None
    font = raster._font(face, size, native)
    with raster._canvas(*target.size, {}) as (draw, painter):
        painter.setFont(font)
        if native and (score >= .98 or " " not in text) and not origin.x().is_integer():
            # Hinted base letters can map a fractional and an integral origin
            # to identical pixels, while their marks rasterize differently.
            point = QPointF(int(origin.x()), origin.y())
            if not raster._error(before, raster._cut(draw(text, point))):
                origin = point

        def render(trial):
            return raster._cut(draw(trial, origin))

        proposal = raster._propose(text, active, residual, target, render, cancel)
        if not proposal or (cancel and cancel()):
            return None
        result = _verify(target, text, proposal[0], font, draw, origin, cancel)
        if (result == text and not native and " " in text and .93 <= score < .98
                and len(proposal[1]) <= 4 and not (cancel and cancel())):
            # A close face can stop registration too early. Try the same
            # reading, point and size with at most one other installed face.
            other = _alternate(face, size, proposal[0], right_width=target.width - 20)
            if other is not None:
                painter.setFont(other)
                result = _verify(target, text, proposal[0], other, draw, origin, cancel)
    return result if result != text else None


def _alternate(face, size, text, right_width):
    closest = None
    error = 2.
    for family in raster._FACES:
        if family == face:
            continue
        font = raster._font(family, size)
        if QFontInfo(font).family().casefold() != family.casefold():
            continue
        gap = abs(QFontMetricsF(font).horizontalAdvance(text) - right_width)
        if gap < error:
            closest, error = font, gap
    return closest
