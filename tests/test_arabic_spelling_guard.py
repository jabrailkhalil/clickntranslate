"""An alternative view may repair a mark without silently changing the letter under it."""
import pytest

from arabic_screen import preserve_spelling


@pytest.mark.parametrize("old, proposed", [
    ("أصوات واجة المستخدم", "اصوات واجة المستخدم"),
    ("آثار", "اثار"),
    ("إغلاق", "اغلاق"),
    ("يؤثر", "يوثّر"),
    ("ماء بئر", "ماء بير"),
    ("تجنب", "تجتّب"),
    ("ثَمر", "تمر"),
    ("حَقل", "خُقل"),
])
def test_keep_distinct_spelling(old, proposed):
    assert preserve_spelling(old, proposed) == old


@pytest.mark.parametrize("old, proposed", [
    ("", "اقرأ"),
    ("مجددا", "مجددًا"),
    ("تجنب", "تجنّب"),
    ("تحت", "تخت"),
    ("تحت", "نحتُ"),
    ("سلاح", "صلاح"),
])
def test_allow_supported_corrections(old, proposed):
    assert preserve_spelling(old, proposed) == proposed
