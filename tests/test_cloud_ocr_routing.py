"""The second step of image translation belongs to the same user request."""
from unittest.mock import Mock

import pytest
from PIL import Image

import api_providers as api
from api_ocr import ApiOCRWorker
import translater
from test_translation_chunks import isolated_translation


def _worker(monkeypatch, config):
    worker = ApiOCRWorker('openai', Image.new('RGB', (12, 8)), 'en', 'ru', config)
    output, failures = [], []
    worker.result_ready.connect(output.append)
    worker.failed.connect(failures.append)
    monkeypatch.setattr(api, 'recognize', lambda *_: api.VisionResult('Text from image', None))
    monkeypatch.setattr(api, 'credential', lambda *_: 'test-token')
    return worker, output, failures


def test_pending_ocr_cannot_use_another_server_after_profile_change(isolated_translation, monkeypatch):
    original = 'https://chosen.test/v1'
    config = {'translator_engine': 'openai-compatible', 'interface_language': 'ru',
              'api_providers': {'openai-compatible': {'url': original, 'model': 'chosen-model'}}}
    worker, output, failures = _worker(monkeypatch, config)
    config['api_providers']['openai-compatible'].update(url='https://other.test/v1', model='other-model')
    monkeypatch.setattr(translater, 'get_cached_translator_config', lambda: config)
    call = Mock(return_value={'choices': [{'message': {'content': 'Результат'}}]})
    monkeypatch.setattr(api, '_post', call)
    worker.run()
    assert not failures
    assert output == [api.VisionResult('Text from image', 'Результат')]
    call.assert_called_once()
    url, headers, body, cancel = call.call_args.args
    assert (url, body['model']) == (original + '/chat/completions', 'chosen-model')


@pytest.mark.parametrize('language', ['ru', 'ar', 'en'])
@pytest.mark.parametrize('code,reason', [
    (401, 'API key rejected'), (403, 'API access denied'), (429, 'API quota or rate limit reached'),
    (None, 'API connection failed or timed out. Check the address and network.'),
])
def test_translation_error_survives_ocr_handoff(isolated_translation, monkeypatch, language, code, reason):
    config = {'translator_engine': 'openai', 'interface_language': language,
              'api_providers': {'openai': {'model': 'test'}}}
    worker, output, failures = _worker(monkeypatch, config)
    monkeypatch.setattr(translater, 'get_cached_translator_config', lambda: config)
    failure = api.ProviderError(reason, status_code=code)
    call = Mock(side_effect=failure)
    monkeypatch.setattr(api, '_post', call)
    worker.run()
    call.assert_called_once()
    assert not output
    assert failures == [api.display_error(failure, language)]
    assert failures != [api.display_error(RuntimeError('unknown'), language)]
    if code == 403:
        assert '403' in failures[0]
