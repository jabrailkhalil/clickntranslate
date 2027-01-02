"""Small deterministic tests. No network, screenshots or saved credentials."""
import json
import sys
from unittest import mock

import pytest
from PIL import Image, ImageDraw
from PyQt5 import QtCore, QtGui, QtWidgets

import api_providers as api
import arabic_pixel_check as pixels
from translater import TranslationCancelledError

RIGHT = 'نَحْوَهُ'
WRONG = 'نَحْوُهُ'
PROVIDER = 'yandex-cloud'
URI = 'gpt://' + 'a' * 20 + '/qwen4-35b-a3b/latest'


@pytest.fixture(scope='module')
def application():
    return QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def sample():
    im = Image.new('RGB', (160, 64), 'white')
    ImageDraw.Draw(im).rectangle((25, 16, 130, 45), fill='black')
    return im


@pytest.fixture
def vision(monkeypatch):
    monkeypatch.setattr(api, '_ARABIC_PIXELS', True)
    monkeypatch.setattr(api, 'credential', lambda *_: 'AQVN' + 'x' * 36)

    def call(*, source='ar', model=URI, direct=False, text=WRONG, target='en', cancel=None, image=None):
        opts = dict(vision=True, direct=direct, model=model)
        conf = {'api_providers': {PROVIDER: opts}}
        content = json.dumps(dict(source=text, translation='as' if direct and target else None))
        raw = {'choices': [{'finish_reason': 'stop', 'message': {'content': content}}]}
        with mock.patch.object(api, '_post', return_value=raw) as post:
            out = api.recognize(PROVIDER, image or sample(), source, target, conf, cancel)
            post.assert_called_once()
            return out
    return call


@pytest.mark.parametrize('param', [
    {'source': 'en'}, {'source': 'auto'}, {'direct': True},
    {'model': URI.replace('qwen4', 'qwen3.6')},
    {'model': URI.replace('latest', 'experimental')},
    {'text': 'ملح'}, {'text': 'Hello'}, {'image': Image.new('RGB', (801, 80), 'white')},
])
def test_unrelated_route_bypasses_verifier(vision, param):
    if 'image' in param:
        param['image'].paste('black', (4, 4, 20, 20))
    with mock.patch.object(pixels, 'verified_word') as fn:
        result = vision(**param)
    assert result.source == param.get('text', WRONG)
    assert result.translation == ('as' if param.get('direct') else None)
    fn.assert_not_called()


def test_no_opt_in_no_call(monkeypatch, vision):
    monkeypatch.setattr(api, '_ARABIC_PIXELS', False)
    with mock.patch.object(pixels, 'verified_word') as fn:
        assert vision().source == WRONG
    fn.assert_not_called()


@pytest.mark.parametrize('target', ['en', None])
def test_only_confirmed_word_replaces_ocr(vision, target):
    with mock.patch.object(pixels, 'verified_word', return_value=RIGHT) as fn:
        assert vision(target=target) == api.VisionResult(RIGHT, None)
        assert fn.call_count == 1 and fn.call_args.args[1] == WRONG


def test_verification_before_wrap_normalization(vision):
    raw = '\n' + WRONG + ' '
    with mock.patch.object(pixels, 'verified_word', return_value=raw) as fn:
        vision(text=raw)
        assert fn.call_args.args[1] == raw


def test_unavailable_renderer_keeps_bytes(vision):
    with mock.patch.object(pixels, 'verified_word', side_effect=RuntimeError('renderer')):
        assert vision(target=None, text=WRONG).source == WRONG


def test_late_cancellation_propagates(vision):
    with mock.patch.object(pixels, 'verified_word', side_effect=TranslationCancelledError('test')):
        with pytest.raises(TranslationCancelledError):
            vision()
    stopped = []
    def cancel_now(*args):
        stopped.append(True)
        return RIGHT
    with mock.patch.object(pixels, 'verified_word', side_effect=cancel_now):
        with pytest.raises(TranslationCancelledError):
            vision(cancel=lambda: bool(stopped))


