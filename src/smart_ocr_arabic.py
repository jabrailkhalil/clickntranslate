"""Veto unsafe replacements of a full Arabic OCR reading.

The caller supplies a complete candidate already selected on independent
evidence. This guard never runs OCR, infers a missing digit or splices text.
"""
import unicodedata


def _plain_words(text):
    # Decompose for inspection only. A hamza in a precomposed letter and
    # marks with canonical combining class zero must also be protected.
    for ch in unicodedata.normalize('NFD', text):
        if ch == ' ':
            continue
        if (unicodedata.category(ch) != 'Lo' or
                not unicodedata.name(ch, '').startswith('ARABIC LETTER ')):
            return False
    return bool(text.strip())


def guard_arabic(full_text: str, candidate: str, *, confirmation: str) -> str:
    """Keep the full reading when either proposed reading loses protected text.

    Compare entire lines in logical order. A match of just the digit runs
    cannot detect a sign separated by a space or a value moved to a new label.
    For plain prose require two recognizers to agree verbatim on one omitted
    letter. Keep every existing character in the same order and require an
    unchanged word for context. Handle empty reads separately.
    """
    if candidate != confirmation or full_text == candidate:
        return full_text
    if not _plain_words(full_text) or not _plain_words(candidate):
        return full_text
    words = len(full_text.split())
    if words < 2 or len(candidate.split()) != words or len(candidate) != len(full_text) + 1:
        return full_text
    offset = next((i for i, ch in enumerate(full_text) if ch != candidate[i]), len(full_text))
    if candidate[offset] == ' ' or full_text[offset:] != candidate[offset + 1:]:
        return full_text
    return candidate
