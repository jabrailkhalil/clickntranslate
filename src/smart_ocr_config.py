"""Process-wide preference shared by the GUI and local OCR workers.

Only standalone source benchmarks have no loaded application profile. Their
legacy switches cannot override the user's choice, including the default off.
"""

_preference = None


def set_preference(value):
    global _preference
    _preference = value is True


def enabled(standalone=False):
    selected = _preference
    return standalone is True if selected is None else selected
