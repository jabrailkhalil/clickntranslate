"""Opt-in pixel checks for isolated Arabic-Indic fields at either end of an RTL line.

Use the original pixels, never the translated sentence. Require agreement
between two binarizations. Keep intact Latin and Persian numeric fields.
Mixed-script tokens need geometric evidence for both glyphs.
"""
import re
from functools import lru_cache

_RUN = re.compile(b'\x01+')
_CAPTION = r'[\u0621-\u064a\u064b-\u065f ]+'
_END = re.compile(rf'(?P<label>{_CAPTION}) (?P<value>[٠-٩](?:[.:]?[٠-٩]){{2}}|٠[٠-٩]{{3}})')
_PAIR = r'(?:[١٧٨۱۷۸][VΛ]|[VΛ][١٧٨۱۷۸])'
_LEFT = re.compile(rf'(?P<label>{_CAPTION}) (?P<value>٪[٠-٩]{{1,4}}|{_PAIR})')
_RIGHT = re.compile(rf'(?P<value>{_PAIR}) (?P<label>{_CAPTION})')


def _spans(projection):
    return [match.span() for match in _RUN.finditer(bytes(projection))]


def _diamond(glyph):
    w, h = glyph.size
    if w < 4 or h < 4 or not .72 <= w/h <= 1.4:
        return False
    rows = [glyph.crop((0, i, w, i+1)).getbbox() for i in range(h)]
    if not all(rows):
        return False
    widths = [r[2]-r[0] for r in rows]
    # At larger sizes a round list bullet can pass the area check despite
    # having two broad ends. Require at least one clearly pointed apex.
    if w >= 8 and min(widths[0], widths[-1]) > .35*w:
        return False
    return (max(widths[0], widths[-1]) <= .55*w and max(widths[1:-1]) == w
            and min(widths[(h-1)//2], widths[h//2]) >= .75*w
            and all(abs(a+b-w) <= 2 for a, _, b, _ in rows)
            and .34 <= glyph.histogram()[255]/(w*h) <= .74)


def _connected(glyph):
    # A second period can share a column with a digit without touching it.
    # Require one component, including diagonal strokes, in each digit.
    w, h = glyph.size
    points = {(n % w, n // w) for n, value in enumerate(glyph.tobytes()) if value}
    if not points or len(points) > 4096:
        return False
    stack = [points.pop()]
    while stack:
        x, y = stack.pop()
        for i in (x-1, x, x+1):
            for j in (y-1, y, y+1):
                if (i, j) in points:
                    points.remove((i, j))
                    stack.append((i, j))
    return not points


def _layout(mask, value):
    spans = _spans(mask.getprojection()[0])
    if len(spans) < 6 or spans[0][0] == 0:
        return None
    cols = []
    for left, right in spans[:5]:
        glyph = mask.crop((left, 0, right, mask.height))
        runs = _spans(glyph.getprojection()[1])
        cols.append((runs[0][0], runs[-1][1], right-left, runs))
    digits = [c for c in cols if len(c[3]) == 1]
    if not digits:
        return None
    top = min(c[0] for c in digits)
    bottom = max(c[1] for c in digits)
    h = bottom - top
    if h < 8 or top < 1 or bottom >= mask.height:
        return None
    gaps = [spans[i+1][0]-spans[i][1] for i in range(5)]
    if (gaps[-1] < .45*h or gaps[-1] <= max(gaps[:-1]) or max(gaps[:-1]) > .55*h
            or spans[4][1]-spans[0][0] > 4.7*h):
        return None

    def digit(i, char):
        a,b,w,runs = cols[i]
        if char == '٠':
            return (len(runs) == 1 and .22*h <= b-a <= .57*h
                    and abs(a+b-top-bottom) <= .32*h
                    and _diamond(mask.crop((spans[i][0], a, spans[i][1], b))))
        return (len(runs) == 1 and b-a >= .72*h and b >= bottom-.15*h
                and .12*h <= w < .98*h
                and _connected(mask.crop((spans[i][0], a, spans[i][1], b))))

    def point(i):
        a,b,w,runs = cols[i]
        return len(runs) == 1 and bottom-b <= .12*h and max(w,b-a) <= .32*h and .6 <= w/(b-a) <= 1.6

    nums = ''.join(v for v in value if v.isdecimal())
    if (len(nums) == 3 and ':' not in value
            and all(digit(i, c) for i, c in zip((0, 2, 4), nums))
            and point(1) and point(3) and abs(cols[1][2]-cols[3][2]) <= 1):
        return '.'.join(nums)

    # A clock must have a diamond at mid-height and a two-dot separator.
    # Do not add a zero on the basis of a plausible time alone.
    if len(nums) == 4:
        # A leading zero already present in the OCR still needs pixel support.
        nums = nums[1:]
    if (value not in (nums, '٠'+nums, nums[0]+':'+nums[1:]) or int(nums[1]) > 5
            or not all(digit(i, c) for i, c in zip((1, 3, 4), nums))):
        return None
    a,b,w,runs = cols[2]
    if (len(runs) != 2 or w > .34*h or bottom-b > .15*h or not .5*h <= b-a <= h
            or any(y-x > .34*h for x,y in runs) or runs[1][0]-runs[0][1] < .15*h):
        return None
    if digit(0, '٠'):
        return '٠'+nums[0]+':'+nums[1:]
    return None


def _isolated(mask, count, right):
    """Return visual-order boxes, rejecting clipped fields and crowded labels."""
    spans = _spans(mask.getprojection()[0])
    if len(spans) <= count:
        return None
    if right:
        gap = spans[-count][0] - spans[-count-1][1]
        spans = spans[-count:]
    else:
        gap = spans[count][0] - spans[count-1][1]
        spans = spans[:count]
    if spans[0][0] < 1 or spans[-1][1] >= mask.width:
        return None
    boxes = []
    for x, y in spans:
        _, top, _, bottom = mask.crop((x, 0, y, mask.height)).getbbox()
        boxes.append((x, top, y, bottom))
    top = min(b[1] for b in boxes)
    bottom = max(b[3] for b in boxes)
    height = bottom - top
    inside = max(b[0]-a[1] for a, b in zip(spans, spans[1:]))
    if (not 8 <= height <= 80 or top == 0 or bottom == mask.height
            or gap < .40*height or gap <= inside or inside > .55*height):
        return None
    return boxes


def _percent(glyph):
    """Two separate corner dots and a descending slash in visual coordinates."""
    w, h = glyph.size
    if not .48*h <= w <= 1.24*h:
        return False
    dots = [0, 0]
    stroke = set()
    for p, ink in enumerate(glyph.tobytes()):
        if not ink:
            continue
        x, y = (p % w + .5)/w, (p // w + .5)/h
        if x < .33 and y < .34:
            dots[0] += 1
        elif x > .67 and y > .66:
            dots[1] += 1
        elif abs(x+y-1) < .24:
            stroke.add(p // w)
        else:
            return False
    return (min(dots) >= 2 and max(dots) <= 2*min(dots) and len(stroke) >= .65*h
            and min(stroke) < .2*h and max(stroke) >= .8*h-1)


def _percent_field(mask, boxes, value):
    # In a right-to-left caption the suffix occupies the left of the digits.
    # A sign on the other side, or a Latin percent, is never relocated.
    sign = mask.crop(boxes[0])
    if not _percent(sign):
        return None
    top, bottom = boxes[0][1::2]
    h = bottom-top
    for digit, box in zip(value[1:], boxes[1:]):
        x, a, y, b = box
        glyph = mask.crop(box)
        if digit == '٠':
            if (not .20*h <= b-a <= .57*h or abs(a+b-top-bottom) > .3*h
                    or not _diamond(glyph)):
                return None
        elif (abs(a-top) > .23*h or abs(b-bottom) > .18*h or not .1*h < y-x <= h
              or not _connected(glyph)):
            return None
    return value[1:] + '٪'


def _shape(glyph):
    """Identify a stroke or two converging arms without consulting OCR text."""
    w, h = glyph.size
    if not _connected(glyph):
        return None
    rows = [_spans(glyph.crop((0, i, w, i+1)).getprojection()[0]) for i in range(h)]
    if not all(rows):
        return None
    if .1*h <= w <= .43*h and all(len(r) == 1 for r in rows):
        centers = [sum(r[0])/2 for r in rows]
        if (centers[-1] - centers[0] >= .09*h
                and all(b >= a-.5 for a, b in zip(centers, centers[1:]))
                and max(centers[h//2:])-min(centers[h//2:]) <= .12*h):
            return '١'
        return None
    if not .52*h <= w <= .97*h:
        return None
    up = len(rows[0]) == 1
    if up:
        rows.reverse()
    if (not all(len(r) == 2 for r in rows[:h//2]) or len(rows[-1]) != 1
            or not all(1 <= len(r) <= 2 for r in rows)):
        return None
    widths = [r[-1][1] - r[0][0] for r in rows]
    if (widths[0] < .85*w or widths[-1] > .5*w
            or any(b > a+1 for a, b in zip(widths[1:], widths[2:]))
            or any(abs(r[0][0]+r[-1][1]-w) > max(2, .22*w) for r in rows)):
        return None
    return '٨' if up else '٧'


def _same_strokes(ink, boxes, shapes):
    """Compare antialiased stroke widths. A real Latin V may denote volts."""
    from PIL import ImageChops, ImageOps
    normalized = []
    for (x, a, y, b), kind in zip(boxes, shapes):
        im = ink.crop((x-1, a, y+1, b))
        normalized.append(ImageOps.flip(im) if kind == '٨' else im)
    if '١' in shapes:
        index = shapes.index('١')
        stem, angle = normalized[index], normalized[1-index]
        w, h = angle.size
        head = h//2
        left = sum(angle.crop((0, 0, w//2, head)).tobytes())
        right = sum(angle.crop((w//2, 0, w, head)).tobytes())
        mass = sum(stem.tobytes())
        return (abs(left-right) <= .045*(left+right)
                and .9 <= (left+right)*h/(2*head*mass) <= 1.08
                and 1.72 <= sum(angle.tobytes())/mass <= 2.03)
    first, other = sorted(normalized, key=lambda g: g.width)
    padding = other.width - first.width
    if padding > 1:
        return False
    # A threshold may expose one extra antialiased edge. Align, do not scale.
    for offset in range(padding+1):
        trial = ImageOps.expand(first, (offset, 0, padding-offset, 0))
        delta = ImageChops.difference(trial, other)
        if sum(delta.tobytes()) <= .10*sum(other.tobytes()):
            return True
    return False


def _mixed_pair(mask, ink, boxes, value):
    if boxes[0][1::2] != boxes[1][1::2]:
        return None
    shapes = [_shape(mask.crop(box)) for box in boxes]
    if None in shapes:
        return None
    for kind, char in zip(shapes, value):
        if char.isdecimal():
            if int(kind) != int(char):
                return None
        elif kind != ('٧' if char == 'V' else '٨'):
            return None
    if _same_strokes(ink, boxes, shapes):
        return ''.join(shapes)
    return None


def _original(image, text):
    match = _END.fullmatch(text)
    basic = bool(match)
    right = False
    if not match:
        match = _LEFT.fullmatch(text)
        if not match:
            match = _RIGHT.fullmatch(text)
            right = True
    if not match or image is None or not any(c.isalpha() for c in match['label']):
        return text
    if (not 20 <= image.width <= 800 or not 12 <= image.height <= 170
            or image.mode not in ('L', 'RGB', 'RGBA')
            or (image.mode == 'RGBA' and image.getextrema()[3][0] < 255)):
        return text
    from PIL import ImageOps
    gray = image.convert('L')
    lo, hi = gray.getextrema()
    if hi-lo < 65:
        return text
    edge = [gray.getpixel((x,y)) for x in (0, gray.width-1) for y in (0, gray.height-1)]
    if max(edge)-min(edge) > .12*(hi-lo):
        return text
    if edge[0] < (lo+hi)/2:
        gray = ImageOps.invert(gray)
    gray = ImageOps.autocontrast(gray)
    value = match['value']
    ink = ImageOps.invert(gray) if not basic and not value.startswith('٪') else None
    readings = []
    for t in (116, 150):
        mask = gray.point([255]*t+[0]*(256-t))
        if basic:
            found = _layout(mask, value)
        else:
            boxes = _isolated(mask, len(value), right)
            if not boxes:
                return text
            if value.startswith('٪'):
                found = _percent_field(mask, boxes, value)
            else:
                found = _mixed_pair(mask, ink, boxes, value)
        if not found:
            return text
        readings.append(found)
    if readings[0] and readings[0] == readings[1]:
        return text[:match.start('value')] + readings[0] + text[match.end('value'):]
    return text


# R23b: optional second opinion on short, partially legible numeric fields.
# Font references are generated locally once. No fixture or font metadata is
# supplied by the caller. Missing fonts disable this extra check.

_FIELD = re.compile(
    r'(?P<before>[\u0621-\u065f ]+ )(?P<value>[%٪]?[٠-٩][٠-٩.:،٫ ]{0,8}[٪%]?)'
    r'(?P<after> [\u0621-\u065f ]+)?'
)
_DIGITS = '٠١٢٣٤٥٦٧٨٩'
_SIGNS = '٪%:.,،٫•·+-VΛIv'
_FACE_NAMES = ('arial', 'tahoma', 'times', 'segoeui', 'calibri', 'dubai-regular',
               'arialbd', 'tahomabd', 'segoeuib')


def _normal(image):
    from PIL import Image
    return image.resize((14, 18), Image.Resampling.BILINEAR)


def _font_dir():
    """Only trust the local system directory reported by Windows."""
    import os
    if os.name != 'nt':
        return None
    import ctypes
    from pathlib import Path
    buf = ctypes.create_unicode_buffer(32768)
    kernel = ctypes.windll.kernel32
    count = kernel.GetWindowsDirectoryW(buf, len(buf))
    if not 0 < count < len(buf) or not re.fullmatch(r'[A-Za-z]:\\[^:]+', buf.value):
        return None
    root = Path(buf.value)
    if not root.is_absolute() or '..' in root.parts or kernel.GetDriveTypeW(root.anchor) != 3:
        return None
    directory = root / 'Fonts'
    if any(p.is_symlink() or p.is_junction() for p in (root, directory)):
        return None
    return directory if directory.is_dir() else None


@lru_cache(maxsize=1)
def _references():
    return _templates(_DIGITS + _SIGNS)


def _templates(alphabet):
    """Build local glyph measurements for one specific review task."""
    from PIL import Image, ImageFont
    directory = _font_dir()
    if directory is None:
        return ()
    banks = []
    for family, size in ((f, sz) for sz in (36, 44) for f in _FACE_NAMES):
        path = directory / (family + '.ttf')
        if path.is_symlink() or not path.is_file():
            continue
        try:
            with path.open('rb') as font_file:
                face = ImageFont.truetype(font_file, size, layout_engine=ImageFont.Layout.BASIC)
            table = {}
            for c in alphabet:
                plane = face.getmask(c, mode='L')
                rendered = Image.frombytes('L', plane.size, bytes(plane))
                bounds = rendered.point([0]*84 + [255]*172).getbbox()
                if not bounds:
                    continue
                x, y, u, v = bounds
                l, t, _, _ = face.getbbox(c)
                table[c] = (u-x, v-y, x+l, y+t, face.getlength(c), _normal(rendered.crop(bounds)))
            if all(c in table for c in _DIGITS) and table['١'][-1].tobytes() != table['٢'][-1].tobytes():
                banks.append(table)
        except (OSError, ValueError):
            continue
    return tuple(banks)


def _windows(ink, mid, threshold):
    spans = _spans(ink.point([0]*threshold + [255]*(256-threshold)).getprojection()[0])
    if len(spans) < 3 or len(spans) > 60:
        return
    boxes = []
    for x, u in spans:
        region = ink.crop((x, 0, u, ink.height))
        _, y, _, v = region.point([0]*threshold + [255]*(256-threshold)).getbbox()
        boxes.append((x, y, u, v))
    for start in range(1, len(spans)-2) if mid else (0,):
        for end in range(start+2, min(len(spans), start+6)):
            group = boxes[start:end]
            top, bottom = min(g[1] for g in group), max(g[3] for g in group)
            h = max(g[3]-g[1] for g in group)
            if (not 11 <= h <= 72 or top < 1 or bottom >= ink.height or bottom-top > 1.65*h
                    or group[0][0] < 1 or group[-1][2]-group[0][0] > 6*h):
                continue
            gaps = [b[0]-a[2] for a,b in zip(group,group[1:])]
            clearance = boxes[end][0]-group[-1][2]
            if mid:
                clearance = min(clearance, group[0][0]-boxes[start-1][2])
            if (clearance < .34*h or clearance < .70*max(gaps) or max(gaps) > .84*h
                    or any(u-x > 1.25*h for x,y,u,v in group)):
                continue
            yield group,h,top


def _recognize(group, h, top, patches, bank):
    """Classify each column. Check the predicted baselines and advances together."""
    from PIL import ImageChops
    scale = h / bank['١'][1]
    reference_top = bank['١'][3]
    candidates = []
    for (x,y,u,v), (patch, mass) in zip(group, patches):
        options = []
        for c,(w,hh,left,t,advance,templ) in bank.items():
            dw = abs((u-x)-w*scale)/h
            dh = abs((v-y)-hh*scale)/h
            dy = abs((y-top)-(t-reference_top)*scale)/h
            if max(dw,dh) > .19 or dy > .26:
                continue
            error = sum(ImageChops.difference(patch,templ).tobytes())/(mass+sum(templ.tobytes()))
            if error > .27:
                continue
            options.append((error + .55*(dw+dh) + .75*dy, c))
        if not options:
            return None
        options.sort()
        best,c = options[0]
        if best > .47 or (len(options)>1 and options[1][0]-best < .05):
            return None
        candidates.append((best,c))
    word = ''.join(c for _,c in candidates)
    heights = [(v-y)/bank[c][1] for (x,y,u,v),c in zip(group,word) if c in _DIGITS[1:]]
    if not heights:
        return None
    scale = sorted(heights)[len(heights)//2]
    base = [y-bank[c][3]*scale for (x,y,u,v),c in zip(group,word)]
    if max(base)-min(base) > max(2.5,.16*h):
        return None
    for i,(current,nxt) in enumerate(zip(word,word[1:])):
        expected = (bank[current][4]-bank[current][2]+bank[nxt][2])*scale
        if abs(group[i+1][0]-group[i][0]-expected) > max(2.5,.17*h):
            return None
    return sum(s for s,_ in candidates)/len(word), word


def _extra_digits(ink, threshold, group, original, observed):
    # A missing angular glyph could instead be a unit (e.g. V). Require a
    # matching independently anchored pen stroke elsewhere in this number.
    if not original.isdecimal() or not observed.startswith(original):
        return False
    for i in range(len(original),len(observed)):
        if observed[i] not in '٧٨':
            continue
        mask = ink.point([0]*threshold + [255]*(256-threshold))
        for j,c in enumerate(original):
            if c not in '١٧٨':
                continue
            boxes = [group[j],group[i]]
            if boxes[0][1::2] != boxes[1][1::2]:
                continue
            kinds = [_shape(mask.crop(box)) for box in boxes]
            if kinds == [c,observed[i]] and _same_strokes(ink,boxes,kinds):
                break
        else:
            return False
    return True


def _read_shapes(ink, mid, threshold, original):
    proposals = []
    for group,h,top in _windows(ink,mid,threshold):
        count = len(original.replace(' ', ''))
        if len(group) not in (count, (3 if count < 3 else 5), (count+1 if original[0] in '٪%' else count)):
            continue
        if len(group) == count and not any(ch in '٧٨،٪%٠ ' for ch in original):
            continue
        glyphs = [_normal(ink.crop(box)) for box in group]
        patches = [(g,sum(g.tobytes())) for g in glyphs]
        local = []
        for bank in _references():
            trial = _recognize(group,h,top,patches,bank)
            if trial and trial[0] <= .26:
                local.append(trial)
        if local:
            best, option = min(local)
            if (option == original or _compatible(original, option)) and not any(
                    score < best+.04 and text != option for score,text in local):
                if len(option)>len(original) and option.isdecimal():
                    if not _extra_digits(ink, threshold, group, original, option):
                        continue
                proposals.append((best,option))
    if not proposals:
        return None
    score,value = min(proposals)
    if any(v != value and s <= score+.08 for s,v in proposals):
        return None
    return value


def _compatible(raw, visual):
    """Use only the original OCR as anchors. Never accept a guessed sign."""
    original = raw.replace(' ','')
    if not visual:
        return None
    if re.fullmatch(r'[٠-٩]\.[٠-٩]\.[٠-٩]',visual):
        if re.fullmatch(r'[٠-٩][.٠]?[٠-٩][.٠]?[٠-٩]', original):
            if re.fullmatch(visual.replace('.',r'[.٠]?'),original):
                return visual
    if re.fullmatch(r'[٠-٢][٠-٩]:[٠-٥][٠-٩]',visual):
        digits = visual.replace(':','')
        if original in (digits, digits[1:] if digits.startswith('٠') else digits):
            return visual
        if (digits.startswith('٠') and re.fullmatch('[٠-٩]{3}', original)
                and original[-2:] == digits[-2:]):
            return visual
    if re.fullmatch(r'[٠-٩]{1,3}٫[٠-٩]{1,3}',visual) and original.replace('،','٫')==visual:
        return visual
    if re.fullmatch(r'٪[٠-٩]{1,3}',visual) and original[0] in '٪%':
        if visual[1:] in (original[1:],original[1:]+'٠'):
            return visual[1:]+'٪'
    if re.fullmatch(r'[٠-٩]{2,3}',visual) and all(ch in _DIGITS for ch in original):
        if len(visual)==len(original) and sum(x!=y for x,y in zip(original,visual))==1:
            if all(x==y or {x,y}=={'٧','٨'} for x,y in zip(original,visual)):
                return visual
        if len(visual)==3 and visual.startswith(original) and len(original) in (1,2):
            return visual
    return None


def inspect_field(image,text):
    previous = _original(image,text)
    if previous != text or image is None:
        return previous
    m = _FIELD.fullmatch(text)
    if (not m or not any(c.isalpha() for c in m['before']) or len(text)>120
            or not 20 <= image.width <= 800 or not 12 <= image.height <= 170
            or image.mode not in ('L','RGB','RGBA')
            or (image.mode=='RGBA' and image.getextrema()[3][0] < 255)):
        return text
    from PIL import ImageOps
    gray = image.convert('L')
    lo,hi = gray.getextrema()
    corners = [gray.getpixel((x,y)) for x in (0,gray.width-1) for y in (0,gray.height-1)]
    if hi-lo < 65 or max(corners)-min(corners) > .12*(hi-lo):
        return text
    ink = ImageOps.autocontrast(ImageOps.invert(gray) if corners[0] > (lo+hi)/2 else gray)
    mid = bool(m['after'])
    seen = _read_shapes(ink,mid,84,m['value'])
    choice = _compatible(m['value'],seen)
    if not choice or choice==m['value'] or seen != _read_shapes(ink,mid,135,m['value']):
        return text
    return m['before']+choice+(m['after'] or '')
