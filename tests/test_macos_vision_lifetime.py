"""Use real image encoding and worker dispatch, without initiating a Mac permission prompt."""
from contextlib import nullcontext
import io
from types import SimpleNamespace
import sys
import threading
from unittest import mock

from PIL import Image
import pytest

import macos_ocr
import ocr


@pytest.fixture
def vision(monkeypatch):
    seen = []
    def decode(payload, size):
        assert size == len(payload)
        with Image.open(io.BytesIO(payload)) as frame:
            seen.append(frame.copy())
        return 'pixels'

    observation = mock.Mock()
    word = mock.Mock()
    word.string.return_value = 'Sample text'
    word.confidence.return_value = .95
    observation.topCandidates_.return_value = [word]
    observation.boundingBox.return_value = SimpleNamespace(
        origin=SimpleNamespace(x=.125, y=.25), size=SimpleNamespace(width=.5, height=.5))
    request, handler = mock.Mock(), mock.Mock()
    request.results.return_value = [observation]
    handler.performRequests_error_.return_value = (True, None)
    vision = mock.Mock()
    vision.VNRecognizeTextRequest.alloc.return_value.init.return_value = request
    vision.VNImageRequestHandler.alloc.return_value.initWithData_options_.return_value = handler
    monkeypatch.setitem(sys.modules, 'Vision', vision)
    monkeypatch.setitem(sys.modules, 'objc', SimpleNamespace(autorelease_pool=nullcontext))
    monkeypatch.setitem(sys.modules, 'Foundation', SimpleNamespace(
        NSData=SimpleNamespace(dataWithBytes_length_=decode)))
    monkeypatch.setattr(macos_ocr, 'supported_languages', lambda: ('en-US', 'ru-RU'))
    return SimpleNamespace(request=request, handler=handler, seen=seen)


@pytest.mark.parametrize('mode', ['RGB', 'RGBA', 'L'])
def test_vision_receives_the_same_pixels_without_copying_an_entire_rgb_frame(vision, mode):
    frame = Image.linear_gradient('L').resize((160, 80)).convert(mode)
    expected = frame.convert('RGB')
    with mock.patch.object(frame, 'convert', wraps=frame.convert) as convert:
        assert ocr._recognize_image_layout(frame, 'apple vision', 'ru') == [
            (20., 20., 80., 40., 'Sample text')]
        if mode == 'RGB':
            convert.assert_not_called()
    assert len(vision.seen) == 1
    assert vision.seen[0].mode == 'RGB' and expected.tobytes() == vision.seen[0].tobytes()
    vision.request.setRecognitionLanguages_.assert_called_once_with(['ru-RU', 'en-US'])


@pytest.mark.parametrize('gap, expected', [(11.9, '東京駅'), (12, '東京駅'), (12.1, '東京 駅')])
def test_vision_normalized_coordinates_keep_the_cjk_spacing_boundary(vision, gap, expected):
    from ocr_text_layout import ocr_text_from_items

    frame = Image.new('RGB', (1280, 720))
    # A 20-pixel high line 10 pixels below the top of a Vision frame.
    observations = []
    for x, word in ((10, '東京'), (34 + gap, '駅')):
        observation = mock.Mock()
        candidate = mock.Mock()
        candidate.string.return_value = word
        candidate.confidence.return_value = .95
        observation.topCandidates_.return_value = [candidate]
        observation.boundingBox.return_value = SimpleNamespace(
            origin=SimpleNamespace(x=x / frame.width, y=690 / frame.height),
            size=SimpleNamespace(width=24 / frame.width, height=20 / frame.height))
        observations.append(observation)
    vision.request.results.return_value = observations
    items = macos_ocr.recognize_image(frame, 'auto')
    layout = ocr._recognize_image_layout(frame, 'apple vision', 'auto')
    for paragraphs in (False, True):
        assert ocr_text_from_items(items, join_paragraphs=paragraphs) == expected
        blocks = ocr._group_screen_ocr_lines(layout, join_paragraphs=paragraphs)
        assert [row[4] for row in blocks] == [expected]


def test_unsupported_vision_language_does_not_encode_the_screenshot(vision):
    frame = Image.new('RGB', (32, 20))
    with pytest.raises(ValueError, match='does not support'):
        macos_ocr.recognize_image(frame, 'ar')
    assert not vision.seen
    vision.handler.performRequests_error_.assert_not_called()


@pytest.mark.parametrize('left,width', [(-.5, .25), (1.1, .25), (.25, -.1), (float('nan'), .3)])
def test_invalid_vision_geometry_keeps_the_words_but_never_draws_outside_the_frame(
        vision, left, width):
    observation = vision.request.results.return_value[0]
    rect = observation.boundingBox.return_value
    rect.origin.x, rect.size.width = left, width
    frame = Image.new('RGB', (32, 20))
    assert macos_ocr.recognize_image(frame, 'ru') == [(None, 'Sample text', .95)]
    assert ocr._recognize_image_layout(frame, 'apple vision', 'ru') == []


@pytest.mark.parametrize('kind', ['area', 'fullscreen'])
@pytest.mark.parametrize('stage', ['encoding', 'recognition'])
def test_cancelled_capture_does_not_start_the_next_native_step(vision, monkeypatch, kind, stage):
    frame = Image.new('RGB', (64, 40))
    stopped = threading.Event()
    if kind == 'area':
        worker = ocr.AppleVisionOCRWorker([('raw', frame), ('high', frame)], 'ru', 'selection', 'test')
        stop = worker.cancel
    else:
        worker = ocr.FullScreenOCRWorker(frame, 'ru', engine='apple vision', cancel_check=stopped.is_set)
        stop = stopped.set
    delivered = []
    worker.result_ready.connect(delivered.append)
    encode = Image.Image.save

    def save(*args, **kwargs):
        encode(*args, **kwargs)
        if stage == 'encoding':
            stop()

    def request(*_args):
        if stage == 'recognition':
            stop()
        return True, None

    monkeypatch.setattr(Image.Image, 'save', save)
    vision.handler.performRequests_error_.side_effect = request
    worker.run()
    assert not delivered
    assert getattr(worker, 'error_message', None) is None
    assert getattr(worker, 'failure_reason', None) is None
    assert vision.handler.performRequests_error_.call_count == int(stage == 'recognition')
    vision.request.results.assert_not_called()


@pytest.mark.skipif(sys.platform != 'darwin', reason='requires the native Vision framework')
def test_native_dark_frame_keeps_text_position_and_next_request_after_cancellation(monkeypatch):
    from PIL import ImageDraw, ImageFont

    frame = Image.new('RGB', (1100, 360), '#171322')
    font = ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial.ttf', 66)
    ImageDraw.Draw(frame).text((140, 223), 'OPEN SETTINGS', font=font, fill='white')
    stopped = threading.Event()
    save = frame.save

    def interrupt(*args, **kwargs):
        save(*args, **kwargs)
        stopped.set()

    with monkeypatch.context() as patch:
        patch.setattr(frame, 'save', interrupt)
        assert not ocr._recognize_image_layout(frame, 'apple vision', 'en', cancel_check=stopped.is_set)
    stopped.clear()
    result = ocr._recognize_image_layout(frame, 'apple vision', 'en', cancel_check=stopped.is_set)
    boxes = [(x, y, w, h) for x, y, w, h, word in result if 'SETTINGS' in word.upper()]
    assert boxes, result
    assert all(95 < x and 185 < y and x + w <= frame.width and y + h <= frame.height
               for x, y, w, h in boxes), boxes
