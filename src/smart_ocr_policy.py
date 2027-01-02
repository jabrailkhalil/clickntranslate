"""R21. Static selection and conservative live retry share the same locked scorer."""

from smart_ocr import RAPID, _numbers, decide


def _live_retry(other, first):
    # A changed counter must not wait. A layout veto on the first reading
    # cannot be overturned by a second transcription either.
    from smart_ocr_live import needs_full_read
    return not _numbers(first.text) and not needs_full_read(first.text, first.text)


def choose(base, language, read, *, live=False, cancelled=lambda: False):
    return decide(base, language, read, preferred=RAPID if live else None,
                  cancelled=cancelled, can_retry=_live_retry if live else None)
