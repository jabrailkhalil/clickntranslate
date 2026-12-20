"""Reproduce the word boxes of Windows OCR on synthetic text, without a desktop capture."""
from types import SimpleNamespace

import pytest

import ocr
from ocr_text_layout import windows_line_text


def line(*items):
    words = [SimpleNamespace(text=text, bounding_rect=SimpleNamespace(x=x, y=y, width=w, height=h))
             for text, x, y, w, h in items]
    return SimpleNamespace(text=' '.join(word.text for word in words), words=words)


@pytest.mark.parametrize('text', ['日本語の文章を翻訳します', '今天天气很好', '「本当？」', '𠮷野家'])
def test_adjacent_east_asian_characters_do_not_acquire_spaces(text):
    row = line(*[(char, 20 + i * 48, 36, 40, 43) for i, char in enumerate(text)])
    result = SimpleNamespace(lines=[row])
    assert windows_line_text(row) == text
    assert ocr.OCRWorker._extract_result_text(result) == text
    assert ocr._windows_ocr_result_to_text(result, join_paragraphs=True) == text
    assert ocr._windows_ocr_lines_in_image(result, 1280, 146)[0][4] == text


def test_cjk_keeps_visible_gaps_and_spaces_between_latin_words():
    row = line(('日', 10, 5, 24, 28), ('本', 38, 5, 24, 28), ('語', 99, 5, 26, 28),
               ('Windows', 140, 5, 130, 28), ('OCR', 280, 5, 60, 28))
    assert windows_line_text(row) == '日本 語 Windows OCR'


@pytest.mark.parametrize('bad_x', [None, float('nan'), float('inf'), 'unknown'])
def test_unusable_word_geometry_keeps_copyable_cjk_text_and_skips_only_its_overlay(bad_x):
    row = line(('日', 10, 5, 24, 28), ('本', bad_x, 5, 24, 28))
    # A provider may expose word strings without an independent line fallback.
    row.text = ''
    result = SimpleNamespace(lines=[row, line(('次', 40, 50, 20, 25))])
    assert windows_line_text(row) == '日本'
    assert ocr.OCRWorker._extract_result_text(result) == '日本\n次'
    assert ocr._windows_ocr_lines_in_image(result, 800, 600) == [(40, 50, 20, 25, '次')]


@pytest.mark.parametrize('reverse', [True, False])
def test_winrt_split_korean_sentence_keeps_word_order_and_one_label(reverse):
    # WinRT reported the final word first, eleven pixels higher on the same baseline.
    parts = [line(('오늘', 402, 65, 81, 43), ('날씨가', 535, 54, 125, 49)),
             line(('좋습니다', 710, 43, 169, 51))]
    result = SimpleNamespace(lines=parts[::-1] if reverse else parts)
    for join in (True, False):
        assert ocr._windows_ocr_result_to_text(result, join_paragraphs=join) == '오늘 날씨가 좋습니다'
        assert ocr.OCRWorker._extract_result_text(result, join_paragraphs=join) == '오늘 날씨가 좋습니다'
    assert ocr._windows_ocr_lines_in_image(result, 1280, 146) == [(402, 43, 477, 65, '오늘 날씨가 좋습니다')]


@pytest.mark.parametrize('x,y', [(510, 30), (60, 92), (250, 30)])
def test_separate_korean_labels_keep_their_own_boxes(x, y):
    result = SimpleNamespace(lines=[line(('설정', 120, 30, 90, 45)), line(('저장', x, y, 80, 45))])
    assert ocr.OCRWorker._extract_result_text(result) == '설정\n저장'
    boxes = ocr._windows_ocr_lines_in_image(result, 1280, 200)
    assert [row[4] for row in boxes] == ['설정', '저장']


def test_missing_word_boxes_preserve_text_without_inventing_a_screen_position():
    first = SimpleNamespace(words=[SimpleNamespace(text=t) for t in ('오늘', '날씨가')])
    second = line(('좋습니다', 710, 43, 169, 51))
    result = SimpleNamespace(lines=[first, second])
    assert ocr.OCRWorker._extract_result_text(result) == '오늘 날씨가\n좋습니다'
    assert ocr._windows_ocr_lines_in_image(result, 1280, 146) == [(710, 43, 169, 51, '좋습니다')]


def test_unpositioned_arabic_words_keep_their_order_and_are_still_copyable():
    row = SimpleNamespace(words=[SimpleNamespace(text=t) for t in ('مرحبا', 'بكم')])
    result = SimpleNamespace(lines=[row])
    assert ocr.OCRWorker._extract_result_text(result) == 'مرحبا بكم'
    assert ocr._windows_ocr_lines_in_image(result, 640, 100) == []


@pytest.mark.parametrize('glyphs', ['は\u3099なな', '葛\U000e0100飾'])
def test_a_mark_reported_in_a_separate_word_does_not_break_up_a_japanese_name(glyphs):
    row = line(*[(char, 20 + i * 36, 36, 34, 36) for i, char in enumerate(glyphs)])
    assert windows_line_text(row) == glyphs


@pytest.mark.parametrize('bad_x,bad_w', [(float('nan'), 50), (100, 0), (100, -5)])
def test_invalid_coordinates_do_not_hide_the_next_positioned_label(bad_x, bad_w):
    result = SimpleNamespace(lines=[line(('Note', bad_x, 10, bad_w, 22)), line(('Next', 40, 50, 80, 22))])
    assert ocr._windows_ocr_result_to_text(result) == 'Note\nNext'
    assert ocr._windows_ocr_lines_in_image(result, 800, 600) == [(40, 50, 80, 22, 'Next')]
