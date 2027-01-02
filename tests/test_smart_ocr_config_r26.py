"""Smart OCR opt-in, model ownership and frozen worker protocol."""
from contextlib import nullcontext
import json
from pathlib import Path
import sys
from unittest.mock import Mock

from PIL import Image
import pytest

import component_catalog
import component_runtime
import component_store
import game_mode
import native_worker_client
import ocr
import ocr_worker
import rapidocr_models
import screen_reader
import smart_ocr_config as preference


@pytest.mark.parametrize('legacy', [False, True])
def test_preference_wins_over_standalone_switches(monkeypatch, legacy):
    monkeypatch.setattr(sys, 'platform', 'win32')
    monkeypatch.setattr(ocr, '_SMART_OCR', legacy)
    monkeypatch.setenv('CLICKNTRANSLATE_SMART_LIVE_OCR', str(int(legacy)))
    assert ocr._smart_ocr_enabled() is legacy
    for selection in (False, True, False, 'false', 1, None):
        preference.set_preference(selection)
        assert ocr._smart_ocr_enabled() is (selection is True)
        assert game_mode._smart_live_enabled() is (selection is True)
    preference.set_preference(True)
    monkeypatch.setattr(sys, 'platform', 'darwin')
    assert not game_mode._smart_live_enabled()


@pytest.fixture
def frozen(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, 'platform', 'win32')
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    # The mock models the Windows resident worker, including the platform
    # switch cached at import time and the Win32 startup data absent on POSIX.
    monkeypatch.setattr(ocr.platform_support, 'IS_WINDOWS', True)
    if not hasattr(ocr.subprocess, 'STARTUPINFO'):
        monkeypatch.setattr(ocr.subprocess, 'STARTUPINFO', lambda: Mock(dwFlags=0), raising=False)
        monkeypatch.setattr(ocr.subprocess, 'STARTF_USESHOWWINDOW', 1, raising=False)
    monkeypatch.delenv('CLICKNTRANSLATE_RAPIDOCR_MODEL_DIR', raising=False)
    monkeypatch.setattr(ocr, '_native_ocr_worker_command', lambda: ['OcrWorker.exe'])
    monkeypatch.setattr(ocr, '_BAND_READER', False)
    monkeypatch.setattr(rapidocr_models, 'asset_path', lambda *_: True)
    monkeypatch.setattr(component_catalog, 'component_store_path', lambda: tmp_path)
    monkeypatch.setattr(component_store.ComponentStore, 'lease', lambda *_: nullcontext())
    (tmp_path / 'runtime').mkdir()
    (tmp_path / 'runtime' / 'COMPONENT.json').write_text('{"ocr_worker_protocol":2}', 'utf8')
    bundle = dict(command=['sdk.exe', 'adapter.py'], folder=tmp_path,
                  receipt=dict(component='ocr.rapidocr', generation='test',
                               upstream=rapidocr_models.RAPIDOCR_VERSION))
    monkeypatch.setattr(component_runtime, 'managed_runtime', lambda *_: bundle)
    calls = []

    def accept(command, identity, path, **kwargs):
        calls.append((command, identity, json.loads(Path(path).read_bytes()), kwargs['environment']))
        return dict(prepared=True, results=[])

    monkeypatch.setattr(native_worker_client.OCR_CLIENT, 'request', accept)
    preference.set_preference(True)
    request = dict(action='recognize', engine='rapidocr', root_dir=str(tmp_path),
                   language_code='en', allow_download=False)
    return bundle, request, calls


def test_preparation_and_fallback_share_the_selected_worker(frozen):
    bundle, request, calls = frozen
    image = Image.new('RGB', (180, 32))
    ocr._call_native_ocr_worker(dict(request, action='prepare'), resident_only=True)
    ocr._call_native_ocr_worker(dict(request, smart_line=1, component_models_only=True),
                                [('smart-line', image)])
    ocr._call_native_ocr_worker(request, [('raw', image)])
    assert len(calls) == 3
    for command, identity, payload, environment in calls:
        assert command == ['OcrWorker.exe'] and identity == calls[0][1]
        assert payload['component_models_only'] and not payload['allow_download']
        assert 'CLICKNTRANSLATE_OCR_LEASE' in environment
    preference.set_preference(False)
    ocr._call_native_ocr_worker(request, [('raw', image)])
    assert calls[-1][0] == bundle['command']
    assert 'component_models_only' not in calls[-1][2]


@pytest.mark.parametrize('invalid', ['folder', 'scope', 'sdk', 'fetch', 'missing', 'override'])
def test_invalid_line_request_cannot_reach_an_older_adapter(frozen, monkeypatch, invalid):
    bundle, request, calls = frozen
    request.update(smart_line=1, component_models_only=True)
    if invalid == 'folder':
        request['root_dir'] += '-old'
    elif invalid == 'scope':
        request['component_models_only'] = False
    elif invalid == 'sdk':
        bundle['receipt']['upstream'] = '0'
    elif invalid == 'fetch':
        request['allow_download'] = True
    elif invalid == 'missing':
        monkeypatch.setattr(rapidocr_models, 'asset_path', lambda *_: None)
    else:
        monkeypatch.setenv('CLICKNTRANSLATE_RAPIDOCR_MODEL_DIR', 'other-model-dir')
    with pytest.raises(RuntimeError):
        ocr._call_native_ocr_worker(request, [('smart-line', Image.new('RGB', (160, 30)))])
    assert not calls


@pytest.mark.parametrize('legacy', [True, False])
def test_bundled_line_requires_the_modern_backend(monkeypatch, tmp_path, legacy):
    path = tmp_path / 'sample.png'
    Image.new('RGB', (100, 25)).save(path)
    name = 'rapidocr_onnxruntime' if legacy else 'rapidocr'
    engine = type('Recognizer', (), {'__module__': name})()
    monkeypatch.setattr(ocr_worker, '_rapidocr_engine', lambda *_: engine)
    read = Mock(return_value=[])
    monkeypatch.setattr(screen_reader, 'read_without_detection', read)
    response, = ocr_worker._recognize_rapidocr(dict(
        smart_line=1, bundled_line=True, component_models_only=False, allow_download=False,
        language_code='en', images=[dict(label='smart-line', path=str(path))]))
    if legacy:
        read.assert_not_called()
        assert response['error'] and 'smart_line' not in response
    else:
        read.assert_called_once()
        assert response['smart_line'] == 1 and not response['error']
