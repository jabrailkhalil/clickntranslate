"""Arabic vowel marks in candidate ranking only. Do not edit the OCR result."""
import re

_ATTACHED = re.compile(
    r"(?<=[\u0621-\u063a\u0641-\u064a\u0671\u0679-\u06d3])"
    r"(?:\u0651[\u064b-\u0650\u0670]?|[\u064b-\u0650]\u0651?|\u0652|\u0670)"
    r"(?![\u064b-\u0652\u0670])"
)


def ranking_view(text):
    """Require two distinct marked letters before relaxing the noise penalty."""
    plain, sites = _ATTACHED.subn("", text)
    return plain if sites >= 2 else text
