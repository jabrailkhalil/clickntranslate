"""Cloud OCR cancellation, transport faults and recovery without a live service."""
from unittest.mock import Mock, MagicMock

import pytest
import requests

import api_providers as api
from api_ocr import ApiOCRWorker
from ocr import FullScreenOCRWorker
from test_desktop_ux import app
from test_live_vision_contract import _reply
from test_yandex_cloud import KEY, PROVIDER, config
from translater import TranslationCancelledError
from vision_samples import sample_image


@pytest.mark.parametrize('screen', [False, True])
def test_cancel_before_qthread_start_skips_credentials_and_network(app, monkeypatch, config, screen):
    image = sample_image((32, 32))
    if screen:
        worker = FullScreenOCRWorker(image, 'en', engine='yandex cloud api')
        worker.request_config = config
    else:
        worker = ApiOCRWorker(PROVIDER, image, 'en', 'ru', config)
    output = []
    worker.result_ready.connect(output.append)
    if not screen:
        worker.failed.connect(output.append)
    key, post = Mock(return_value=KEY), Mock()
    monkeypatch.setattr(api, 'credential', key)
    monkeypatch.setattr(api, '_post', post)
    worker.requestInterruption() if screen else worker.cancel()
    worker.start()
    assert worker.wait(5000)
    app.processEvents()
    key.assert_not_called()
    post.assert_not_called()
    assert not output


@pytest.mark.parametrize('error', [requests.ReadTimeout, requests.ConnectTimeout, requests.ConnectionError])
@pytest.mark.parametrize('cancelled', [False, True])
def test_pending_cancellation_takes_precedence_over_a_late_connection_failure(monkeypatch, error, cancelled):
    def fail(*args, **kwargs):
        raise error('private content echoed by transport')

    session = Mock()
    session.post.side_effect = fail
    monkeypatch.setattr(api, '_session', lambda: session)
    with pytest.raises(TranslationCancelledError if cancelled else api.ProviderError) as failure:
        api._post('https://example.test', {}, {}, lambda: cancelled and session.post.called)
    session.post.assert_called_once()
    assert 'private' not in str(failure.value)
    if not cancelled:
        assert 'сеть' in api.display_error(failure.value, 'ru')


@pytest.mark.parametrize('status', [408, 504])
def test_gateway_timeout_keeps_the_status_and_reports_a_connection_problem(monkeypatch, status):
    response = MagicMock(status_code=status)
    response.__enter__.return_value = response
    session = Mock()
    session.post.return_value = response
    monkeypatch.setattr(api, '_session', lambda: session)
    with pytest.raises(api.ProviderError) as failure:
        api._post('https://example.test', {}, {})
    assert failure.value.status_code == status
    session.post.assert_called_once()
    assert 'сеть' in api.display_error(failure.value, 'ru')
    response.iter_content.assert_not_called()


@pytest.mark.parametrize('source', ['', '  \n'])
def test_translation_without_source_cannot_become_a_successful_ocr_result(config, monkeypatch, source):
    post = Mock(return_value=_reply({'source': source, 'translation': 'Invented caption'}))
    monkeypatch.setattr(api, '_post', post)
    with pytest.raises(api.ProviderError, match='invalid recognition'):
        api.recognize(PROVIDER, sample_image((32, 32)), 'en', 'ru', config)
    post.assert_called_once()


@pytest.mark.parametrize('bad', [None, '', 'abc', '-3', '1.0', '0' * 256, '5\nsec'])
def test_bad_retry_delay_is_not_reflected_or_used(bad):
    from api_ocr import retry_delay
    delay = api._retry_after_seconds(bad)
    assert delay is None
    assert retry_delay(api.ProviderError('quota', status_code=429, retry_after=delay)) == 30


def test_http_date_retry_delay():
    from datetime import datetime, timezone, timedelta
    from email.utils import format_datetime
    deadline = datetime.now(timezone.utc) + timedelta(seconds=120)
    assert 115 <= api._retry_after_seconds(format_datetime(deadline, usegmt=True)) <= 120


@pytest.mark.parametrize('status', [200, 403, 429])
def test_cancel_after_connect_closes_response_before_reading_any_bytes(monkeypatch, status):
    response = MagicMock(status_code=status)
    response.__enter__.return_value = response
    session = Mock()
    session.post.return_value = response
    monkeypatch.setattr(api, '_session', lambda: session)
    with pytest.raises(TranslationCancelledError):
        api._post('https://example.test', {}, {}, lambda: session.post.called)
    response.iter_content.assert_not_called()
    response.__exit__.assert_called_once()