@pytest.mark.parametrize('word', ['', 'نحو', 'كُتُب كُتُب', 'اَُُل', 'هذا 123', WRONG + '\n', 'مَ' * 11])
def test_skip_outside_single_marked_word(application, word):
    with mock.patch.object(pixels, '_ink') as ink:
        assert pixels.verified_word(sample(), word) == word
        ink.assert_not_called()


def test_abstain_on_ambiguous_or_clipped_crop(application):
    transparent = sample().convert('RGBA')
    transparent.putalpha(240)
    edge = sample()
    edge.putpixel((0, 12), (0, 0, 0))
    faint = sample()
    faint.putpixel((8, 8), (230, 230, 230))
    low = sample().convert('L').point(lambda i: 224 if i == 0 else 255)
    with mock.patch.object(pixels, '_place') as match:
        for image in [transparent, edge, faint, low, Image.new('L', (801, 220))]:
            assert pixels.verified_word(image, WRONG) == WRONG
        match.assert_not_called()
        assert pixels.verified_word(sample(), WRONG, lambda: True) == WRONG
        match.assert_not_called()


def test_no_mark_erasure_even_before_pixel_matching():
    render = mock.Mock()
    assert not pixels._supported(RIGHT, RIGHT.replace('وَ', 'و'), None, render, None)
    render.assert_not_called()


def test_real_opaque_tahoma_crop_in_worker(application, vision):
    if 'Tahoma' not in QtGui.QFontDatabase().families():
        pytest.skip('Requires the benchmark font')
    pic = QtGui.QImage(352, 116, QtGui.QImage.Format_RGB32)
    pic.fill(QtGui.QColor('#1d2125'))
    painter = QtGui.QPainter(pic)
    try:
        font = QtGui.QFont('Tahoma')
        font.setPixelSize(29)
        painter.setFont(font)
        painter.setPen(QtGui.QColor('#f6f7fa'))
        painter.drawText(QtCore.QRect(1, 7, 336, 100), int(QtCore.Qt.AlignCenter), RIGHT)
    finally:
        painter.end()
    ptr = pic.constBits()
    ptr.setsize(pic.byteCount())
    image = Image.frombytes('RGB', (352, 116), bytes(ptr), 'raw', 'BGRX')
    class Worker(QtCore.QThread):
        def run(self):
            self.result = [pixels.verified_word(image, w) for w in (WRONG, RIGHT)]
    worker = Worker()
    worker.start()
    worker.wait()
    assert all(x in [WRONG, RIGHT] for x in worker.result)
    assert worker.result[1] == RIGHT
    if application.platformName() == 'offscreen' and QtCore.qVersion().startswith('5.15.'):
        assert worker.result[0] == RIGHT
    assert vision(image=image).source == worker.result[0]


@pytest.mark.skipif(sys.platform != 'win32', reason='Requires the Windows GDI renderer')
@pytest.mark.parametrize('quality,bg,fg,face,before,after', [
    (4, 33, 244, 'Tahoma', 'بِالشَّرْبِ', 'بِالشُّرْبِ'),
    (5, 243, 26, 'Arial', 'يَذْكُرُهُ', 'يَذْكُرَهُ'),
])
def test_gdi_pixel_evidence(application, vision, quality, bg, fg, face, before, after):
    from gdi_surface import Surface
    with Surface((bg,) * 3, (fg,) * 3, quality) as buf:
        image = buf.draw(after, face, 28)
        if image is None:
            pytest.skip('Test font unavailable')
        image = image.crop((80, 6, 432, 122))
    assert vision(image=image, text=before).source == after
    assert vision(image=image, text=after).source == after
    image.putpixel((13, 30), (116,) * 3)
    assert vision(image=image, text=before).source == before
    assert vision(image=image, text=after).source == after


@pytest.mark.skipif(sys.platform != 'win32', reason='Requires Windows')
def test_gdi_frees_resources_after_failure():
    from gdi_surface import Surface
    surface = Surface((255, 255, 255), (0, 0, 0), 4)
    with pytest.raises(ValueError):
        with surface:
            assert surface.draw(RIGHT, 'Definitely not an installed font 9001', 28) is None
            raise ValueError('injected')
    with pytest.raises(RuntimeError):
        surface.draw(RIGHT, 'Tahoma', 28)
