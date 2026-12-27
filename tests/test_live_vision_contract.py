"""Replay the Qwen OCR edge cases with synthetic pixels and no API access."""
import json
from unittest.mock import Mock

import pytest
from PIL import Image

import api_providers as api
from test_yandex_cloud import PROVIDER, MODEL, config


def _reply(data):
    return {'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps(data)}}]}


def _sample():
    frame = Image.new("RGB", (480, 120), "#161618")
    frame.putpixel((479, 119), (22, 22, 25))
    return frame


@pytest.mark.parametrize('engine', ['openai', PROVIDER])
@pytest.mark.parametrize('read', [api.recognize, api.recognize_regions])
@pytest.mark.parametrize('direct', [True, False])
@pytest.mark.parametrize('mode,color', [('L', 0), ('RGB', '#161618'), ('RGBA', (255, 255, 255, 255))])
def test_uniform_region_never_uploads_or_invents_a_caption(config, monkeypatch, engine, read, direct, mode, color):
    config['api_providers'][engine] = dict(vision=True, direct=direct, model=MODEL)
    post = Mock(side_effect=AssertionError('a blank frame should not be billed'))
    monkeypatch.setattr(api, '_post', post)
    result = read(engine, Image.new(mode, (480, 90), color), 'auto', 'ru', config)
    post.assert_not_called()
    if read is api.recognize:
        assert result.source == '' and result.translation == ('' if direct else None)
    else:
        assert isinstance(result, api.VisionLayout) and not result
        assert result.translations == ([] if direct else None)


@pytest.mark.parametrize('regions', [True, False])
@pytest.mark.parametrize('target,enabled', [('ru', True), ('ru', False), (None, True)])
def test_yandex_qwen_constrains_the_exact_ocr_fields(config, monkeypatch, regions, target, enabled):
    direct = bool(target and enabled)
    config['api_providers'][PROVIDER]['direct'] = enabled
    row = {'source': 'رَأَيْتُ مَلَكًا.', 'translation': 'Я видел ангела.' if direct else None}
    if regions:
        row['box'] = [100, 100, 800, 700]
    post = Mock(return_value=_reply({'regions': [row]} if regions else row))
    monkeypatch.setattr(api, '_post', post)
    result = (api.recognize_regions if regions else api.recognize)(PROVIDER, _sample(), 'ar', target, config)
    post.assert_called_once()
    request = post.call_args.args[2]
    output = request['response_format']
    assert output['type'] == 'json_schema' and output['json_schema']['strict'] is True
    schema = output['json_schema']['schema']
    if regions:
        assert schema['required'] == ['regions']
        schema = schema['properties']['regions']['items']
        coords = schema['properties']['box']
        assert coords['minItems'] == coords['maxItems'] == 4
        assert coords['items']['minimum'] == 0 and coords['items']['maximum'] == 1000
        assert result.translations == ([row['translation']] if direct else None)
        assert result[0][-1] == row['source']
        assert ('"translation":null' in request['messages'][0]['content']) is (not direct)
    else:
        assert result == api.VisionResult(row['source'], row['translation'])
    assert set(schema['required']) == set(row)
    assert schema['additionalProperties'] is False
    assert schema['properties']['translation']['type'] == ('string' if direct else 'null')


def test_text_fast_path_is_specific_to_the_verified_yandex_model(config, monkeypatch):
    post = Mock(return_value={'choices': [{'message': {'content': 'Авторизация'}}]})
    monkeypatch.setattr(api, '_post', post)
    for provider, model, fast in ((PROVIDER, MODEL, True),
                                  (PROVIDER, MODEL.replace('qwen3.6-35b-a3b', 'yandexgpt'), False),
                                  ('openai-compatible', MODEL, False)):
        config['api_providers'][provider] = {'model': model, 'url': api.BY_KEY[provider].url or 'https://other.test'}
        api.translate(provider, 'Sign in', 'en', 'ru', config)
        body = post.call_args.args[2]
        assert 'response_format' not in body
        assert body.get('reasoning_effort') == ('none' if fast else None)
        assert body.get('temperature') == (0 if fast else None)


def test_wrong_shape_cannot_trigger_another_paid_request(config, monkeypatch):
    wrong = {'regions': [{'bbox_2d': [0, 0, 300, 600], 'text_content': 'Apply'}]}
    post = Mock(return_value=_reply(wrong))
    monkeypatch.setattr(api, '_post', post)
    with pytest.raises(api.ProviderError, match='invalid text positions'):
        api.recognize_regions(PROVIDER, _sample(), 'en', 'ru', config)
    post.assert_called_once()


def _menu(background, ink):
    # Two synthetic rows with ascenders and inter-letter gaps.
    image = Image.new("RGB", (400, 140), background)
    for left, top, count in [(136, 30, 16), (144, 82, 14)]:
        for i in range(count):
            x = left + i * 8
            image.paste(ink, (x, top, x + 3, top + 20))
    return image


@pytest.mark.parametrize('background, ink', [('white', 'black'), ('#15151b', '#f9f9fa')])
@pytest.mark.parametrize('target', ['en', None])
def test_one_column_qwen_boxes_follow_real_pixels_in_reading_order(config, monkeypatch, background, ink, target):
    rows = [
        {'source': 'Применить', 'translation': 'Apply' if target else None, 'box': [250, 140, 750, 280]},
        {'source': 'Отменить', 'translation': 'Cancel' if target else None, 'box': [250, 390, 750, 500]},
    ]
    post = Mock(return_value=_reply({'regions': rows}))
    monkeypatch.setattr(api, '_post', post)
    result = api.recognize_regions(PROVIDER, _menu(background, ink), 'ru', target, config)
    assert result == [(135, 29, 125, 22, 'Применить'), (143, 81, 109, 22, 'Отменить')]
    assert result.translations == (['Apply', 'Cancel'] if target else None)
    post.assert_called_once()


@pytest.mark.parametrize('case', ['busy', 'edge', 'columns', 'wrong_row', 'multi', 'distant', 'wide_gap', 'button'])
def test_questionable_menu_geometry_preserves_every_original_box(case):
    from yandex_cloud import align_menu_rows
    frame = _menu('white', 'black')
    regions = [(104, 22, 185, 19, 'First'), (103, 61, 190, 18, 'Second')]
    if case == 'busy':
        frame.paste('black', (101, 114, 267, 124))
    elif case == 'edge':
        frame.putpixel((0, 40), (0, 0, 0))
    elif case == 'columns':
        regions[1] = (256, 22, 95, 19, 'Second')
    elif case == 'wrong_row':
        regions.reverse()
    elif case == 'multi':
        regions[1] = (103, 61, 190, 18, 'Two\nlines')
    elif case == 'distant':
        regions[1] = (103, 122, 190, 16, 'Second')
    elif case == 'wide_gap':
        frame.paste('white', (172, 82, 218, 102))
    elif case == 'button':
        frame.paste('black', (144, 82, 255, 102))
    before = list(regions)
    align_menu_rows(frame, regions)
    assert regions == before


def test_equal_font_rows_keep_consistent_height_when_ink_includes_descenders():
    from yandex_cloud import align_menu_rows
    frame = _menu('white', 'black')
    frame.paste('white', (100, 98, 320, 102))
    regions = [(104, 22, 185, 19, 'First'), (103, 70, 190, 19, 'Second')]
    align_menu_rows(frame, regions)
    assert regions == [(135, 29, 125, 22, 'First'), (143, 79, 109, 22, 'Second')]


@pytest.mark.parametrize('translated', [True, False])
def test_new_parameters_are_not_imposed_on_another_vision_model(config, monkeypatch, translated):
    config['api_providers'][PROVIDER]['model'] = MODEL.replace('qwen3.6-35b-a3b', 'another-model')
    config['api_providers'][PROVIDER]['direct'] = translated
    post = Mock(return_value=_reply({'source': 'Menu', 'translation': 'Меню' if translated else None}))
    monkeypatch.setattr(api, '_post', post)
    api.recognize(PROVIDER, _sample(), 'en', 'ru', config)
    assert not {'temperature', 'reasoning_effort', 'response_format'}.intersection(post.call_args.args[2])
