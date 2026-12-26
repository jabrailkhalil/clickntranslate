"""Translation receives the same text from a row of OCR boxes as from a single line."""
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest

import component_runtime
import ocr
from ocr_paragraphs import tesseract_items
from ocr_text_layout import ocr_text_from_items, windows_line_text


@pytest.mark.parametrize('glyphs,gap,expected', [
    (['日', '本', '語'], 2, '日本語'),
    (['你', '好', '，', '世', '界', '！'], 2, '你好，世界！'),
    (['𠮷', '野', '家'], 0, '𠮷野家'),
    (['く', '\u3099', 'ん'], 0, 'く\u3099ん'),
    (['東京', '駅'], 12, '東京駅'),
    (['東京', '駅'], 15, '東京 駅'),
    (['本', 'OCR', 'text'], 3, '本 OCR text'),
    (['꽃이', '핀다'], 3, '꽃이 핀다'),
    (['Cafe', '\u0301'], 0, 'Cafe\u0301'),
    (['مَلَك', '\u064c'], 0, 'مَلَكٌ'),
    (['Open', 'file'], 2, 'Open file'),
])
@pytest.mark.parametrize('path', ['windows', 'text', 'paragraph', 'overlay', 'tesseract', 'tesseract-full'])
def test_boxes_preserve_word_boundaries(glyphs, gap, expected, path, monkeypatch):
    width, height = 20, 20
    # Tesseract emits logical order. In Arabic the first glyph is on the right.
    coords = [i * (width + gap) for i in range(len(glyphs))]
    if glyphs[0] == 'مَلَك':
        coords.reverse()
    row = [(x, 0, width, height, text) for x, text in zip(coords, glyphs)]
    if path == 'windows':
        words = [SimpleNamespace(text=t, bounding_rect=SimpleNamespace(x=x, y=y, width=w, height=h))
                 for x, y, w, h, t in row]
        actual = windows_line_text(SimpleNamespace(words=words))
    elif path in ('text', 'paragraph'):
        items = [([[x, y], [x+w, y], [x+w, y+h], [x, y+h]], t, 1.0) for x, y, w, h, t in row]
        actual = ocr_text_from_items(items, join_paragraphs=path == 'paragraph')
    elif path == 'overlay':
        actual = ocr._group_screen_ocr_lines(row)[0][4]
    else:
        data = dict(zip(('left', 'top', 'width', 'height', 'text'), zip(*row)))
        for key in ('page_num', 'block_num', 'par_num', 'line_num'):
            data[key] = [1] * len(row)
        if path == 'tesseract':
            actual = ocr_text_from_items(tesseract_items(data), join_paragraphs=True)
        else:
            monkeypatch.setattr(ocr.ScreenCaptureOverlay, 'get_tesseract_cmd', lambda: 'fixture')
            monkeypatch.setattr(ocr, '_configure_installed_tesseract_data', lambda *_: 'fixture')
            monkeypatch.setattr(component_runtime, 'tesseract_generation', lambda *_: ('fixture', Path('.')))
            monkeypatch.setattr(component_runtime, 'tesseract_lease', lambda *_: nullcontext())
            monkeypatch.setattr(component_runtime, 'recognize_tesseract', lambda *a, **kw: data)
            actual = ocr._recognize_image_layout(None, 'tesseract', 'ja')[0][4]
    assert actual == expected
