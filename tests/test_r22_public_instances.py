"""No automatic replacement for a retired service or an untrusted redirect."""
from copy import deepcopy
import json
from unittest import mock
from urllib.parse import urlsplit

import pytest

import api_providers as api
from engine_center import text as center_text
from settings_sections import PAGE_APPLICATION, PAGE_CAPTIONS, page_caption
import translater
from test_translation_chunks import isolated_translation
from test_translation_reconnection import _reply
from test_translation_transport_details import transport


@pytest.mark.parametrize('lang', sorted(PAGE_CAPTIONS))
def test_libre_without_a_server_points_to_current_settings_without_sending_text(
        isolated_translation, monkeypatch, lang):
    session, key = mock.Mock(), mock.Mock()
    monkeypatch.setattr(translater, '_get_http_session', session)
    monkeypatch.setattr(api, 'credential', key)
    config = {'interface_language': lang}
    with pytest.raises(RuntimeError) as failed:
        translater.translate_text('Private', 'en', 'fr', engine='LibreTranslate', request_config=config)
    message = str(failed.value)
    separator = ' ← ' if lang == 'ar' else ' → '
    path = separator.join((page_caption(lang, PAGE_APPLICATION), center_text(lang, 'title'), 'API', 'LibreTranslate'))
    assert path in message and 'Private' not in message and 'http' not in message
    assert message != path
    if lang != 'en':
        assert 'Open ' not in message
    session.assert_not_called()
    key.assert_not_called()


def test_unconfigured_libre_document_does_not_send_batches_or_switch_engines(isolated_translation, monkeypatch):
    session = mock.Mock()
    monkeypatch.setattr(translater, '_get_http_session', session)
    monkeypatch.setattr(translater, 'get_cached_translator_config', lambda: {'interface_language': 'ru'})
    result = list(translater.iter_translate_texts(['One', 'Two', 'Three', 'Four', 'Last'], 'en', 'ru',
                                                  engine='LibreTranslate'))
    assert len(result) == 5
    assert all(not text and 'Приложение → Движки и API → API → LibreTranslate' in error
               for _, text, error in result)
    session.assert_not_called()


@pytest.mark.parametrize('url,key', [('http://localhost:5000', ''), ('https://chosen.invalid/path', 'fixture')])
def test_saved_libre_address_and_key_stay_bound_to_one_profile(transport, monkeypatch, url, key):
    monkeypatch.delenv('CLICKNTRANSLATE_LIBRETRANSLATE_API_KEY')
    monkeypatch.delenv('CLICKNTRANSLATE_LIBRETRANSLATE_URL')
    config = {'api_providers': {'libretranslate': {'url': url}}}
    original = deepcopy(config)
    credential = mock.Mock(return_value=key)
    monkeypatch.setattr(api, 'credential', credential)
    transport.respond = lambda _: _reply(200, {'translatedText': 'Bonjour'})
    assert translater.translate_text('Hello', 'en', 'fr', engine='LibreTranslate', request_config=config) == 'Bonjour'
    assert config == original
    credential.assert_called_once_with('libretranslate', config)
    assert [r.url for r in transport.sent] == [url + '/translate']
    body = json.loads(transport.sent[0].body)
    if key:
        assert body['api_key'] == key
    else:
        assert 'api_key' not in body


def test_missing_managed_key_does_not_send_text_or_change_the_saved_profile(isolated_translation, monkeypatch):
    config = {'api_providers': {'libretranslate': {'url': 'https://libretranslate.com/'}}}
    original = deepcopy(config)
    session = mock.Mock()
    monkeypatch.setattr(translater, '_get_http_session', session)
    monkeypatch.setattr(api, 'credential', lambda *_: '')
    with pytest.raises(RuntimeError, match='LibreTranslate'):
        translater.translate_text('Private', 'en', 'fr', engine='LibreTranslate', request_config=config)
    session.assert_not_called()
    assert config == original


@pytest.mark.parametrize('status', [302, 307, 308])
@pytest.mark.parametrize('engine,text', [('LibreTranslate', 'Private'), ('Lingva', 'Private'), ('Lingva', 'A/B')])
def test_unkeyed_requests_do_not_follow_redirects_to_new_operators(transport, monkeypatch, status, engine, text):
    monkeypatch.delenv('CLICKNTRANSLATE_LIBRETRANSLATE_API_KEY')
    monkeypatch.setenv('CLICKNTRANSLATE_LIBRETRANSLATE_URL', 'https://chosen.invalid')

    def redirect(request):
        result = _reply(status)
        result.headers['Location'] = 'https://another.invalid/moved'
        return result

    transport.respond = redirect
    with pytest.raises(RuntimeError, match=f'HTTP {status}'):
        translater.translate_text(text, 'en', 'fr', engine=engine)
    hosts = [urlsplit(r.url).hostname for r in transport.sent]
    assert hosts == (['chosen.invalid'] if engine == 'LibreTranslate'
                     else [urlsplit(url).hostname for url in translater._lingva_public_instances()])


def test_empty_lingva_server_list_makes_no_http_call(isolated_translation, monkeypatch):
    session = mock.Mock()
    monkeypatch.setattr(translater, '_lingva_public_instances', lambda: ())
    monkeypatch.setattr(translater, '_get_http_session', session)
    with pytest.raises(RuntimeError, match='Lingva'):
        translater.translate_text('Private', 'en', 'fr', engine='Lingva')
    session.assert_not_called()
