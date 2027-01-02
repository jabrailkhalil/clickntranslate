"""Smart OCR live handoff, cancellation and ONNX session lifetime."""
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest
from PIL import Image

import game_mode
import ocr_worker
import rapidocr_models
import smart_ocr_chroma as chroma
import smart_ocr_live
import smart_ocr_runtime as runtime
import worker_lease


@pytest.fixture
def live(monkeypatch):
    monkeypatch.setattr(runtime, 'sys', SimpleNamespace(platform='win32'))
    monkeypatch.setattr(worker_lease, 'memory_pressure_high', lambda: False)
    monkeypatch.setattr(game_mode, '_qimage_to_pil_rgb', lambda original: original)
    monkeypatch.setattr(smart_ocr_live, 'live_fields', lambda original: None)
    img = Image.new('RGB', (260, 28))
    sep = chroma.ChromaCounter(img, 5, 3)
    monkeypatch.setattr(chroma, 'chroma_counter', Mock(return_value=sep))
    worker = SimpleNamespace(language_code='en', context='game-continuous',
                             pil_variants=[('game', img)], result_ready=Mock(),
                             _is_cancelled=Mock(return_value=False), smart_budget=Mock())
    worker.smart_budget.status.allow.return_value = True
    return worker, img


@pytest.mark.parametrize('word,score,ok', [
    ('Value: 004', .97, True), ('Value: 04', .99, False),
    ('Value: 004', .969, False), ('Value: -004', .998, False),
])
def test_colour_row_is_emitted_once_or_delegated(live, monkeypatch, word, score, ok):
    w, img = live
    read = Mock(return_value=(word, score))
    monkeypatch.setattr(runtime, '_reader', Mock(return_value=read))
    assert runtime.try_smart(w, img) is ok
    read.assert_called_once_with(runtime.RAPID)
    assert w.result_ready.emit.call_args_list == ([call(word)] if ok else [])
    w.smart_budget.status.record.assert_called_once_with(not ok)


@pytest.mark.parametrize('mode', ['cancel', 'no reader', 'cooldown', 'pressure'])
def test_colour_row_does_not_publish_when_interrupted(live, monkeypatch, mode):
    w, img = live
    def read(_):
        w._is_cancelled.return_value = True
        return 'Value: 004', 1
    factory = Mock(return_value=None if mode == 'no reader' else read)
    monkeypatch.setattr(runtime, '_reader', factory)
    w.smart_budget.status.allow.return_value = mode != 'cooldown'
    monkeypatch.setattr(worker_lease, 'memory_pressure_high', lambda: mode == 'pressure')
    assert runtime.try_smart(w, img) is (mode == 'cancel')
    assert factory.call_count == int(mode in ('cancel', 'no reader'))
    w.result_ready.emit.assert_not_called()
    w.smart_budget.status.record.assert_not_called()


def test_affinity_does_not_leak_into_next_request(monkeypatch):
    for k, v in [('_RESIDENT_ENGINE', None), ('_RESIDENT_KEY', None), ('_SERVING', True)]:
        monkeypatch.setattr(ocr_worker, k, v)
    monkeypatch.setattr(ocr_worker, '_rapidocr_class', lambda: object)
    create = Mock(side_effect=lambda *a, **kw: object())
    query = Mock(side_effect=[None, 3, 3, 2])
    monkeypatch.setattr(rapidocr_models, 'create_engine', create)
    monkeypatch.setattr(rapidocr_models, '_thread_budget', query)
    req = dict(component_models_only=True, language_code='en', root_dir='models')
    engine = ocr_worker._rapidocr_engine
    initial = engine(req)
    assert engine(dict(req, respect_affinity=3)) is initial
    opt = dict(req, respect_affinity=True)
    assert engine(opt) is initial
    capped = engine(opt)
    assert capped is not initial and engine(opt) is capped
    assert engine(opt) is not capped
    engine(req)
    assert query.call_args_list == [call(None, respect_affinity=True)] * 4
    assert [c.kwargs for c in create.call_args_list] == [
        dict(managed=True), dict(managed=True, thread_limit=3),
        dict(managed=True, thread_limit=2), dict(managed=True)]
