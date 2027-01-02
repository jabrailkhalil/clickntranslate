"""Preview discovery and launch must agree. No SDK, GUI or child process needed."""
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

import component_catalog
import component_runtime
import component_store
import native_worker_client
import ocr
import ocr_worker
import platform_support
import rapidocr_models as models
import worker_lease

OVERRIDE = 'CLICKNTRANSLATE_RAPIDOCR_MODEL_DIR'
BANDS = 'CLICKNTRANSLATE_OCR_BANDS'


@pytest.fixture
def tree(tmp_path, monkeypatch):
    folder = tmp_path / 'approved'
    runtime = dict(folder=folder, command=['private', 'legacy.py'],
                   receipt=dict(component='ocr.rapidocr', upstream=models.RAPIDOCR_VERSION,
                                generation='fixture'))
    sdk = folder / 'runtime' / 'site-packages' / 'rapidocr'
    sdk.mkdir(parents=True)
    (sdk / '__init__.py').touch()
    (folder / 'runtime' / 'COMPONENT.json').write_text('{"ocr_worker_protocol":2}')
    root = folder / 'models' / 'ppocrv5'
    override = tmp_path / 'external'
    bundle = tmp_path / 'assets' / 'rapidocr_models'
    for path in (root, override, bundle):
        path.mkdir(parents=True)

    def asset(key):
        data = key.encode()
        return (key + '.onnx', len(data), hashlib.sha256(data).hexdigest())

    def place(directory, *keys):
        for key in keys:
            (directory / asset(key)[0]).write_bytes(key.encode())

    # A complete developer override and source fallback must not repair or
    # expand a managed generation. Only en/zh assets are actually installed.
    place(root, 'det', 'cls', 'en', 'ch')
    place(override, 'det', 'cls', 'en', 'ch', 'korean', 'latin')
    place(bundle, 'arabic', 'korean')
    monkeypatch.setattr(models, '__file__', str(tmp_path / 'src' / 'rapidocr_models.py'))
    monkeypatch.setattr(models, 'MODEL_ASSETS', {k: asset(k) for k in ('det','cls','en','ch','latin','arabic')})
    monkeypatch.setattr(models, '_KOREAN_MODEL', asset('korean'))
    monkeypatch.setattr(models, 'LANGUAGE_MODELS', dict(en='en', zh='ch', es='latin', ar='arabic'))
    monkeypatch.setenv(OVERRIDE, str(override))
    monkeypatch.setenv(BANDS, '1')
    monkeypatch.setenv('CLICKNTRANSLATE_RAPIDOCR_DIR', str(folder))
    monkeypatch.setattr(ocr, 'APP_LANGUAGE_CODES', set('en zh ja ko es ar'.split()))
    monkeypatch.setattr(ocr, '_BAND_READER', True)
    monkeypatch.setattr(models, '_BAND_READER', True)
    monkeypatch.setattr(worker_lease, 'memory_pressure_high', lambda: False)
    active = Mock(return_value=runtime)
    monkeypatch.setattr(component_runtime, 'managed_runtime', active)
    # Exercise the actual Windows eligibility checks on every test host.
    command = component_runtime.source_ocr_adapter_command

    def windows_command(info):
        with patch.object(sys, 'platform', 'win32'), patch.object(sys, 'frozen', False, create=True):
            return command(info)

    monkeypatch.setattr(component_runtime, 'source_ocr_adapter_command', windows_command)
    return SimpleNamespace(folder=folder, runtime=runtime, root=root, override=override,
                           sdk=sdk, place=place, active=active)


def test_managed_inventory_uses_only_active_generation(tree, monkeypatch):
    assert set(ocr._rapidocr_installed_language_codes()) == {'en', 'zh', 'ja'}
    tree.active.assert_called_once()
    assert set(models.installed_languages(str(tree.override))) == {'en', 'zh', 'ja'}
    invoke = Mock()
    monkeypatch.setattr(ocr, '_call_native_ocr_worker', invoke)
    assert not ocr.prepare_selected_ocr('rapidocr', 'ko-KR')
    tree.place(tree.root, 'korean')
    assert 'ko' in ocr._rapidocr_installed_language_codes()
    (tree.root / 'cls.onnx').unlink()
    assert not ocr.rapidocr_status()[0]
    assert not ocr._rapidocr_installed_language_codes()
    assert not ocr.prepare_selected_ocr('rapidocr', 'en')
    invoke.assert_not_called()


