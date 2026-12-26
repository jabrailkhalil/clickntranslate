"""Reading order shared by the GUI and the isolated OCR worker."""

import math
import unicodedata

from ocr_paragraphs import cjk_boundary


def is_rtl_text(text):
    directions = [unicodedata.bidirectional(c) for c in text]
    return sum(d in {'R', 'AL'} for d in directions) > directions.count('L')


def inline_reading_order(items, *, position, text):
    """Order word boxes without reversing characters or Latin runs in RTL."""
    return _reading_order(sorted(items, key=position), text)


def _reading_order(ordered, text):
    if not is_rtl_text(' '.join(str(text(item)) for item in ordered)):
        return ordered
    groups = []
    latin_run = []
    kinds = []
    for item in ordered:
        directions = {unicodedata.bidirectional(c) for c in str(text(item))}
        kinds.append(-1 if directions.intersection({'R', 'AL'}) else
                     1 if directions.intersection({'L', 'EN', 'AN'}) else 0)
    # OCR can split a decimal, time or URL into number/Latin and punctuation
    # boxes. Neutral separators inside that run must keep their visual order.
    following = [0] * len(kinds)
    next_kind = 0
    for index in range(len(kinds) - 1, -1, -1):
        following[index] = next_kind
        if kinds[index]:
            next_kind = kinds[index]
    for index, item in enumerate(ordered):
        if kinds[index] == 1 or (kinds[index] == 0 and latin_run and following[index] == 1):
            latin_run.append(item)
        else:
            if latin_run:
                groups.append(latin_run)
                latin_run = []
            groups.append([item])
    if latin_run:
        groups.append(latin_run)
    return [item for group in reversed(groups) for item in group]


def windows_word_rects(words):
    """Unpositioned text can be copied, but has no reliable overlay bounds."""
    try:
        rects = [word.bounding_rect for word in words]
        if all(r.width > 0 and r.height > 0 and
               all(math.isfinite(n) for n in (r.x, r.y, r.width, r.height)) for r in rects):
            return rects
    except (AttributeError, TypeError, ValueError, OverflowError, OSError):
        pass
    return []


def _inline_text(words, text_of, spaced):
    """Assemble a logical OCR line without turning glyph boxes into words."""
    parts = []
    previous = None
    for word in words:
        text = str(text_of(word)).strip()
        if not text:
            continue
        if previous is not None:
            if text[0].isascii():
                parts.append(' ')
            elif unicodedata.category(text[0]).startswith('M'):
                parts[-1] += text
                previous = word
                continue
            elif not cjk_boundary(parts[-1], text) or spaced(previous, word):
                parts.append(' ')
        parts.append(text)
        previous = word
    return ''.join(parts)


def _word_gap(gap, height):
    # Vision returns normalized coordinates. Converting both edges to pixels
    # can put an exact 0.6-height gap a few ulps above the threshold.
    return gap > .6 * height + 1e-8


def _windows_gap(previous, current):
    # Unknown geometry cannot justify a space inside a Han or kana sequence.
    rects = windows_word_rects((previous, current))
    if not rects:
        return False
    a, b = rects
    return _word_gap(b.x - (a.x + a.width), max(a.height, b.height))


def _row_gap(previous, current):
    if previous[0] is None or current[0] is None:
        return False
    return _word_gap(current[0] - (previous[0] + previous[2]), max(previous[3], current[3]))


def positioned_line_text(rows):
    """Rows are in reading order and start with x, y, width, height, text."""
    return _inline_text(rows, lambda row: row[4], _row_gap)


def windows_line_text(line, *, words=None):
    """WinRT emits individual Han and kana glyphs, and Arabic words in visual order."""
    if words is None:
        words = list(getattr(line, 'words', ()) or ())
    if not words:
        return str(getattr(line, 'text', '') or '')
    if is_rtl_text(' '.join(str(word.text) for word in words)):
        try:
            words = inline_reading_order(words, position=lambda word: float(word.bounding_rect.x),
                                         text=lambda word: word.text)
        except (AttributeError, TypeError, ValueError, OSError):
            # Some results have text only. Keep the original reading order in that case.
            if getattr(line, 'text', ''):
                return str(line.text)
    return _inline_text(words, lambda word: word.text, _windows_gap) or str(getattr(line, 'text', '') or '')


