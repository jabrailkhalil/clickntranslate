"""Provider-level dispatch and exact label mapping for synthetic OCR frames."""
from types import SimpleNamespace
from unittest import mock

import pytest

import background_tasks
import ocr
import translater
from test_desktop_ux import app
from test_dynamic_session_boundaries import live_overlays
from test_translation_chunks import isolated_translation
from test_translation_reconnection import _reply, _session


def _frame(texts):
    return [(0, 20 * i, 100, 18, text) for i, text in enumerate(texts)]


def _translate_screen(texts, engine, *, owner=None):
    owner = owner or SimpleNamespace(_translation_run_id=11, _ocr_scale_x=1,
                                     _ocr_scale_y=1, _translation_result_ready=mock.Mock())
    ocr.FullScreenTranslateOverlay._translate_all(owner, 11, _frame(texts), 'en', 'ru', engine)
    if owner._translation_run_id != 11:
        owner._translation_result_ready.emit.assert_not_called()
        return []
    run, blocks, error = owner._translation_result_ready.emit.call_args.args
    assert not error and run == 11
    assert [item[1] for item in blocks] == texts
    return [item[2] for item in blocks]


@pytest.mark.parametrize('engine,limit,byte_count', [
    ('MyMemory', 500, True), ('Google', 1500, True), ('Lingva', 1500, True),
    ('LibreTranslate', 1500, True), ('Hy-MT', 1000, True), ('Argos', 1800, False),
    ('Custom API', 3500, False),
])
def test_screen_batches_include_marker_cost_and_respect_engine_units(
        isolated_translation, monkeypatch, engine, limit, byte_count):
    texts = [f'{i}: ' + 'مَلَكٌ 東京 🚩' * 8 for i in range(52)]
    calls = []

    def translate(text, _source, _target, **options):
        assert options['engine'] == engine
        calls.append(text)
        return text

    monkeypatch.setattr(translater, 'translate_text', translate)
    assert _translate_screen(texts, engine) == texts
    assert 1 < len(calls) < len(texts)
    assert all(len(q.encode('utf-8') if byte_count else q) <= limit for q in calls)
    assert all(q.count('[[[CXT') <= 24 for q in calls)


def test_single_oversized_ocr_label_goes_to_the_scalar_chunk_planner_without_markers(
        isolated_translation, monkeypatch):
    large = 'é' * 340
    texts = ['First', large, 'Last', 'Footer']
    translate = mock.Mock(side_effect=lambda q, *_a, **_kw: q)
    monkeypatch.setattr(translater, 'translate_text', translate)
    assert _translate_screen(texts, 'MyMemory') == texts
    assert [c.args[0] for c in translate.call_args_list] == [
        'First', large, '[[[CXT0000]]]\nLast\n[[[CXT0001]]]\nFooter']


@pytest.mark.parametrize('game', [False, True])
def test_real_transport_keeps_every_numbered_marker_with_its_entire_label(
        isolated_translation, monkeypatch, live_overlays, game):
    texts = [f'Line-{i}: ' + 'مَلَكٌ' * 6 for i in range(35)]
    submitted = []

    def post(_url, *, params, **_options):
        submitted.append(params['q'])
        return _reply(200, {
            'responseStatus': 200, 'responseData': {'translatedText': params['q'].replace('Line', 'Строка')},
        })

    _session(monkeypatch, post)
    if game:
        overlay = live_overlays(fullscreen=True)
        overlay.engine = 'MyMemory'
        lines = _frame(texts)
        overlay._live.observe(lines, 1)
        jobs = []
        monkeypatch.setattr(background_tasks.TRANSLATION_EXECUTOR, 'submit', lambda task: jobs.append(task) or True)
        overlay._start_block_translation(lines)
        jobs.pop()()
        result = [block[5] for block in overlay._blocks]
    else:
        result = _translate_screen(texts, 'MyMemory')
    assert result == [label.replace('Line', 'Строка') for label in texts]
    assert all(len(q.encode('utf-8')) <= 500 for q in submitted)
    for q in submitted:
        if q in texts:
            continue
        labels = ocr._split_marked_screen_translation(q, q.count('[[[CXT'))
        assert labels and all(label in texts for label in labels)


def test_marker_retry_and_later_batches_keep_the_same_libre_connection(
        isolated_translation, monkeypatch):
    first, second = 'https://first.invalid', 'https://second.invalid'
    monkeypatch.setenv('CLICKNTRANSLATE_LIBRETRANSLATE_URL', first)
    urls = []

    def post(url, *, json, **_kw):
        urls.append(url)
        monkeypatch.setenv('CLICKNTRANSLATE_LIBRETRANSLATE_URL', second)
        text = json['q']
        return _reply(200, {'translatedText': 'Markers removed' if '[[[CXT' in text else text.upper()})

    _session(monkeypatch, post)
    texts = [f'Box {i}' for i in range(26)]
    assert _translate_screen(texts, 'LibreTranslate') == [text.upper() for text in texts]
    assert len(urls) >= len(texts) and set(urls) == {first + '/translate'}
    assert _translate_screen(['New frame'], 'LibreTranslate') == ['NEW FRAME']
    assert urls[-1] == second + '/translate'


def test_google_quota_fallback_covers_one_whole_screen_including_later_batches(
        isolated_translation, monkeypatch):
    primary = []

    def google(url, *, params, **_kw):
        if 'translate.googleapis.com' in url:
            primary.append(params['q'])
            return _reply(429)
        return _reply(200, [params['q'].upper()])

    _session(monkeypatch, google)
    texts = [f'Box {i}' for i in range(60)]
    assert _translate_screen(texts, 'Google') == [text.upper() for text in texts]
    assert len(primary) == 1
    assert _translate_screen(['Another frame'], 'Google') == ['ANOTHER FRAME']
    assert len(primary) == 2


def test_closed_screen_skips_marker_retries_and_the_next_batch(isolated_translation, monkeypatch):
    owner = SimpleNamespace(_translation_run_id=11, _ocr_scale_x=1,
                            _ocr_scale_y=1, _translation_result_ready=mock.Mock())

    def interrupted(*args, **kwargs):
        owner._translation_run_id += 1
        return _reply(200, [[['Markers lost']]])

    sent = _session(monkeypatch, interrupted)
    assert _translate_screen([f'Line {i}' for i in range(50)], 'Google', owner=owner) == []
    sent.assert_called_once()


def test_google_nested_null_metadata_keeps_paragraphs_and_marked_labels(
        isolated_translation, monkeypatch):
    # Mirror dt=t metadata observed with synthetic EN -> RU requests.
    def reply(pairs):
        return _reply(200, [[[tr, src, None, None, 3, None, None, [[]], [[None, True]]]
                             for src, tr in pairs], None, 'en'])

    _session(monkeypatch, [
        reply([('Hello world.\n\n', 'Привет, мир.\n\n'), ('The red ball!\r\n', 'Красный шар!\r\n'),
               ('This is a test.', 'Это испытание.')]),
        reply([('[[[CXT0000]]]\n', '[[[CXT0000]]]\n'), ('Hello world.\n', 'Привет, мир.\n'),
               ('[[[CXT0001]]]\n', '[[[CXT0001]]]\n'), ('The red ball.', 'Красный шар.')]),
    ])
    assert translater.translate_text('Hello world.\n\nThe red ball!\r\nThis is a test.', 'en', 'ru',
                                     engine='Google') == 'Привет, мир.\n\nКрасный шар!\r\nЭто испытание.'
    assert _translate_screen(['Hello world.', 'The red ball.'], 'Google') == ['Привет, мир.', 'Красный шар.']
