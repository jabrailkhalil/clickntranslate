"""Exercise the real route and quality scorer with local stand-ins for both SDKs."""
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call

from PIL import Image
import pytest

import component_runtime as components
import ocr
import rapidocr_models as models
import smart_ocr_platform as peer
import smart_ocr_runtime as runtime
from smart_ocr_live import LiveFields


def response(text, confidence=.999):
    return {'results': [dict(label='smart-line', smart_line=1, text=text, confidence=confidence)]}


@pytest.fixture
def local(monkeypatch, tmp_path):
    # Keep model discovery real, with tiny files and no external search paths.
    monkeypatch.setattr(runtime, 'sys', SimpleNamespace(platform='win32', path=[], frozen=False))
    monkeypatch.setattr(models, '__file__', str(tmp_path / 'src/rapidocr_models.py'))
    monkeypatch.delenv('CLICKNTRANSLATE_RAPIDOCR_MODEL_DIR', raising=False)
    root = tmp_path / 'rapid'
    assets = root / 'models/ppocrv5'
    assets.mkdir(parents=True)
    for key in ('det', 'cls', 'en', 'cyrillic'):
        monkeypatch.setitem(models.MODEL_ASSETS, key, (key, 1, 'unused'))
        (assets / key).write_bytes(b'x')
    installed = {'rapidocr': {'folder': root}}
    lookup = Mock(side_effect=installed.get)
    native = Mock(return_value=response('Ready'))
    tess = Mock(return_value=dict(text=['Ready'], conf=['99']))
    monkeypatch.setattr(components, 'managed_runtime', lookup)
    monkeypatch.setattr(components, 'smart_ocr_adapter_command', lambda _: ['local-adapter'])
    monkeypatch.setattr(components, 'tesseract_generation', Mock(return_value=True))
    monkeypatch.setattr(components, 'tesseract_lease', Mock(side_effect=lambda _: nullcontext()))
    monkeypatch.setattr(components, 'recognize_tesseract', tess)
    monkeypatch.setattr(ocr, '_configure_installed_tesseract_data', Mock(return_value='data'))
    monkeypatch.setattr(ocr, '_rapidocr_unmanaged_root', lambda: str(root))
    monkeypatch.setattr(ocr, '_call_native_ocr_worker', native)
    monkeypatch.setattr(ocr.ScreenCaptureOverlay, 'get_tesseract_cmd', Mock(side_effect=AssertionError))
    monkeypatch.setattr(peer, 'confirms', Mock(return_value=False))
    monkeypatch.setattr('worker_lease.memory_pressure_high', lambda: False)
    monkeypatch.setattr(runtime, '_prepare', lambda w, im, live: (im, im.height))
    return SimpleNamespace(installed=installed, lookup=lookup, native=native, tess=tess, root=root)


def worker(live=False, lang='en', **options):
    return SimpleNamespace(language_code=lang, context='game-continuous' if live else 'primary',
                           _is_cancelled=lambda: False, result_ready=Mock(), **options)


def line(color='black'):
    # These two inputs select RapidOCR and Tesseract respectively for manual reads.
    return Image.new('RGB', (240, 40), color)


@pytest.mark.parametrize('live,lang,text,confidence', [
    (False, 'en', 'Ready', .999), (False, 'ru', 'Готово', .999),
    (True, 'en', 'Ready', .999), (True, 'en', 'Score: 007', .48),
    (True, 'en', 'Change −0.05%', .48),
])
def test_rapid_only_never_discovers_a_peer(local, live, lang, text, confidence):
    job = worker(live, lang)
    local.native.return_value = response(text, confidence)
    assert runtime.try_smart(job, line())
    job.result_ready.emit.assert_called_once_with(text)
    local.lookup.assert_called_once_with('rapidocr')
    components.tesseract_generation.assert_not_called()
    peer.confirms.assert_not_called()
    request = local.native.call_args.args[0]
    assert request['component_models_only'] and not request['allow_download']
    assert request['check_counter'] is live and not local.native.call_args.kwargs['reuse_only']


def test_selected_tesseract_uses_only_its_own_managed_language(local):
    local.installed.clear()
    job = worker(tess_cmd='tess')
    assert runtime.try_smart(job, line('white'))
    job.result_ready.emit.assert_called_once_with('Ready')
    local.lookup.assert_not_called()
    local.native.assert_not_called()
    components.tesseract_lease.assert_called_once_with('tess')
    assert local.tess.call_args.args[1:] == ('tess', 'data', 'eng', 7)


def test_rapid_as_peer_can_only_reuse_existing_model(local):
    job = worker(tess_cmd='tess')
    assert runtime.try_smart(job, line())
    assert local.native.call_args.kwargs['reuse_only'] is True
    local.tess.assert_not_called()
    local.native.reset_mock()
    (local.root / 'models/ppocrv5/cls').unlink()
    assert not runtime.try_smart(job, line())
    local.native.assert_not_called()
    job.result_ready.emit.assert_called_once_with('Ready')


@pytest.mark.parametrize('platform,backend', [
    ('source', 'rapidocr'), ('source', 'rapidocr_onnxruntime'), ('frozen', 'worker'), ('frozen', ''),
])
def test_unmanaged_needs_local_backend_and_complete_model_set(local, monkeypatch, platform, backend):
    local.installed.clear()
    runtime.sys.frozen = platform == 'frozen'
    if runtime.sys.frozen:
        monkeypatch.setattr(ocr, '_native_ocr_worker_command', lambda: [backend] if backend else [])
    else:
        (local.root / (backend + '.py')).touch()
    assets = local.root / 'models/ppocrv5'
    job = worker()
    accepted = backend in ('rapidocr', 'worker')
    assert runtime.try_smart(job, line()) is accepted
    assert job.result_ready.emit.call_count == local.native.call_count == int(accepted)
    if accepted:
        request = local.native.call_args.args[0]
        assert Path(request['root_dir']) == local.root
        assert request['component_models_only'] is False and request['allow_download'] is False
    (assets / 'det').unlink()
    assert not runtime.try_smart(job, line())
    assert local.native.call_count == int(accepted)


