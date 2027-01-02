"""Regression boundaries for the optional local Arabic post-read."""
from unittest.mock import Mock

from PIL import Image
import pytest

import arabic_word
import component_runtime
import ocr
import smart_ocr_indic as numeric
import smart_ocr_vowels as marks
import smart_ocr_word as words


def image():
    return Image.new('RGB', (135, 58), 'white')


def running():
    return False


@pytest.mark.parametrize('text', ['الرصيد ٠١', 'المبلغ ۵', 'أي 12', '١٢:٠٠'])
@pytest.mark.parametrize('rapid', [True, False])
def test_number_review_is_mutually_exclusive(text, rapid, monkeypatch):
    im = image()
    numeric_check = Mock(return_value=text)
    vowel_check, probe = Mock(), Mock()
    monkeypatch.setattr(numeric, 'inspect_field', numeric_check)
    monkeypatch.setattr(marks, 'inspect_vowels', vowel_check)
    monkeypatch.setattr(ocr, '_rapid_word_text', probe)
    assert ocr._review_arabic_line(im, text, running, rapid=rapid) == text
    assert numeric_check.call_count == int(rapid)
    vowel_check.assert_not_called()
    probe.assert_not_called()


@pytest.mark.parametrize('candidate,expected', [
    ('مَلَك', 'مَلَك'), ('ملك', ''), ('مَلك', ''), ('S 2', ''), (None, ''),
])
def test_missing_short_word_needs_full_witness_and_existing_worker(monkeypatch, candidate, expected):
    patch = image()
    monkeypatch.setattr(arabic_word, 'word_crop', lambda *a, **k: patch)
    monkeypatch.setattr(words, '_confirmed', lambda i, word, c: word)
    probe = Mock(return_value=candidate)
    monkeypatch.setattr(ocr, '_rapid_word_text', probe)
    assert ocr._review_arabic_line(image(), '', running, rapid=True) == expected
    probe.assert_called_once_with(patch, running, reuse_only=True)


@pytest.mark.parametrize('source', ['', 'S o', 'اكتب', 'كِتاب', 'مَلَك', '١', 'م'])
def test_unconfirmed_or_interrupted_does_not_change_source(monkeypatch, source):
    im = image()
    monkeypatch.setattr(arabic_word, 'word_crop', lambda *a, **k: im)
    monkeypatch.setattr(words, '_confirmed', lambda *a: None)
    probe = Mock(return_value='مَلِك')
    assert words.recover(im, source, probe, running) == source
    probe.reset_mock()
    assert words.recover(im, source, probe, lambda: True) == source
    probe.assert_not_called()


def test_no_local_session_does_not_start_an_engine(monkeypatch):
    monkeypatch.setattr(ocr, '_isolated_rapidocr_enabled', lambda: False)
    start = Mock()
    monkeypatch.setattr(ocr, '_get_rapidocr_engine', start)
    assert ocr._rapid_word_text(image(), running, reuse_only=True) is None
    start.assert_not_called()


def test_no_engine_download_or_word_retry_in_legacy_adapter(monkeypatch):
    monkeypatch.setattr(ocr, '_isolated_rapidocr_enabled', lambda: True)
    monkeypatch.setattr(component_runtime, 'managed_runtime', lambda *a: {})
    monkeypatch.setattr(ocr, '_rapidocr_local_root', lambda: 'qa')
    request = Mock(return_value={'results': [{'word_mode': True, 'text': 'مَلَك'}]})
    monkeypatch.setattr(ocr, '_call_native_ocr_worker', request)
    assert ocr._rapid_word_text(image(), running, reuse_only=True) == 'مَلَك'
    assert request.call_args.args[0]['allow_download'] is False
    assert request.call_args.kwargs['reuse_only'] is True
    monkeypatch.setattr(component_runtime, 'managed_runtime', lambda *a: {'version': 1})
    monkeypatch.setattr(component_runtime, 'source_ocr_adapter_command', lambda *a: None)
    assert ocr._rapid_word_text(image(), running, reuse_only=True) is None
    assert request.call_count == 1


@pytest.mark.parametrize('rapid', [False, True])
@pytest.mark.parametrize('cancel', [False, True])
def test_default_engine_runs_before_review_and_cancellation_suppresses_result(monkeypatch, rapid, cancel):
    monkeypatch.setattr(ocr, '_SMART_OCR', True)
    im = image()
    order = []
    results = []
    def base(*args, **kwargs):
        order.append('selected')
        return ('', 'too_short') if rapid else 'ملك'
    if rapid:
        w = ocr.RapidOCRWorker([('raw', im)], 'primary', 'qa')
        w.language_code = 'ar'
        monkeypatch.setattr(ocr, '_recognize_rapidocr_variants', base)
    else:
        w = ocr.TesseractOCRWorker([('raw', im)], 'ar', 'cmd', 'primary', 'qa')
        monkeypatch.setattr(ocr, '_recognize_tesseract_variants_with_cmd', base)
    def review(original, text, cancelled, **kw):
        assert original is im and kw['rapid'] is rapid
        order.append('review')
        if cancel:
            w.cancel()
        return 'مَلِك'
    monkeypatch.setattr(ocr, '_review_arabic_line', review)
    w.smart_image = im
    w.result_ready.connect(results.append)
    w.run()
    assert order == ['selected', 'review']
    assert results == ([] if cancel else ['مَلِك'])
    assert w.smart_image is None
    assert getattr(w, '_numeric_crop' if rapid else '_vowel_crop') is None
    if not cancel:
        assert w.failure_reason is None


@pytest.mark.parametrize('reason', ['rapidocr_error', 'rapidocr_unavailable'])
def test_engine_failure_does_not_probe_a_session(monkeypatch, reason):
    monkeypatch.setattr(ocr, '_SMART_OCR', True)
    im = image()
    w = ocr.RapidOCRWorker([('raw', im)], 'primary', 'qa')
    w.language_code, w.smart_image = 'ar', im
    monkeypatch.setattr(ocr, '_recognize_rapidocr_variants', lambda *a, **k: ('', reason))
    check = Mock(return_value='unexpected')
    monkeypatch.setattr(ocr, '_review_arabic_line', check)
    w.run()
    check.assert_not_called()
    assert w.failure_reason == reason
    assert w._numeric_crop is None
