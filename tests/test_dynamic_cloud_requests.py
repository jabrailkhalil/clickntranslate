"""Exercise the actual vision worker under the timed live-region scheduler."""
import json
from unittest.mock import Mock

import pytest

import api_ocr
from api_ocr import ApiOCRWorker
import api_providers as api
from test_desktop_ux import app
from test_dynamic_periodic_freshness import frame, NEW, OLD
from test_dynamic_session_boundaries import live_overlays


def answer(text):
    content = json.dumps({'source': text, 'translation': 'T:' + text if text else ''})
    return {'output': [{'type': 'message', 'content': [{'type': 'output_text', 'text': content}]}]}


@pytest.fixture
def live_cloud(live_overlays, monkeypatch):
    def run_to_completion(worker):
        worker.run()
        worker.finished.emit()

    monkeypatch.setattr(api_ocr, 'ApiOCRWorker', ApiOCRWorker)
    monkeypatch.setattr(ApiOCRWorker, 'start', run_to_completion)
    post = Mock(return_value=answer(OLD))
    secret = Mock(return_value='fake-credential')
    monkeypatch.setattr(api, 'credential', secret)
    monkeypatch.setattr(api, '_post', post)
    overlay = live_overlays(direct=True)
    overlay.config['api_providers']['openai']['model'] = 'test'
    def ticks(image, count=1):
        for _ in range(count):
            overlay._process_frame(image)
    return overlay, ticks, post, secret


def test_identical_region_avoids_repeat_billing_but_keeps_tiny_edit_confirmation(live_cloud):
    overlay, ticks, post, _ = live_cloud
    before, after = frame(OLD), frame(NEW)
    ticks(before, 61)
    assert overlay.translation_label.text() == 'T:' + OLD
    assert post.call_count == 1
    post.return_value = answer(NEW)
    ticks(after, 12)
    assert overlay.translation_label.text() == 'T:' + OLD
    ticks(after, 24)
    assert overlay.translation_label.text() == 'T:' + NEW
    assert post.call_count == 3


def test_fresh_request_after_error_key_change_and_session_pause(live_cloud):
    overlay, ticks, post, secret = live_cloud
    image = frame(OLD)
    post.side_effect = [api.ProviderError('API connection failed'), answer(OLD), answer(OLD), answer(OLD)]
    ticks(image, 25)
    assert overlay.translation_label.text() == 'T:' + OLD
    assert post.call_count == 2
    secret.return_value = 'rotated'
    ticks(image, 24)
    assert post.call_count == 3
    overlay._toggle_pause()
    overlay._toggle_pause()
    ticks(image)
    assert post.call_count == 4


def test_yandex_real_qthread_tracks_entire_image_and_connection(live_overlays, app, monkeypatch):
    # Exercise queued result / finished ordering rather than calling run() inline.
    from threading import get_ident
    from test_yandex_cloud import KEY, MODEL, PROVIDER
    monkeypatch.setattr(api_ocr, 'ApiOCRWorker', ApiOCRWorker)
    overlay = live_overlays(direct=True)
    overlay.config['ocr_engine'] = 'Yandex Cloud API'
    profile = dict(model=MODEL, vision=True, direct=True)
    overlay.config['api_providers'] = {PROVIDER: profile}
    monkeypatch.setattr(api, 'credential', lambda *_: KEY)
    requests = []

    def respond(url, headers, body, cancel):
        requests.append((get_ident(), body['model']))
        content = json.dumps(dict(source=OLD, translation='OK'))
        return {'choices': [{'finish_reason': 'stop', 'message': {'content': content}}]}
    monkeypatch.setattr(api, '_post', respond)
    image = frame(OLD)

    def scan():
        overlay._unchanged_ticks = 100
        overlay._process_frame(image)
        worker = overlay._active_ocr_worker
        assert worker is not None and worker.wait(5000)
        app.processEvents()
        assert overlay._active_ocr_worker is None
        assert overlay.translation_label.text() == 'OK'

    scan()
    scan()
    assert len(requests) == 1
    # Change just the last pixel in the second block of the original RGB buffer.
    image.setPixel(image.width() - 1, image.height() - 1, 0xff000000)
    scan()
    assert len(requests) == 2
    profile['model'] = MODEL.replace('a' * 20, 'b' * 20)
    scan()
    assert [model for _, model in requests] == [MODEL, MODEL, profile['model']]
    assert all(tid != get_ident() for tid, _ in requests)


def test_stable_empty_region_requires_confirmation_then_waits_for_new_pixels(live_cloud):
    overlay, ticks, post, _ = live_cloud
    post.return_value = answer('')
    background = frame('')
    background.setPixel(5, 5, 0xff556688)  # Nonuniform backdrop, empty model response.
    ticks(background, 50)
    assert post.call_count == 2
    post.return_value = answer(NEW)
    ticks(frame(NEW, dark=True))
    assert overlay.translation_label.text() == 'T:' + NEW
    assert post.call_count == 3
