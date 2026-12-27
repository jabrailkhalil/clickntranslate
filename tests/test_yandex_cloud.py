"""Isolated API and OpenCode contracts. No real credentials or paid requests."""
import json
from pathlib import Path
import sqlite3
from unittest import mock

import pytest
from vision_samples import sample_image

import api_providers as api
import languages
import provider_catalog
import yandex_cloud as yc

PROVIDER = 'yandex-cloud'
FOLDER = 'a' * 20
KEY = 'AQVN' + 'x' * 36
MODEL = f'gpt://{FOLDER}/qwen3.6-35b-a3b/latest'


@pytest.fixture
def config(monkeypatch):
    monkeypatch.setattr(api, 'credential', lambda *_: KEY)
    return {'api_providers': {PROVIDER: dict(model=MODEL, vision=True, direct=True)}}


@pytest.fixture
def opencode(monkeypatch, tmp_path):
    monkeypatch.setattr(Path, 'home', classmethod(lambda cls: tmp_path))
    config = tmp_path / '.config' / 'opencode' / 'opencode.jsonc'
    config.parent.mkdir(parents=True)
    source = {'provider': {'yandex': {
        'options': {'baseURL': yc.ENDPOINT, 'headers': {'OpenAI-Project': FOLDER}},
        'models': {f'gpt://{FOLDER}/yandexgpt/latest': {}, MODEL: {}},
    }}}
    config.write_text('// test\n' + json.dumps(source)[:-1] + ', /* ok */ }', encoding='utf-8')
    data = tmp_path / '.local' / 'share' / 'opencode'
    data.mkdir(parents=True)
    return config, data


def _insert(root, records):
    db = sqlite3.connect(root / 'opencode.db')
    try:
        db.execute('CREATE TABLE credential(integration_id TEXT,active INTEGER,value TEXT)')
        with db:
            db.executemany('INSERT INTO credential VALUES (?,?,?)',
                           ((name, active, json.dumps(dict(type='key', key=key)))
                            for name, active, key in records))
    finally:
        db.close()


def test_import_matches_only_active_account_and_does_not_change_opencode(opencode):
    _, data = opencode
    _insert(data, [('another', 1, 'other'), ('yandex', 0, 'old'), ('yandex', 1, KEY)])
    before = (data / 'opencode.db').read_bytes()
    with mock.patch('provider_secrets.set_key', side_effect=AssertionError):
        assert yc.import_opencode() == (KEY, MODEL)
    assert (data / 'opencode.db').read_bytes() == before


def test_import_legacy_json_and_project_mismatch(opencode):
    path, data = opencode
    (data / 'auth.json').write_text(json.dumps({'yandex': dict(type='api', key=KEY)}))
    assert yc.import_opencode() == (KEY, MODEL)
    path.write_text(path.read_text().replace('gpt://' + FOLDER, 'gpt://' + 'b' * 20))
    assert yc.import_opencode() is None


@pytest.mark.parametrize('records', [
    [], [('yandex', 0, KEY)], [('yandex', 1, KEY), ('yandex', 1, KEY)], [('yandex', 1, 'not-a-key')],
])
def test_ambiguous_disabled_or_invalid_key_does_not_revive_legacy_secrets(opencode, records):
    _, data = opencode
    _insert(data, records)
    (data / 'auth.json').write_text(json.dumps({'yandex': dict(type='api', key=KEY)}))
    assert yc.import_opencode() is None


def test_import_checks_host_before_reading_any_key(opencode):
    path, _ = opencode
    path.write_text(path.read_text().replace(yc.ENDPOINT, yc.ENDPOINT + '.invalid'))
    with mock.patch.object(yc, '_opencode_key', side_effect=AssertionError):
        assert yc.import_opencode() is None


@pytest.mark.parametrize('value', ['{}', 'null', '[]', '{', '{"provider":null}', '{"secret":"PRIVATE"}'])
def test_bad_files_are_non_fatal(opencode, value):
    path, _ = opencode
    path.write_text(value)
    assert yc.import_opencode() is None


