import os
from pathlib import Path
import sys

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest
import ocr
import ocr_worker
from ocr_text_layout import ocr_text_from_items


def box(left, top, right, bottom):
    return [[left, top], [right, top], [right, bottom], [left, bottom]]


@pytest.mark.parametrize('module', [ocr, ocr_worker])
@pytest.mark.parametrize('parser', ['_parse_rapidocr_output', '_parse_easyocr_output'])
def test_split_words_keep_reading_order_despite_slight_vertical_offsets(module, parser):
    # Coordinates reproduce the second line of a real DejaVu Sans OCR probe.
    output = [
        [box(183, 86, 653, 124), 'translation test 12345', .99],
        [box(30, 87, 179, 128), 'Screen', .99],
        [box(140, 36, 265, 74), 'world', .99],
        [box(32, 37, 139, 72), 'Hello', .99],
    ]
    items = getattr(module, parser)(output)
    assert [item[1] for item in items] == ['Hello', 'world', 'Screen', 'translation test 12345']
    assert ocr_text_from_items(items) == 'Hello world\nScreen translation test 12345'
    assert ocr_worker._result_for_items('sample', items, 10)['text'] == 'Hello world\nScreen translation test 12345'


def test_adjacent_lines_and_missing_boxes_stay_separate():
    items = [
        (box(0, 20, 100, 35), 'Second', .9),
        (box(0, 0, 100, 15), 'First', .9),
        (None, 'Unpositioned', .9),
    ]
    assert ocr_text_from_items(items) == 'First\nSecond\nUnpositioned'
    assert ocr_text_from_items([]) == ''


@pytest.mark.parametrize('bad_box', [None, [], [[4]], [['bad', 1]], [[0, 0], [float('nan'), 30]]])
@pytest.mark.parametrize('engine', ['rapidocr', 'easyocr'])
def test_missing_geometry_keeps_plain_text_but_cannot_create_a_fullscreen_label(monkeypatch, engine, bad_box):
    import json
    from PIL import Image

    raw = [(box(10, 4, 80, 20), 'Visible', .92), (bad_box, 'Other text', float('nan'))]
    items = getattr(ocr_worker, '_parse_' + engine + '_output')(raw)
    encoded = json.dumps(ocr_worker._result_for_items('screen', items, 10), allow_nan=False)
    payload = json.loads(encoded)
    assert payload['text'] == 'Visible\nOther text'
    assert payload['confidence'] == .92
    assert 'Other text' in ocr_text_from_items(payload['items'], join_paragraphs=True)
    monkeypatch.setattr(ocr, '_call_native_ocr_worker', lambda *args, **kwargs: {'results': [payload]})
    assert ocr._recognize_image_layout(Image.new('RGB', (100, 30)), engine, 'en') == [(10, 4, 70, 16, 'Visible')]


@pytest.mark.parametrize('module', [ocr, ocr_worker])
def test_rapidocr_partial_arrays_and_bad_confidence_do_not_discard_text(module):
    from types import SimpleNamespace

    output = SimpleNamespace(txts=['Hola', 'mundo', '¡Bien!'], boxes=[box(0, 2, 20, 12)],
                             scores=[.98, None, 'n/a'])
    items = module._parse_rapidocr_output(output)
    assert [(text, score) for _, text, score in items] == [('Hola', .98), ('mundo', 0), ('¡Bien!', 0)]
    assert ocr_worker._result_for_items('screen', items, 10)['text'] == 'Hola\nmundo\n¡Bien!'


def test_large_drop_cap_does_not_merge_two_lines():
    items = [
        (box(25, 0, 100, 15), 'first', .9),
        (box(25, 20, 100, 35), 'second', .9),
        (box(0, 0, 20, 35), 'T', .9),
    ]
    assert 'first second' not in ocr_text_from_items(items)


@pytest.mark.parametrize('paragraphs', [False, True])
@pytest.mark.parametrize('fragments,arabic', [
    (['1', '.', '2'], 'رقم الإصدار'),
    (['12', ':', '34'], 'موعد الاجتماع'),
    (['1', ',', '250'], 'المبلغ الإجمالي'),
    (['example', '.', 'com'], 'الموقع الرسمي لهذا البرنامج'),
    (['https', ':', '/', '/', 'example', '.', 'com'], 'الموقع الرسمي لهذا البرنامج'),
])
def test_neutral_separators_inside_latin_and_numeric_runs_do_not_reverse_them(paragraphs, fragments, arabic):
    texts = fragments + [arabic]
    items = [(box(index*20, 0, index*20+18, 20), text, .99) for index, text in enumerate(texts)]
    assert ocr_text_from_items(items, join_paragraphs=paragraphs) == arabic + ' ' + ' '.join(fragments)


def test_arabic_punctuation_does_not_become_a_latin_run():
    items = [(box(index*20, 0, index*20+18, 20), text, .99)
             for index, text in enumerate(['الثاني', '،', 'الأول'])]
    assert ocr_text_from_items(items) == 'الأول ، الثاني'
