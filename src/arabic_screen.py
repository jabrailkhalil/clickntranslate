"""Conservative single-line routing on explicit Arabic area selections.

Pixel-confirmed readings take precedence. No word lists, screenshots or
recognition outputs are retained between calls.
"""
from collections import Counter
import math
import re
import unicodedata

from PIL import Image, ImageOps

_LETTERS = re.compile(r'[\u0621-\u063a\u0641-\u064a]')
_MARKS = re.compile(r'[\u064b-\u0652]')
_ONE = re.compile(r'[\u0621-\u063a\u0641-\u064a]{2,12}')
_LINE = re.compile(r'[\u0621-\u063a\u0641-\u0652\u060c\u061b\u061f .!:()-]+')


def _quantile(hist, n):
    for i, count in enumerate(hist):
        n -= count
        if n < 0:
            return i
    return 255


def screen_line(image):
    """Use a border median for polarity, even with bright glyphs on a dark HUD."""
    if image is None or image.mode not in ('L', 'RGB', 'RGBA'):
        return None
    w, h = image.size
    if not (16 <= w <= 800 and 12 <= h <= 170 and .46*h <= w <= 14*h):
        return None
    if image.mode == 'RGBA' and image.getextrema()[3][0] != 255:
        return None
    gray = image.convert('L') if image.mode != 'L' else image
    border = gray.copy()
    border.paste(0, (1, 1, w-1, h-1))
    hist = border.histogram()
    hist[0] -= (w-2)*(h-2)
    n = 2*(w+h)-4
    bg = _quantile(hist, n//2)
    if _quantile(hist, n*9//10) - _quantile(hist, n//10) > 60:
        return None
    if bg < 128:
        gray = ImageOps.invert(gray)
        bg = 255-bg
    peak = bg-_quantile(gray.histogram(), w*h//100)
    if peak < 48:
        return None
    mask = gray.point([255 if i < bg - peak*.44 else 0 for i in range(256)])
    box = mask.getbbox()
    if not box:
        return None
    left, top, right, bottom = box
    if min(left, top, w-right, h-bottom) < 1 or bottom-top < 8:
        return None
    # A second baseline can be mistaken for inter-letter marks. If both
    # sides of a gap carry substantial ink, delegate to the page reader.
    rows = mask.resize((1, h), Image.Resampling.BOX).tobytes()[top:bottom]
    total = sum(rows)
    if total < 10 or total > 144*len(rows):
        return None
    mass = space = 0
    for v in rows:
        mass += v
        space = space + 1 if v <= 1 else 0
        if space >= max(2, len(rows)//12) and .20*total < mass < .80*total:
            return None
    return ImageOps.autocontrast(gray, cutoff=1)


def _tidy(s):
    return ' '.join(unicodedata.normalize('NFC', s or '').split())


def _page(data):
    from ocr_paragraphs import tesseract_items
    from ocr_text_layout import ocr_text_from_items
    s = _tidy(ocr_text_from_items(tesseract_items(data), join_paragraphs=True))
    if len(data.get('conf', ())) != len(data['text']):
        return s, -1
    try:
        conf = [float(c) for c, t in zip(data['conf'], data['text']) if t.strip()]
    except (ValueError, TypeError):
        return s, -1
    return s, min(conf) if conf and all(0 <= v <= 100 for v in conf) else -1


def preserve_spelling(original, candidate):
    """Do not trade written letters for a better vowel reading or silently drop a hamza."""
    old, new = _tidy(original), _tidy(candidate)
    if not old or old == new:
        return candidate
    src = _MARKS.sub('', old)
    dst = _MARKS.sub('', new)
    # Decomposed hamza above/below and madda are part of letter spelling.
    def bare(s):
        return re.sub(r'[\u0653-\u0655]', '', unicodedata.normalize("NFD", s))
    if src != dst and bare(src) == bare(dst):
        return original
    # When a letter is read differently and a short vowel or shadda
    # appears on that same letter, agreement in preprocessing is insufficient.
    def cells(s):
        return re.findall(r'([^\u064b-\u0652])([\u064b-\u0652]*)', s)
    if len(src) == len(dst) and src != dst:
        groups = ('بتثنيى', 'جحخ', 'دذ', 'رز', 'سش', 'صض', 'طظ', 'عغ', 'فق')
        for (a, m), (b, n) in zip(cells(old), cells(new)):
            if a != b and m != n and any(a in g and b in g for g in groups):
                return original
    return candidate


def choose_tesseract(original, line_page, options):
    """Require agreement across preprocessing, not multiple votes from a single view."""
    candidate, low = _page(line_page)
    old = _tidy(original)
    if (candidate == old or not _LINE.fullmatch(candidate) or len(_LETTERS.findall(candidate)) < 2
            or low < 58 or len(candidate) > 90):
        return original
    if any(v.isdigit() or v.isalpha() and not _LETTERS.fullmatch(v) for v in old):
        return original
    if (abs(len(candidate)-len(old)) > 2 and old) or old.count(' ') > candidate.count(' '):
        return original
    if Counter(_MARKS.findall(old)) - Counter(_MARKS.findall(candidate)):
        return original
    if Counter(c for c in old if unicodedata.category(c).startswith("P")) - Counter(candidate):
        return original
    agreed, oppose = set(), set()
    for (view, mode), page in options.items():
        if mode not in (6, 7):
            continue
        token, conf = _page(page)
        if token == candidate and conf >= 50:
            agreed.add(view)
        elif token == old and conf >= 50:
            oppose.add(view)
    if len(agreed) > len(oppose) and (len(agreed) >= 2 or low >= 85):
        return preserve_spelling(original, candidate)
    return original


def line_views(original, gray):
    """Keep the original colour view and vary horizontal sampling and padding."""
    height = gray.height
    wide = gray.resize((round(1.35*gray.width), height), Image.Resampling.BICUBIC)
    framed = ImageOps.expand(gray, (round(height*.16), round(height*.11)), fill=255)
    return [('colour', original.convert('RGB')), ('wide', wide.convert('RGB')), ('pad', framed.convert('RGB'))]


def _scores(rows):
    if not isinstance(rows, (tuple, list)) or len(rows) != 3:
        return None
    values = {}
    for entry in rows:
        if not isinstance(entry, dict):
            return None
        name = entry.get('label')
        if name not in ('colour','wide','pad') or entry.get('error') or entry.get('line_mode') is not True:
            return None
        if (type(entry.get('boxes_count')) is not int or type(entry.get('confidence')) not in (int,float)
                or not isinstance(entry.get('text'), str)):
            return None
        text = _tidy(entry['text'])
        confidence = float(entry['confidence'])
        if (name in values or not math.isfinite(confidence) or not 0 <= confidence <= 1
                or entry.get('boxes_count') != 1):
            return None
        values[name] = text, confidence
    if len(values) != 3:
        return None
    return values


def compact_word(gray):
    """Exclude layouts where the shortcut cannot succeed before starting any OCR."""
    if gray.width > 4.5 * gray.height:
        return False
    # A sizeable interior gap can indicate a missing word boundary.
    # Derive the split from the rim after normalization. A fixed
    # threshold on a gray panel can merge two words through the background.
    left, top, right, bottom = 0, 0, gray.width-1, gray.height-1
    rim = min(gray.getpixel(p) for p in ((left, top), (left, bottom),
                                        (right, top), (right, bottom)))
    cut = (rim + gray.getextrema()[0]) // 2
    col = gray.point([255 if x < cut else 0 for x in range(256)])
    ink = col.getbbox()
    if ink and min(*ink[:2], gray.width-ink[2], gray.height-ink[3]) > 0:
        xs = col.crop(ink).resize((ink[2]-ink[0], 1), Image.Resampling.BOX).tobytes()
        if bytes(max(3,round(.32*(ink[3]-ink[1])))) not in xs:
            return True
    return False


def rapid_consensus(rows, gray):
    """Return a fast unaccented word or a proposal for a failed page read."""
    values = _scores(rows)
    if not values:
        return None, None
    single, count = Counter(txt for txt, score in values.values()).most_common(1)[0]
    if (count < 2 or not _LINE.fullmatch(single) or len(_LETTERS.findall(single)) < 2
            or len(single) > 64):
        return None, None
    scores = [score for text,score in values.values() if text == single]
    if sum(scores)/count < .76 or min(scores) < .6:
        return None, None
    if count == 3 and min(scores) >= .91 and sum(scores) >= 2.82 and _ONE.fullmatch(single) and compact_word(gray):
        return single, None
    return None, single


def _mixed_fragment(old):
    letters = [v for v in old if v.isalpha()]
    return (len(letters) <= 3 and _LETTERS.search(old) is not None
            and re.search('[a-zA-Z]', old) is not None)


def can_rescue(page):
    """Only these page errors can be affected by a second reading."""
    old = _tidy(page)
    if broken_blocks(old):
        return True
    if any(v.isdigit() for v in old) or _MARKS.search(old):
        return False
    return not any(v.isalpha() for v in old) or _mixed_fragment(old)


def recover_rapid(original, proposal):
    """Keep good page reads, shortcuts, intact identifiers and existing vowels."""
    if not proposal or not isinstance(proposal, str) or not _LINE.fullmatch(proposal):
        return original
    old = _tidy(original)
    if not old or (_MARKS.search(proposal) and broken_blocks(old)):
        return proposal
    if any(v.isdigit() for v in old) or _MARKS.search(old):
        return original
    if not any(v.isalpha() for v in old):
        return proposal
    if _mixed_fragment(old) and len(_LETTERS.findall(old)) < len(_LETTERS.findall(proposal)):
        return proposal
    return original


def mark_views(gray, rows):
    """For tall vocalized words, try more horizontal sampling, retaining every dot."""
    if gray.width > 2.65 * gray.height:
        return None
    values = _scores(rows)
    if not values or sum(bool(_MARKS.search(t)) for t, _ in values.values()) < 2:
        return None
    box = gray.point([255 if x < 185 else 0 for x in range(256)]).getbbox()
    if not box or min(*box[:2], gray.width-box[2], gray.height-box[3]) < 1:
        return None
    cut = gray.crop(box)
    patch = ImageOps.expand(cut, (round(cut.height*.17), round(cut.height*.07)), fill=255)

    def widen(im, factor):
        return im.resize((round(im.width*factor), im.height), Image.Resampling.BICUBIC).convert('RGB')

    return [('colour', widen(gray, 2)), ('wide', widen(patch, 1.65)), ('pad', widen(patch, 2))]


def marked_agreement(rows):
    """Require the same complete, well-formed reading in two geometries."""
    values = _scores(rows)
    if not values:
        return None
    text, support = Counter(t for t, _ in values.values()).most_common(1)[0]
    if support < 2 or not 2 <= len(_LETTERS.findall(text)) <= 12 or not _MARKS.search(text):
        return None
    if not re.fullmatch(r'(?:[\u0621-\u063a\u0641-\u064a][\u064b-\u0652]{0,2})+', text):
        return None
    for marks in re.findall(r'[\u064b-\u0652]+', text):
        if len(marks) > 1 and marks.count('\u0651') != 1:
            return None
    scores = [score for t, score in values.values() if t == text]
    if min(scores) < .64 or sum(scores)/support < .73:
        return None
    return text


def broken_blocks(original):
    """Repeated isolated symbols are a symptom of treating marks as text boxes."""
    pieces = _tidy(original).split()
    if not pieces:
        return True
    if len(pieces) < 3 or any(len(tok) > 2 for tok in pieces):
        return False
    if _MARKS.search(original) or any(len(_LETTERS.findall(tok)) > 1 for tok in pieces):
        return False
    fragments = sum(len(tok) == 1 and tok.isascii() and not tok.isdigit() for tok in pieces)
    return fragments >= 2 and any(_LETTERS.search(tok) or not tok.isalnum() for tok in pieces)


def _initial_marks(initial):
    """Reuse the screen reader evidence only when two distinct views show tashkeel."""
    if not isinstance(initial, (tuple, list)) or len(initial) != 3:
        return None
    checked = []
    for row, name, label in zip(initial, ('colour','tone','frame'), ('colour','wide','pad')):
        if (not isinstance(row, dict) or row.get('label') != name
                or row.get('screen_line') is not True):
            return None
        checked.append(dict(row, label=label, line_mode=True))
    values = _scores(checked)
    if not values or sum(bool(_LETTERS.search(t) and _MARKS.search(t))
                         for t, _ in values.values()) < 2:
        return None
    return values


def _vowel_views(gray):
    """Retain the entire ink box. Only stretch along the line, never across it."""
    box = gray.point([255 if x < 175 else 0 for x in range(256)]).getbbox()
    if not box or min(*box[:2], gray.width-box[2], gray.height-box[3]) < 1:
        return None
    crop = gray.crop(box)
    h = crop.height
    patch = ImageOps.expand(crop, (round(.12*h), round(.06*h)), fill=255)
    return [(label, patch.resize((round(zoom*patch.width), patch.height),
                                 Image.Resampling.BICUBIC).convert('RGB'))
            for label, zoom in zip(('colour','wide','pad'), (1.4,1.8,2.0))]


def _legal_marks(text):
    if (not 2 <= len(_LETTERS.findall(text)) <= 20 or not _MARKS.search(text)
            or not re.fullmatch(r'(?:[\u0621-\u063a\u0641-\u064a][\u064b-\u0652]{0,2} ?)+', text)):
        return False
    return all(len(m) == 1 or (m.count('\u0651') == 1 and '\u0652' not in m)
               for m in re.findall(r'[\u064b-\u0652]+', text))


def _extends_marks(old, text):
    """Preserve every base letter, boundary, hamza and mark on its original cell."""
    if not _legal_marks(text) or _MARKS.sub('', old) != _MARKS.sub('', text):
        return False
    def cells(s):
        return re.findall(r'[^\u064b-\u0652]([\u064b-\u0652]*)', s)
    return (len(old) < len(text) and _LETTERS.match(old) is not None
            and all(not (Counter(m) - Counter(n)) for m, n in zip(cells(old), cells(text))))


def _restore_marks(page, first, ordinary, gray, probe, cancelled):
    """Only refine the completed legacy answer. An inconclusive retry is a no-op."""
    if not first or cancelled():
        return page
    old = _tidy(page)
    evidence = list(first.values())
    if not old or re.fullmatch(r'[A-Za-z] [.&]|[.&] [A-Za-z]', old):
        # Only an empty or severely fragmented result warrants another OCR call.
        views = _vowel_views(gray)
        if not views or cancelled():
            return page
        try:
            wide = _scores(probe(views))
        except Exception:
            return page
        if not wide or cancelled():
            return page
        candidate, count = Counter(t for t, _ in wide.values()).most_common(1)[0]
        if (count == 3 and _legal_marks(candidate)
                and min(c for _, c in wide.values()) >= .68):
            return candidate
        return page
    # For readable text, reuse existing observations. Keep the original reading
    # if any letter, boundary or already present vowel conflicts.
    if not ordinary or not _LETTERS.match(old):
        return page
    evidence.extend(ordinary.values())
    text, support = Counter(t for t, _ in evidence).most_common(1)[0]
    if (support >= 4 and _extends_marks(old, text)
            and all(t == text or _extends_marks(t, text) for t, _ in evidence)
            and min(c for t, c in evidence if t == text) >= .73):
        return text
    return page


def plan_rapid(original, gray, probe, cancelled, *, initial=None):
    """Return a short answer or a one-use recovery step for the normal page result."""
    rows = None
    proposal = None
    if compact_word(gray):
        rows = probe(line_views(original, gray))
        if cancelled():
            return None, None
        fast, proposal = rapid_consensus(rows, gray)
        if fast:
            return fast, None

    def after_page(page):
        if cancelled() or not can_rescue(page):
            return page
        candidate = proposal
        first = rows
        if first is None:
            first = probe(line_views(original, gray))
            if cancelled():
                return page
            _, candidate = rapid_consensus(first, gray)
        if not candidate:
            retry = mark_views(gray, first)
            if retry and not cancelled():
                candidate = marked_agreement(probe(retry))
        return page if cancelled() else recover_rapid(page, candidate)

    first = _initial_marks(initial) if rows is not None else None
    if not first:
        return None, after_page
    ordinary = _scores(rows)

    def refine(page):
        prior = after_page(page)
        if cancelled() or prior != page or not ordinary:
            return prior
        return _restore_marks(prior, first, ordinary, gray, probe, cancelled)

    return None, refine
