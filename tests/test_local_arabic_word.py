"""Only synthetic crops and isolated engines. No clipboard or screen access."""
import sys
from unittest.mock import Mock, patch

import pytest
from PIL import Image, ImageDraw
from PyQt5 import QtWidgets

import arabic_pixel_check as pixels
import arabic_word as local
import ocr


@pytest.fixture(scope="module")
def application():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def sample():
    image = Image.new("RGBA", (156, 80), "white")
    ImageDraw.Draw(image).rectangle((48, 25, 106, 52), fill="black")
    return image


@pytest.mark.parametrize('rapid', [False, True])
def test_word_crop_keeps_the_original_and_ignores_risky_edges(rapid):
    x = sample()
    raw = x.tobytes()
    crop = local.word_crop(x, rapid=rapid)
    assert x.tobytes() == raw
    assert crop.mode == ('RGB' if rapid else 'L')
    assert crop.size == ((94, 34) if rapid else (67, 36))
    x.putpixel((0, 0), (255, 255, 255, 254))
    assert local.word_crop(x, rapid=rapid) is None
    x = sample()
    x.putpixel((1, 25), (0, 0, 0, 255))
    assert local.word_crop(x, rapid=rapid) is None
    for size in [(10, 9), (801, 31), (49, 221), (70, 61)]:
        assert local.word_crop(Image.new('RGB', size, 'white'), rapid=rapid) is None


@pytest.mark.skipif(sys.platform != 'win32', reason='Requires the Windows GDI renderer')
def test_real_opaque_capture_with_native_arabic_marks(application):
    from gdi_surface import Surface
    after = 'بِالشُّرْبِ'
    before = 'بِالشَّرْبِ'
    with Surface((33,)*3, (244,)*3, 4) as buf:
        rendered = buf.draw(after, 'Tahoma', 28)
        if rendered is None:
            pytest.skip('Test font unavailable')
        x = rendered.crop((80, 6, 432, 122)).convert('RGBA')
    assert pixels.verified_word(x, before) == after
    assert pixels.confirmed_word(x, before) == after
    assert pixels.confirmed_word(x, after) == after
    assert pixels.confirmed_word(x, 'قلم') is None
    assert pixels.confirmed_word(x, before, lambda: True) is None
    x.putpixel((5, 5), (33, 33, 33, 220))
    assert pixels.confirmed_word(x, after) is None
    assert pixels.verified_word(x, before) == before


def test_abstain_on_ambiguous_input(application):
    x = sample()
    for bad in ['', 'ك', 'عين زرقاء', '1سنة', 'برْْد', 'مرحبا!', 'رسالة\n', 'أ'*11]:
        assert pixels.confirmed_word(x, bad) is None
    assert pixels._accept('علَم', 'علم', 'علم', None) is None


@pytest.mark.parametrize('language,source,decision,fail', [
    ('ar', True, 'نَحْوَهُ', False), ('ar', True, None, False), ('ar', True, None, True),
    ('ar', False, None, False), ('en', True, None, False),
])
@pytest.mark.parametrize('engine', ['tesseract', 'rapidocr'])
def test_workers_short_circuit_only_with_evidence(application, monkeypatch, language, source, decision, fail, engine):
    x = sample()
    variants = [('raw', x.convert('L'))]
    candidate = Mock(return_value='نَحْوُهُ')
    verifier = Mock(return_value=decision, side_effect=ValueError if fail else None)
    if engine == 'tesseract':
        worker = ocr.TesseractOCRWorker(variants, language, 'unused', 'primary', 2)
        fallback = Mock(return_value='original')
        monkeypatch.setattr(ocr, '_configure_installed_tesseract_data', lambda *args: 'data')
        monkeypatch.setattr(ocr, '_run_tesseract_ocr_image_with_cmd', candidate)
        monkeypatch.setattr(ocr, '_recognize_tesseract_variants_with_cmd', fallback)
    else:
        worker = ocr.RapidOCRWorker(variants, 'primary', 2)
        worker.language_code = language
        fallback = Mock(return_value=('original', ''))
        monkeypatch.setattr(ocr, '_rapid_word_text', candidate)
        monkeypatch.setattr(ocr, '_recognize_rapidocr_variants', fallback)
    if source:
        worker.word_image = x
    monkeypatch.setattr(pixels, 'confirmed_word', verifier)
    received = []
    worker.result_ready.connect(received.append)
    worker.run()
    assert received == [decision or 'original']
    assert bool(fallback.call_count) == (decision is None)
    assert candidate.call_count == verifier.call_count == int(source and language == 'ar')
    if verifier.called:
        assert verifier.call_args.args[0] is x
        if engine == 'tesseract':
            assert candidate.call_args.kwargs['single_word'] is True
    assert getattr(worker, 'word_image', None) is None


def test_cancel_after_hypothesis_suppresses_reply_and_fallback(application):
    worker = ocr.RapidOCRWorker([('raw', sample())], 'primary', 17)
    worker.language_code = 'ar'
    worker.word_image = sample()
    received = []
    worker.result_ready.connect(received.append)
    with patch.object(ocr, '_rapid_word_text', side_effect=lambda *a: worker.cancel() or 'نَحْوُهُ'), \
         patch.object(ocr, '_recognize_rapidocr_variants') as fallback, \
         patch.object(pixels, 'confirmed_word') as verify:
        worker.run()
    verify.assert_not_called()
    fallback.assert_not_called()
    assert not received


