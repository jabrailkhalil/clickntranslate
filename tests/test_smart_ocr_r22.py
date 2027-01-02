from types import SimpleNamespace
import json
from unittest.mock import Mock

from PIL import Image, ImageDraw
import pytest

import ocr
import smart_ocr_indic as indic
import smart_ocr_live as live
import smart_ocr_platform as peer
import smart_ocr_runtime as adapter
import smart_ocr_tesseract as helper


@pytest.mark.parametrize('text,expected', [('abc', True), ('A 0', False), ('aBc', False),
                                            ('a\nbc', False), ('á', True), ('05', False)])
def test_peer_agreement_is_conservative(monkeypatch, text, expected):
    monkeypatch.setattr(peer, 'sys', SimpleNamespace(platform='win32'))
    monkeypatch.setattr(peer, '_windows', lambda *_: text)
    proposed = 'á' if text == 'á' else '5' if text == '05' else 'abc'
    assert peer.confirms(object(), 'en', proposed, lambda: False) is expected


def test_windows_worker_closes_bitmap_and_honors_cancel(monkeypatch):
    bmp = Mock()
    monkeypatch.setattr(ocr, '_get_available_windows_ocr_language_tags', lambda: ['en-US'])
    monkeypatch.setattr(ocr, '_get_windows_ocr_engine', lambda tag: object())
    monkeypatch.setattr(ocr, 'load_image_from_pil', lambda im: bmp)
    monkeypatch.setattr(peer, 'sys', SimpleNamespace(platform='win32'))
    async def fail(*args):
        raise RuntimeError('missing OS service')
    monkeypatch.setattr(ocr, 'run_ocr_with_engine', fail)
    assert not peer.confirms(object(), 'en', '05', lambda: True)
    assert not peer.confirms(object(), 'ru', '05', lambda: False)
    bmp.close.assert_not_called()
    assert not peer.confirms(object(), 'en', '05', lambda: False)
    bmp.close.assert_called_once()


def test_mac_peer_does_not_autodetect_unsupported_languages(monkeypatch):
    import macos_ocr
    reader = Mock(return_value=[((0,0,20,10), '05', .99)])
    monkeypatch.setattr(peer, 'sys', SimpleNamespace(platform='darwin'))
    monkeypatch.setattr(macos_ocr, 'supported_languages', lambda: ('en-US',))
    monkeypatch.setattr(macos_ocr, 'recognize_image', reader)
    assert not peer.confirms(object(), 'ru', '05', lambda: False)
    assert not peer.confirms(object(), 'ar', '05', lambda: False)
    reader.assert_not_called()
    assert peer.confirms(object(), 'en', '05', lambda: False)
    assert not peer.confirms(object(), 'en', '5', lambda: False)


@pytest.mark.parametrize('agreement,stopped', [(True,False), (True,True), (False,False)])
def test_darwin_tess_requires_agreement(monkeypatch, agreement, stopped):
    import component_runtime
    import contextlib
    w = SimpleNamespace(tess_cmd='tess', language_code='en', context='primary',
                        _is_cancelled=Mock(return_value=False), result_ready=Mock())
    monkeypatch.setattr(component_runtime, 'tesseract_generation', lambda c: object())
    monkeypatch.setattr(component_runtime, 'tesseract_lease', lambda c: contextlib.nullcontext())
    monkeypatch.setattr(ocr, '_configure_installed_tesseract_data', lambda *args: 'data')
    monkeypatch.setattr(component_runtime, 'recognize_tesseract',
                        lambda *a, **kw: dict(text=['05'], conf=['99']))
    def confirm(*args):
        w._is_cancelled.return_value = stopped
        return agreement
    monkeypatch.setattr(peer, 'confirms', confirm)
    assert adapter._mac_tess_line(w, object(), 'en') is agreement
    assert w.result_ready.emit.call_count == int(agreement and not stopped)


@pytest.mark.parametrize('value', ['/', 'a|b', '11: 42', 'Stats: 44/45','Count: 11111',
                                   'Clock: 44:56', '/usr/log'])
def test_layout_risk_needs_full_recognition(value):
    assert live.needs_full_read(value, 'OK')
    assert live.needs_full_read('OK', value)
    assert not live.needs_full_read('Score: 1040', 'Score: 1040')


