"""R21 source-only local recognition tests. No network, display, or model downloads."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PIL import Image, ImageDraw

import ocr
import smart_ocr as core
import smart_ocr_runtime as runtime
from smart_ocr_policy import choose
from smart_ocr_text import line_from_tsv


def features():
    return core.prior_features(Image.new('L', (300, 54), 'white'), 'en', 18)


def stub(lang='en', context='primary'):
    return SimpleNamespace(language_code=lang, context=context, result_ready=Mock(),
                           _is_cancelled=Mock(return_value=False))


@pytest.mark.parametrize('lang', sorted(core.LANGUAGES))
def test_no_third_call_or_empty_replacement(lang):
    read = Mock(side_effect=[('', 0), ('ABC', .85)])
    d = choose(features(), lang, read)
    assert d.result.text == 'ABC' and d.checked
    assert {c.args[0] for c in read.call_args_list} == {'rapid', 'tess'}
    assert read.call_count == 2


@pytest.mark.parametrize('text', ['05', 'Score: 30', '٣٫١٤', '−1,3%', '11:00'])
def test_live_numbers_do_not_wait_for_second_reader(text):
    read = Mock(return_value=(text, 0))
    d = choose(features(), 'en', read, live=True)
    read.assert_called_once_with('rapid')
    assert d.result.text == text


@pytest.mark.parametrize('a,b,lang', [
    ('05', '5', 'en'), ('3.5%', '35%', 'en'), ('−30', '30', 'ru'),
    ('مَلَكٌ', 'ملك', 'ar'), ('١٢', '١٣', 'ar')])
def test_existing_marks_and_numbers_are_protected(a, b, lang):
    read = Mock(side_effect=[(a, .01), (b, .99)])
    d = core.decide(features(), lang, read, strategy='always')
    assert d.result.text == a and d.reason == 'protected'


def test_unknown_language_and_cancellation():
    read = Mock(return_value=('', 0))
    with pytest.raises(ValueError):
        choose(features(), 'auto', read)
    assert choose(features(), 'en', read, cancelled=lambda: True) is None
    read.assert_not_called()
    assert choose(features(), 'ru', read, cancelled=lambda: read.called) is None
    assert read.call_count == 1


def test_bad_confidence_and_tsv():
    data = {'text': [' ', '東京', '駅'], 'conf': ['-1', '98', 'nan']}
    assert line_from_tsv(data, 'ja') == ('東京駅', .49)
    assert line_from_tsv(data, 'en') == ('東京 駅', .49)
    assert core.reading('rapid', ('ok', float('inf')), features(), 'en').confidence == 0


@pytest.mark.parametrize('lang,context', [('auto', 'primary'), ('en', 'fullscreen')])
def test_no_implicit_language_or_full_page(lang, context):
    w = stub(lang, context)
    assert runtime.try_smart(w, None) is False
    w.result_ready.emit.assert_not_called()


def test_pressure_and_multiline_keep_normal_reader(monkeypatch):
    im = Image.new('RGB', (168, 70), 'white')
    painter = ImageDraw.Draw(im)
    for y in (10, 48):
        painter.text((10, y), 'Two lines', fill='black')
    assert runtime._prepare(stub(), im, False) is None
    monkeypatch.setattr('worker_lease.memory_pressure_high', lambda: True)
    monkeypatch.setattr(runtime, '_prepare', Mock(side_effect=AssertionError))
    assert runtime.try_smart(stub(), im) is False


def fake_reader(monkeypatch, read):
    monkeypatch.setattr('worker_lease.memory_pressure_high', lambda: False)
    monkeypatch.setattr(runtime, '_prepare', lambda *args: (Image.new('RGB', (98, 36)), 36))
    monkeypatch.setattr(runtime, '_reader', lambda *args: read)


def test_second_exception_and_cancel(monkeypatch):
    w = stub(context='game-continuous')
    read = Mock(side_effect=[('hello', 0), RuntimeError('gone')])
    fake_reader(monkeypatch, read)
    assert runtime.try_smart(w, None)
    w.result_ready.emit.assert_called_once_with('hello')
    assert read.call_count == 2
    w = stub(context='game-continuous')
    def cancel(k):
        w._is_cancelled.return_value = True
        return 'stale', .95
    fake_reader(monkeypatch, cancel)
    assert runtime.try_smart(w, None)
    w.result_ready.emit.assert_not_called()


def test_missing_reader_delegates(monkeypatch):
    fake_reader(monkeypatch, None)
    w = stub()
    w.smart_image = object()
    assert not ocr._try_smart_line(w) and w.smart_image is None
    w.result_ready.emit.assert_not_called()


@pytest.mark.parametrize('engine', ['tess', 'rapid'])
def test_worker_uses_opt_in_once(monkeypatch, engine):
    monkeypatch.setattr(ocr, '_SMART_OCR', True)
    fake_reader(monkeypatch, Mock(return_value=('ok', .99)))
    w = (ocr.RapidOCRWorker([], 'primary', 'qa') if engine == 'rapid' else
         ocr.TesseractOCRWorker([], 'en', 'ignored', 'primary', 'qa'))
    w.language_code = 'en'
    w.smart_image = object()
    result = []
    w.result_ready.connect(result.append)
    w.run()
    assert result == ['ok'] and w.smart_image is None


@pytest.mark.parametrize('word,score,want', [
    ('07 February', .92, True), ('05', .85, True), ('3h40m', .98, False),
    ('read', .70, False), ('', .0, False)])
def test_transfer_constraints(monkeypatch, word, score, want):
    fake_reader(monkeypatch, Mock())
    w = stub()
    monkeypatch.setattr(runtime, 'decide', lambda *args, **kwargs: SimpleNamespace(
        result=SimpleNamespace(text=word, quality=score)))
    assert runtime.try_smart(w, None) is want
    assert w.result_ready.emit.call_count == int(want)


@pytest.mark.parametrize('lang', ['ar', 'fa', 'ja', 'ko', 'zh', 'auto'])
def test_unvalidated_transfer_preserves_selected_worker(monkeypatch, lang):
    monkeypatch.setattr(runtime, '_prepare', Mock(side_effect=AssertionError))
    assert runtime.try_smart(stub(lang), None) is False


def test_preview_exception_returns_to_normal_worker(monkeypatch):
    w = stub()
    w.smart_image = object()
    monkeypatch.setattr(runtime, 'try_smart', Mock(side_effect=OSError))
    assert ocr._try_smart_line(w) is False
    w.result_ready.emit.assert_not_called()


def test_manual_cancelled_after_read(monkeypatch):
    w = stub()
    def read(engine):
        w._is_cancelled.return_value = True
        return 'stale', .99
    fake_reader(monkeypatch, read)
    assert runtime.try_smart(w, None) is True
    w.result_ready.emit.assert_not_called()


@pytest.mark.parametrize('new,score,expected', [
    ('Score: 05', .99, 'Score: 05'), ('Score: 05', .50, 'Score 05'),
    ('Score: 5', .99, 'Score 05'), ('Score: 050', .99, 'Score 05')])
def test_counter_detection_requires_same_digits(monkeypatch, new, score, expected):
    import ocr_worker
    base = dict(label='smart-line', text='Score 05', confidence=.80)
    monkeypatch.setattr(ocr_worker, '_parse_rapidocr_output', lambda *args, **kwargs: [])
    monkeypatch.setattr(ocr_worker, '_result_for_items', lambda *args: dict(text=new, confidence=score))
    got = ocr_worker._review_counter(Mock(), object(), base)
    assert got['text'] == expected


@pytest.mark.parametrize('word,score', [('Ready', .02), ('10', .94)])
def test_no_extra_detection_for_plain_words_and_confident_scores(word, score):
    import ocr_worker
    row = dict(text=word, confidence=score)
    detect = Mock()
    assert ocr_worker._review_counter(detect, None, row) is row
    detect.assert_not_called()


def test_detector_failure_does_not_replace_line():
    import ocr_worker
    row = dict(label='smart-line', text='Score: 90', confidence=.80)
    failed = Mock(side_effect=RuntimeError)
    assert ocr_worker._review_counter(failed, None, row) is row
    failed.assert_called_once()


@pytest.mark.parametrize('word,returned,expected', [
    ('Value: I', 'Value: 1', 'Value: 1'), ('Value: I', '', 'Value: I'),
    ('Value: A', 'Value: A', 'Value: A')])
def test_unreadable_counter_never_invents_a_digit(monkeypatch, word, returned, expected):
    import ocr_worker
    base = dict(label='smart-line', text=word, confidence=.89)
    monkeypatch.setattr(ocr_worker, '_parse_rapidocr_output', lambda *args, **kwargs: [])
    monkeypatch.setattr(ocr_worker, '_result_for_items', lambda *args: dict(text=returned, confidence=.80))
    assert ocr_worker._review_counter(Mock(), object(), base)['text'] == expected


@pytest.mark.parametrize('manual,live,lang,width,want', [
    (True, True, 'en', 300, True), (False, True, 'en', 300, False),
    (True, False, 'en', 300, False), (True, True, 'ar', 300, False),
    (True, True, 'en', 801, True), (True, True, 'en', 1201, False)])
@pytest.mark.parametrize('platform', ['win32', 'linux', 'darwin'])
def test_live_entry_filters_before_copy(monkeypatch, manual, live, lang, width, want, platform):
    import game_mode
    from PyQt5.QtGui import QImage
    # The live review is Windows-only. Exercise both eligibility and the
    # unsupported-platform fallback on every host without patching global sys.
    monkeypatch.setattr(game_mode, 'sys', SimpleNamespace(platform=platform))
    want = want and platform == 'win32'
    monkeypatch.setattr(ocr, '_SMART_OCR', manual)
    monkeypatch.setenv('CLICKNTRANSLATE_SMART_LIVE_OCR', '1' if live else '0')
    monkeypatch.setattr(ocr, 'usable_ocr_engine', lambda value: value)
    monkeypatch.setattr(game_mode, '_start_game_worker', Mock())
    monkeypatch.setattr(game_mode, '_connect_game_worker_result', Mock())
    owner = SimpleNamespace(config={'ocr_engine': 'RapidOCR'}, source_language=lang,
                            _workers=set(), _ocr_finished=Mock())
    q = QImage(width, 32, QImage.Format_RGB32)
    q.fill(0xffffffff)
    game_mode.GameTranslationOverlay._start_ocr(owner, q)
    w = owner._active_ocr_worker
    assert hasattr(w, 'smart_image') == want
    if want:
        q.fill(0xff000000)
        assert w.smart_image.pixel(0, 0) != q.pixel(0, 0)


@pytest.mark.parametrize('k', ['rapid', 'tess'])
def test_manual_worker_retains_original_until_launch(monkeypatch, k):
    image = Image.new('RGBA', (96, 38), 'white')
    owner = SimpleNamespace(get_tesseract_cmd=lambda: 'not-executed')
    launch = Mock()
    monkeypatch.setattr(ocr, '_launch_area_worker', launch)
    if k == 'rapid':
        ocr.ScreenCaptureOverlay._start_rapidocr_worker(owner, [], 'primary', 'qa', smart_image=image)
    else:
        ocr.ScreenCaptureOverlay._start_tesseract_worker(owner, [], 'en', 'primary', 'qa',
                                                         smart_image=image, batch_area=True)
        assert owner.ocr_worker.batch_area
    assert owner.ocr_worker.smart_image is image
    launch.assert_called_once()
