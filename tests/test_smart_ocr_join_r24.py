from unittest.mock import Mock

import pytest

import smart_ocr_real as real


def reading(label, parts, confidence=.98):
    return dict(label=label, text=" ".join(token for token, *_ in parts), confidence=confidence,
                items=[([(a, 0), (b, 0), (b, 28), (a, 28)], token, score)
                       for token, a, b, score in parts])


def run(*results):
    return real.inspect_real(results, results[1]['text'], lambda: False)


@pytest.mark.parametrize('digits', ('1', '١', '٠١', '09', '۴'))
def test_equal_digit_run_may_gain_only_a_supported_boundary(digits):
    full = reading("raw", [('مرحلة', 22, 126, .97), (digits, 0, 27, .98)])
    split = reading("enhanced", [('مرح', 47, 126, .94), ('حلة' + digits, 0, 72, .87)])
    out = run(full, split)
    if digits == '۴':
        assert out == split['text']
    else:
        assert out == full['text']
    for other in (digits + '1', '2', '٢', '۰۰', '٠٢', '٠١.٠', '1/2', '-1', '+1'):
        alt = reading("raw", [('مرحلة', 22, 126, .98), (other, 0, 27, .99)])
        assert run(alt, split) == split['text']


@pytest.mark.parametrize("a,confidence,want", [(141, .98, False), (107, .98, True),
                                              (107, .92, False), (5, .99, False)])
def test_two_letter_overlap_requires_visual_support(a, confidence, want):
    full = reading('raw', [('الكتابة', 60, 270, confidence), ('هنا', 0, 57, .95)])
    cut = reading('binary', [('الكتا', a, 270, .91), ('تابة', 60, 143, .94), ('هنا', 0, 57, .99)])
    assert run(full, cut) == (full['text'] if want else cut['text'])
    assert real.inspect_real([full, cut], cut['text'], lambda: True) == cut['text']


def test_preserve_marked_words():
    full = reading('raw', [('الكتابة', 60, 270, .96), ('هنا', 0, 57, .95)])
    cut = reading('binary', [('الكتَا', 107, 270, .91), ('تابة', 60, 143, .94), ('هنا', 0, 57, .99)])
    assert run(full, cut) == cut['text']


def test_fewer_boxes_are_not_enough(monkeypatch):
    import ocr
    source = reading('raw', [('موسوعة', 200, 300, .99), ('الككتابة', 100, 198, .84), ('العربية', 0, 90, .95)], .91)
    other = reading('enhanced', [('موسوعة الكتابة العربية', 0, 300, .98)])
    monkeypatch.setattr(real, '_views', lambda image: [1, 2])
    image = Mock(width=350, height=60)
    for answers, expect in [([other['text'], other['text']], other['text']),
                            ([other['text'], source['text']], source['text']),
                            (['موسوعة الكتابة', 'موسوعة الكتابة'], source['text'])]:
        read = Mock(side_effect=answers)
        monkeypatch.setattr(ocr, '_rapid_word_text', read)
        assert real.inspect_real([source, other], source['text'], lambda: False, image=image) == expect
        assert all(c.kwargs.get('reuse_only') for c in read.call_args_list)
