"""One-pass preparation for an isolated, opaque line. No OCR or global state.

Returns Pillow L for WinRT GRAY8, or the original image on unsupported inputs.
Never use a scaled crop for positioned overlays without mapping its boxes back.
"""

from PIL import Image, ImageChops


def _quantile(hist, rank):
    for value, count in enumerate(hist):
        rank -= count
        if rank < 0:
            return value
    return 255


def _suppress_background(plane):
    """Separate ink from the backdrop only when there is clear tonal headroom."""
    w, h = plane.size
    upper = plane.crop((0, 0, w, 2))
    lower = plane.crop((0, h - 2, w, h))
    edge = [a + b for a, b in zip(upper.histogram(), lower.histogram())]
    lo, hi = _quantile(edge, w * 0.1), _quantile(edge, w * 3.9)
    if hi - lo < 64:
        return plane
    hist = plane.histogram()
    dark = _quantile(hist, w * h * 0.02)
    light = _quantile(hist, w * h * 0.98)
    if max(light - hi, lo - dark) < 64:
        return plane
    # A two-colour panel under narrow lettering requires different contrast on
    # each side. Trust this only if both edge strips agree on its boundaries.
    split = (
        sum(edge[lo + 8 : hi - 7]) <= w * 0.08
        and sum(ImageChops.difference(upper, lower).histogram()[16:]) <= w * 0.02
    )
    if not split and h >= 60:
        return plane
    peak = light if light - hi >= lo - dark else dark

    def normalize(background):
        return plane.point(lambda v: (v - background) * (255 / (peak - background)))

    if split:
        mask = upper.point(lambda v: 255 if v > (hi + lo) // 2 else 0)
        mask = mask.resize((w, h), Image.Resampling.NEAREST)
        return Image.composite(normalize(hi), normalize(lo), mask)
    return normalize(hi if peak == light else lo)


def prepare(image: Image.Image, lang: str) -> Image.Image:
    """Prepare an already cropped Russian or English line, preserving input."""
    code = (lang or "").lower().replace("_", "-").split("-")[0]
    width, height = image.size
    if (
        code not in ("en", "ru")
        or image.mode not in ("L", "RGB", "RGBA")
        or not 8 <= height <= 220
        or not 16 <= width <= 2400
    ):
        return image
    if image.mode == "RGBA" and image.getchannel("A").getextrema() != (255, 255):
        return image
    # WinRT returned no text below 40 px on our Windows build. Cap scaling to
    # 5x and 4096 px wide, leaving unusually wide or tiny inputs to the caller.
    target = max(height, min(60, height * 5, 4096 * height // width))
    if target < 40:
        return image
    plane = image if image.mode == "L" else image.convert("L")
    plane = _suppress_background(plane)
    if height == target:
        return plane
    return plane.resize((round(width * target / height), target), Image.Resampling.BILINEAR)


def views(image, lang):
    """Two different scales. Require exact agreement or use ordinary area OCR."""
    from PIL import ImageOps, ImageStat

    first = prepare(image, lang)
    if first is image or first.width > 3000:
        return ()
    second = ImageOps.autocontrast(first, cutoff=1)
    if ImageStat.Stat(second).mean[0] >= 128:
        second = ImageOps.invert(second)
    size = tuple(round(dim * 1.3) for dim in second.size)
    return first, second.resize(size, Image.Resampling.BICUBIC)


def consistent_case(value: str) -> bool:
    """Defer isolated glyphs and conflicting casing to the ordinary voting pass."""
    words = value.split()
    if not words or any(len(word) < 2 for word in words):
        return False
    if any(word.isupper() for word in words):
        return all(word.isupper() for word in words)
    return all(word.islower() or word.istitle() for word in words)