def test_recognizer_configuration_is_local_to_this_call(monkeypatch):
    class Engine:
        use_cls = use_det = True

        def _load_rec_model(self):
            self.loaded = True

        def __call__(self, patch):
            assert not self.use_cls and not self.use_det and self.loaded
            return []
    engine = Engine()
    with patch('ocr_text_layout.parse_rapidocr_output', return_value=[]) as parse:
        assert local.rapid_word_items(engine, sample()) == []
        assert parse.call_args.kwargs['engine'] is not engine
    assert engine.use_cls and engine.use_det


def test_worker_response_requires_positive_ack(monkeypatch):
    monkeypatch.setattr(ocr, '_native_ocr_worker_enabled', lambda: True)
    monkeypatch.setattr(ocr, '_rapidocr_local_root', lambda: 'root')
    sent = []
    result = dict(text='نَحْوَهُ')
    def send(payload, **kw):
        sent.append(payload)
        return {'results': [result]}
    with patch('component_runtime.managed_runtime', return_value=None), patch.object(ocr, '_call_native_ocr_worker', send):
        assert ocr._rapid_word_text(sample(), lambda: False) is None
        result['word_mode'] = True
        assert ocr._rapid_word_text(sample(), lambda: False) == result['text']
        assert all(r['allow_download'] is False and r['language_code'] == 'ar' for r in sent)


def test_native_adapter_dispatches_only_an_explicit_arabic_word(tmp_path, monkeypatch):
    import ocr_worker
    path = tmp_path / 's.png'
    sample().save(path)
    engine = Mock(return_value=[])
    monkeypatch.setattr(ocr_worker, '_rapidocr_engine', lambda request: engine)
    obj = dict(language_code='ar', arabic_word=True, images=[dict(path=str(path), label='word')])
    with patch.object(local, 'rapid_word_items', return_value=[]) as probe, \
         patch.object(ocr_worker, '_parse_rapidocr_output', return_value=[]):
        assert ocr_worker._recognize_rapidocr(obj)[0]['word_mode'] is True
        for changes in (dict(language_code='en'), dict(arabic_word=False), dict(images=obj['images']*2)):
            assert 'word_mode' not in ocr_worker._recognize_rapidocr({**obj, **changes})[0]
    probe.assert_called_once()
    assert engine.call_count == 4


def test_invalid_batch_keeps_the_ordinary_per_page_path():
    variants = [('raw', sample())]*3
    with patch('component_runtime.tesseract_generation', return_value=True), \
         patch('component_runtime.tesseract_lease'), \
         patch('component_runtime.recognize_tesseract_batch', return_value=[{}]):
        assert ocr._tesseract_word_pages(variants, 'cmd', 'data', None) is None


@pytest.mark.skipif(sys.platform != 'win32', reason='Requires the Windows GDI renderer')
@pytest.mark.parametrize('word,proposal', [
    ('مَلَكًا', 'مَلَكَا'), ('مَلِكًا', 'مَلِكَا')
])
def test_double_stroke_before_a_final_alif_is_visually_supported(application, word, proposal):
    from gdi_surface import Surface
    with Surface((33,)*3, (244,)*3, 4) as buf:
        rendered = buf.draw(word, 'Arial', 40)
        if rendered is None:
            pytest.skip('Test font unavailable')
        x = rendered.crop((80, 6, 432, 122)).convert('RGBA')
    assert pixels.confirmed_word(x, proposal) == word
    assert pixels.confirmed_word(x, word) == word


def test_cold_windows_rapidocr_uses_helper_for_both_attempts(monkeypatch):
    monkeypatch.setattr(ocr.platform_support, 'IS_WINDOWS', True)
    monkeypatch.setattr(sys, 'frozen', False, raising=False)
    monkeypatch.setattr(ocr, '_native_ocr_worker_enabled', lambda: False)
    monkeypatch.delenv('CLICKNTRANSLATE_USE_OCR_WORKER', raising=False)
    replies = {'results': [dict(text='كلمة', word_mode=True)]}
    with patch.object(ocr, '_get_rapidocr_engine') as direct, \
         patch('component_runtime.managed_runtime', return_value=None), \
         patch.object(ocr, '_rapidocr_local_root', return_value='root'), \
         patch.object(ocr, '_call_native_ocr_worker', return_value=replies), \
         patch.object(ocr, '_recognize_with_native_ocr_worker', return_value=('original', None)):
        assert ocr._rapid_word_text(sample(), lambda: False) == 'كلمة'
        assert ocr._recognize_rapidocr_variants([('raw', sample())], 'primary', 4)[0] == 'original'
        direct.assert_not_called()


def test_explicit_worker_choice_is_preserved_on_other_platforms(monkeypatch):
    monkeypatch.setattr(ocr.platform_support, 'IS_WINDOWS', False)
    monkeypatch.setattr(ocr, '_native_ocr_worker_enabled', lambda: False)
    assert not ocr._isolated_rapidocr_enabled()
    monkeypatch.setattr(ocr, '_native_ocr_worker_enabled', lambda: True)
    assert ocr._isolated_rapidocr_enabled()
