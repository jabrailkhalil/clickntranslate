"""Provider limits should preserve the glyph at the edge of each request."""
import pytest

import translater
from translation_chunks import PROVIDER_BYTE_LIMITS, provider_chunks, split_text


@pytest.mark.parametrize('engine', list(PROVIDER_BYTE_LIMITS))
@pytest.mark.parametrize('unit', [
    'مَ', 'لَّ', 'e\u0301', 'か\u3099', 'कि', 'क्ष', '❤️', '1️⃣', '👍🏾',
    '👩🏽‍🔬', '👨‍👩‍👧‍👦', '🇮🇩', '\r\n',
    '\u1112\u1161\u11ab', '하\u11ab', 'กำ', 'ກຳ', 'ی\u200c',
])
def test_each_possible_byte_boundary_keeps_combining_text_together(engine, unit):
    budget = PROVIDER_BYTE_LIMITS[engine]
    for inside in range(1, len(unit)):
        prefix = 'x' * (budget - len(unit[:inside].encode('utf-8')))
        parts = provider_chunks(prefix + unit + 'z', engine)
        assert parts == [prefix, unit + 'z']
        assert all(len(part.encode('utf-8')) <= budget for part in parts)


@pytest.mark.parametrize('unit', [
    'لَّ', 'e\u0301', 'कि', '👨🏽‍🚀', '🇩🇪', '\r\n',
    '\u1112\u1161\u11ab', '하\u11ab', 'กำ', 'ກຳ', 'ی\u200c',
])
def test_argos_character_boundary_keeps_whole_visible_units(unit):
    prefix = 'X' * (1801 - len(unit))
    assert provider_chunks(prefix + unit + 'z', 'argos') == [prefix, unit + 'z']


@pytest.mark.parametrize('unit', ['لَ', 'لِ', 'لُ', 'لْ', 'لَّ', 'لَّ', 'e\u0301', '👩🏽‍🔬'])
def test_argos_inner_sentence_limit_keeps_marks_with_their_letter(unit):
    splitter = translater._SentenceSplitter()
    for inside in range(1, len(unit)):
        prefix = 'س' * (translater._MAX_SENTENCE_CHARS - inside)
        source = prefix + unit + 'كٌ'
        assert provider_chunks(source, 'argos') == [source]
        assert splitter.split_sentences(source) == [prefix, unit + 'كٌ']


def test_arabic_question_ends_a_sentence_for_requests_and_argos():
    question = '«مَنْ هَذَا؟» '
    answer = 'هَذَا مَلِكٌ.'
    text = question + answer
    assert split_text(text, max_chars=len(question) + len('هَذَا ')) == [question, answer]
    assert translater.split_sentences(text) == [question.rstrip(), answer]


def test_consecutive_flags_are_paired_from_the_start_of_the_run():
    assert split_text('🇫🇷🇩🇪🇪🇸🇮🇩', max_chars=5) == ['🇫🇷🇩🇪', '🇪🇸🇮🇩']
    assert split_text('x🇫🇷🇩🇪🇪🇸🇮🇩', max_chars=5) == ['x🇫🇷🇩🇪', '🇪🇸🇮🇩']


def test_adjacent_korean_syllables_can_still_be_separated():
    first, second = '\u1112\u1161\u11ab', '\u1100\u1173\u11af'
    assert split_text(first + second, max_chars=4) == [first, second]
    assert split_text('한글번역', max_chars=2) == ['한글', '번역']


def test_combining_cluster_bigger_than_budget_still_makes_progress():
    text = 'e' + '\u0301' * 9000 + '👩🏿‍💻'
    parts = split_text(text, max_bytes=500, max_chars=350)
    assert ''.join(parts) == text
    assert all(0 < len(part) <= 350 and len(part.encode('utf-8')) <= 500 for part in parts)


def test_cancellation_between_adjacent_unicode_clusters():
    total = 0

    def cancel():
        nonlocal total
        total += 1
        if total == 3:
            raise InterruptedError

    with pytest.raises(InterruptedError):
        split_text('مَلَكٌ' * 300, max_bytes=500, check_cancel=cancel)
    assert total == 3
