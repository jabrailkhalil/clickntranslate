"""Conservative Arabic single-line review for RapidOCR page detections.

Work on the detector's original RTL boxes. Geometry only *requests* a
whole-line read. Never synthesize a replacement from the fragments.
"""
import math
import re
from typing import NamedTuple


_LINE = re.compile(r"[ء-غف-ي]+(?: [ء-غف-ي]+)+؟?")
_PLAIN = re.compile(r"[ا-غف-ي]")


class _Box(NamedTuple):
    left: float
    top: float
    right: float
    bottom: float
    token: str
    confidence: float


def _box(item):
    quad, token, confidence = item
    if len(quad) != 4 or not isinstance(token, str) or not token.strip():
        raise ValueError
    xs, ys = zip(*quad)
    if not all(map(math.isfinite, (*xs, *ys, confidence))) or not 0 < confidence <= 1:
        raise ValueError
    if min(xs) >= max(xs) or min(ys) >= max(ys):
        raise ValueError
    return _Box(min(xs), min(ys), max(xs), max(ys), token.strip(), confidence)


def _orphan_dots(boxes, text, raw):
    # Some detectors report the two dots under a final ي a second time
    # as a tiny line of bullets. Never remove an inline list marker.
    dots = boxes[-1]
    if (dots.token not in ("••", ".•") or not raw.endswith("\n" + dots.token)
            or raw.count("\n") != 1 or len(boxes) < 3 or not 1 <= (dots.right - dots.left) / (dots.bottom - dots.top) <= 3):
        return text
    for box in boxes[:-1]:
        h = box.bottom - box.top
        if (box.token.endswith("ي") and box.left <= dots.left < dots.right <= box.right
                and dots.right - dots.left <= .4*h and dots.bottom - dots.top <= .22*h
                and box.bottom - .22*h <= dots.top <= box.bottom
                and dots.bottom <= box.bottom + .18*h):
            return text[:-len(dots.token)].rstrip()
    return text


def _same_line(boxes):
    # Reject multiple baselines, reversed order and duplicate containers.
    if max(b.top for b in boxes) >= min(b.bottom for b in boxes):
        return False
    return all(a.left > b.left and a.right > b.right for a, b in zip(boxes, boxes[1:]))


def _seams(boxes):
    for i, (a, b) in enumerate(zip(boxes, boxes[1:])):
        span = min(a.right - a.left, b.right - b.left)
        # One repeated Arabic base letter inside an overlapping pair.
        if (.14 * span <= b.right - a.left <= .65 * span
                and len(a.token.split()[-1]) >= 3 and len(b.token) >= 2
                and a.token[-1] == b.token[0] and _PLAIN.fullmatch(b.token[0])):
            yield i


def _single_seam(boxes, i, proposal):
    tokens = [b.token for b in boxes]
    a, b = tokens[i:i+2]
    for boundary in (a + b[1:], a[:-1] + " " + b, a + " " + b[1:]):
        if proposal == " ".join(tokens[:i] + [boundary] + tokens[i+2:]):
            return True
    return False


def _double_seam(boxes, seams, proposal):
    # Two other page variants must agree on both joins. Permit
    # one dropped final letter elsewhere, but no other word changes.
    words = [b.token for b in boxes]
    for i in reversed(seams):
        words[i:i+2] = [words[i] + words[i+1][1:]]
    before = " ".join(words).split()
    after = proposal.split()
    if len(before) != len(after):
        return False
    changed = [(x, y) for x, y in zip(before, after) if x != y]
    return (not changed or (len(changed) == 1 and changed[0][1][:-1] == changed[0][0]
                            and _PLAIN.fullmatch(changed[0][1][-1])))


def _weak_word(boxes, proposal):
    new = proposal.split()
    if len(new) != len(boxes):
        return False
    edits = [(b, w) for b, w in zip(boxes, new) if b.token != w]
    if len(edits) != 1:
        return False
    box, new_word = edits[0]
    old = box.token
    if box.confidence >= .90 or len(old) != len(new_word) or len(old) < 4:
        return False
    changes = [(x, y) for x, y in zip(old, new_word) if x != y]
    return (len(changes) == 1 and old[0] == new_word[0] and old[-1] == new_word[-1]
            and all(_PLAIN.fullmatch(c) for c in changes[0]))


