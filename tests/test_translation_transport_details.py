"""Use Requests' real preparation/redirect logic with a memory-only adapter."""
import json
from urllib.parse import quote, quote_plus

import pytest
import requests

import translater
from test_translation_chunks import isolated_translation
from test_translation_reconnection import _reply


_PRIVATE = 'Not for logs · личный текст'
_KEY = 'fake-private-api-key'
_URL = 'https://provider.invalid/private-path'


class FixtureAdapter(requests.adapters.BaseAdapter):
    def __init__(self):
        self.sent = []
        self.respond = None

    def send(self, request, **_kwargs):
        self.sent.append(request)
        reply = self.respond(request)
        reply.request = request
        reply.url = request.url
        reply._content_consumed = True
        return reply

    def close(self):
        pass


@pytest.fixture
def transport(isolated_translation, monkeypatch):
    adapter = FixtureAdapter()
    with requests.Session() as session:
        session.trust_env = False
        session.mount('http://', adapter)
        session.mount('https://', adapter)
        monkeypatch.setattr(translater, '_get_http_session', lambda: session)
        monkeypatch.setenv('CLICKNTRANSLATE_LIBRETRANSLATE_URL', _URL)
        monkeypatch.setenv('CLICKNTRANSLATE_LIBRETRANSLATE_API_KEY', _KEY)
        yield adapter


@pytest.mark.parametrize('message', [
    _PRIVATE, 'API key rejected ' + _KEY, {'message': _PRIVATE}, 'Bad request ' + quote(_PRIVATE),
    ['secret', _PRIVATE], '<html>' + _PRIVATE + '</html>',
])
def test_server_error_detail_has_no_untrusted_echo(message):
    value = translater._server_error_detail(_reply(403, {'error': message}))
    assert value in {'HTTP 403', 'API key rejected'}


@pytest.mark.parametrize('provider', ['google', 'mymemory', 'lingva', 'libretranslate'])
@pytest.mark.parametrize('status', [401, 403, 429])
def test_real_prepared_http_denials_preserve_status_without_text_keys_or_private_urls(
        transport, provider, status):
    transport.respond = lambda request: _reply(status, {
        'message': f'API key rejected {_KEY}. Source: {_PRIVATE}. URL: {request.url}',
    })
    with pytest.raises(Exception) as failed:
        translater.translate_text(_PRIVATE, 'en', 'fr', engine=provider)
    assert translater._provider_status_code(failed.value) == status
    assert f'HTTP {status}' in str(failed.value)
    for secret in (_PRIVATE, _KEY, 'private-path', quote(_PRIVATE), quote_plus(_PRIVATE)):
        assert secret not in str(failed.value)
    assert getattr(failed.value, 'response', None) is None
    assert len(transport.sent) == (2 if provider == 'lingva' or (provider == 'google' and status == 429) else 1)


@pytest.mark.parametrize('provider', ['lingva', 'mymemory'])
def test_json_errors_inside_http_success_are_not_allowed_to_echo_the_source(transport, provider):
    text = _PRIVATE + '/path'
    echoed = f'Bad value: {quote_plus(text)} ({text})'
    transport.respond = lambda _: _reply(200, {
        'responseStatus': 400, 'responseDetails': echoed,
        'errors': [{'message': echoed}],
    })
    with pytest.raises(Exception) as failure:
        translater.translate_text(text, 'en', 'fr', engine=provider)
    assert str(failure.value).strip()
    assert _PRIVATE not in str(failure.value) and quote_plus(text) not in str(failure.value)


@pytest.mark.parametrize('statuses', [(429, 403), (401, 429)])
def test_lingva_mixed_denials_show_the_same_status_as_the_retry_policy(transport, statuses):
    results = iter(statuses)
    transport.respond = lambda _: _reply(next(results), {'error': _PRIVATE})
    with pytest.raises(RuntimeError, match='HTTP 429') as failure:
        translater.translate_text('Hello', 'en', 'fr', engine='lingva')
    assert translater._provider_status_code(failure.value) == 429
    assert len(transport.sent) == 2


@pytest.mark.parametrize('status', [400, 413, 422])
def test_libre_retries_only_rejected_arrays_as_single_posts_to_the_chosen_server(transport, status):
    def respond(request):
        assert request.method == 'POST' and request.url == _URL + '/translate'
        body = json.loads(request.body)
        assert body['api_key'] == _KEY and body['format'] == 'text'
        if isinstance(body['q'], list):
            return _reply(status, {'error': 'Batch unsupported'})
        return _reply(200, {'translatedText': body['q'].upper()})

    transport.respond = respond
    texts = ['First.', 'Second.', 'Third.', 'Fourth.', 'Fifth.']
    rows = list(translater.iter_translate_texts(texts, 'en', 'fr', engine='libretranslate'))
    assert rows == [(i, s.upper(), '') for i, s in enumerate(texts)]
    assert [json.loads(r.body)['q'] for r in transport.sent] == [texts[:4], *texts]


@pytest.mark.parametrize('status', [307, 308])
def test_libre_keyed_request_never_follows_redirects(transport, status):
    def respond(request):
        reply = _reply(status)
        reply.headers['Location'] = 'https://other.invalid/'
        return reply

    transport.respond = respond
    with pytest.raises(Exception, match=f'HTTP {status}'):
        translater.translate_text(_PRIVATE, 'en', 'fr', engine='libretranslate')
    assert len(transport.sent) == 1
    assert transport.sent[0].method == 'POST' and transport.sent[0].url == _URL + '/translate'
