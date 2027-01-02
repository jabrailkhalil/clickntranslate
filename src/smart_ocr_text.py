"""Shared conversion of the OCR worker's TSV columns for a single horizontal line."""
import math


def line_from_tsv(data, language):
    parts = []
    scores = []
    for part, raw in zip(data.get('text', ()), data.get('conf', ())):
        word = str(part or '').strip()
        if not word:
            continue
        parts.append(word)
        try:
            value = float(raw)
        except (ValueError, TypeError):
            value = 0.0
        scores.append(value if math.isfinite(value) and 0 <= value <= 100 else 0.0)
    if not parts:
        return '', 0.0
    separator = '' if language in ('zh', 'ja') else ' '
    return separator.join(parts), sum(scores) / (100 * len(scores))
