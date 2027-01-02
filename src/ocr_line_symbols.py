"""Route rows of repeating pictograms through ordinary detection, including numeric lookalikes."""


def repeating_shapes(image):
    import re
    from PIL import Image

    w, h = image.size
    if w < 2 * h or h < 15 or w > 1440 or h > 220:
        return False
    gray = image.convert("L")
    edges = gray.crop((0, 0, w, 1)).tobytes() + gray.crop((0, h - 1, w, h)).tobytes()
    if max(edges) - min(edges) > 32:
        return False
    bg = edges[0]
    low, high = gray.getextrema()
    contrast = max(bg - low, high - bg)
    if contrast < 40:
        return False
    mask = gray.point([255 if abs(i - bg) > 0.4 * contrast else 0 for i in range(256)])
    cols = mask.resize((w, 1), Image.Resampling.BOX).tobytes()
    spans = [m.span() for m in re.finditer(b"[^\x00]+", cols)]
    if not 3 <= len(spans) <= 20:
        return False
    widths = [b - a for a, b in spans]
    if min(widths) < 0.82 * max(widths) or min(widths) < 6:
        return False
    gaps = [c - b for (_, b), (c, _) in zip(spans, spans[1:])]
    if min(gaps) < 0.16 * max(widths) or max(gaps) - min(gaps) > max(2, 0.12 * max(widths)):
        return False
    profiles = []
    for a, b in spans:
        symbol = mask.crop((a, 0, b, h))
        _, y, _, end = symbol.getbbox()
        if not 0.67 * (b - a) <= end - y <= 1.4 * (b - a):
            return False
        # Compare external edges, allowing an interior tick or fill state to change.
        outer = symbol.crop((0, y, b - a, end)).resize((16, 16), Image.Resampling.NEAREST)
        lines = outer.tobytes()
        profiles.append(
            [(line.find(255), line.rfind(255)) for line in (lines[k : k + 16] for k in range(0, 256, 16))]
        )
    return all(
        sum(abs(a - x) + abs(b - y) for (a, b), (x, y) in zip(profiles[0], p)) <= 12 for p in profiles[1:]
    )