@pytest.mark.parametrize('body', [[], None, [None], [{}], [{'7': ''}], [{'8': 'malformed'}],
                                  [{'7': 'bad'}], [{'7': '', '8': ''}]])
def test_bad_native_result_never_partially_commits(body):
    with pytest.raises(Exception):
        helper._parse(json.dumps(body), [(50, 25, [7])])


def test_grouped_tess_supports_empty_pages_and_unicode():
    page = '1\t1\t0\t0\t0\t0\t0\t0\t40\t20\t-1\t\n'
    word = '5\t1\t1\t1\t1\t1\t3\t5\t16\t8\t94.2\tПривет\n'
    parsed = helper._parse(json.dumps([{'7':page, '13':page+word}]), [(40,20,[7,13])])
    assert parsed[0][13]['text'][-1] == 'Привет'
    assert all(not x for x in parsed[0][7]['text'])


def test_grouped_tess_unsupported_and_unknown_binary(monkeypatch, tmp_path):
    assert helper.grouped([], None, None, 'ara', None, None) is None
    (tmp_path / helper._DLL).write_bytes(b'unknown library')
    with pytest.raises(ValueError):
        helper._check_library(tmp_path, 'eng')


def sample_timer():
    # Five connected-column groups, ending well before the RTL caption.
    image = Image.new('L', (112,34), 255)
    pen = ImageDraw.Draw(image)
    pen.polygon([(6,14),(9,17),(6,20),(3,17)], fill=0)
    pen.rectangle((13,10,20,23), fill=0)
    pen.rectangle((25,12,27,15), fill=0)
    pen.rectangle((25,20,27,23), fill=0)
    pen.rectangle((31,10,40,23), fill=0)
    pen.rectangle((46,10,49,23), fill=0)
    pen.rectangle((66,9,92,25), fill=0)
    return image


def test_numeric_pixels_require_distinct_zero_and_colon():
    image = sample_timer()
    assert indic.inspect_field(image, 'مثال ٢٣٤') == 'مثال ٠٢:٣٤'
    image.paste(255, (3,14,10,21))
    assert indic.inspect_field(image, 'مثال ٢٣٤') == 'مثال ٢٣٤'


@pytest.mark.parametrize('value', ['مثال ٠٢:٣٤','مثال ٢٣٤٪','مثال ٢.٣٤','مثال ٢٩٤',
                                   'مثال -٢٣٤','مثال ۲۳۴','مثال 234','٢٣٤','مثال ٢٣٤\n'])
def test_numeric_fields_do_not_change_unrelated_formats(value):
    assert indic.inspect_field(sample_timer(), value) == value


def test_arabic_never_uses_short_path(monkeypatch):
    monkeypatch.setattr(adapter, 'try_smart', Mock(side_effect=AssertionError))
    w = ocr.RapidOCRWorker([], 'primary', 'qa')
    w.language_code = 'ar'
    im = w.smart_image = sample_timer()
    assert not ocr._try_smart_line(w) and w._numeric_crop is im and w.smart_image is None
    adapter.try_smart.assert_not_called()


@pytest.mark.parametrize('word,checked,ok', [
    ('MixedCase', 'MixedCase', True),
    ('Blue label', 'BIue label', False),
    ('Blue label', 'Blue label', True),
])
def test_ambiguous_strokes(monkeypatch, word, checked, ok):
    import worker_lease
    monkeypatch.setattr(worker_lease, 'memory_pressure_high', lambda: False)
    monkeypatch.setattr(adapter, '_prepare', lambda *args: (Image.new('RGB',(140,35)),35))
    monkeypatch.setattr(peer,'confirms', lambda *_: True)
    read = Mock(return_value=(checked,.95))
    monkeypatch.setattr(adapter, '_reader', lambda *args: read)
    monkeypatch.setattr(adapter,'decide', lambda *a, **k: SimpleNamespace(
        result=SimpleNamespace(engine='rapid',quality=.72,text=word)))
    w=SimpleNamespace(language_code='en',context='primary',result_ready=Mock(),_is_cancelled=lambda:False)
    assert adapter.try_smart(w,None) is ok
    if 'label' in word:
        read.assert_called_once_with('tess')
    else:
        read.assert_not_called()
    assert w.result_ready.emit.call_count==int(ok)


