"""Live cloud OCR with synthetic frames and a fully local provider transport."""
import json

import pytest
from PyQt5 import QtGui

from test_desktop_ux import app
from test_dynamic_cloud_requests import live_yandex
from test_dynamic_session_boundaries import live_overlays
from test_yandex_cloud import MODEL, PROVIDER


def reply(response, fullscreen, source='', translation=''):
    data = dict(source=source, translation=translation)
    if fullscreen:
        data = dict(regions=[dict(data, box=[10, 10, 100, 100])] if source else [])
    payload = {'choices': [{'message': {'content': json.dumps(data)}}]}
    response.iter_content.return_value = [json.dumps(payload).encode()]


def ticks(overlay, count=61):
    for _ in range(count):
        overlay._scan_once()


def edit_one_pixel(grab):
    image = grab.return_value.toImage()
    image.setPixel(image.width() - 1, image.height() - 1, 0xff000000)
    grab.return_value = QtGui.QPixmap.fromImage(image)


@pytest.mark.parametrize('fullscreen', [False, True])
@pytest.mark.parametrize('change', ['pixel', 'model', 'key'])
def test_previous_blank_cannot_confirm_a_missed_read_of_a_new_request(live_yandex, fullscreen, change):
    overlay, grab, post, response, _, key = live_yandex(fullscreen)
    reply(response, fullscreen)
    ticks(overlay)
    assert post.call_count == 2
    if change == 'pixel':
        edit_one_pixel(grab)
    elif change == 'model':
        overlay.config['api_providers'][PROVIDER]['model'] = MODEL.replace('a' * 20, 'b' * 20)
    else:
        key.return_value = 'AQVN' + 'y' * 36
    # First read of the new request misses the text. A second independent
    # read of that exact image and connection must still be possible.
    overlay._unchanged_ticks = 100
    overlay._scan_once()
    assert post.call_count == 3
    reply(response, fullscreen, 'Bank', 'Банк')
    ticks(overlay)
    if fullscreen:
        assert [block[5] for block in overlay._blocks] == ['Банк']
    else:
        assert overlay.translation_label.text() == 'Банк'
    assert post.call_count == 4


def test_filtered_fullscreen_noise_stops_billing_after_two_reads(live_yandex):
    overlay, grab, post, response, _, _ = live_yandex(True)
    reply(response, True, '.', '.')
    ticks(overlay)
    assert not overlay._blocks
    assert post.call_count == 2
    edit_one_pixel(grab)
    reply(response, True, '猫', 'Кот')
    ticks(overlay)
    assert [block[5] for block in overlay._blocks] == ['Кот']
    assert post.call_count == 3


def test_failed_empty_confirmation_does_not_retry_on_every_tick(live_yandex):
    overlay, _, post, response, _, _ = live_yandex(False)
    reply(response, False)
    overlay._scan_once()
    response.status_code = 504
    ticks(overlay, 8)
    assert post.call_count == 2
    response.status_code = 200
    reply(response, False, 'Bank', 'Банк')
    ticks(overlay)
    assert overlay.translation_label.text() == 'Банк'
    assert post.call_count == 3


@pytest.mark.parametrize('fullscreen', [False, True])
def test_pause_discards_a_pending_empty_confirmation(live_yandex, fullscreen):
    overlay, _, post, response, _, _ = live_yandex(fullscreen)
    reply(response, fullscreen)
    overlay._scan_once()
    overlay._toggle_pause()
    overlay._toggle_pause()
    if not fullscreen:
        overlay._scan_once()
    assert post.call_count == 2
    reply(response, fullscreen, 'Bank', 'Банк')
    overlay._scan_once()
    if fullscreen:
        assert [block[5] for block in overlay._blocks] == ['Банк']
    else:
        assert overlay.translation_label.text() == 'Банк'
    assert post.call_count == 3


@pytest.mark.parametrize('fullscreen', [False, True])
def test_key_rotation_during_request_discards_old_result_and_retries(live_yandex, fullscreen):
    overlay, _, post, response, _, key = live_yandex(fullscreen)

    def rotate(*args, **kwargs):
        key.return_value = 'AQVN' + 'y' * 36
        return response

    post.side_effect = rotate
    overlay._scan_once()
    assert not overlay._ocr_busy and post.call_count == 1
    if fullscreen:
        assert not overlay._blocks
    else:
        assert not overlay.translation_label.text()
    post.side_effect = None
    reply(response, fullscreen, 'Bank', 'Берег')
    ticks(overlay)
    if fullscreen:
        assert [block[5] for block in overlay._blocks] == ['Берег']
    else:
        assert overlay.translation_label.text() == 'Берег'
    assert post.call_count == 2


@pytest.mark.parametrize('change', ['pixel', 'model', 'target'])
def test_same_caption_honours_new_request_settings_and_ignores_idle_rephrasing(live_yandex, change):
    overlay, grab, post, response, _, _ = live_yandex(False)
    overlay._scan_once()
    assert overlay.translation_label.text() == 'Банк'
    if change == 'pixel':
        edit_one_pixel(grab)
    elif change == 'model':
        overlay.config['api_providers'][PROVIDER]['model'] = MODEL.replace('a' * 20, 'b' * 20)
    else:
        overlay.target_language = 'fr'
    reply(response, False, 'Bank', 'Banque' if change == 'target' else 'Берег')
    ticks(overlay)
    assert post.call_count == 2
    expected = {'pixel': 'Банк', 'model': 'Берег', 'target': 'Banque'}
    assert overlay.translation_label.text() == expected[change]
