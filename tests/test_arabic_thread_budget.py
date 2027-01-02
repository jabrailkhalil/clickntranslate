"""Arabic ONNX sessions may use the worker affinity only in the opt-in Windows path."""
import ctypes
import sys
from types import SimpleNamespace
from unittest import mock

import pytest

import rapidocr_models as models


PIXEL = 'CLICKNTRANSLATE_ARABIC_PIXEL_CHECK'
SCREEN = 'CLICKNTRANSLATE_ARABIC_SCREEN_CHECK'
THREADS = 'EngineConfig.onnxruntime.intra_op_num_threads'


class _Engine:
    def __init__(self, params):
        self.params = params


@pytest.fixture
def worker(monkeypatch):
    rapid = SimpleNamespace(EngineType=SimpleNamespace(ONNXRUNTIME='onnx'),
                            ModelType=SimpleNamespace(MOBILE='mobile'), OCRVersion=str)
    monkeypatch.setitem(sys.modules, 'rapidocr', rapid)
    monkeypatch.setattr(models, 'asset_path', lambda key, roots: key)
    monkeypatch.setattr(models, 'verify_model', lambda path, key: path)
    monkeypatch.setattr(models, 'sys', SimpleNamespace(platform='win32'))
    monkeypatch.setenv(PIXEL, '1')
    monkeypatch.setenv(SCREEN, '1')
    state = SimpleNamespace(mask=1)

    def read_affinity(current, process, system):
        assert current.value == ctypes.c_void_p(-1).value
        ctypes.cast(process, ctypes.POINTER(ctypes.c_size_t))[0] = state.mask
        ctypes.cast(system, ctypes.POINTER(ctypes.c_size_t))[0] = -1
        return 1

    state.query = mock.Mock(side_effect=read_affinity)
    kernel = SimpleNamespace(GetProcessAffinityMask=state.query)
    monkeypatch.setattr(ctypes, 'windll', SimpleNamespace(kernel32=kernel), raising=False)
    return state


@pytest.mark.parametrize('mask, expected', [(1 << 7, 1), (0b100010, 2), (7, None), (65535, None), (0, None)])
def test_worker_mask_controls_constructor_parameters(worker, mask, expected):
    worker.mask = mask
    params = models.create_engine(_Engine, 'ar-EG').params
    if expected is None:
        assert THREADS not in params
    else:
        assert params[THREADS] == expected
    assert params['Global.use_cls'] is False
    assert 'EngineConfig.onnxruntime.inter_op_num_threads' not in params


def test_arabic_model_group_supports_noncontiguous_high_bits(worker):
    worker.mask = (1 << (ctypes.sizeof(ctypes.c_size_t) * 8 - 1)) | 1
    assert models.create_engine(_Engine, 'fa').params[THREADS] == 2


@pytest.mark.parametrize('key, value', [(PIXEL, None), (SCREEN, None), (PIXEL, '0'), (SCREEN, 'true')])
def test_both_flags_must_be_explicit(worker, monkeypatch, key, value):
    if value is None:
        monkeypatch.delenv(key)
    else:
        monkeypatch.setenv(key, value)
    assert THREADS not in models.create_engine(_Engine, 'ar').params
    worker.query.assert_not_called()


@pytest.mark.parametrize('platform, language', [('linux', 'ar'), ('darwin', 'ar'), ('win32', 'en'),
                                               ('win32', 'ru'), ('win32', 'zh')])
def test_other_devices_and_recognizers_keep_their_defaults(worker, platform, language):
    models.sys.platform = platform
    assert THREADS not in models.create_engine(_Engine, language).params
    worker.query.assert_not_called()


@pytest.mark.parametrize('failure', [False, OSError('affinity unavailable'), AttributeError('missing API')])
def test_affinity_failure_preserves_onnx_default(worker, failure):
    worker.query.side_effect = failure if failure else None
    worker.query.return_value = 0
    assert THREADS not in models.create_engine(_Engine, 'ar').params
