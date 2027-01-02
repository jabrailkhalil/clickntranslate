"""Test a competing reading against the normal page path.
Never substitute a letter on the basis of heuristics. Require confirmation.
"""

import unicodedata as ud
from PIL import ImageOps

LATIN = frozenset(("es", "pt", "fr", "tr", "de", "it", "pl", "vi"))


def plain(image):
    """Retain faint strokes lost by contrast stretching."""
    gray = image.convert("L")
    edges = gray.crop((0, 0, gray.width, 1)).histogram()
    return ImageOps.invert(gray) if sum(edges[:128]) * 2 > gray.width else gray


def key(text):
    return ud.normalize("NFC", " ".join(text.split()))


def adds_one_mark(original, alternative):
    if len(original) != len(alternative):
        return False
    changes = [(a, b) for a, b in zip(original, alternative) if a != b]
    if len(changes) != 1:
        return False
    old, new = changes[0]
    # Only recover a missing mark on a formerly bare letter. Don't replace
    # a mark, pile marks on each other or swap letters.
    seq = ud.normalize("NFD", new)
    return old.isalpha() and len(seq) == 2 and seq[0] == old and bool(ud.combining(seq[1]))


def confirm(worker, code, main, scores, rivals):
    # The regular area path can confirm any competing literal transcription.
    if not worker or not main or not scores:
        return main
    floor = min(scores)
    avg = sum(scores) / len(scores)
    if code in ("ja", "zh") and floor < 50 and main.startswith(("-", "−", "―")):
        return None
    if code in ("ja", "zh") and floor >= 75:
        # Keep a high-confidence primary result unless another preparation
        # reproduces that result with weak local support.
        support = [
            min((float(v) for v, t in zip(page["conf"], page["text"]) if t.strip()), default=100)
            for page in rivals
            if key(page.get("line_text", "")) == key(main)
        ]
        if min(support, default=100) >= 50:
            return main
    options = []
    for page in rivals:
        alt = key(page.get("line_text", ""))
        values = [float(v) for v, t in zip(page["conf"], page["text"]) if t.strip()]
        if not values or not alt or alt == key(main) or not all(0 <= v <= 100 for v in values):
            continue
        low = min(values)
        mean = sum(values) / len(values)
        if code in LATIN:
            if mean < 85 or low < 60 or not adds_one_mark(key(main), alt):
                continue
        elif code in ("ar", "fa"):
            if low < 60 or mean < avg - 5:
                continue
        elif code in ("ja", "zh"):
            if low < 25 or (floor >= 20 and (low < floor - 5 or mean < avg - 5)):
                continue
        else:
            continue
        options.append(alt)
    if not options:
        return main
    worker.line_dispute = (main, tuple(options))
    return None


def adjudicate(dispute, page):
    """Keep the original accepted reading unless the normal area path confirms its rival."""
    original, rivals = dispute
    return page if key(page) in rivals else original
