"""Reading order shared by the GUI and the isolated OCR worker."""

import math
import unicodedata


def is_rtl_text(text):
    directions = [unicodedata.bidirectional(c) for c in text]
    return sum(d in {'R', 'AL'} for d in directions) > directions.count('L')


def inline_reading_order(items, *, position, text):
    """Order word boxes without reversing characters or Latin runs in RTL."""
    ordered = sorted(items, key=position)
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


def windows_line_text(line):
    """WinRT can return Arabic words in visual left-to-right order."""
    words = list(getattr(line, 'words', ()) or ())
    if not words:
        return str(getattr(line, 'text', '') or '')
    if is_rtl_text(' '.join(str(word.text) for word in words)):
        words = inline_reading_order(words, position=lambda word: float(word.bounding_rect.x),
                                     text=lambda word: word.text)
    return ' '.join(str(word.text) for word in words if str(word.text).strip())


def ocr_box_bounds(box):
    try:
        xs = [float(point[0]) for point in box]
        ys = [float(point[1]) for point in box]
        if not xs or not all(math.isfinite(value) for value in xs + ys):
            return None
        return min(xs), min(ys), max(xs), max(ys)
    except (TypeError, ValueError, OverflowError, IndexError, KeyError):
        return None


def ocr_visual_lines(items):
    """Group boxes by baseline, retaining their visual left-to-right order.

    A one-pixel difference between the tops of word boxes is not a new line.
    Compare centres with a tolerance based on the smaller box's height so a
    tall box cannot pull together two separate lines of ordinary text.
    """
    positioned = [(item, ocr_box_bounds(item[0])) for item in items]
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
    return [[item for item, bounds in sorted(line, key=lambda pair: pair[1][0] if pair[1] else 0)]
            for _anchor, line in lines]


def ocr_lines(items):
    """Join visual word boxes in their logical reading direction."""
    result = []
    for line in ocr_visual_lines(items):
        ordered = inline_reading_order(line,
            position=lambda item: (ocr_box_bounds(item[0]) or (0,))[0],
            text=lambda item: item[1])
        result.append(ordered)
    return result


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


def parse_rapidocr_output(output):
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
    return parse_ocr_rows((next(boxes, None), text, next(scores, 0.0)) for text in result.txts)


def ocr_text_from_items(items, *, join_paragraphs=False):
    if join_paragraphs:
        from ocr_paragraphs import boxes_from_items, paragraph_text
        return paragraph_text(boxes_from_items(items))
    return '\n'.join(' '.join(item[1] for item in line) for line in ocr_lines(items)).strip()