def test_legacy_adapter_cannot_advertise_preview_languages(tree, monkeypatch):
    tree.runtime['receipt']['upstream'] = 'unknown'
    tree.place(tree.root, 'korean')
    assert set(ocr._rapidocr_installed_language_codes()) == {'en', 'zh'}
    invoke = Mock()
    monkeypatch.setattr(ocr, '_call_native_ocr_worker', invoke)
    assert not ocr.prepare_selected_ocr('rapidocr', 'ja')
    # A package from the host interpreter cannot stand in for the private SDK.
    tree.sdk.rename(tree.sdk.with_name('removed'))
    (tree.override / 'rapidocr.py').touch()
    monkeypatch.syspath_prepend(str(tree.override))
    assert not ocr._rapidocr_installed_language_codes()
    assert not ocr.rapidocr_status()[0]
    assert not ocr.prepare_selected_ocr('rapidocr', 'en')
    invoke.assert_not_called()


def test_legacy_backend_exposes_only_its_bundled_pair(tree, monkeypatch):
    invoke = Mock()
    monkeypatch.setattr(ocr, '_call_native_ocr_worker', invoke)
    tree.runtime['receipt']['upstream'] = 'legacy'
    tree.sdk.rename(tree.sdk.with_name('rapidocr_onnxruntime'))
    tree.place(tree.root, 'korean', 'latin')
    assert set(ocr._rapidocr_installed_language_codes()) == {'en', 'zh'}
    assert not ocr.prepare_selected_ocr('rapidocr', 'es')
    invoke.assert_not_called()


def test_local_override_and_non_preview_contracts(tree, monkeypatch):
    tree.active.return_value = None
    assert set(ocr._rapidocr_installed_language_codes()) == {'en', 'zh', 'es', 'ar', 'ja', 'ko'}
    tree.active.assert_called_once()
    tree.active.reset_mock()
    monkeypatch.setattr(models, '_BAND_READER', False)
    monkeypatch.setattr(ocr, '_BAND_READER', False)
    assert set(models.installed_languages(str(tree.folder))) == {'en', 'zh', 'es', 'ar'}
    tree.active.assert_not_called()


def test_worker_never_reuses_local_weights_for_a_component(tree, monkeypatch):
    class Fake:
        def __init__(self, params):
            self.params = params

    fake = SimpleNamespace(EngineType=SimpleNamespace(ONNXRUNTIME='onnx'),
                           ModelType=SimpleNamespace(MOBILE='mobile'), OCRVersion=str)
    monkeypatch.setitem(sys.modules, 'rapidocr', fake)
    monkeypatch.setattr(ocr_worker, '_rapidocr_class', lambda: Fake)
    monkeypatch.setattr(ocr_worker, '_SERVING', True)
    monkeypatch.setattr(ocr_worker, '_RESIDENT_KEY', None)
    monkeypatch.setattr(ocr_worker, '_RESIDENT_ENGINE', None)
    request = dict(root_dir=str(tree.folder), language_code='ko')
    local = ocr_worker._rapidocr_engine(request)
    assert Path(local.params['Rec.model_path']).parent == tree.override
    request['component_models_only'] = True
    with pytest.raises(RuntimeError, match='missing: korean'):
        ocr_worker._rapidocr_engine(request)
    tree.place(tree.root, 'korean')
    managed = ocr_worker._rapidocr_engine(request)
    assert managed is ocr_worker._rapidocr_engine(request)
    for part in ('Det', 'Cls', 'Rec'):
        assert Path(managed.params[f'{part}.model_path']).parent == tree.root
    (tree.root / 'ch.onnx').write_bytes(b'xx')
    with pytest.raises(RuntimeError, match='checksum failed'):
        ocr_worker._rapidocr_engine(dict(request, language_code='ja'))
    tree.active.assert_not_called()