def _views(image):
    from PIL import ImageOps
    # _area_variants has normalized polarity and padded this frame.
    gray = image.convert("L")
    lo, hi = gray.getextrema()
    if hi - lo < 64 or gray.getpixel((0, 0)) != 255:
        return
    ink = gray.point([255 if x <= (255 + lo) // 2 else 0 for x in range(256)])
    bb = ink.getbbox()
    if not bb or bb[3] - bb[1] < 12 or bb[2] - bb[0] < 3 * (bb[3] - bb[1]):
        return
    line = gray.crop(bb).point([
        max(0, min(255, round(255 * (1.1 - 1.25 * (255 - x) / (255 - lo)))))
        for x in range(256)
    ])
    for side, margin in ((.12, .12), (.20, .27)):
        border = (round(side * line.height), round(margin * line.height))
        yield ImageOps.expand(line, border=border, fill=255).convert("RGB")


_SPLIT_LINE = re.compile(r"[ء-غف-ي]+(?: [ء-غف-ي]+)+(?: ?[0-9٠-٩]+)?")
_NUMBER_END = re.compile(r"(?<=[ء-غف-ي])(?=[0-9٠-٩])")


def _joined_variant(results, text):
    """Prefer a whole raw reading to duplicate letters in overlapping scaled boxes."""
    if len(results) < 2 or not _SPLIT_LINE.fullmatch(text):
        return None
    raw = results[0]
    proposal = raw.get("text", "")
    if (proposal == text or raw.get("label") != "raw" or raw.get("error")
            or not re.fullmatch(r"[ء-غف-ي]+(?: [ء-غف-ي]+)*(?: [0-9٠-٩]+)?", proposal)
            or not 1 <= len(raw["items"]) <= 14):
        return None
    whole = [_box(item) for item in raw["items"]]
    if (not _same_line(whole) or min(b.confidence for b in whole) < .90
            or " ".join(b.token for b in whole) != proposal):
        return None
    # The number must survive verbatim. Allow a word/number boundary only
    # if it occurs in the alternative reading. Never invent a space.
    for view in results[1:]:
        if (view.get("error") or view.get("label") not in ("enhanced", "binary")
                or view.get("text") != text or not 2 <= len(view["items"]) <= 14):
            continue
        boxes = [_box(item) for item in view["items"]]
        if not _same_line(boxes) or " ".join(b.token for b in boxes) != text:
            continue
        for i, (a, b) in enumerate(zip(boxes, boxes[1:])):
            overlap = b.right - a.left
            span = min(a.right - a.left, b.right - b.left)
            if not .18 * span <= overlap <= .65 * span:
                continue
            left = a.token.split()[-1]
            right = _NUMBER_END.split(b.token.split()[0])[0]
            if min(len(left), len(right)) < 3:
                continue
            for n in (1, 2):
                if left[-n:] != right[:n] or not overlap >= .5 * n * span / min(len(left), len(right)):
                    continue
                joined = left + right[n:]
                if not any(joined in w.token.split() and w.confidence >= .93 for w in whole):
                    continue
                tokens = [x.token for x in boxes]
                tokens[i:i+2] = [a.token + b.token[n:]]
                if _NUMBER_END.sub(" ", " ".join(tokens)) == proposal:
                    return proposal
    return None


def _one_extra_letter(a, b):
    # A merged line may contain one duplicated Arabic letter. Ignore spaces
    # only when comparing alternatives, never when returning the prediction.
    a, b = a.replace(" ", ""), b.replace(" ", "")
    if len(a) < 10 or len(a) != len(b) + 1 or a[0] != b[0] or a[-1] != b[-1]:
        return False
    i = next((i for i, c in enumerate(b) if a[i] != c), len(b))
    return _PLAIN.fullmatch(a[i]) is not None and a[i+1:] == b[i:]


def _whole_witness(results, text):
    if not _LINE.fullmatch(text):
        return None
    source = [r for r in results if r.get("text") == text and not r.get("error")]
    if len(source) != 1 or not 3 <= len(source[0]["items"]) <= 14:
        return None
    boxes = [_box(b) for b in source[0]["items"]]
    if (not _same_line(boxes) or min(b.confidence for b in boxes) >= .9
            or " ".join(b.token for b in boxes) != text):
        return None
    matches = set()
    for r in results:
        s = r.get("text", "")
        if (r.get("error") or not 1 <= len(r.get("items", ())) < len(boxes)
                or not max(.90, source[0]["confidence"] + .01) <= r["confidence"] <= 1
                or not _LINE.fullmatch(s) or not _one_extra_letter(text, s)):
            continue
        grouped = [_box(b) for b in r["items"]]
        if _same_line(grouped) and " ".join(b.token for b in grouped) == s:
            matches.add(s)
    return matches.pop() if len(matches) == 1 else None


def _review(results, text, cancelled, image):
    if not isinstance(text, str) or not text or len(text) > 90 or not results or cancelled():
        return text
    joined = _joined_variant(results, text)
    if joined is not None:
        return joined
    witness = _whole_witness(results, text)
    if witness:
        return _verified_views(image, text, cancelled, lambda line: line == witness)
    raw = results[0]
    if raw.get("label") != "raw" or raw.get("error") or not 2 <= len(raw["items"]) <= 14:
        return text
    if text != text.strip() or " ".join(raw["text"].split()) != " ".join(text.split()):
        return text
    boxes = [_box(item) for item in raw["items"]]
    if " ".join(b.token for b in boxes) != " ".join(text.split()):
        return text
    if boxes[-1].token in ("••", ".•"):
        return _orphan_dots(boxes, text, raw["text"])
    if not _LINE.fullmatch(text) or not _same_line(boxes):
        return text
    variants = {r["label"]: r for r in results[1:] if not r.get("error")}
    if any(v["text"] == text for v in variants.values()):
        return text
    seams = list(_seams(boxes))
    if len(seams) == 2 and seams[1] > seams[0] + 1 and len(boxes) >= 6:
        other = [variants.get(k) for k in ("enhanced", "binary")]
        if all(r and .9 <= r["confidence"] <= 1 for r in other):
            proposal = other[0]["text"]
            if (proposal == other[1]["text"] and _LINE.fullmatch(proposal)
                    and _double_seam(boxes, seams, proposal)):
                return proposal
        return text
    if len(seams) == 1 and len(boxes) >= 3:
        def allowed(s):
            return _single_seam(boxes, seams[0], s)
    elif (not seams and len(variants) >= 2
          and sum(b.confidence < .90 for b in boxes) == 1
          and all(b.confidence >= .85 for b in boxes)
          and any(b.confidence < .90 and len(b.token) >= 4 for b in boxes)
          and any(b.confidence >= .97 for b in boxes)
          and all(not re.search("[ء-غف-ي]", r["text"]) or
                  (.9 <= r["confidence"] <= 1 and _weak_word(boxes, r["text"]))
                  for r in variants.values())):
        def allowed(s):
            return (_weak_word(boxes, s) and all(
                not re.search("[ء-غف-ي]", r["text"]) or r["text"] == s for r in variants.values()))
    else:
        return text
    return _verified_views(image, text, cancelled, allowed)


def _verified_views(image, text, cancelled, allowed):
    if image is None or image.width > 900 or image.height > 200:
        return text
    from ocr import _rapid_word_text
    first = None
    for view in _views(image):
        if cancelled():
            return text
        answer = _rapid_word_text(view, cancelled, reuse_only=True)
        if not answer or cancelled() or not _LINE.fullmatch(answer) or not allowed(answer):
            return text
        if first is not None:
            return answer if answer == first else text
        first = answer
    return text


def inspect_real(results, text, cancelled, *, image=None):
    """Review raw page results without mutating boxes or starting another engine."""
    try:
        return _review(results, text, cancelled or (lambda: False), image)
    except (TypeError, AttributeError, KeyError, ValueError, IndexError, OSError, RuntimeError):
        return text
