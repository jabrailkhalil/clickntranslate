"""Provider bytes must reach the UI intact, or fail without populating the cache."""
import json
from unittest import mock

import pytest
import requests
from vision_samples import sample_image

import api_providers as api
import cache_manager
import translater
from test_api_connections import config
from test_translation_chunks import configured_libre, isolated_translation
from test_translation_reconnection import _reply, _session


ENGINES = ['google', 'mymemory', 'lingva', 'libretranslate']
TEXT = 'مَلَكٌ · Привет · e\u0301 · 東京 · 👩🏾‍🔬'


def _wire(engine, text, encoding='utf-8', content_type='application/json', *, graphql=False):
    body = {
        'google': [[[text, 'Source']]],
        'mymemory': {'responseStatus': 200, 'responseData': {'translatedText': text}},
        'lingva': {'data': {'translation': {'target': {'text': text}}}} if graphql else {'translation': text},
        'libretranslate': {'translatedText': text},
    }[engine]
    reply = _reply(200)
    reply._content = json.dumps(body, ensure_ascii=False).encode(encoding)
    reply.headers['Content-Type'] = content_type
    reply.encoding = requests.utils.get_encoding_from_headers(reply.headers)
    return reply


@pytest.mark.parametrize('engine', ENGINES)
@pytest.mark.parametrize('encoding,header,expected', [
    ('utf-8', 'text/plain', TEXT),
    ('utf-8-sig', 'application/json; charset=utf-8', TEXT),
    ('utf-16', 'application/json', TEXT),
    ('utf-16-be', 'application/json', TEXT),
    ('utf-32-le', 'application/json', TEXT),
    ('cp1251', 'application/json; charset=windows-1251', 'Ёж и вьюга'),
    ('shift_jis', 'text/plain; charset=shift_jis', '東京'),
])
def test_unicode_and_explicit_legacy_charsets_reach_ui_and_cache_intact(
        configured_libre, monkeypatch, engine, encoding, header, expected):
    request = _session(monkeypatch, lambda *_a, **_kw: _wire(engine, expected, encoding, header))
    for _ in range(2):
        assert translater.translate_text('Source', 'en', 'fr', engine=engine) == expected
    request.assert_called_once()


@pytest.mark.parametrize('engine', ENGINES)
@pytest.mark.parametrize('corruption', [b'\xff', b'\\ud800', b'\\udc00', b'\\u0000'])
def test_damaged_text_is_not_displayed_or_reused_after_reconnection(
        configured_libre, monkeypatch, engine, corruption):
    def broken(*args, **kwargs):
        response = _wire(engine, 'Bad[insert]text')
        response._content = response.content.replace(b'[insert]', corruption)
        return response

    request = _session(monkeypatch, broken)
    with pytest.raises((ValueError, RuntimeError, requests.RequestException)):
        translater.translate_text('Source', 'en', 'fr', engine=engine)
    assert translater._TranslationCache('en', 'fr').get('Source', engine) is None
    request.side_effect = lambda *_a, **_kw: _wire(engine, TEXT)
    assert translater.translate_text('Source', 'en', 'fr', engine=engine) == TEXT


@pytest.mark.parametrize('engine', ENGINES)
def test_a_literal_replacement_character_in_valid_json_is_still_user_text(
        configured_libre, monkeypatch, engine):
    _session(monkeypatch, lambda *_a, **_kw: _wire(engine, 'U+FFFD = �'))
    assert translater.translate_text('Source', 'en', 'fr', engine=engine) == 'U+FFFD = �'


@pytest.mark.parametrize('provider', ['openai', 'deepl'])
@pytest.mark.parametrize('bad', ['x\ud800y', '\x00'])
def test_paid_translation_never_returns_malformed_unicode(config, monkeypatch, bad, provider):
    post = mock.Mock(return_value={
        'translations': [{'text': bad}],
        'status': 'completed', 'output': [{'type': 'message', 'content': [{'type': 'output_text', 'text': bad}]}],
    })
    monkeypatch.setattr(api, '_post', post)
    with pytest.raises(api.ProviderError):
        api.translate(provider, 'Hello', 'en', 'fr', config)
    post.assert_called_once()


@pytest.mark.parametrize('regions', [False, True])
@pytest.mark.parametrize('bad_field', ['source', 'translation'])
def test_escaped_surrogates_in_nested_vision_json_never_reach_widgets(config, monkeypatch, regions, bad_field):
    item = {'source': 'Source', 'translation': 'Translation', 'box': [0, 0, 100, 100]}
    item[bad_field] = 'Bad\udc01text'
    response = json.dumps({'regions': [item]} if regions else item)
    monkeypatch.setattr(api, '_text_response', mock.Mock(return_value=response))
    recognize = api.recognize_regions if regions else api.recognize
    with pytest.raises(api.ProviderError):
        recognize('openai', sample_image((40, 20)), 'en', 'fr', config)


@pytest.mark.parametrize('invalid', ['x\ud800y', '\x00'])
def test_corrupt_text_in_old_cache_is_not_used(isolated_translation, monkeypatch, invalid):
    monkeypatch.setattr(cache_manager, 'get_cached_translation', lambda *_args, **_options: invalid)
    assert translater._TranslationCache('en', 'fr').get('Hello', 'google') is None


@pytest.mark.parametrize('damaged', [None, [], [None, 'Second'], [42, 'Second'], {'error': 'missing'}])
def test_google_does_not_cache_a_truncated_answer_when_one_segment_is_invalid(
        isolated_translation, monkeypatch, damaged):
    _session(monkeypatch, [_reply(200, [[['Un.', 'First'], damaged]]), _reply(200, [[['Un. '], ['Deux.']]])])
    with pytest.raises(ValueError):
        translater.translate_text('First. Second.', 'en', 'fr', engine='google')
    assert translater.translate_text('First. Second.', 'en', 'fr', engine='google') == 'Un. Deux.'


@pytest.mark.parametrize('text', ['.', '..', 'Docs/File.txt'])
def test_lingva_special_path_segments_use_intact_graphql_variables(isolated_translation, monkeypatch, text):
    request = _session(monkeypatch, lambda *_a, **_kw: _wire('lingva', TEXT, 'utf-8-sig', graphql=True))
    assert translater.translate_text(text, 'en', 'fr', engine='lingva') == TEXT
    assert request.call_args.kwargs['json']['variables']['text'] == text
