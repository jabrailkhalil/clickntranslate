"""Synthetic Arabic box geometry, with no files, models or network."""
from copy import deepcopy
from unittest.mock import Mock

from PIL import Image
import pytest

import ocr
from smart_ocr_real import inspect_real


def box(left, token, score=.98, *, top=10, w=40, h=40):
    return [
        [(left, top), (left + w, top), (left + w, top + h), (left, top + h)],
        token, score,
    ]


def page(*items):
    text = " ".join(i[1] for i in items)
    return [{"label": "raw", "text": text, "items": list(items)}], text


def alt(label, text, confidence=.95):
    return {"label": label, "text": text, "confidence": confidence}


@pytest.fixture
def raster():
    image = Image.new("RGB", (380, 65), "white")
    image.paste("black", (20, 15, 350, 45))
    return image


@pytest.fixture
def probe(monkeypatch):
    stub = Mock()
    monkeypatch.setattr(ocr, "_rapid_word_text", stub)
    return stub


def joined():
    return page(box(165, "عرض"), box(100, "المك"), box(70, "كتبة"))


def test_overlapping_rtl_fragments_require_two_matching_full_reads(raster, probe):
    results, text = joined()
    untouched = deepcopy(results)
    probe.return_value = "عرض المكتبة"
    assert inspect_real(results, text, None, image=raster) == "عرض المكتبة"
    assert untouched == results
    assert probe.call_count == 2
    assert all(c.kwargs == {"reuse_only": True} for c in probe.call_args_list)
    assert len({c.args[0].size for c in probe.call_args_list}) == 2


@pytest.mark.parametrize("second", [
    "عرض المك تبة", "عرض المكتبة ١", "المكتبة عرض", "عرض المكتبة؟", None, "",
])
def test_one_correct_read_is_insufficient(second, raster, probe):
    results, text = joined()
    probe.side_effect = ["عرض المكتبة", second]
    assert inspect_real(results, text, None, image=raster) == text
    assert probe.call_count == 2


@pytest.mark.parametrize("answer", [
    "عرض المكتب", "عُرض المكتبة", "عرض المكتبة٢", "عرض مكتبة", "عرض", "", None,
    RuntimeError("no active model"),
])
def test_no_arbitrary_substitution_or_retry(answer, raster, probe):
    results, text = joined()
    probe.side_effect = [answer]
    assert inspect_real(results, text, None, image=raster) == text
    probe.assert_called_once()


@pytest.mark.parametrize("word", [
    "١", "0", "۳", "عَرْض", "عـرض", "عرض!", "View", "عرض\tكل", "عرض\u200d",
])
def test_digit_mark_and_mixed_text_never_reclassified(word, raster, probe):
    results, text = page(box(165, word), box(100, "المك"), box(70, "كتبة"))
    assert inspect_real(results, text, None, image=raster) == text
    probe.assert_not_called()


def test_never_rejoin_adjacent_nonoverlapping_real_words(raster, probe):
    results, text = page(box(165, "كل"), box(100, "كتاب"), box(55, "بسيط"))
    assert inspect_real(results, text, None, image=raster) == text
    results, text = page(box(165, "كل"), box(100, "كتاب"), box(70, "بسيط", top=80))
    assert inspect_real(results, text, None, image=raster) == text
    probe.assert_not_called()


@pytest.mark.parametrize("case", ["nan", "empty", "wrong", "consensus", "selected", "no_ink", "wide"])
def test_uncertain_input_is_a_noop(case, raster, probe):
    results, text = joined()
    if case == "nan":
        results[0]["items"][0][2] = float("nan")
    elif case == "empty":
        results[0]["items"][0][0] = []
    elif case == "wrong":
        results[0]["label"] = "enhanced"
    elif case == "consensus":
        results.append(alt("enhanced", text))
    elif case == "selected":
        text = "عرض المكتبة"
    elif case == "no_ink":
        raster = Image.new("RGB", (300, 100), "white")
    else:
        raster = raster.resize((1600, 100))
    assert inspect_real(results, text, None, image=raster) == text
    probe.assert_not_called()


def test_cancel_in_review(raster, probe):
    results, text = joined()
    assert inspect_real(results, text, lambda: True, image=raster) == text
    probe.assert_not_called()
    probe.return_value = "عرض المكتبة"
    assert inspect_real(results, text, lambda: probe.called, image=raster) == text
    probe.assert_called_once()


@pytest.mark.parametrize("suffix", ["••", ".•"])
def test_tiny_second_detection_under_yeh_preserves_all_digits_and_marks(suffix, probe):
    body = "٠٤٫٢۵ 15 فِي"
    items = [box(160, "٠٤٫٢۵"), box(100, "15"), box(40, "فِي"), box(52, suffix, top=46, w=12, h=7)]
    raw = {"label": "raw", "items": items, "text": body + "\n" + suffix}
    assert inspect_real([raw], body + "\n\n" + suffix, None) == body
    raw["text"] = body + " " + suffix
    assert inspect_real([raw], raw["text"], None) == raw["text"]
    raw["text"] = body + "\n" + suffix
    items[-1] = box(52, suffix, top=54, w=12, h=7)
    assert inspect_real([raw], raw["text"], None) == raw["text"]
    probe.assert_not_called()


def test_two_seams_require_distinct_high_confidence_variants(probe):
    results, text = page(box(320, "اقرأ"), box(270, "من"), box(220, "المك"), box(190, "كتبة"),
                         box(130, "والمد"), box(100, "درسة"))
    both = "اقرأ من المكتبة والمدرسة"
    results.append(alt("binary", both))
    for other in (alt("binary", both), alt("enhanced", both, .77),
                  alt("enhanced", "اقرأ من المكتبة والمدارس")):
        assert inspect_real(results + [other], text, None) == text
    assert inspect_real(results + [alt("enhanced", both)], text, None) == both
    probe.assert_not_called()


def test_low_confidence_edit_is_internal_and_preserves_anchors(raster, probe):
    results, text = page(box(180, "عرض"), box(100, "الكتلب", .88))
    results.extend([alt("enhanced", "C", .51), alt("binary", "OC", .57)])
    for proposed in ("عرض الكتلة", "عرض الكتابة", "عرب الكتاب", "عرض الكتأب"):
        probe.return_value = proposed
        assert inspect_real(results, text, None, image=raster) == text
    probe.return_value = "عرض الكتاب"
    assert inspect_real(results, text, None, image=raster) == "عرض الكتاب"
    results[1] = alt("enhanced", "عرض الكتلة")
    probe.reset_mock()
    assert inspect_real(results, text, None, image=raster) == text
    probe.assert_not_called()
