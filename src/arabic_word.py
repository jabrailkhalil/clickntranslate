"""Small opaque Arabic selections. No new OCR models or GUI objects."""
from copy import copy
from PIL import Image, ImageChops, ImageOps


def word_crop(image, *, rapid):
    """Prepare a hypothesis, never replace the untouched verification image."""
    if image is None or not 16 <= image.width <= 800 or not 12 <= image.height <= 220:
        return None
    if image.mode == 'RGBA':
        if image.getextrema()[3][0] != 255:
            return None
        image = image.convert('RGB')
    if image.mode not in ('L', 'RGB'):
        return None
    gray = image.convert('L') if image.mode != 'L' else image
    bg = gray.getpixel((0, 0))
    ink = ImageChops.difference(gray, Image.new('L', gray.size, bg))
    peak = ink.getextrema()[1]
    if peak < 90 or sum(ink.histogram()[:6]) < gray.width * gray.height * .55:
        return None
    low, high = gray.getextrema()
    if min(bg-low, high-bg) > 5:
        return None
    edges = ink.copy()
    edges.paste(0, (3, 3, gray.width-3, gray.height-3))
    if edges.getextrema()[1] > 8:
        return None
    box = ink.point([0 if x * 7 < peak else 255 for x in range(256)]).getbbox()
    if not box:
        return None
    l, t, r, b = box
    w, h = r-l, b-t
    if not (16 <= w <= 400 and 12 <= h <= 105 and h * .52 <= w <= h * 5.2):
        return None
    if min(l, t, gray.width-r, gray.height-b) < 3:
        return None
    patch = ink.crop(box).point([max(0, 255-round(255*v/peak)) for v in range(256)])
    if not rapid:
        return ImageOps.expand(patch, border=max(3, round(h * .14)), fill=255)
    patch = ImageOps.expand(patch.convert('RGB'), border=(round(.13*h), round(.10*h)), fill='white')
    return patch.resize((round(1.4*patch.width), patch.height), Image.Resampling.BICUBIC)


def rapid_word_items(engine, patch):
    """Share the ONNX session. Do not change the page detector's settings."""
    from ocr_text_layout import parse_rapidocr_output
    engine._load_rec_model()
    single = copy(engine)
    single.use_det = single.use_cls = False
    return parse_rapidocr_output(single(patch), image=patch, engine=single, language_code='ar')
