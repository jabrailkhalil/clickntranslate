"""Conservative detached-mark check for Arabic-script lines."""

import re
from PIL import Image


def components(mask):
    """Eight-connected components, sorted by rows. Abort on very busy textures."""
    active = []
    result = []
    row = mask.tobytes()
    width, height = mask.size
    count = 0
    for y in range(height):
        new = []
        prev = {id(v): v for a, b, v in active}
        for match in re.finditer(b"\xff+", row[y * width : (y + 1) * width]):
            count += 1
            if count > 900 or len(new) > 85:
                return []
            a, b = match.span()
            # One connected component can occupy several intervals on a row.
            touch = list({id(v): v for i, j, v in active if i <= b and j >= a}.values())
            if not touch:
                group = [a, y, b, y + 1, b - a]
            else:
                group = touch[0]
                prev.pop(id(group), None)
                for other in touch[1:]:
                    if group is other:
                        continue
                    prev.pop(id(other), None)
                    group[0] = min(group[0], other[0])
                    group[1] = min(group[1], other[1])
                    group[2] = max(group[2], other[2])
                    group[4] += other[4]
                    for item in active + new:
                        if item[2] is other:
                            item[2] = group
                group[0] = min(group[0], a)
                group[2] = max(group[2], b)
                group[3] = y + 1
                group[4] += b - a
            new.append([a, b, group])
        result.extend(prev.values())
        if len(result) > 125:
            return []
        active = new
    result.extend({id(v): v for a, b, v in active}.values())
    return result


def joined(image):
    """Require one common baseline and only small detached marks elsewhere."""
    w, h = image.size
    if not (20 <= h <= 104 and 2.4 * h <= w <= min(800, 16 * h)):
        return False
    gray = image.convert("L")
    edges = gray.crop((0, 0, w, 2)).tobytes() + gray.crop((0, h - 2, w, h)).tobytes()
    if max(edges) - min(edges) > 30:
        return False
    bg = sorted(edges)[len(edges) // 2]
    lo, hi = gray.getextrema()
    contrast = max(bg - lo, hi - bg)
    if contrast < 70 or min(bg - lo, hi - bg) > 0.20 * contrast:
        return False
    mask = gray.point([255 if abs(i - bg) >= 0.38 * contrast else 0 for i in range(256)])
    bbox = mask.getbbox()
    if not bbox:
        return False
    x, top, r, bottom = bbox
    height = bottom - top
    if not (0.45 * h <= height <= 0.88 * h and r - x >= 0.60 * w):
        return False
    scan = mask.crop(bbox).resize((1, height), Image.Resampling.BOX).tobytes()
    if 0 in scan:
        return False
    blobs = components(mask)
    large = [v for v in blobs if v[3] - v[1] >= 0.34 * height or v[2] - v[0] >= 0.41 * height]
    if len(large) < 3 or len(blobs) - len(large) < 2:
        return False
    high = max(v[1] for v in large)
    low = min(v[3] for v in large)
    if high >= low or low < top + 0.46 * height or high > top + 0.85 * height:
        return False
    if sum(v[2] - v[0] for v in large) < 0.46 * w:
        return False
    small = 0
    for a, y, b, end, size in blobs:
        if end > high and y < low:
            continue
        if b - a > 0.37 * height or end - y > 0.28 * height or size > 0.059 * height**2:
            return False
        small += size
    if not 0.02 * height**2 <= small <= 0.29 * sum(v[-1] for v in blobs):
        return False
    # Look for a separating seam on slanted text. Resample only a small bounded crop.
    for delta in range(1, 1 + round(0.30 * h)):
        for dy in (delta, -delta):
            shear = mask.transform(
                mask.size,
                Image.Transform.AFFINE,
                (1, 0, 0, dy / w, 1, -dy * 0.5),
                Image.Resampling.NEAREST,
            )
            seq = shear.resize((1, h), Image.Resampling.BOX).tobytes()
            mass = sum(seq)
            seen = 0
            for value in seq:
                if value <= 2 and 0.025 * mass < seen < 0.975 * mass:
                    return False
                seen += value
    return True
