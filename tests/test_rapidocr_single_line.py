"""A simple caption may use recognition without page detection. Ambiguous text keeps the old pass."""
from types import SimpleNamespace
from unittest import mock

import numpy as np
import pytest

import rapidocr_models as models


def _result(text='Открой синюю дверь', score=.99):
    return (SimpleNamespace(boxes=None, scores=None), None,
            SimpleNamespace(txts=(text,), scores=(score,)), [])


class _Detector:
    def __init__(self, params):
        self.text_det = SimpleNamespace(limit_side_len=736)
        self.use_det = self.use_rec = self.use_cls = True
        self.return_word_box = False
        self.text_rec = None
        self.calls = []
        self.line = _result()
        self.regular = _result()

    def _load_det_model(self):
        return self.text_det

    def _load_rec_model(self):
        if self.text_rec is None:
            self.text_rec = object()
        return self.text_rec

    def detect_and_crop(self, img, op_record):
        return self._load_det_model().limit_side_len

    def run_ocr_steps(self, img, op_record):
        if not self.use_det:
            assert self.text_rec and not self.use_cls and self.use_rec
            self.calls.append('line')
            return self.line
        side = self.detect_and_crop(img, op_record)
        self.calls.append(side)
        assert 'padding_1' not in op_record
        op_record['padding_1'] = {'top': side, 'left': 0}
        return self.regular


def _engine(code):
    stub = SimpleNamespace(EngineType=SimpleNamespace(ONNXRUNTIME='onnx'),
                           ModelType=SimpleNamespace(MOBILE='mobile'), OCRVersion=str)
    with mock.patch.dict('sys.modules', rapidocr=stub), \
            mock.patch.object(models, 'asset_path', side_effect=lambda key, roots: key), \
            mock.patch.object(models, 'verify_model', side_effect=lambda path, key: path):
        return models.create_engine(_Detector, code)


def _line(background=16, size=28):
    image = np.full((92, 448, 3), background, dtype=np.uint8)
    for x in (34, 50, 70, 93, 128, 144, 164, 184):
        image[25:25 + size, x:x + 12] = 255 - background
    return image


@pytest.mark.parametrize('code', ['ru', 'ru-RU'])
@pytest.mark.parametrize('background', [16, 236])
def test_one_caption_gets_a_single_position_without_loading_the_page_detector(code, background):
    engine = _engine(code)
    meta = {'preprocess': {'ratio_h': 1., 'ratio_w': 1.}}
    with mock.patch.object(engine, '_load_det_model', side_effect=AssertionError):
        steps = engine.run_ocr_steps(_line(background), meta)
    assert steps is engine.line and engine.calls == ['line']
    assert steps[0].boxes.tolist() == [[[34, 25], [196, 25], [196, 53], [34, 53]]]
    assert steps[0].scores == [1.]
    assert set(meta) == {'preprocess'}
    assert engine.text_det.limit_side_len == 736
    assert engine.use_cls and engine.use_det
    rec = engine.text_rec
    assert engine.run_ocr_steps(_line(size=13), {}) is engine.regular
    assert engine.calls == ['line', 448]
    assert engine.text_rec is rec


@pytest.mark.parametrize('unreliable', [
    _result(''), _result('Да'), _result('Иди'), _result('Нажми Shift'), _result('Выйти B лес'),
    _result('123 456'), _result('Открой дверь', .90), _result('Открой дверь', float('nan')),
    (None, None, SimpleNamespace(txts=None, scores=[]), []),
    (None, None, SimpleNamespace(txts=('Один', 'два'), scores=[.99, .99]), []),
])
def test_uncertain_line_uses_original_coordinates_and_padding(unreliable):
    engine = _engine('ru')
    engine.line = unreliable
    meta = {}
    assert engine.run_ocr_steps(_line(), meta) is engine.regular
    assert engine.calls == ['line', 448]
    assert meta == {'padding_1': {'top': 448, 'left': 0}}


def test_disjoint_columns_and_requests_for_word_boxes_still_use_detection():
    engine = _engine('ru')
    two_columns = _line()
    two_columns[30:57, 310:330] = 220
    engine.run_ocr_steps(two_columns, {})
    engine.return_word_box = True
    engine.run_ocr_steps(_line(), {})
    assert engine.calls == [448, 448]


@pytest.mark.parametrize('code,side', [('en', 448), ('ru', 448), ('uk', 448), ('ar', 192)])
def test_keep_existing_profiles_for_other_scripts_multiline_text_and_small_print(code, side):
    engine = _engine(code)
    image = _line()
    if code == 'ru':
        image[62:89, 46:65] = 213
    engine.run_ocr_steps(image, {})
    assert engine.calls == [side]
    for img in (np.zeros((768, 1360, 3), dtype=np.uint8), np.zeros((160, 162, 3), dtype=np.uint8)):
        engine.run_ocr_steps(img, {})
    assert engine.calls[1:] == [736, 736]


@pytest.mark.parametrize("kind", ["status_dot", "square"])
def test_do_not_turn_a_status_icon_next_to_a_caption_into_punctuation(kind):
    import cv2
    image = np.roll(_line(), 30, axis=1)
    if kind == "status_dot":
        cv2.circle(image, (28, 40), 20, (253, 253, 253), -1)
    else:
        image[20:60, 8:48] = 254
    engine = _engine("ru")
    engine.run_ocr_steps(image, {})
    assert engine.calls == [448]


def test_wide_strips_do_not_allocate_connected_component_maps():
    image = np.tile(_line(), (1, 6, 1))
    with mock.patch("cv2.connectedComponentsWithStats", side_effect=AssertionError):
        assert models._large_single_line(image) is None


def test_empty_photographic_or_low_contrast_surface_is_not_a_simple_line():
    engine = _engine('ru')
    noisy = np.random.default_rng(42).integers(0, 256, (84, 635, 3), dtype=np.uint8)
    gradient = _line()
    gradient[0, 0] = 225
    for image in (_line(120), np.zeros_like(gradient), noisy, gradient):
        engine.run_ocr_steps(image, {})
    assert engine.calls == [448] * 4