def _korean_fragments(first, second):
    """Repair a WinRT line break only when the gap matches an existing word space."""
    if not first or not second or len(first) + len(second) < 3:
        return None
    if not all('\uac00' <= str(words[0].text)[:1] <= '\ud7a3' for words in (first, second)):
        return None
    if not windows_word_rects(first) or not windows_word_rects(second):
        return None
    left, right = sorted((first, second), key=lambda group: group[0].bounding_rect.x)
    a, b = left[-1].bounding_rect, right[0].bounding_rect
    height = min(a.height, b.height)
    gap = b.x - (a.x + a.width)
    if (height <= 0 or max(a.height, b.height) > 1.5 * height or not 0 <= gap <= 1.2 * height
            or abs((a.y + a.height / 2) - (b.y + b.height / 2)) > .4 * height):
        return None
    for group in (left, right):
        for before, after in zip(group, group[1:]):
            rect = before.bounding_rect
            spacing = after.bounding_rect.x - (rect.x + rect.width)
            if abs(spacing - gap) <= .25 * height:
                return left + right
    return None


def windows_ocr_lines(lines):
    """Keep the text and its original word rectangles together for each OCR mode."""
    pending = None
    for line in lines:
        try:
            words = list(getattr(line, 'words', ()) or ())
            joined = _korean_fragments(pending[1], words) if pending else None
            text = windows_line_text(line, words=joined or words)
        except (AttributeError, TypeError, ValueError, OSError):
            text, words, joined = str(getattr(line, 'text', '') or ''), [], None
        if joined:
            pending = text, joined
            continue
        if pending:
            yield pending
        pending = text, words
    if pending:
        yield pending


def ocr_box_bounds(box):
    try:
        xs = [float(point[0]) for point in box]
        ys = [float(point[1]) for point in box]
        if not xs or not all(math.isfinite(value) for value in xs + ys):
            return None
        return min(xs), min(ys), max(xs), max(ys)
    except (TypeError, ValueError, OverflowError, IndexError, KeyError):
        return None


def _visual_groups(positioned):
    """Group (item, bounds) by baseline, retaining their left-to-right order.

    A one-pixel difference between the tops of word boxes is not a new line.
    Compare centres with a tolerance based on the smaller box's height so a
    tall box cannot pull together two separate lines of ordinary text.
    """
    positioned.sort(key=lambda pair: (pair[1][1], pair[1][0]) if pair[1] else (math.inf, math.inf))
    lines = []
    active = []
    for item, bounds in positioned:
        if bounds is None:
            lines.append((None, [(item, bounds)]))
            continue
        centre = (bounds[1] + bounds[3]) / 2
        height = max(1, bounds[3] - bounds[1])
        # A baseline cannot overlap a box entirely below it. Keep completed
        # lines out of the search instead of revisiting every previous row.
        active = [(anchor, line) for anchor, line in active if anchor[3] >= bounds[1]]
        for anchor, line in reversed(active):
            anchor_centre = (anchor[1] + anchor[3]) / 2
            tolerance = .5 * min(height, max(1, anchor[3] - anchor[1]))
            if abs(centre - anchor_centre) <= tolerance:
                line.append((item, bounds))
                break
        else:
            line = [(item, bounds)]
            lines.append((bounds, line))
            active.append((bounds, line))
    return [sorted(line, key=lambda pair: pair[1][0] if pair[1] else 0) for _anchor, line in lines]


def ocr_visual_lines(items):
    """Group polygons by baseline, retaining their visual left-to-right order."""
    groups = _visual_groups([(item, ocr_box_bounds(item[0])) for item in items])
    return [[item for item, _bounds in group] for group in groups]


def positioned_visual_lines(rows):
    """Group validated rectangles without rebuilding polygons from their bounds."""
    positioned = []
    for row in rows:
        x, y, width, height = row[:4]
        positioned.append((row, (x, y, x + width, y + height)))
    return [[row for row, _bounds in group] for group in _visual_groups(positioned)]


def _logical_lines(items):
    # Reuse the same bounds for grouping, reading order and word spacing.
    for line in _visual_groups([(item, ocr_box_bounds(item[0])) for item in items]):
        yield _reading_order(line, lambda pair: pair[0][1])


def ocr_lines(items):
    """Join visual word boxes in their logical reading direction."""
    return [[item for item, _bounds in line] for line in _logical_lines(items)]


