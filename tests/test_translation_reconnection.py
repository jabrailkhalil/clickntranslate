"""Operation-scoped transport failures, quotas, reconnection and provider choice."""
import json
import threading
from types import SimpleNamespace
from unittest import mock

import pytest
import requests

import api_providers as api
import document_translation as documents
import translater
from test_api_document_failures import api_config, response as api_response
from test_translation_chunks import configured_libre, isolated_translation


def _reply(status, payload=None):
    reply = requests.Response()
    reply.status_code = status
    reply.url = 'https://mock.invalid/translate?q=PRIVATE_SOURCE'
    reply.headers['Content-Type'] = 'application/json'
    reply._content = json.dumps(payload or {}, ensure_ascii=False).encode()
    return reply


def _session(monkeypatch, operation):
    request = mock.Mock(side_effect=operation)
    monkeypatch.setattr(translater, '_get_http_session', lambda: SimpleNamespace(get=request, post=request))
    return request


@pytest.mark.parametrize('engine', ['google', 'mymemory', 'lingva', 'libretranslate'])
@pytest.mark.parametrize('failure', ['timeout', 'connection', 'denied'])
def test_transport_diagnostics_do_not_repeat_source_or_url_and_next_operation_can_recover(
        configured_libre, monkeypatch, engine, failure):
    state = {'down': True}

    def call(*args, **kwargs):
        if state['down']:
            if failure == 'timeout':
                raise requests.Timeout()
            if failure == 'connection':
                raise requests.ConnectionError('Connection failed for /translate?q=PRIVATE_SOURCE')
            return _reply(403, {'error': 'Access denied'})
        return _reply(200, {
            'google': [[['Bonjour', 'Hello']]],
            'mymemory': {'responseStatus': 200, 'responseData': {'translatedText': 'Bonjour'}},
            'lingva': {'translation': 'Bonjour'}, 'libretranslate': {'translatedText': 'Bonjour'},
        }[engine])

    request = _session(monkeypatch, call)
    offline_fallback = mock.Mock()
    monkeypatch.setattr(translater, 'hymt_translate', offline_fallback)
    output, results = documents.translate_document_text('Hello', 'en', 'fr', provider_engine=engine)
    assert results[0].error and output.strip()
    assert 'PRIVATE_SOURCE' not in results[0].error and 'PRIVATE_SOURCE' not in output
    assert translater._TranslationCache('en', 'fr').get('Hello', engine) is None
    state['down'] = False
    assert translater.translate_text('Hello', 'en', 'fr', engine=engine) == 'Bonjour'
    attempts = request.call_count
    state['down'] = True
    assert translater.translate_text('Hello', 'en', 'fr', engine=engine) == 'Bonjour'
    assert request.call_count == attempts
    offline_fallback.assert_not_called()


@pytest.mark.parametrize('path', [False, True])
@pytest.mark.parametrize('status', [401, 403, 429])
def test_lingva_denied_instances_stop_repeated_document_requests_but_keep_the_cache(
        isolated_translation, monkeypatch, status, path):
    request = _session(monkeypatch, lambda *_args, **_kw: _reply(status, {'error': 'Temporarily denied'}))
    cache = translater._TranslationCache('en', 'fr')
    cache.save('Cached.', 'Déjà traduit.', 'lingva')
    values = ['First/line' if path else 'First.', 'Second.', 'Cached.', 'Last.']
    result = list(translater.iter_translate_texts(values, 'en', 'fr', engine='lingva'))
    assert request.call_count == 2  # one attempt per endpoint
    assert result[2] == (2, 'Déjà traduit.', '')
    assert result[0][2] and result[0][2] == result[1][2] == result[3][2]


