"""Verify the entry gates, fallback and scheduling without starting a native worker."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import game_mode as live
import ocr
import smart_ocr_real


def test_additional_counter_does_not_consume_primary_change(monkeypatch):
    # A -> B below threshold, B -> C below threshold, A -> C visible.
    monkeypatch.setattr(live, "_smart_live_enabled", lambda: True)
    monkeypatch.setattr(live, "game_frame_fingerprint", lambda f: f.value)
    monkeypatch.setattr(live, "_region_change",
                        lambda a, b: live._FRAME_CHANGED if abs(a - b) >= 2 else live._FRAME_SAME)
    monkeypatch.setattr(live, "_local_caption_sample", lambda f: f.value)
    monkeypatch.setattr(live, "_local_edit", lambda a, b, **kw: b == 11)
    owner = SimpleNamespace(
        config={"translator_engine": "HyMT", "ocr_engine": "RapidOCR"},
        _last_frame=10, _caption_sample=10, _pending_detail=None,
        _unchanged_ticks=3, _empty_ocr_frames=0, interval_ms=450, _last_source_text="score 11",
        _set_status=Mock(), _prepare_windows_background=Mock(return_value=True),
        card=SimpleNamespace(isHidden=lambda: True), _start_ocr=Mock(),
    )
    def tick(n):
        live.GameTranslationOverlay._process_frame(owner, SimpleNamespace(value=n, isNull=lambda: False))
    tick(11)
    assert owner._last_frame == 10 and owner._caption_sample == 11
    assert owner._unchanged_ticks == 4 and owner._start_ocr.call_count == 1
    tick(11)
    assert owner._start_ocr.call_count == 1
    tick(12)
    assert owner._last_frame == 12 and owner._unchanged_ticks == 0
    assert owner._start_ocr.call_count == 2
    owner._last_frame = 10
    owner._unchanged_ticks = 21
    tick(11)
    assert owner._last_frame == 11 and owner._unchanged_ticks == 0
    assert owner._start_ocr.call_count == 3


@pytest.mark.parametrize("context,lang,join,gate,smart,should_review", [
    ("primary", "ar", True, True, True, True),
    ("primary", "ar", True, True, False, False),
    ("primary", "ar", True, False, True, False),
    ("primary", "ar", False, True, True, False),
    ("primary", "fa", True, True, True, False),
    ("game-continuous", "ar", True, True, True, False),
])
def test_local_box_review_needs_explicit_intent(monkeypatch, context, lang, join, gate, smart, should_review):
    monkeypatch.setattr(ocr, "_SMART_OCR", smart)
    monkeypatch.setattr(ocr, "_rapidocr_local_root", lambda: ".")
    results = []
    raw = object()
    monkeypatch.setattr(ocr, "_call_native_ocr_worker", lambda *a, **k: {"results": results})
    selected = SimpleNamespace(text="لعبة ١٢ ••")
    monkeypatch.setattr(ocr, "_select_best_auto_ocr_candidate", lambda *a, **k: (selected, ""))
    def active():
        return False

    def recognize():
        return ocr._recognize_with_native_ocr_worker(
            "rapidocr", [("raw", raw)], context, "test",
            language_code=lang, join_paragraphs=join, cancel_check=active, review_boxes=gate,
        )
    probe = Mock(return_value="لعبة ١٢")
    monkeypatch.setattr(smart_ocr_real, "inspect_real", probe)
    assert recognize() == ("لعبة ١٢" if should_review else selected.text, "")
    if should_review:
        probe.assert_called_once_with(results, selected.text, active, image=raw)
        probe.return_value = "لعبة ٢١"
        assert recognize() == (selected.text, "")
        probe.side_effect = ValueError()
        assert recognize() == (selected.text, "")
    else:
        probe.assert_not_called()
