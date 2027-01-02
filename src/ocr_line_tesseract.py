"""One-line Tesseract preprocessing. No OCR, dictionaries, filesystem or learned state.

Use only when a crop is already known to contain one horizontal text line.
Returned PSM is for the same language as the input. The source stays intact.
"""

from __future__ import annotations

import math

from PIL import Image, ImageChops

_ALIASES = {"ara": "ar", "eng": "en", "rus": "ru", "jpn": "ja", "kor": "ko", "chi_sim": "zh"}
_GAMMA = {"ar": 1.5, "en": 0.65, "ru": 0.65, "ja": 0.65, "zh": 1.0, "ko": 1.0}
_MASK = [255] * 128 + [0] * 128
_BICUBIC = Image.Resampling.BICUBIC


def _quantile(hist, n):
    for i, count in enumerate(hist):
        n -= count
        if n < 0:
            return i
    return 255


def _background(image):
    w, h = image.size
    rim = image.crop((0, 0, w, 1)).histogram()
    last = image.crop((0, h - 1, w, h)).histogram()
    counts = [a + b for a, b in zip(rim, last)]
    return tuple(_quantile(counts[k : k + 256], w) for k in range(0, len(counts), 256))


def _normalize(image, code):
    if code in ("zh", "ko"):
        # A red glyph can have the same luminance as a dark blue background.
        rgb = image if image.mode == "RGB" else image.convert("RGB")
        difference = ImageChops.difference(rgb, Image.new("RGB", image.size, _background(rgb)))
        r, g, b = difference.split()
        gray = ImageChops.lighter(ImageChops.lighter(r, g), b)
        background = 0
    else:
        gray = image.convert("L")
        background = _background(gray)[0]
    hist = gray.histogram()
    count = gray.width * gray.height
    lo = _quantile(hist, count // 100)
    hi = _quantile(hist, 99 * count // 100)
    if hi - lo < 5:
        return None
    flip = background < (lo + hi) / 2
    low = lo + 0.1 * (hi - lo)
    span = 0.8 * (hi - lo)
    gamma = _GAMMA[code]
    levels = (min(1, max(0, (i - low) / span)) for i in range(256))
    return gray.point([round(255 * (1 - x if flip else x) ** gamma) for x in levels])


def _align_short_label(gray):
    """Estimate tilt from opposite thirds, then check vertical stroke alignment."""
    w, h = gray.size
    if not (h <= w <= 5 * h and h <= 160 and w <= 512):
        return gray
    mask = gray.point(_MASK)
    left = mask.crop((0, 0, w // 3, h)).getbbox()
    right = mask.crop((2 * w // 3, 0, w, h)).getbbox()
    if not left or not right:
        return gray
    top, bottom = left[1] - right[1], left[3] - right[3]
    if top * bottom <= 0 or min(abs(top), abs(bottom)) < 0.45 * max(abs(top), abs(bottom)):
        return gray
    dx = 2 * (2 * w // 3) + right[0] + right[2] - left[0] - left[2]
    slope = (top + bottom) / max(1, dx)
    if not 0.045 < abs(slope) < 0.33:
        return gray
    flat = gray.rotate(-math.degrees(math.atan(slope)), resample=_BICUBIC, expand=True, fillcolor=255)

    def energy(img):
        columns = img.resize((img.width, 1), Image.Resampling.BOX).tobytes()
        return sum((255 - x) ** 2 for x in columns)

    best = flat
    score = energy(flat) * 1.05
    for step in (-4, -3, -2, -1, 1, 2, 3, 4):
        k = step * 0.1
        matrix = (1, k, -k * flat.height / 2, 0, 1, 0)
        trial = flat.transform(flat.size, Image.Transform.AFFINE, matrix, _BICUBIC, fillcolor=255)
        value = energy(trial)
        if value > score:
            best, score = trial, value
    return best


def _prepare(image: Image.Image, lang: str) -> tuple[Image.Image, int]:
    """Prepare a single line for one Tesseract call. Unknown or degenerate inputs pass through."""
    key = lang.lower().strip()
    code = _ALIASES.get(key, key.replace("_", "-").split("-")[0])
    w, h = image.size
    if code not in _GAMMA or min(w, h) < 5 or w * h > 4_000_000 or w > 96 * h:
        return image, 7
    if "A" in image.getbands() or "transparency" in image.info:
        layer = image.convert("RGBA")
        image = Image.new("RGB", image.size, "white")
        image.paste(layer, mask=layer.getchannel("A"))
    gray = _normalize(image, code)
    if gray is None:
        return image, 7
    if code in ("zh", "ja"):
        aligned = _align_short_label(gray)
        if aligned is not gray:
            return aligned, 7
    raw_line = code in ("ar", "ko")
    if raw_line:
        box = gray.point(_MASK).getbbox()
        if box:
            x, y, r, b = box
            gray = gray.crop((max(0, x - 2), max(0, y - 2), min(w, r + 2), min(h, b + 2)))
    height = 36 if code == "ko" else 48
    width = max(1, round(gray.width * height / gray.height))
    if width <= 4608 and gray.height != height:
        gray = gray.resize((width, height), Image.Resampling.LANCZOS)
    return gray, 13 if raw_line else 7


_GROUP = {
    "es": "en",
    "fr": "en",
    "de": "en",
    "it": "en",
    "tr": "en",
    "pt": "en",
    "id": "en",
    "uk": "ru",
    "vi": "en",
    "pl": "en",
    "fa": "ar",
}
_ISO = dict(
    spa="es",
    fra="fr",
    deu="de",
    ita="it",
    tur="tr",
    por="pt",
    ind="id",
    ukr="uk",
    vie="vi",
    pol="pl",
    fas="fa",
)


def prepare(image: Image.Image, lang: str) -> tuple[Image.Image, int]:
    key = lang.strip().lower().replace("_", "-").split("-")[0]
    root = _ISO.get(key, key)
    return _prepare(image, _GROUP.get(root, lang))


def read_line(image, code, command, directory, lang, cancel, worker=None):
    from component_runtime import recognize_tesseract_batch
    from ocr_line_mode import plausible
    from PIL import ImageOps

    frame, psm = prepare(image.convert("RGB"), code)
    from ocr_paragraphs import tesseract_items
    from ocr_text_layout import ocr_text_from_items

    if code in ("ar", "fa"):
        rim = frame.resize((round(frame.width * 1.075), frame.height), _BICUBIC)
    else:
        gray = _normalize(image, _GROUP.get(code, code))
        if gray is None:
            return None
        rim = ImageOps.expand(gray, max(2, gray.height // 6), fill=255)
    from ocr_line_guard import LATIN, plain, confirm

    frames = [frame, rim]
    if worker is not None and image.height < 48 and code in LATIN | {"ar", "fa"}:
        frames.append(plain(image))
    pages = recognize_tesseract_batch(
        frames, command, directory, lang, psm, cancel_check=cancel, line_text=False
    )
    if len(pages) != len(frames):
        return None
    choices = []
    for data in pages[:2]:
        text = ocr_text_from_items(tesseract_items(data), join_paragraphs=True).strip()
        scores = [float(c) for word, c in zip(data["text"], data["conf"]) if word.strip()]
        if not scores or not all(0 <= v <= 100 for v in scores):
            return None
        choices.append((sum(scores) / len(scores), text))
    (best, text), (second, other) = sorted(choices, reverse=True)
    if code in ("ar", "fa") and (best < 65 or text != other and best < 89):
        return None
    if text.endswith(".") and text[:-1].isupper() and len(text.split()) == 1:
        return None
    if text != other and (best < 85 or best - second < 14):
        return None
    if (
        best < 45
        or text.startswith(("|", "^", "€:"))
        or text.endswith((" -", " |"))
        or not plausible(text, image)
    ):
        return None
    if len(pages) > 2:
        rival = pages[2]
        rival["line_text"] = ocr_text_from_items(tesseract_items(rival), join_paragraphs=True).strip()
        return confirm(worker, code, text, [best], [rival])
    return text


def east_asian_rows(image, code, command, directory, lang, cancel, areas, worker=None):
    """Use one process, one TSV page per region and the existing paragraph rules."""
    import re
    from component_runtime import recognize_tesseract_batch
    from ocr_line_mode import plausible
    from ocr_text_layout import ocr_text_from_items

    frames = []
    psm = None
    for rect in areas:
        if cancel():
            return None
        frame, mode = prepare(image.crop(rect), code)
        if psm is not None and mode != psm:
            return None
        psm = mode
        frames.append(frame)
    if not frames:
        return None
    from ocr_line_guard import plain, confirm

    if worker is not None and image.width <= 6 * image.height and len(areas) == 1 and code in ("ja", "zh"):
        source = image.crop(areas[0])
        frames.append(plain(source))
        if code == "ja":
            from PIL import ImageOps

            gray = _normalize(source, code)
            if gray is not None:
                frames.append(ImageOps.expand(gray, max(2, gray.height // 6), fill=255))
    pages = recognize_tesseract_batch(
        frames, command, directory, lang, psm, cancel_check=cancel, line_text=True
    )
    if len(pages) != len(frames) or cancel():
        return None
    items = []
    for data, (x, y, r, b) in zip(pages, areas):
        scores = [float(c) for word, c in zip(data["text"], data["conf"]) if word.strip()]
        if not scores or not all(0 <= v <= 100 for v in scores):
            return None
        confidence = sum(scores) / len(scores)
        if confidence < (38 if len(areas) > 1 else 20):
            return None
        text = data["line_text"]
        if code == "ja" and not re.search(r"[\u3040-\u30ff\u3400-\u9fff]", text):
            return None
        if code == "ko" and "ㆍ" in text:
            return None
        if (
            text.startswith(("|", "^"))
            or text.endswith((" -", " |"))
            or not plausible(text, image.crop((x, y, r, b)))
        ):
            return None
        if len(areas) == 1 and len(pages) > 1:
            if not confirm(worker, code, text, scores, pages[1:]):
                return None
        items.append(([[x, y], [r, y], [r, b], [x, b]], text, confidence / 100))
    return ocr_text_from_items(items, join_paragraphs=True)