@pytest.mark.parametrize('engine', ['google', 'lingva'])
@pytest.mark.parametrize('document', [False, True])
def test_quota_hit_once_per_endpoint_and_only_for_this_operation(
        isolated_translation, monkeypatch, engine, document):
    primary = 'translate.googleapis.com' if engine == 'google' else 'lingva.vercel.app'
    contacted = []
    limited = True

    def call(url, **kwargs):
        first = primary in url
        contacted.append(first)
        if first and limited:
            return _reply(429)
        if engine == 'google':
            return _reply(200, [[['Recovered']]] if first else ['Backup'])
        return _reply(200, {'translation': 'Recovered' if first else 'Backup'})

    _session(monkeypatch, call)
    if document:
        rows = list(translater.iter_translate_texts(['First', 'Second', 'Third'], 'en', 'fr', engine=engine))
        assert [row[1] for row in rows] == ['Backup'] * 3
    else:
        result = translater.translate_text('a' * 1500 + 'b' * 1500 + 'c', 'en', 'fr', engine=engine)
        assert result == 'Backup' * 3
    assert contacted == [True, False, False, False]
    limited = False
    assert translater.translate_text('New operation', 'en', 'fr', engine=engine) == 'Recovered'
    assert contacted[-1] is True


@pytest.mark.parametrize('code', [456, 529])
@pytest.mark.parametrize('service', ['https://api.deepl.com/v2', 'https://api-free.deepl.com/v2'])
def test_deepl_limits_block_the_tail_and_keep_the_original_code(api_config, monkeypatch, code, service):
    api_config['api_providers']['deepl']['url'] = service
    post = mock.Mock(side_effect=lambda *_a, **_kw: api_response(code))
    monkeypatch.setattr(api, '_session', lambda: SimpleNamespace(post=post))
    rows = list(translater.iter_translate_texts(['One', 'Two', 'Three'], 'en', 'fr', engine='DeepL API'))
    post.assert_called_once()
    assert all('лимит' in row[2] for row in rows)
    with pytest.raises(api.ProviderError) as failure:
        translater.translate_text('Next operation', 'en', 'fr', engine='deepl')
    assert failure.value.status_code == code and post.call_count == 2


@pytest.mark.parametrize('engine', ['argos', 'hymt'])
def test_missing_offline_runtime_stops_only_this_operation_without_online_fallback(
        isolated_translation, monkeypatch, engine):
    monkeypatch.setattr(translater, '_argos_document_worker_supported', lambda: False)
    monkeypatch.setattr(translater, '_managed_argos_runtime', lambda: None)
    monkeypatch.setattr(translater, 'argos_runtime_available', lambda: True)
    backend = mock.Mock(side_effect=translater.OfflineProviderUnavailable(
        engine, 'en', 'fr', 'Local model missing', component='runtime'))
    monkeypatch.setattr(translater, '_try_argos_translate' if engine == 'argos' else 'hymt_translate', backend)
    network = _session(monkeypatch, AssertionError('No provider switch'))
    cache = translater._TranslationCache('en', 'fr')
    cache.save('Cached.', 'Conservé.', engine)
    rows = list(translater.iter_translate_texts(['First', 'Cached.', 'Last'], 'en', 'fr', engine=engine))
    backend.assert_called_once()
    assert rows[0][2] == rows[2][2] == 'Local model missing'
    assert rows[1] == (1, 'Conservé.', '')
    backend.side_effect = None
    backend.return_value = 'Installed'
    assert translater.translate_text('First', 'en', 'fr', engine=engine) == 'Installed'
    network.assert_not_called()


def test_ordinary_lingva_outage_does_not_disable_future_document_parts(isolated_translation, monkeypatch):
    request = _session(monkeypatch, [_reply(503), _reply(502), _reply(200, {'translation': 'Rétabli'})])
    rows = list(translater.iter_translate_texts(['Failure', 'Recovered'], 'en', 'fr', engine='lingva'))
    assert rows[0][2] and rows[1] == (1, 'Rétabli', '') and request.call_count == 3


def test_cancellation_between_lingva_instances_has_priority(isolated_translation, monkeypatch):
    cancel = threading.Event()

    def reject(*args, **kwargs):
        cancel.set()
        return _reply(429)

    request = _session(monkeypatch, reject)
    with pytest.raises(translater.TranslationCancelledError):
        list(translater.iter_translate_texts(['First', 'Second'], 'en', 'fr',
                                            engine='lingva', cancel_callback=cancel.is_set))
    request.assert_called_once()
