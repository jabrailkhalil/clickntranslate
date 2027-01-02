"""Arabic full-reading guard, with no OCR or UI dependencies."""
import pytest

from smart_ocr_arabic import guard_arabic


@pytest.mark.parametrize('full, proposed', [
    ('05 مبتدئ', '5 مبتدى'),
    ('05 مبتدئ', 'مبتدئ'),
    ('رقم ٠٥', 'رقم ٥'),
    ('رقم ۰۵', 'رقم 05'),
    ('موعد ٠٥:٤١', 'موعد ٥:٤١'),
    ('قيمة ١٬٠٠٠٫٥٠', 'قيمة ١٠٠٠٫٥٠'),
    ('قيمة − ٥', 'قيمة + ٥'),
    ('قيمة ٥ ٪', 'قيمة ٥ %'),
    ('من ٣ حتى ٤', 'من ٤ حتى ٣'),
    ('درجة ٥ من عشرة', 'درجة من ٥ عشرة'),
    ('رقم 05', 'رمز 05'),
    ('عند الباب', 'عند 5'),
    ('ملك البيت', 'مَلَك البيت'),
    ('مَلَك البيت', 'ملك البيت'),
    ('ه\u0670ذا البيت', 'هذا البيت'),
    ('هل أكل', 'هل اكل'),
    ('هل ا\u0654كل', 'هل اكل'),
    ('من\u200f هنا', 'من هنا'),
    ('من هنا', 'من\u061c هنا'),
    ('من هنا', 'من\nهنا'),
    ('من هنا', 'هنا من'),
    ('من هنا', ''),
    ('', 'من هنا'),
    ('بيت', 'بنت'),
    ('من هنا', 'من هناك غدا'),
    ('من هنا', 'من  هنا'),
    ('من  هنا', 'من و هنا'),
    ('من هنا', 'من هناكما'),
    ('من البيت', 'من الحقل'),
    ('قفل الباب', 'قلب الباب'),
    ('قريب جدا', 'بعيد جدا'),
    ('لا توجد بيانات كافية', 'ل توجد بيانات كافية'),
    ('من هنا', 'من '),
    ('من هنا', 'من here'),
])
def test_even_agreement_never_overrides_protected_readings(full, proposed):
    assert guard_arabic(full, proposed, confirmation=proposed) == full


def test_proposals_cannot_override_the_full_reader_on_their_own():
    full = 'ل توجد بيانات كافية'
    candidate = 'لا توجد بيانات كافية'
    for other in ('', full, 'لا توجد معلومات كافية'):
        assert guard_arabic(full, candidate, confirmation=other) == full
    assert guard_arabic(full, candidate, confirmation=candidate) == candidate