def test_profile_address_and_key_are_not_imported_from_untrusted_settings(config):
    item = config['api_providers'][PROVIDER]
    item.update(url='https://wrong.test', key=KEY)
    with mock.patch.object(api, '_post', side_effect=AssertionError), pytest.raises(api.ProviderError):
        api.translate(PROVIDER, 'Hello', 'auto', 'ru', config)
    exported = api.clean_profiles(config['api_providers'])
    assert KEY not in json.dumps(exported)
    assert exported[PROVIDER]['url'] == yc.ENDPOINT
    assert exported[PROVIDER]['model'] == MODEL
    item.update(model=f'gpt://{FOLDER}/{KEY}')
    assert KEY not in json.dumps(api.clean_profiles(config['api_providers']))


@pytest.mark.parametrize('value', [KEY, 'Api-Key ' + KEY, 'Authorization: Api-Key ' + KEY,
                                   'Bearer ' + KEY, json.dumps({'api_key': {'id': 'unused'}, 'secret': KEY})])
def test_text_and_authorization_header(config, value):
    result = {'choices': [{'finish_reason': 'stop', 'message': {'content': 'Привет'}}]}
    with mock.patch.object(api, '_post', return_value=result) as post:
        assert api.translate(PROVIDER, 'Hello', 'auto', 'ru', config, api_key=value) == 'Привет'
    post.assert_called_once()
    url, headers, body, cancel = post.call_args.args
    assert url == yc.ENDPOINT + '/chat/completions'
    assert headers['Authorization'] == 'Api-Key ' + KEY
    assert headers['OpenAI-Project'] == FOLDER
    assert body['model'] == MODEL and body['messages'][1]['content'] == 'Hello'
    assert KEY not in json.dumps(body)
    assert PROVIDER in api.configured_engines(config)
    assert provider_catalog.provider_id('Yandex Cloud') == PROVIDER
    assert languages.supports_auto_source(PROVIDER)


@pytest.mark.parametrize('key', ['bad', '{"private_key":"invalid"}', KEY + '\nX-Extra: value', '', 'id'])
def test_bad_key_is_not_sent_or_echoed(config, key):
    with mock.patch.object(api, '_post', side_effect=AssertionError), pytest.raises(api.ProviderError) as error:
        api.translate(PROVIDER, 'Hello', 'auto', 'ru', config, api_key=key)
    assert not key or key not in str(error.value)


@pytest.mark.parametrize('engine', list(api.VISION_ENGINES) + ['Windows'])
def test_mac_restart_retains_cloud_ocr_without_opening_vault(config, monkeypatch, engine):
    import main
    import platform_support
    monkeypatch.setattr(platform_support, 'IS_MAC', True)
    config['ocr_engine'] = engine
    with mock.patch('provider_secrets.get_key', side_effect=AssertionError):
        loaded, keys = main.merge_config_defaults(config)
    assert loaded['ocr_engine'] == ('Apple Vision' if engine == 'Windows' else engine)
    assert ('ocr_engine' in keys) == (engine == 'Windows')


def test_folder_shortcut_and_cache_scope(config):
    assert yc.model_uri(FOLDER) == f'gpt://{FOLDER}/yandexgpt/latest'
    assert yc.model_uri(FOLDER, vision=True) == MODEL
    assert yc.model_uri(FOLDER + '/yandexgpt/latest') == yc.model_uri(FOLDER)
    assert yc.model_uri('gpt://unknown/model') == ''
    assert yc.model_uri(MODEL + '?key=bad') == ''
    assert yc.model_uri(MODEL + '\nX-Extra: value') == ''
    first = api.cache_identity(PROVIDER, config)
    assert first != api.cache_identity(PROVIDER, config, api_key=KEY + 'z')
    config['api_providers'][PROVIDER]['model'] = MODEL.replace(FOLDER, 'z' * 20)
    assert api.cache_identity(PROVIDER, config) != first


@pytest.mark.parametrize('direct', [True, False])
def test_image_input_modes(config, direct):
    config['api_providers'][PROVIDER]['direct'] = direct
    answer = json.dumps(dict(source='Hello 123', translation='Привет 123' if direct else None))
    result = {'choices': [{'finish_reason': 'stop', 'message': {'content': answer}}]}
    with mock.patch.object(api, '_post', return_value=result) as post:
        out = api.recognize(PROVIDER, sample_image((32, 24)), 'en', 'ru', config)
    assert out.source == 'Hello 123'
    assert out.translation == ('Привет 123' if direct else None)
    post.assert_called_once()
    url, headers, body, cancel = post.call_args.args
    assert url == yc.ENDPOINT + '/chat/completions'
    assert headers['OpenAI-Project'] == FOLDER
    assert body['messages'][1]['content'][1]['image_url']['url'].startswith('data:image/png;base64,')
    assert api.VISION_ENGINES['Yandex Cloud API'] == PROVIDER


