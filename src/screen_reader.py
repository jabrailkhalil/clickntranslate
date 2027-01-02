"""Opt-in local OCR for bounded, horizontal screen selections.

Never use the reference text or previous frames. Agreement across views of the
same pixels is evidence for an early return, not proof of correct spelling.
"""
from collections import Counter
import re
import unicodedata

from PIL import Image, ImageOps

TESS_LANG = {'eng': 'en', 'rus': 'ru', 'chi_sim': 'zh', 'jpn': 'ja', 'kor': 'ko', 'ara': 'ar'}
LANGUAGES = frozenset(TESS_LANG.values())
_SCRIPTS = {k: re.compile(v) for k, v in {
    'ru': r'[А-Яа-яЁё]', 'en': r'[a-zA-Z]', 'zh': r'[\u3400-\u9fff]',
    'ja': r'[\u3400-\u9fff\u3041-\u30ff]', 'ko': r'[\uac00-\ud7a3]',
    'ar': r'[\u0621-\u063a\u0641-\u064a]',
}.items()}


def _quantile(hist, n):
    for i, count in enumerate(hist):
        n -= count
        if n < 0:
            return i
    return 255


def _plane(im):
    w, h = im.size
    rim = im.copy()
    rim.paste(0, (1, 1, w-1, h-1))
    hist = rim.histogram()
    hist[0] -= (w-2)*(h-2)
    size = 2*(w+h)-4
    if _quantile(hist, 9*size//10)-_quantile(hist, size//10) > 65:
        return None
    bg = _quantile(hist, size//2)
    hist = im.histogram()
    lo = _quantile(hist, w*h//100)
    hi = _quantile(hist, 99*w*h//100)
    if max(bg-lo, hi-bg) < 44:
        return None
    # Compare both tails to the border. A grey panel may have white lettering.
    if hi-bg > bg-lo:
        im, bg, lo = ImageOps.invert(im), 255-bg, 255-hi
    scale = 255/(bg-lo)
    return im.point([max(0, min(255, round(255-(bg-x)*scale))) for x in range(256)])


def _separate_rows(gray):
    """Check horizontal contrast before selecting a polarity or normalising the panel."""
    from PIL import ImageChops
    w, h = gray.size
    delta = ImageChops.difference(gray.crop((0, 0, w-1, h)), gray.crop((1, 0, w, h)))
    counts = delta.point([255 if v >= 26 else 0 for v in range(256)])
    rows = counts.resize((1, h), Image.Resampling.BOX).tobytes()
    weight = sum(rows)
    above = gap = hits = 0
    for index, value in enumerate(rows):
        if value > 1:
            hits += 1
            gap = 0
        else:
            gap += 1
        above += value
        if (gap >= max(4, round(.10*h)) and hits >= 5 and index+5 < h
                and weight*.11 <= above <= weight*.89
                and sum(v > 1 for v in rows[index+1:]) >= 5):
            return True
    return False


def analyze(image):
    """Require one contained ink band. Fail closed on clipping and busy backgrounds."""
    if image is None or image.mode not in ('L', 'RGB', 'RGBA'):
        return None
    w, h = image.size
    if not (16 <= w <= 800 and 12 <= h <= 170 and .55*h <= w <= 20*h):
        return None
    if image.mode == 'RGBA' and image.getextrema()[3][0] != 255:
        return None
    gray = image.convert('L')
    if _separate_rows(gray):
        return None
    normalized = _plane(gray)
    if normalized is None and image.mode != 'L':
        # Equal-luma coloured labels can disappear under ordinary greyscale.
        channels = sorted(image.split()[:3], key=lambda c: c.getextrema()[1]-c.getextrema()[0], reverse=True)
        for channel in channels:
            normalized = _plane(channel)
            if normalized is not None:
                break
    if normalized is None:
        return None
    ink = normalized.point([255 if v < 130 else 0 for v in range(256)])
    box = ink.getbbox()
    if not box:
        return None
    x, y, r, b = box
    height = b-y
    if min(x, y, w-r, h-b) < 1 or height < 7 or r-x < .72*height or r-x > 24*height:
        return None
    mask = ink.crop(box)
    rows = mask.resize((1, height), Image.Resampling.BOX).tobytes()
    total = sum(rows)
    if not 6*height <= total <= 152*height:
        return None
    gap = mass = 0
    for v in rows:
        mass += v
        gap = gap+1 if v <= 1 else 0
        if gap >= max(2, height//12) and .20*total < mass < .80*total:
            return None
    columns = mask.resize((r-x, 1), Image.Resampling.BOX).tobytes()
    widest = max((len(q) for q in re.findall(b'\0+', columns)), default=0)
    if widest > 1.65*height:
        return None
    return normalized, height, widest


def _framed(features):
    normalized, height, _ = features
    # Keep every pixel including faint marks outside the main glyph rectangle.
    factor = min(3., max(1., 32/height), 1800/normalized.width)
    if factor > 1.05:
        normalized = normalized.resize(tuple(round(x*factor) for x in normalized.size), Image.Resampling.LANCZOS)
    return ImageOps.expand(normalized, max(3, round(height*factor*.15)), fill=255)


def tess_views(features):
    return [features[0], _framed(features)]


def rapid_views(original, features):
    return [('colour', original.convert('RGB')), ('tone', features[0].convert('RGB')),
            ('frame', _framed(features).convert('RGB'))]


def compact_line(original, features, lang):
    """Use more of the recognizer's fixed input height for small Latin/Cyrillic text."""
    if lang not in ('en', 'ru') or not features:
        return None
    plane, h, _ = features
    if h > 16 or original.height < 1.6*h or plane.size != original.size:
        return None
    box = plane.point([255 if v < 130 else 0 for v in range(256)]).getbbox()
    if not box:
        return None
    x, y, r, b = box
    d = max(1, round(.15*h))
    frame = (max(0, x-d), max(0, y-d), min(original.width, r+d), min(original.height, b+d))
    # Never remove a faint stroke that lies outside the main ink envelope.
    faint = plane.point([255 if v < 210 else 0 for v in range(256)]).getbbox()
    if not faint or any((faint[0] < frame[0], faint[1] < frame[1],
                        faint[2] > frame[2], faint[3] > frame[3])):
        return None
    return original.crop(frame)


def _clean(text):
    return ' '.join(unicodedata.normalize("NFC", text or '').split())


def _eligible(text, lang, features, *, direct=False):
    alpha = _SCRIPTS.get(lang)
    if alpha is None or not 2 <= len(text) <= 72 or len(alpha.findall(text)) < 2:
        return False
    allowed = ' -.,?!:()、。！？：・'
    if direct:
        allowed += "，‘’“”「」『』[]'…0123456789"
        allowed += '"+/%×&【】（）《》〈〉々·#'
        if lang in ('zh', 'ko', 'ja', 'ru'):
            allowed += 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ'
    if any(not (alpha.fullmatch(c) or c in allowed) for c in text):
        return False
    _, height, gap = features
    limit = .55 if lang in ('ja', 'zh', 'ko') else .38
    if direct and lang in ('ja', 'zh'):
        limit = .95
    if ' ' not in text and gap >= max(3, round(height*limit)):
        return False
    return True


def recover_spacing(text, lang, features):
    """Align Hangul syllable blocks to blank columns. Only change spaces, never glyphs."""
    if lang != 'ko' or not text or not features:
        return text
    # Mixed fonts, punctuation and wrapped lines do not obey this pitch model.
    cells = text.replace(' ', '')
    if not 3 <= len(cells) <= 32 or not all(_SCRIPTS[lang].fullmatch(c) for c in cells):
        return text
    plane, h, _ = features
    ink = plane.point([255 if v < 130 else 0 for v in range(256)])
    box = ink.getbbox()
    if not box:
        return text
    w = box[2]-box[0]
    cols = ink.crop(box).resize((w, 1), Image.Resampling.BOX).tobytes()
    gaps = [(m.start(), m.end()) for m in re.finditer(b'\0+', cols)]
    # Allow for side bearings. Word spacing is extra blank width beyond the usual bearing.
    bearing = .11*h
    clear = [(left, right) for left, right in gaps if right-left >= .31*h]
    pitch = (w + bearing - sum(b-a-bearing for a, b in clear)) / len(cells)
    if not .79*h <= pitch <= 1.22*h:
        return text
    breaks = set()
    offset = 0.
    for left, right in clear:
        mark = left + bearing - offset
        n = round(mark/pitch)
        if not 0 < n < len(cells) or n in breaks or abs(mark-n*pitch) > .21*pitch:
            return text
        breaks.add(n)
        offset += right-left-bearing
    # A missing gap is ambiguous. Only collapse systematic letter spacing.
    if len(breaks) <= text.count(' ') < len(cells)-1:
        return text
    # Retain an existing space if the pixel evidence is ambiguous.
    for m in re.finditer(' ', text):
        n = len(text[:m.start()].replace(' ', ''))
        if n in breaks:
            continue
        if text.count(' ') != len(cells)-1 or any(.225*h <= b-a < .31*h for a, b in gaps):
            return text
    return ''.join((' ' if i in breaks else '')+s for i, s in enumerate(cells))


def rescue_fragment(text, reason, proposal, lang):
    """Do not conceal an engine error, discard marks or rewrite a comparable reading."""
    if (not proposal or reason not in (None, '', 'empty', 'rapidocr_empty', 'too_short',
                                       'no_text_signal', 'low_rapidocr_confidence')):
        return False
    if lang not in LANGUAGES:
        return False
    if not text:
        return True
    if not isinstance(text, str) or '\n' in text or any(c.isdigit() or unicodedata.combining(c) for c in text):
        return False
    letters = _SCRIPTS[lang]
    n, m = len(letters.findall(text)), len(letters.findall(proposal))
    return m >= 3 and n * 3 <= m * 2 and len(text.split()) <= max(4, m)


def _reading(data):
    from ocr_paragraphs import tesseract_items
    from ocr_text_layout import ocr_text_from_items
    text = _clean(ocr_text_from_items(tesseract_items(data), join_paragraphs=True))
    tokens, conf = data.get('text', ()), data.get('conf', ())
    if len(tokens) != len(conf):
        return '', -1
    numbers = [float(v) for s, v in zip(tokens, conf) if s.strip()]
    return text, min(numbers) if numbers and all(0 <= v <= 100 for v in numbers) else -1


def tess_consensus(data, lang, features):
    """One vote per preprocessing view. Do not vote across segmentation modes."""
    if len(data) < 4:
        return None
    reads = [_reading(row) for row in data]
    left, right = reads[-2:]
    text = right[0]
    if left[0] != text or not _eligible(text, lang, features):
        return None
    # Internal spaces in CJK runs can reflect a segmented glyph. Ask the page scorer.
    if lang in ('ja', 'zh') and ' ' in text:
        return None
    votes = [conf for token, conf in reads if token == text and conf >= 50]
    if (len(votes) < 3 or min(left[1], right[1]) < 58 or sum(votes)/len(votes) < 78
            or any(t != text and c >= 88 for t, c in reads if t)):
        return None
    if lang == 'ar' and any(re.search(r'[\u064b-\u0652]', s) for s, _ in reads):
        return None
    return text


def _rapid_reading(row, expected, lang, features):
    if (not isinstance(row, dict) or row.get('screen_line') is not True or row.get('error')
            or row.get('label') != expected or not isinstance(row.get('text'), str)
            or type(row.get('boxes_count')) is not int or row['boxes_count'] != 1
            or type(row.get('confidence')) not in (int, float)
            or not 0 <= row['confidence'] <= 1):
        return None
    return recover_spacing(_clean(row['text']), lang, features), float(row['confidence'])


def confident_original(row, lang, features):
    """Only stop after the original crop when the worker and client both accept it."""
    if not features or lang == 'ar':
        return None
    read = _rapid_reading(row, 'colour', lang, features)
    if not read:
        return None
    threshold = .98 if any(c.isdigit() for c in read[0]) else .94
    if read[1] >= threshold and _eligible(read[0], lang, features, direct=True):
        return read[0]
    return None


def matching_pages(rows, code):
    if (code not in ('ja', 'zh') or not isinstance(rows, (list, tuple))
            or len(rows) != 2 or not all(isinstance(r, dict) for r in rows)
            or [r.get('label') for r in rows] != ['raw', 'enhanced']):
        return False
    a, b = rows
    text = a.get('text')
    if (not isinstance(text, str) or not text or text != b.get('text')
            or len(text) > 80 or '\n' in text or not _SCRIPTS[code].search(text)):
        return False
    # Mixed text may contain a number or a shortcut. It needs stronger support.
    threshold = .95 if any(c.isdigit() for c in text) else .89
    return all(not r.get('error') and r.get('boxes_count') == 1
               and type(r.get('confidence')) in (int, float)
               and threshold <= r['confidence'] <= 1 for r in rows)


def _unit_reading(text, lang):
    """Narrow script-specific exception for grouped amounts with a unit."""
    return lang in ('zh', 'ja', 'ko') and re.fullmatch(
        r'[+-]?[0-9]{1,3}(?:,[0-9]{3}){1,3}[\u3400-\u9fff\uac00-\ud7a3]{1,2}', text
    ) and _SCRIPTS[lang].search(text[-1])


def _structured_line(readings, lang, features):
    """Keep a complete reading when only punctuation width or word gaps vary."""
    words = [text for text, _ in readings]
    scores = [score for _, score in readings]
    if min(scores) < .89 or max(map(len, words)) > 68:
        return None
    if lang == 'ko':
        if len(set(words)) == 1 and re.fullmatch(r'[0-9]{4}년', words[0]):
            if min(scores) >= .92 and min(scores[:2]) >= .99:
                return words[0]
        if (min(scores[:2]) >= .93 and words[0] == words[1] == words[2]+'.'
                and re.fullmatch(r'[가-힣 ]{6,}\.', words[0]) and ' ' in words[0]):
            return words[0]
        return None
    if lang != 'zh' or min(scores) < .91:
        return None
    # Retain exact digits, including grouping. Never insert an unread symbol.
    if any(re.search(r'[0-9] +[0-9]', s) for s in words):
        return None
    if (len(set(words)) == 1 and '；' in words[0] and min(scores) >= .97
            and _eligible(words[0].replace('；', '，'), lang, features, direct=True)):
        return words[0]
    if not all(_eligible(s, lang, features, direct=True) for s in words):
        return None
    if any('(' in s or '（' in s for s in words):
        normalized = {s.replace('（', '(').replace('）', ')') for s in words}
        if len(normalized) == 1 and min(scores) >= .93:
            balanced = [s for s in words if re.fullmatch(r'[^()（）]+（[^()（）]+）', s)]
            if balanced and sum('）' in s for s in words) >= 2:
                return balanced[0]
        return None
    if not any(c.isdigit() for c in words[0]) or len({s.replace(' ', '') for s in words}) != 1:
        return None
    # Only consider boundaries between numbers and Han characters.
    if any(any(not (re.fullmatch(r'[0-9] [\u3400-\u9fff]|[\u3400-\u9fff] [0-9]', s[i-1:i+2]))
               for i,c in enumerate(s) if c == ' ') for s in words):
        return None
    candidate, count = Counter(words).most_common(1)[0]
    if count == 2 and min(scores) >= .94 and ' ' in candidate and words[0] == candidate:
        return candidate
    best, score = max(readings, key=lambda x:x[1])
    if score >= .99 and ' ' not in best and len(set(words)) == 3:
        return best
    return None


def korean_line(rows, features):
    """For a single Hangul line require unanimous glyphs and nested spaces."""
    if not features or not isinstance(rows, (list, tuple)) or len(rows) != 3:
        return None
    readings = [_rapid_reading(row, label, 'ko', features)
                for row, label in zip(rows, ('colour', 'tone', 'frame'))]
    if None in readings or min(score for _, score in readings) < .88:
        return None
    if sum(score for _, score in readings) < 2.73:
        return None
    top = max((s for s, _ in readings), key=lambda s: s.count(' '))
    if not _eligible(top, 'ko', features, direct=True) or len(_SCRIPTS['ko'].findall(top)) < 3:
        return None
    chars = top.replace(' ', '')
    if any(s.replace(' ', '') != chars for s, _ in readings):
        return None

    def boundaries(s):
        return {match.start() - index for index, match in enumerate(re.finditer(' ', s))}
    spaces = boundaries(top)
    if not all(boundaries(s) <= spaces for s, _ in readings):
        from korean_spacing import add_korean_spaces
        corrected = {add_korean_spaces(s, 'ko', features) for s, _ in readings}
        if len(corrected) != 1:
            return None
        return corrected.pop()
    return top


def rapid_consensus(rows, lang, features):
    """Return a fast reading and, separately, a proposal for a failed read."""
    if not isinstance(rows, (tuple, list)):
        return None, None
    if len(rows) == 1 and isinstance(rows[0], dict) and rows[0].get('early_line') is True:
        return confident_original(rows[0], lang, features), None
    if len(rows) != 3:
        return None, None
    readings = [_rapid_reading(row, name, lang, features)
                for name, row in zip(('colour', 'tone', 'frame'), rows)]
    if None in readings:
        return None, None
    if lang == 'ar' and any(unicodedata.combining(c) for s, _ in readings for c in s):
        return None, None
    if lang in ('zh', 'ko'):
        agreed = _structured_line(readings, lang, features)
        if agreed:
            return agreed, None
    text, support = Counter(s for s, _ in readings).most_common(1)[0]
    if (support == 3 and _unit_reading(text, lang)
            and min(score for _, score in readings) >= .93):
        return text, None
    if support < 2 or not _eligible(text, lang, features, direct=True):
        return None, None
    scores = [c for s, c in readings if s == text]
    # A short, separated level or signed bonus can survive all three views.
    # Do not extend this to fractions, runs of digits, or unseparated counters.
    if (lang in ('ja', 'zh', 'ko') and support == 3 and min(scores) >= .93
            and re.fullmatch(r'[^0-9+/%.,:−-]+[ +−-][1-9][0-9]{0,2}', text)):
        return text, None
    # Counters can turn a zero into a letter in all three views.
    if any(c.isdigit() for c in text) and min(scores) < .96:
        return None, None
    if support == 3 and min(scores) >= .80 and sum(scores) >= 2.70:
        return text, None
    if (support == 2 and lang != 'ar' and readings[0][0] == text and min(scores) >= .94
            and all(s == text or c < min(scores) for s, c in readings)):
        return text, None
    if min(scores) >= .72 and sum(scores)/support >= .83:
        return None, text
    return None, None


def read_without_detection(engine, patch, code):
    """Use a private wrapper over the resident session. Never mutate the page settings."""
    from copy import copy
    from ocr_text_layout import parse_rapidocr_output
    engine._load_rec_model()
    single = copy(engine)
    single.use_det = single.use_cls = False
    return parse_rapidocr_output(single(patch), image=patch, engine=single, language_code=code)


def edge_line(image, lang):
    """Check a horizontal band by contrast when the panel has no uniform rim."""
    if lang not in ('ko', 'zh', 'ja', 'en', 'ru') or image is None:
        return None
    w, h = image.size
    if (image.mode not in ('RGB', 'RGBA', 'L') or not (16 <= w <= 1200 and 12 <= h <= 125)
            or not 1.1*h <= w <= 21*h or image.mode == 'RGBA' and image.getextrema()[3][0] != 255):
        return None
    from PIL import ImageChops
    gray = image.convert('L')
    if _separate_rows(gray):
        return None
    delta = ImageChops.difference(gray.crop((0, 0, w-1, h)), gray.crop((1, 0, w, h)))
    edges = delta.point([255 if v >= 36 else 0 for v in range(256)])
    rows = edges.resize((1, h), Image.Resampling.BOX).tobytes()
    peak = max(rows)
    cut = max(4, round(.18*peak))
    band = [j for j, mass in enumerate(rows) if mass >= cut]
    if not band or peak < 12:
        return None
    y, b = band[0], band[-1]+1
    height = b-y
    if (not y or b == h or height < max(7, h*.35) or len(band)<.85*height
            or w > 31*height or abs(y-(h-b))>.35*h
            or max(rows[0], rows[-1]) >= max(2,peak*.12)):
        return None
    cols = edges.crop((0,y,w-1,b)).resize((w-1,1), Image.Resampling.BOX).tobytes()
    widest = max((len(q) for q in re.findall(b'\0+', cols)), default=0)
    if widest > 1.4*height:
        return None
    return height


def edge_text(row, lang, size, height):
    if (not height or not isinstance(row, dict) or row.get('label') != 'colour'
            or row.get('screen_line') is not True or row.get('error')
            or type(row.get('boxes_count')) is not int or row['boxes_count'] != 1
            or not isinstance(row.get('text'), str)
            or type(row.get('confidence')) not in (int, float)):
        return None
    text = _clean(row['text'])
    east = lang in ('zh', 'ko', 'ja')
    floor = .965 if east else .98
    if any(c.isdigit() for c in text):
        floor = max(floor, .985)
    if not floor <= row['confidence'] <= 1 or not _eligible(text, lang, (None, height, 0), direct=True):
        return None
    pitch = size[0] / (height * len(text.replace(' ', '')))
    if not ((.60 <= pitch <= 2.1) if east else (.31 <= pitch <= 1.4)):
        return None
    return text


def russian_alternative(rows, features):
    """Keep the original reading solely for a possible script conflict after detection."""
    if not isinstance(rows, (list, tuple)) or len(rows) != 3:
        return None
    reads = [_rapid_reading(row, label, 'ru', features)
             for row, label in zip(rows, ('colour','tone','frame'))]
    if not all(reads):
        return None
    text, score = reads[0]
    if score < .70 or not re.fullmatch(r'[А-Яа-яЁё]{4,}(?: [А-Яа-яЁё]+)*', text):
        return None
    return text


def matches_mixed_script(page, candidate):
    """Never transliterate. Only choose an actual model reading of the same shapes."""
    if not (page and candidate and re.search('[a-zA-Z]',page)
            and re.search('[А-Яа-яЁё]',page)
            and re.fullmatch(r'[А-Яа-яЁё]{4,}(?: [А-Яа-яЁё]+)*',candidate)):
        return False
    if not any(re.search('[a-zA-Z]', word) and re.search('[А-Яа-яЁё]', word)
               for word in page.split()):
        return False
    return page.translate(str.maketrans('ABCEHKMOPTXYaceopxy','АВСЕНКМОРТХУасеорху')) == candidate


def faded_row(gray):
    """Keep a dim second line visible even if normalising the foreground erased it."""
    from PIL import ImageChops
    w, h = gray.size
    if h < 17:
        return False
    diff = ImageChops.difference(gray.crop((0, 0, w-1, h)), gray.crop((1, 0, w, h)))
    energy = diff.resize((1, h), Image.Resampling.BOX).tobytes()
    peak = max(energy)
    if peak < 6:
        return False
    gap = max(2, round(.06*h))
    low = max(1, round(peak*.09))
    hot = max(3, round(peak*.15))
    # A distant second row can be much dimmer than the main label.
    wide_gap = max(5, round(.18*h))
    faint = max(2, round(peak*.08))
    top = run = 0
    mass = sum(energy)
    for j,value in enumerate(energy):
        top += value
        run = run+1 if value<=low else 0
        if (run >= wide_gap and .04*mass <= top <= .96*mass
                and sum(v >= faint for v in energy[:j+1-run]) >= 5
                and sum(v >= faint for v in energy[j+1:]) >= 5):
            return True
        if run<gap or not .1*mass <= top <= .9*mass:
            continue
        if sum(v>=hot for v in energy[:j+1-run])>=5 and sum(v>=hot for v in energy[j+1:])>=5:
            return True
    return False