@pytest.mark.parametrize('adapter', ['local', 'current', 'legacy'])
@pytest.mark.parametrize('preview', [False, True])
def test_resident_and_busy_fallback_use_matching_scope(tree, monkeypatch, adapter, preview):
    if adapter == 'local':
        tree.active.return_value = None
    elif adapter == 'legacy':
        tree.runtime['receipt']['upstream'] = 'unknown'
    monkeypatch.setattr(ocr, '_BAND_READER', preview)
    if not preview:
        monkeypatch.delenv(BANDS)
    monkeypatch.setattr(platform_support, 'IS_WINDOWS', True)
    monkeypatch.setattr(platform_support, 'system_subprocess_env',
                        lambda: {k: os.environ[k] for k in (BANDS, OVERRIDE) if k in os.environ})
    monkeypatch.setattr(ocr, '_native_ocr_worker_command', lambda: ['local', 'worker.py'])
    monkeypatch.setattr(component_catalog, 'component_store_path', lambda: tree.folder)
    monkeypatch.setattr(component_store, 'ComponentStore',
                        lambda root: SimpleNamespace(root=root, lease=lambda generation: nullcontext()))
    attempts = []

    def inspect(path, env, identity):
        payload = json.loads(Path(path).read_text('utf8'))
        assert payload['allow_download'] is False
        assert ('component_models_only' in payload) == (preview and adapter == 'current')
        assert (BANDS in env) == (preview and adapter != 'legacy')
        if adapter != 'local':
            assert payload['root_dir'] == str(tree.folder)
            assert OVERRIDE not in env
        elif preview or identity is None:
            assert env[OVERRIDE] == os.environ[OVERRIDE]
        else:
            assert OVERRIDE not in env  # historical non-preview resident
        attempts.append(identity)

    def busy(command, identity, path, **kwargs):
        inspect(path, kwargs['environment'], identity)
        raise native_worker_client.WorkerBusy()

    def run(command, **kwargs):
        inspect(command[-1], kwargs['env'], None)
        return subprocess.CompletedProcess(command, 0, '{}', '')

    monkeypatch.setattr(native_worker_client.OCR_CLIENT, 'request', busy)
    monkeypatch.setattr(subprocess, 'run', run)
    req = dict(action='prepare', engine='rapidocr', allow_download=False, language_code='en')
    assert ocr._call_native_ocr_worker(req) == {}
    monkeypatch.setenv(OVERRIDE, str(tree.override / 'changed'))
    assert ocr._call_native_ocr_worker(req) == {}
    assert len(attempts) == 4
    assert (attempts[0] != attempts[2]) == (preview and adapter == 'local')


def test_preview_does_not_prepare_without_a_local_sdk(tree, monkeypatch):
    tree.active.return_value = None
    monkeypatch.setattr(ocr, '_python_package_file_present', lambda *args: False)
    invoke = Mock()
    monkeypatch.setattr(ocr, '_call_native_ocr_worker', invoke)
    assert not ocr.prepare_selected_ocr('rapidocr', 'zh')
    invoke.assert_not_called()


def test_preview_busy_defers_to_page_without_launching_an_extra_process(tree, monkeypatch):
    from PIL import Image
    monkeypatch.setattr(platform_support, 'IS_WINDOWS', True)
    monkeypatch.setattr(ocr, '_isolated_rapidocr_enabled', lambda: True)
    monkeypatch.setattr(ocr, '_eligible_band', lambda *a, **k: [(0, 0, 80, 28)])
    monkeypatch.setattr('ocr_line_symbols.repeating_shapes', lambda im: False)
    monkeypatch.setattr(component_catalog, 'component_store_path', lambda: tree.folder)
    monkeypatch.setattr(component_store, 'ComponentStore',
                        lambda root: SimpleNamespace(root=root, lease=lambda generation: nullcontext()))
    busy = Mock(side_effect=native_worker_client.WorkerBusy())
    run = Mock(side_effect=AssertionError('unexpected one-shot fallback'))
    monkeypatch.setattr(native_worker_client.OCR_CLIENT, 'request', busy)
    monkeypatch.setattr(subprocess, 'run', run)
    worker = SimpleNamespace(language_code='en', _is_cancelled=lambda: False)
    assert ocr._try_band(worker, 'rapidocr', Image.new('RGB', (80, 28))) is None
    tree.active.assert_called_once()
    busy.assert_called_once()
    run.assert_not_called()