def order_ocr_items(items):
    return [item for line in ocr_lines(items) for item in line]


def parse_ocr_rows(rows):
    """Normalize native results for both direct recognition and the JSON worker.

    A recognizer can return useful text without a corresponding detector box.
    Preserve the words for plain text and leave those positions unknown.
    """
    items = []
    for row in rows if rows is not None else ():
        if not isinstance(row, (tuple, list)) or len(row) < 2:
            continue
        text = str(row[1] or '').strip()
        if not text:
            continue
        try:
            score = float(row[2]) if len(row) > 2 else 0.0
        except (ValueError, TypeError, OverflowError):
            score = 0.0
        try:
            box = [[float(x), float(y)] for x, y in row[0]]
            if not box or not all(math.isfinite(x) and math.isfinite(y) for x, y in box):
                box = None
        except (ValueError, TypeError, OverflowError):
            box = None
        items.append((box, text, score if math.isfinite(score) else 0.0))
    return order_ocr_items(items)


def _confirm_overlapping_word(items, image, engine):
    """Re-read at most one ambiguous crop. Never guess a word from spacing alone."""
    from copy import copy

    for i, ((a, left, _), (b, right, _)) in enumerate(zip(items, items[1:])):
        # A detached prefix can include the first letter of the next crop.
        if not (a and b and 2 <= len(left) <= 4 and 3 <= len(right) <= 32
                and left[-1] == right[0] and left.isascii() and right.isascii()
                and left.isalpha() and right.isalpha()):
            continue
        x0, top_a, end_a, bottom_a = ocr_box_bounds(a)
        start_b, top_b, x1, bottom_b = ocr_box_bounds(b)
        y0, y1 = min(top_a, top_b), max(bottom_a, bottom_b)
        if not (0 <= x0 < start_b < end_a < x1 <= image.width
                and 0 <= y0 < y1 <= image.height
                and end_a - start_b >= .5 * (end_a - x0)
                and min(bottom_a, bottom_b) - max(top_a, top_b) >= .6 * (y1 - y0)):
            continue
        try:
            crop = image.crop((math.floor(x0), math.floor(y0), math.ceil(x1), math.ceil(y1)))
            # RapidOCR stores per-call flags on the instance. Share only the loaded models.
            check = copy(engine)(crop, use_det=False, use_cls=False)
            if (tuple(check.txts) == (left + right[1:],) and len(check.scores) == 1
                    and .98 <= float(check.scores[0]) <= 1):
                box = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
                return items[:i] + [(box, check.txts[0], float(check.scores[0]))] + items[i + 2:]
        except Exception:
            # The original detection remains valid if a recognizer cannot retry.
            pass
        break
    return items


def parse_rapidocr_output(output, *, image=None, engine=None, language_code=''):
    # Legacy RapidOCR returns (rows, timings). PP-OCRv5 returns parallel
    # arrays, some of which may be absent or shorter than the text array.
    result = output[0] if isinstance(output, tuple) and output else output
    if not hasattr(result, 'txts'):
        return parse_ocr_rows(result if isinstance(result, (list, tuple)) else ())
    if result.txts is None:
        return []
    raw_boxes, raw_scores = getattr(result, 'boxes', None), getattr(result, 'scores', None)
    boxes = iter(raw_boxes if raw_boxes is not None else ())
    scores = iter(raw_scores if raw_scores is not None else ())
    items = parse_ocr_rows((next(boxes, None), text, next(scores, 0.0)) for text in result.txts)
    if (language_code == 'en' and 2 <= len(items) <= 24 and engine is not None
            and image is not None and 22 <= image.height <= 192 and image.width >= 2 * image.height):
        return _confirm_overlapping_word(items, image, engine)
    return items


def _item_gap(previous, current):
    a, b = previous[1], current[1]
    if not a or not b:
        return False
    return _word_gap(b[0] - a[2], max(a[3] - a[1], b[3] - b[1]))


def ocr_text_from_items(items, *, join_paragraphs=False):
    if join_paragraphs:
        from ocr_paragraphs import boxes_from_items, paragraph_text
        return paragraph_text(boxes_from_items(items))
    return '\n'.join(_inline_text(line, lambda pair: pair[0][1], _item_gap)
                     for line in _logical_lines(items)).strip()