def test_failed_checks_have_a_bounded_cooldown():
    b=live.ReviewBudget()
    for veto in (True,False,True,True):
        assert b.allow()
        b.record(veto)
    assert not any(b.allow() for _ in range(4))
    assert b.allow()
    b.record(True)
    assert b.allow()


def test_arabic_full_worker_preserves_prefix_and_releases_original(monkeypatch):
    from PIL import ImageOps
    monkeypatch.setattr(ocr,'_SMART_OCR',True)
    monkeypatch.setattr(ocr,'_recognize_rapidocr_variants',lambda *a,**k:('مِثال ٢٣٤',None))
    w=ocr.RapidOCRWorker([('raw',sample_timer().convert('RGB'))],'primary','qa')
    w.language_code='ar'
    w.smart_image=ImageOps.invert(sample_timer())
    got=[]
    w.result_ready.connect(got.append)
    w.run()
    assert got==['مِثال ٠٢:٣٤'] and w._numeric_crop is None


def test_reject_forged_shape():
    image=sample_timer()
    image.paste(0,(3,14,10,21))
    assert indic.inspect_field(image,'مثال ٢٣٤')=='مثال ٢٣٤'
    image=sample_timer().convert('RGBA')
    image.putalpha(127)
    assert indic.inspect_field(image,'مثال ٢٣٤')=='مثال ٢٣٤'


@pytest.mark.parametrize('state', ['empty', 'busy', 'other-language', 'no-model', 'temporary', 'expired'])
def test_secondary_reader_cannot_start_or_displace_a_worker(state, monkeypatch):
    from native_worker_client import NativeWorkerClient, WorkerBusy
    client=NativeWorkerClient()
    launch=Mock(side_effect=AssertionError)
    monkeypatch.setattr(client,'_start',launch)
    close=Mock(side_effect=AssertionError)
    monkeypatch.setattr(client,'_stop',close)
    if state=='busy':
        client._lock.acquire()
    if state not in ('empty','busy'):
        client._identity='ru' if state=='other-language' else 'en'
        client._process=Mock()
        client._process.poll.return_value=1 if state=='expired' else None
        client._has_model=state!='no-model'
        if state=='temporary':
            client._temporary_owner=object()
    with pytest.raises(WorkerBusy):
        client.request(['unused'],'en','unused',reuse_only=True)
    launch.assert_not_called()
    close.assert_not_called()
    assert client._lock.locked()==(state=='busy')
    if state=='busy':
        client._lock.release()


def test_expiring_secondary_cannot_restart(monkeypatch):
    from native_worker_client import NativeWorkerClient, WorkerBusy
    c=NativeWorkerClient()
    c._process=Mock()
    c._process.poll.return_value=None
    c._identity='en'
    c._has_model=True
    c._process.stdin.write.side_effect=BrokenPipeError
    monkeypatch.setattr(c,'_start',Mock(side_effect=AssertionError))
    monkeypatch.setattr(c,'_stop',Mock())
    with pytest.raises(WorkerBusy):
        c.request(['unused'],'en','unused',reuse_only=True)
    c._start.assert_not_called()
    c._stop.assert_called_once()
    assert not c._lock.locked()


def test_opt_in_and_default_use_distinct_tesseract_paths(monkeypatch):
    import component_runtime
    from contextlib import nullcontext
    monkeypatch.setattr(ocr,'_SMART_OCR',False)
    monkeypatch.setattr(ocr,'_tesseract_model_scope',lambda *a: nullcontext())
    monkeypatch.setattr(component_runtime,'tesseract_lease',lambda *a: nullcontext())
    monkeypatch.setattr(component_runtime,'tesseract_generation',lambda *a: True)
    variants=[('test',Image.new('L',(80,30)))]
    call=Mock(return_value=[{'fake':True}])
    monkeypatch.setattr(helper,'grouped',call)
    monkeypatch.delenv('CLICKNTRANSLATE_TESSERACT_GROUPED',raising=False)
    assert ocr._tesseract_screen_pages(variants,'cmd','path',None,None,language='eng')[0]==[{}]
    call.assert_not_called()
    monkeypatch.setenv('CLICKNTRANSLATE_TESSERACT_GROUPED','1')
    assert ocr._tesseract_screen_pages(variants,'cmd','path',None,None,language='eng')[0]==[{'fake':True}]
    call.side_effect=ValueError
    assert ocr._tesseract_screen_pages(variants,'cmd','path',None,None,language='rus')[0]==[{}]
