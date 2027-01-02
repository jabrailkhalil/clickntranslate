"""Exercise the actual request builders with synthetic replies and no external traffic."""
import json
from urllib.parse import parse_qs, urlsplit
from unittest import mock

import pytest

import api_providers as api
import translater
from test_translation_chunks import isolated_translation
from test_translation_reconnection import _reply
from test_translation_transport_details import transport
from vision_samples import sample_image


@pytest.mark.parametrize('limited', [False, True])
@pytest.mark.parametrize('status', [206, 302, 307, 308])
def test_google_only_accepts_complete_replies_from_the_selected_url(transport, limited, status):
    def respond(request):
        if request.url.startswith('https://outside.invalid/'):
            return _reply(200, ['Unexpected'] if limited else [[['Unexpected']]])
        if limited and len(transport.sent) == 1:
            return _reply(429)
        reply = _reply(status, ['Partial'] if limited else [[['Partial']]])
        if status >= 300:
            reply.headers['Location'] = 'https://outside.invalid/redirect'
        return reply

    transport.respond = respond
    with pytest.raises(RuntimeError, match=f'HTTP {status}') as error:
        translater.translate_text('Private', 'auto', 'zh', engine='Google')
    assert translater._provider_status_code(error.value) == status
    assert 'Private' not in str(error.value)
    assert translater._TranslationCache('auto', 'zh').get('Private', 'google') is None
    assert len(transport.sent) == 1 + limited
    for request in transport.sent:
        parsed = urlsplit(request.url)
        assert parse_qs(parsed.query)['tl'] == ['zh-CN']
        assert parse_qs(parsed.query)['sl'] == ['auto']
        assert parsed.hostname in {'translate.googleapis.com', 'clients5.google.com'}


def test_google_single_query_cannot_silently_discard_extra_results(transport):
    replies = iter([_reply(429), _reply(200, ['First.', 'Second.']), _reply(200, [[['Un. '], ['Deux.']]])])
    transport.respond = lambda _: next(replies)
    with pytest.raises(ValueError):
        translater.translate_text('First. Second.', 'en', 'fr', engine='Google')
    assert translater.translate_text('First. Second.', 'en', 'fr', engine='Google') == 'Un. Deux.'
    assert len(transport.sent) == 3


@pytest.mark.parametrize('source,target', [('zh', 'en'), ('en', 'zh')])
@pytest.mark.parametrize('count', [1, 2])
def test_libretranslate_uses_its_own_chinese_code_for_single_and_batch(transport, source, target, count):
    values = ['One', 'Two'][:count]
    transport.respond = lambda _: _reply(200, {'translatedText': values[0] if count == 1 else values})
    result = list(translater.iter_translate_texts(values, source, target, engine='LibreTranslate'))
    assert result == [(i, s, '') for i, s in enumerate(values)]
    assert len(transport.sent) == 1
    body = json.loads(transport.sent[0].body)
    assert (body['source'], body['target']) == (source, target)
    for service in ('google', 'lingva', 'mymemory'):
        assert translater.translator_api_code('zh', service) == 'zh-CN'


@pytest.mark.parametrize('model', ['gemini-test', 'models/gemini-test'])
def test_gemini_model_id_and_resource_name_build_the_same_path(monkeypatch, model):
    config = {'api_providers': {'gemini': {'model': model}}}
    post = mock.Mock(return_value={'candidates': [{'finishReason': 'STOP',
        'content': {'parts': [{'text': 'Bonjour'}]}}]})
    monkeypatch.setattr(api, '_post', post)
    assert api.translate('gemini', 'Hello', 'en', 'fr', config, api_key='fixture') == 'Bonjour'
    post.assert_called_once()
    url, headers, _, _ = post.call_args.args
    assert url == 'https://generativelanguage.googleapis.com/v1beta/models/gemini-test:generateContent'
    assert headers['x-goog-api-key'] == 'fixture'
    assert config['api_providers']['gemini']['model'] == model


def test_gemini_empty_resource_name_is_rejected_before_dispatch(monkeypatch):
    post = mock.Mock()
    monkeypatch.setattr(api, '_post', post)
    with pytest.raises(api.ProviderError, match='Set the model'):
        api.translate('gemini', 'Hello', 'en', 'fr', {'api_providers': {'gemini': {'model': 'models/'}}},
                      api_key='fixture')
    post.assert_not_called()


def _message(text, **meta):
    return {'type': 'message', 'content': [{'type': 'output_text', 'text': text}], **meta}


def _openai(monkeypatch, response):
    post = mock.Mock(return_value=response)
    monkeypatch.setattr(api, '_post', post)
    config = {'api_providers': {'openai': {'model': 'test'}}}
    try:
        return api.translate('openai', 'Hello', 'en', 'fr', config, api_key='fixture')
    finally:
        post.assert_called_once()


def test_openai_responses_keep_only_the_final_translation(monkeypatch):
    output = [_message('Checking', phase='commentary'), _message('Bonjour', phase='final_answer')]
    assert _openai(monkeypatch, {'status': 'completed', 'output': output}) == 'Bonjour'
    with pytest.raises(api.ProviderError):
        _openai(monkeypatch, {'status': 'completed', 'output': output[:1]})


@pytest.mark.parametrize('status,item_status', [
    ('in_progress', 'completed'), ('queued', 'completed'), ('cancelled', 'completed'),
    ('completed', 'incomplete'), ('completed', 'in_progress'),
])
def test_openai_does_not_publish_partial_responses(monkeypatch, status, item_status):
    with pytest.raises(api.ProviderError):
        _openai(monkeypatch, {'status': status, 'output': [_message('Partial', status=item_status)]})


@pytest.mark.parametrize('service', ['openai', 'gemini'])
def test_direct_image_translation_uses_the_same_protocol_as_text(monkeypatch, service):
    config = {'api_providers': {service: {'model': 'models/gemini-test' if service == 'gemini' else 'test',
                                         'vision': True, 'direct': True}}}
    text = json.dumps({'source': 'Hello', 'translation': 'Bonjour'})
    if service == 'gemini':
        suffix = '/models/gemini-test:generateContent'
        response = {'candidates': [{'finishReason': 'STOP', 'content': {'parts': [{'text': text}]}}]}
    else:
        suffix = '/responses'
        response = {'status': 'completed', 'output': [
            _message('Reading the image', phase='commentary'), _message(text, phase='final_answer')]}
    post = mock.Mock(return_value=response)
    monkeypatch.setattr(api, '_post', post)
    monkeypatch.setattr(api, 'credential', lambda *_: 'fixture')
    result = api.recognize(service, sample_image((48, 28)), 'en', 'fr', config)
    assert result == api.VisionResult('Hello', 'Bonjour')
    post.assert_called_once()
    assert post.call_args.args[0] == api.BY_KEY[service].url + suffix