def test_unmanaged_linux_never_cold_starts_a_worker(local):
    local.installed.clear()
    runtime.sys.platform = 'linux'
    (local.root / 'rapidocr.py').touch()
    assert not runtime.try_smart(worker(), line())
    local.native.assert_not_called()


def test_unmanaged_custom_model_override_keeps_the_normal_worker(local, monkeypatch):
    local.installed.clear()
    (local.root / 'rapidocr.py').touch()
    monkeypatch.setenv('CLICKNTRANSLATE_RAPIDOCR_MODEL_DIR', str(local.root / 'external'))
    assert not runtime.try_smart(worker(), line())
    local.native.assert_not_called()


def test_managed_never_borrows_override_or_uses_legacy_adapter(local, monkeypatch):
    monkeypatch.setattr(components, 'smart_ocr_adapter_command', lambda _: None)
    assert not runtime.try_smart(worker(), line())
    monkeypatch.setattr(components, 'smart_ocr_adapter_command', lambda _: ['adapter'])
    override = local.root / 'external'
    override.mkdir()
    (local.root / 'models/ppocrv5/en').rename(override / 'en')
    monkeypatch.setenv('CLICKNTRANSLATE_RAPIDOCR_MODEL_DIR', str(override))
    assert not runtime.try_smart(worker(), line())
    local.native.assert_not_called()


@pytest.mark.parametrize('fields,text,confidence,accepted', [
    (None, 'Rate 4.5 MB', .94, True), (None, 'Rate 4.5 MB', .9399, False),
    (LiveFields('counter', 5, 2), 'Score: 07', .94, True),
    (LiveFields('counter', 5, 2), 'Score: 7', .999, False),
    (LiveFields('fraction', 5, 2), 'Lives 7/8', .94, True),
    (LiveFields('fraction', 5, 2), 'Lives 78', .999, False),
])
def test_live_fields_keep_their_own_vetoes_without_tesseract(local, fields, text, confidence, accepted):
    job = worker(True, smart_fields=fields, smart_status_strip=fields is None)
    local.native.return_value = response(text, confidence)
    assert runtime.try_smart(job, line()) is accepted
    assert job.result_ready.emit.call_count == int(accepted)
    local.lookup.assert_called_once_with('rapidocr')
    local.tess.assert_not_called()


@pytest.mark.parametrize('candidate,accepted', [(None, False), ('BIue label', False), ('Blue label', True)])
def test_ambiguous_strokes_still_need_exact_independent_text(local, candidate, accepted):
    job = worker()
    local.native.return_value = response('Blue label', .64)
    if candidate is not None:
        local.installed['tesseract'] = {'command': ['tess']}
        local.tess.return_value = dict(text=candidate.split(), conf=['99', '99'])
    assert runtime.try_smart(job, line()) is accepted
    assert job.result_ready.emit.call_count == int(accepted)
    assert local.tess.call_count == int(candidate is not None)
    peer.confirms.assert_not_called()


@pytest.mark.parametrize('text', ['/cmd', 'a|b', 'Time: 11: 42'])
def test_unconditional_veto_never_waits_for_a_second_engine(local, text):
    job = worker(True, smart_budget=Mock())
    local.native.return_value = response(text, .05)
    assert not runtime.try_smart(job, line())
    local.lookup.assert_called_once_with('rapidocr')
    job.smart_budget.record.assert_called_once_with(True)
    job.result_ready.emit.assert_not_called()


@pytest.mark.parametrize('bad_receipt', [True, False])
def test_invalid_peer_install_cannot_authorize_a_weak_live_read(local, bad_receipt):
    local.installed['tesseract'] = {'command': ['tess']}
    if bad_receipt:
        components.tesseract_generation.side_effect = components.ComponentError('invalid_generation')
    else:
        ocr._configure_installed_tesseract_data.return_value = ''
    local.native.return_value = response('Weak', .03)
    job = worker(True)
    assert not runtime.try_smart(job, line())
    local.tess.assert_not_called()
    job.result_ready.emit.assert_not_called()


@pytest.mark.parametrize('live', [True, False])
def test_missing_required_peer_runs_selected_full_worker_once(monkeypatch, local, live):
    monkeypatch.setattr(ocr, '_SMART_OCR', True)
    full = Mock(return_value=('Full text', None))
    monkeypatch.setattr(ocr, '_recognize_rapidocr_variants', full)
    local.native.return_value = response('Weak', .03)
    job = ocr.RapidOCRWorker([('game' if live else 'raw', line())],
                             'game-continuous' if live else 'primary', 'qa')
    job.smart_image = line('white')
    job.language_code = 'en'
    result = []
    job.result_ready.connect(result.append)
    job.run()
    assert result == ['Full text'] and job.smart_image is None
    full.assert_called_once()
    assert local.lookup.call_args_list == [call('rapidocr'), call('tesseract')]
    assert local.native.call_count == int(live)
    local.tess.assert_not_called()


def test_ineligible_live_input_skips_pixel_conversion(monkeypatch):
    import game_mode
    convert = Mock(side_effect=AssertionError)
    monkeypatch.setattr(game_mode, '_qimage_to_pil_rgb', convert)
    assert runtime._prepare(worker(True, pil_variants=[]), object(), True) is None
    convert.assert_not_called()
