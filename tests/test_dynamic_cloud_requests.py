"""Exercise the actual vision worker under the timed live-region scheduler."""
import json
from unittest.mock import Mock

import pytest

import api_ocr
from api_ocr import ApiOCRWorker
import api_providers as api
from ocr import create_position_ocr_worker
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


@pytest.fixture
def live_yandex(live_overlays, monkeypatch):
    from unittest.mock import MagicMock
    from types import SimpleNamespace
    from PyQt5 import QtGui
    import game_mode
    import ocr
    from test_dynamic_worker_admission import actual_tick
    from test_yandex_cloud import KEY, MODEL, PROVIDER

    def run(worker):
        worker.run()
        worker.finished.emit()

    monkeypatch.setattr(api_ocr, 'ApiOCRWorker', ApiOCRWorker)
    monkeypatch.setattr(ApiOCRWorker, 'start', run)
    monkeypatch.setattr(ocr, 'create_position_ocr_worker', create_position_ocr_worker)
    monkeypatch.setattr(ocr.FullScreenOCRWorker, 'start', run)
    key = Mock(return_value=KEY)
    monkeypatch.setattr(api, 'credential', key)
    clock = SimpleNamespace(monotonic=Mock(return_value=1000.0))
    monkeypatch.setattr(game_mode, 'time', clock)

    def start(fullscreen):
        overlay = live_overlays(fullscreen, direct=True)
        actual_tick(overlay, monkeypatch, fullscreen)
        overlay.config['ocr_engine'] = 'Yandex Cloud API'
        overlay.config['api_providers'] = {PROVIDER: dict(model=MODEL, vision=True, direct=True)}
        grab = Mock(return_value=QtGui.QPixmap.fromImage(frame(OLD)))
        monkeypatch.setattr(overlay, '_grab_screen' if fullscreen else '_grab_region', grab)
        reply = {'source': 'Bank', 'translation': 'Банк'}
        if fullscreen:
            reply = {'regions': [dict(reply, box=[10, 10, 100, 100]),
                                  dict(reply, box=[10, 200, 100, 300], translation='Берег')]}
        payload = {'choices': [{'message': {'content': json.dumps(reply)}}]}
        response = MagicMock(status_code=200, headers={})
        response.__enter__.return_value = response
        response.iter_content.return_value = [json.dumps(payload).encode()]
        session = Mock()
        session.post.return_value = response
        monkeypatch.setattr(api, '_session', lambda: session)
        return overlay, grab, session.post, response, clock.monotonic, key
    return start


def test_fullscreen_periodic_refresh_reuses_only_pixel_identical_cloud_layout(live_yandex):
    from PyQt5 import QtGui
    overlay, grab, post, _, _, key = live_yandex(True)
    for _ in range(61):
        overlay._scan_once()
    assert [block[5] for block in overlay._blocks] == ['Банк', 'Берег']
    assert post.call_count == 1
    image = frame(OLD)
    image.setPixel(image.width() - 1, image.height() - 1, 0xff000000)
    grab.return_value = QtGui.QPixmap.fromImage(image)
    overlay._unchanged_ticks = 100
    overlay._scan_once()
    assert post.call_count == 2
    key.return_value = 'AQVN' + 'y' * 36
    overlay._unchanged_ticks = 100
    overlay._scan_once()
    assert post.call_count == 3
    overlay._toggle_pause()
    overlay._toggle_pause()
    assert post.call_count == 4


@pytest.mark.parametrize('fullscreen', [False, True])
@pytest.mark.parametrize('status', [401, 403, 429])
def test_dynamic_denial_stops_screen_reads_until_retry_then_recovers(live_yandex, fullscreen, status):
    from PyQt5 import QtGui
    overlay, grab, post, response, clock, _ = live_yandex(fullscreen)
    response.status_code = status
    response.headers = {'Retry-After': '37'} if status == 429 else {}
    overlay._scan_once()
    assert post.call_count == 1
    if fullscreen:
        assert overlay._status_is_error
    else:
        assert not overlay.status_label.isHidden() and overlay.status_label.toolTip()
    for i in range(8):
        clock.return_value += 1
        grab.return_value = QtGui.QPixmap.fromImage(frame(NEW, dark=not bool(i % 2)))
        overlay._scan_once()
    assert post.call_count == grab.call_count == 1
    response.status_code = 200
    if status == 429:
        clock.return_value = 1036
        overlay._scan_once()
        assert post.call_count == 1
        clock.return_value = 1037
    else:
        clock.return_value = 1060
    overlay._scan_once()
    assert post.call_count == 2
    if fullscreen:
        assert not overlay._status_is_error and overlay._blocks[0][5] == 'Банк'
    else:
        assert overlay.status_label.isHidden() and overlay.translation_label.text() == 'Банк'


def test_fullscreen_first_empty_response_needs_an_independent_confirmation(live_yandex):
    overlay, _, post, response, _, _ = live_yandex(True)
    response.iter_content.return_value = [json.dumps({
        'choices': [{'message': {'content': '{"regions":[]}'}}]}).encode()]
    for _ in range(45):
        overlay._scan_once()
    assert post.call_count == 2
    assert not overlay._blocks


@pytest.mark.parametrize('fullscreen', [False, True])
def test_manual_resume_rechecks_connection_without_replaying_denied_frames(live_yandex, fullscreen):
    overlay, grab, post, response, _, _ = live_yandex(fullscreen)
    response.status_code = 403
    overlay._scan_once()
    response.status_code = 200
    overlay._scan_once()
    assert grab.call_count == 1
    overlay._toggle_pause()
    overlay._toggle_pause()
    overlay._scan_once()
    assert post.call_count == 2
    assert not overlay._ocr_busy
    if fullscreen:
        assert overlay._blocks[0][5] == 'Банк'
    else:
        assert overlay.translation_label.text() == 'Банк'
