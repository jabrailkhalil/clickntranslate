"""Regression tests for scoring rendered Arabic without rewriting the candidate."""
import pytest
from PIL import Image

import ocr
from ocr_line_marks import ranking_view


@pytest.mark.parametrize(
    'text',
    ['plain', 'فارسی', 'لا ١٢', 'مَ', 'مَّ', 'كُُتُُب', 'َ ُ', 'AَBُ', '١َ٢ُ', 'سَ ل', 'مَِرُ', 'عملٌ'],
)
def test_noise_and_single_site_are_not_erased(text):
    assert ranking_view(text) == text


@pytest.mark.parametrize('word', ['مَلَكٌ', 'مَلِكٌ', 'مَلَّك', 'مَلَّك'])
def test_scoring_never_merges_different_words(word, monkeypatch):
    monkeypatch.setattr(ocr, '_BAND_READER', True)
    assert ranking_view(word) == 'ملك'
    saved = ocr._RANK_ATTACHED_MARKS.set(True)
    try:
        assert ocr._score_recognized_text(word) == ocr._score_recognized_text('ملك')
        result = ocr._make_auto_ocr_candidate(word, 'rapidocr', language_code='ar', confidence=0.93)
        assert not result.reject_reason
        assert result.text == word
        assert ocr._normalized_auto_candidate_text('مَلَكٌ') != ocr._normalized_auto_candidate_text('مَلِكٌ')
        assert ocr._language_script_group('fa') == 'arabic'
        assert ocr._script_match_score('فارسی', 'fa') > 0
        assert ocr._auto_ocr_rejection_reason('سََََ', 99) == 'too_noisy'
    finally:
        ocr._RANK_ATTACHED_MARKS.reset(saved)
    assert ocr._score_recognized_text(word) < ocr._score_recognized_text('ملك')


@pytest.mark.parametrize('engine', ['tesseract', 'rapidocr'])
@pytest.mark.parametrize(
    'lang,band,join,enabled,changed',
    [('ar', True, True, True, True), ('fa', True, True, True, True),
     ('ar', False, True, True, False), ('ar', True, False, True, False),
     ('ar', True, True, False, False), ('en', True, True, True, False)],
)
def test_mark_scope_does_not_leak_on_worker_error(monkeypatch, engine, lang, band, join, enabled, changed):
    monkeypatch.setattr(ocr, '_BAND_READER', enabled)
    monkeypatch.setattr(ocr, '_try_band', lambda *args: None)
    monkeypatch.setattr(ocr, '_log_ocr_exception', lambda *a, **k: None)
    state = []

    def fail(*args, **kwargs):
        state.append(ocr._RANK_ATTACHED_MARKS.get())
        raise RuntimeError('deliberate test error')

    pixels = Image.new('RGB', (110, 30))
    pixels.putpixel((15, 11), (60, 170, 70))
    variants = [('raw', pixels)]
    if engine == 'tesseract':
        worker = ocr.TesseractOCRWorker(variants, lang, 'testing', 'area', 'demo')
        monkeypatch.setattr(ocr, '_recognize_tesseract_variants_with_cmd', fail)
    else:
        worker = ocr.RapidOCRWorker(variants, 'area', 'demo')
        worker.language_code = lang
        monkeypatch.setattr(ocr, '_recognize_rapidocr_variants', fail)
    worker.band_image = pixels if band else None
    worker.join_paragraphs = join
    assert not ocr._RANK_ATTACHED_MARKS.get()
    worker.run()
    assert state == [changed]
    assert not ocr._RANK_ATTACHED_MARKS.get()
