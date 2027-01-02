"""Opt-in single-line recognition policy. Only operate on pixels for the current request."""

import re
from PIL import Image, ImageOps

LATIN = frozenset("en de es fr it pt id tr pl vi".split())
CYRILLIC = frozenset(("ru", "uk"))
ARABIC = frozenset(("ar", "fa"))
SUPPORTED = LATIN | CYRILLIC | ARABIC | {"zh", "ja", "ko"}
WIDTH = {
    **{c: 0.64 for c in "0123456789"},
    ":": 0.27,
    ".": 0.27,
    ",": 0.27,
    "[": 0.45,
    "]": 0.45,
    "·": 0.29,
    "/": 0.46,
    "!": 0.32,
    "?": 0.53,
    "+": 0.69,
}


def _tone(image):
    from screen_reader import _plane

    gray = image.convert("L")
    plane = _plane(gray)
    if plane is not None:
        return plane
    w, h = gray.size
    border = gray.crop((0, 0, w, 2)).tobytes() + gray.crop((0, h - 2, w, h)).tobytes()
    median = sorted(border)[len(border) // 2]
    plane = ImageOps.autocontrast(gray, cutoff=1)
    if median < 128:
        plane = ImageOps.invert(plane)
    return plane


def _fit(image, plane):
    mask = plane.point([255 if v < 150 else 0 for v in range(256)])
    bb = mask.getbbox()
    if not bb:
        return image
    x, y, r, b = bb
    pad = max(1, round(0.12 * (b - y)))
    bounds = max(0, x - pad), max(0, y - pad), min(image.width, r + pad), min(image.height, b + pad)
    if b - y < 6 or r - x < 0.18 * image.width or bounds == (0, 0, *image.size):
        return image
    return image.crop(bounds)


def gaps(text, plane, language):
    """Align projected gaps to East Asian text, adding spaces only."""
    chars = text.replace(" ", "")
    if not 3 <= len(chars) <= 48 or text != " ".join(text.split()):
        return text
    pattern = r"[가-힣]" if language == "ko" else r"[\u3400-\u9fff]"
    if len(re.findall(pattern, chars)) < 3:
        return text
    marks = [0.0]
    for c in chars:
        value = 1.0 if re.fullmatch(pattern, c) else WIDTH.get(c)
        if value is None:
            return text
        marks.append(marks[-1] + value)
    old = {m.start() - i for i, m in enumerate(re.finditer(" ", text))}
    mask = plane.point([255 if v < 145 else 0 for v in range(256)])
    box = mask.getbbox()
    if not box:
        return text
    cells = mask.crop(box)
    w, h = cells.size
    step = w / marks[-1]
    if step < 8 or not 0.72 * h <= step <= 1.55 * h:
        return text
    columns = cells.resize((w, 1), Image.Resampling.BOX).tobytes()
    gaps = [m.span() for m in re.finditer(b"\x00+", columns)]
    if not gaps:
        return text
    largest = max(b - a for a, b in gaps)
    if not max(4, 0.25 * step) <= largest <= 0.79 * step:
        return text
    clear = [(a, b) for a, b in gaps if b - a >= max(0.22 * step, 0.64 * largest)]
    if len(clear) >= len(chars) - 1:
        return text
    if language == "zh" and (
        not all(re.fullmatch(pattern, c) for c in chars)
        or len(clear) != 1
        or len(chars) < 6
        or largest < 0.40 * step
    ):
        return text
    if len(clear) <= len(old) or len(clear) > len(chars) // 2 + 1:
        return text
    runner = max((b - a for a, b in gaps if (a, b) not in clear), default=0)
    if min(b - a for a, b in clear) < 1.5 * runner:
        return text
    pitch = (w - sum(b - a for a, b in clear)) / (marks[-1] - 0.11 * (len(clear) + 1))
    breaks = set()
    offset = 0.0
    for a, b in clear:
        mark = (a - offset) / pitch + 0.11
        n = min(range(1, len(chars)), key=lambda k: abs(marks[k] - mark))
        if n in breaks or abs(marks[n] - mark) > 0.185:
            return text
        if n not in old and (
            chars[n] in "].,!?:" or chars[n - 1] in "[" or chars[n].isdigit() and chars[n - 1].isdigit()
        ):
            return text
        breaks.add(n)
        offset += b - a - 0.11 * pitch
    if language == "zh" and (min(breaks) < 2 or max(breaks) > len(chars) - 2):
        return text
    if not old < breaks:
        return text
    return "".join((" " if n in breaks else "") + s for n, s in enumerate(chars))


def choose(image, language, read):
    """Select a main image, reserving at most one retry for ambiguous readings."""
    if language not in SUPPORTED or language in ("ja", "zh"):
        return read("raw", image)
    plane = _tone(image)
    fitted = _fit(image, plane)
    row = read("rgbfit", fitted)
    if row["confidence"] >= 0.96:
        return row
    if language in LATIN and (fitted.height > 0.62 * image.height or fitted.width > 0.84 * image.width):
        from ocr_line_panel import inner_panel

        panel = inner_panel(image)
        if panel is not None and (
            1.27 * panel.height < fitted.height or 1.20 * panel.width < fitted.width
        ):
            retry = read("panel", panel)
            old, new = row["text"], retry["text"]
            if (
                retry["confidence"] > row["confidence"] + 0.05
                and len(new.replace(" ", "")) >= 0.86 * len(old.replace(" ", ""))
                and (not re.search(r"\d", old) or re.findall(r"\d+", old) == re.findall(r"\d+", new))
            ):
                return retry
            return row
    if language in CYRILLIC and row["confidence"] < 0.90:
        box = plane.point([255 if v < 150 else 0 for v in range(256)]).getbbox()
        if not box:
            return row
        x, y, r, b = box
        pad = max(1, round(0.30 * (b - y)))
        framed = plane.crop(
            (max(0, x - 1), max(0, y - 1), min(image.width, r + 1), min(image.height, b + 1))
        )
        retry = read("rim", ImageOps.expand(framed, pad, fill=255).convert("RGB"))
        if retry["confidence"] > row["confidence"] + 0.04:
            return retry
    elif language in ARABIC and row["confidence"] < 0.86:
        wider = image.resize((round(image.width * 1.22), image.height), Image.Resampling.BICUBIC)
        retry = read("wide", wider)
        if retry["confidence"] > row["confidence"] + 0.03:
            return retry
    return row


def recognize(engine, original, code, package, check_width):
    from screen_reader import read_without_detection

    def read(label, image):
        result = package(label, read_without_detection(engine, image, code), 0)
        result.update(screen_line=True, policy=label)
        return result

    row = choose(original, code, read)
    if code == "zh" and len(row["text"]) >= 10:
        from screen_reader import analyze

        features = analyze(original)
        if features is not None:
            row = check_width(row, original, features, read)
    if code in ("ko", "zh") and row["text"]:
        from ocr_line_spacing import reinforce

        plane = _tone(original)

        text = gaps(row["text"], plane, code)
        text = reinforce(text, plane, code)
        if text != row["text"]:
            row = dict(row, text=text, policy=row.get("policy", "frame") + "-space")
    row["band_version"] = 2
    return row


def plausible(text, image):
    """Reject very short readings of a much wider ink region. Never invent text."""
    if (
        not isinstance(text, str)
        or not text
        or len(text) > 256
        or len(text.splitlines()) != 1
        or not any(c.isalnum() for c in text)
        or "\ufffd" in text
    ):
        return False
    count = sum(not c.isspace() for c in text)
    if count >= image.width / 6:
        return True
    mask = _tone(image).point([255 if v < 145 else 0 for v in range(256)])
    box = mask.getbbox()
    if not box:
        return False
    x, y, right, bottom = box
    return right - x <= (1.24 * count + 1.25) * max(8, bottom - y)


def accept_rows(result, patches, boxes):
    """A missing, incomplete or reordered region invalidates the whole shortcut."""
    from ocr_text_layout import ocr_text_from_items

    if not 1 <= len(boxes) <= 4 or len(result) != len(boxes) or len(patches) != len(boxes):
        return None
    items = []
    for row, (label, image), (x, y, r, b) in zip(result, patches, boxes):
        if (
            row.get("band_version") != 2
            or row.get("error")
            or row.get("screen_line") is not True
            or row.get("label") != label
            or type(row.get("boxes_count")) is not int
            or row["boxes_count"] != 1
            or type(row.get("confidence")) not in (int, float)
            or not (0.75 if len(boxes) > 1 else 0.52) <= row["confidence"] <= 1
            or not plausible(row.get("text"), image)
        ):
            return None
        items.append(([[x, y], [r, y], [r, b], [x, b]], row["text"].strip(), row["confidence"]))
    return ocr_text_from_items(items, join_paragraphs=True)


def validation_text(text, code):
    """Treat attached Arabic vowels as part of the preceding letter for noise scoring.

    This is only the input to the existing rejection heuristic. Never modify
    the string returned for translation, not even its normalization form.
    """
    if code not in ARABIC:
        return text
    return re.sub(r"(?<=[\u0621-\u063a\u0641-\u064a])[\u064b-\u0652]{1,2}", "", text)