@pytest.mark.parametrize('model,effort', [
    ('deepseek-v4.1-flash', 'none'), ('qwen4-35b-a3b', 'none'), ('glm-5.4', 'low'),
])
@pytest.mark.parametrize('suffix', ['', '/latest'])
def test_multimodal_request_uses_exact_model_for_text_crop_and_boxes(config, model, effort, suffix):
    uri = f'gpt://{FOLDER}/{model}{suffix}'
    config['api_providers'][PROVIDER]['model'] = uri
    original = 'Нажмите Shift + F2, чтобы открыть меню.'
    translated = 'Press Shift + F2 to open the menu.'
    area = dict(source=original, translation=translated)
    rows = dict(regions=[dict(area, box=[0, 0, 1000, 1000])])
    replies = [{'choices': [{'message': {'content': json.dumps(body)}}]}
               for body in ({'translation': translated}, area, rows)]
    image = sample_image((128, 48))
    with mock.patch.object(api, '_post', side_effect=replies) as post:
        assert api.translate(PROVIDER, original, 'ru', 'en', config) == translated
        assert api.recognize(PROVIDER, image, 'ru', 'en', config) == api.VisionResult(original, translated)
        assert api.recognize_regions(PROVIDER, image, 'ru', 'en', config).translations == [translated]
    assert post.call_count == 3
    for call, fields in zip(post.call_args_list, [['translation'], ['source', 'translation'], ['regions']]):
        url, headers, body, _ = call.args
        assert url == yc.ENDPOINT + '/chat/completions'
        assert headers['OpenAI-Project'] == FOLDER and headers['x-data-logging-enabled'] == 'false'
        assert body['model'] == uri and body['reasoning_effort'] == effort
        schema = body['response_format']['json_schema']
        assert schema['strict'] is True and schema['schema']['required'] == fields
        assert KEY not in json.dumps(body)


@pytest.mark.parametrize('bad', [
    'Translation: example', '[]', 'null', '{"translation":null}', '{"translation":"  "}',
    '{"translation":"\\u0000"}', '{"translation":"\\ud800"}', '{"translation":"OK","note":"extra"}',
])
def test_bad_structured_translation_is_never_returned_or_retried(config, bad):
    config['api_providers'][PROVIDER]['model'] = f'gpt://{FOLDER}/qwen4-35b-a3b/latest'
    reply = {'choices': [{'message': {'content': bad}}]}
    with mock.patch.object(api, '_post', return_value=reply) as post, pytest.raises(api.ProviderError):
        api.translate(PROVIDER, 'Hello!', 'en', 'ru', config)
    post.assert_called_once()


def test_explicit_import_prefers_deepseek_only_in_the_current_project(opencode):
    path, data = opencode
    _insert(data, [('yandex', 1, KEY)])
    other = f'gpt://{"b" * 20}/deepseek-v4.1-flash/latest'
    source = path.read_text().replace(MODEL, other)
    qwen = f'gpt://{FOLDER}/qwen4-35b-a3b/latest'
    source = source.replace(f'gpt://{FOLDER}/yandexgpt/latest', qwen)
    path.write_text(source)
    assert yc.import_opencode() == (KEY, qwen)
    deepseek = f'gpt://{FOLDER}/deepseek-v4.1-flash/latest'
    path.write_text(source.replace(other, deepseek))
    assert yc.import_opencode() == (KEY, deepseek)


@pytest.mark.parametrize('unverified', ['deepseek-v4-flash/latest', 'qwen4-35b-a3b/rc', 'glm-5.4/custom'])
def test_another_model_revision_keeps_the_existing_chat_contract(config, unverified):
    config['api_providers'][PROVIDER]['model'] = f'gpt://{FOLDER}/{unverified}'
    with mock.patch.object(api, '_post', return_value={'choices': [{'message': {'content': 'Привет'}}]}) as post:
        assert api.translate(PROVIDER, 'Hello!', 'en', 'ru', config) == 'Привет'
    assert not {'response_format', 'temperature', 'reasoning_effort'}.intersection(post.call_args.args[2])
