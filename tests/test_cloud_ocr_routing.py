"""The second step of image translation belongs to the same user request."""
from unittest.mock import Mock

import pytest
from PIL import Image

import api_providers as api
from api_ocr import ApiOCRWorker
import translater
from test_translation_chunks import isolated_translation
from test_fullscreen_positioning import application, controlled_overlay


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


@pytest.mark.parametrize('direct', [True, False])
def test_fullscreen_request_uses_capture_profile_for_pixels_and_text(
        controlled_overlay, isolated_translation, monkeypatch, direct):
    import json
    from unittest.mock import patch
    from PyQt5 import QtCore, QtGui
    import ocr
    config = {'ocr_engine': 'Custom API', 'translator_engine': 'openai-compatible',
              'interface_language': 'ru', 'history': False, 'api_providers': {
                  'openai-compatible': {'url': 'https://chosen.test/v1', 'model': 'old',
                                        'vision': True, 'direct': direct}}}
    monkeypatch.setattr(ocr, 'get_cached_ocr_config', lambda: config)
    monkeypatch.setattr(translater, 'get_cached_translator_config', lambda: config)
    monkeypatch.setattr(ocr, '_launch_capture_worker', lambda *_: None)
    monkeypatch.setattr(api, 'credential', lambda *_: 'test-token')
    reply = {'regions': [{'source': 'Hello', 'box': [40, 100, 800, 360],
                          'translation': 'Привет' if direct else None}]}
    def ok(value):
        return {'choices': [{'finish_reason': 'stop', 'message': {'content': value}}]}
    call = Mock(side_effect=[ok(json.dumps(reply)), ok('Привет')])
    monkeypatch.setattr(api, '_post', call)
    owner = controlled_overlay
    owner.screenshot = QtGui.QPixmap(200, 80)
    owner.screenshot.fill(QtCore.Qt.white)
    painter = QtGui.QPainter(owner.screenshot)
    painter.drawText(10, 30, 'Hello')
    painter.end()
    owner._restart_translation_from_controls()
    worker = owner.ocr_worker
    config['api_providers']['openai-compatible'].update(url='https://other.test/v1', model='new')
    try:
        with patch('threading.Thread.start', lambda task: task.run()):
            worker.run()
        assert [(request.args[0], request.args[2]['model']) for request in call.call_args_list] == [
            ('https://chosen.test/v1/chat/completions', 'old')] * (1 if direct else 2)
        assert [x[1:] for x in owner.translated_blocks] == [('Hello', 'Привет')]
    finally:
        worker.finished.emit()


def test_fullscreen_access_denied_is_localized_without_server_details(controlled_overlay, monkeypatch):
    from PyQt5 import QtCore, QtGui
    import ocr
    config = {'ocr_engine': 'OpenAI API', 'interface_language': 'ru', 'api_providers': {
        'openai': {'model': 'test', 'vision': True, 'direct': True}}}
    monkeypatch.setattr(ocr, 'get_cached_ocr_config', lambda: config)
    monkeypatch.setattr(ocr, '_launch_capture_worker', lambda *_: None)
    monkeypatch.setattr(api, 'credential', lambda *_: 'test-token')
    call = Mock(side_effect=api.ProviderError('private server detail', status_code=403))
    monkeypatch.setattr(api, '_post', call)
    owner = controlled_overlay
    owner.screenshot = QtGui.QPixmap(200, 80)
    owner.screenshot.fill(QtCore.Qt.white)
    painter = QtGui.QPainter(owner.screenshot)
    painter.drawText(10, 30, 'Hello')
    painter.end()
    owner._restart_translation_from_controls()
    worker = owner.ocr_worker
    try:
        worker.run()
        assert '403' in owner.error_message and 'Доступ запрещён' in owner.error_message
        assert 'private' not in owner.error_message and 'test-token' not in owner.error_message
        assert not owner.translated_blocks and not owner.loading
        call.assert_called_once()
    finally:
        worker.finished.emit()
