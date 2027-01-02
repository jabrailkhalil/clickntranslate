"""Conservative single-line route for compact, separated label/value displays."""
import re

_COUNTER = re.compile(r'([A-Za-z]{3,18}): ([0-9]{1,9})')


def _runs(values):
    return [match.span() for match in re.finditer(b'\x01+', bytes(values))]


def _counter_geometry(image):
    if not (48 <= image.height <= 240 and 2 * image.height <= image.width <= min(1280, 12 * image.height)):
        return None
    ink = image.convert('L').point([255] * 128 + [0] * 128)
    xs, ys = ink.getprojection()
    rows = _runs(ys)
    if len(rows) != 1:
        return None
    top, bottom = rows[0]
    h = bottom - top
    cols = _runs(xs)
    if h < 16 or h > image.height * .85 or not 5 <= len(cols) <= 28:
        return None
    # A colon occupies one narrow column of two separated dots. Do not
    # infer characters from shapes. Every visible column must be accounted
    # for, including a minus sign, decimal point or trailing unit.
    separators = []
    for i, (left, right) in enumerate(cols):
        glyph = ink.crop((left, top, right, bottom))
        spans = _runs(glyph.getprojection()[1])
        if (right - left <= h * .30 and len(spans) == 2
                and all(b - a <= h * .32 for a, b in spans)
                and spans[1][0] - spans[0][1] >= h * .15):
            separators.append(i)
        elif (spans[-1][1] - spans[0][0] < h * .45 or right - left > h * 1.15):
            return None
    if len(separators) != 1:
        return None
    index = separators[0]
    count = len(cols) - index - 1
    if not (3 <= index <= 18 and 1 <= count <= 9):
        return None
    if any(ink.crop((x, top, y, bottom)).getbbox()[1] > h * .20 for x, y in cols[index+1:]):
        return None
    margin = max(3, h // 5)
    box = (max(0, cols[0][0]-margin), max(0, top-margin),
           min(image.width, cols[-1][1]+margin), min(image.height, bottom+margin))
    return index, count, box


def read_game_counter(engine, image):
    """Return no candidate on ambiguity, preserving the normal detector."""
    geometry = _counter_geometry(image)
    if geometry is None:
        return None
    letters, digits, box = geometry
    try:
        from screen_reader import read_without_detection
        first = read_without_detection(engine, image, 'en')
        if len(first) != 1 or first[0][2] < .94:
            return None
        match = _COUNTER.fullmatch(first[0][1])
        if not match or tuple(map(len, match.groups())) != (letters, digits):
            return None
        # A second crop must independently produce the exact same string.
        # Neither O/0 nor an inferred leading zero is ever substituted.
        second = read_without_detection(engine, image.crop(box), 'en')
        if len(second) == 1 and second[0][2] >= .94 and second[0][1] == first[0][1]:
            return first
    except Exception:
        # Legacy engines may not expose the separate recognition step.
        return None
    return None
