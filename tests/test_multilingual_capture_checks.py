"""Conservative checks before handing a selection to translation."""
from unittest.mock import Mock

import pytest
from PIL import Image, ImageDraw

import ocr_worker
import screen_reader


def mask():
    im = Image.new("L", (200, 28), 255)
    pen = ImageDraw.Draw(im)
    for x in range(3, 184, 20):
        pen.rectangle((x, 4, x+14, 22), outline=0)
    return im, 19, 3


def row(label, text, score=.98):
    return dict(label=label, text=text, confidence=score, screen_line=True, boxes_count=1)


def test_korean_three_views_can_preserve_a_word_boundary():
    rows = [row('colour', '한글 화면'), row('tone', '한글화면'), row('frame', '한글화면')]
    assert screen_reader.korean_line(rows, mask()) == '한글 화면'
    for invalid in [dict(text='한글화면1'), dict(confidence=.8), dict(boxes_count=2),
                    dict(confidence=float('nan')), dict(screen_line=False), dict(error='error')]:
        assert screen_reader.korean_line(rows[:2] + [{**rows[2], **invalid}], mask()) is None


def test_chinese_retry_needs_both_views_and_preserves_input():
    source = row('colour', '今天早上我去了一个公园')
    text = '今天早上我去了一个大公园'
    original = Image.new('RGB', (275, 34))
    def attempt(frame, tone):
        f = Mock(side_effect=[frame, tone])
        return ocr_worker.check_han_width(source, original, mask(), f)
    good = row('frame', text)
    other = row('tone', text)
    assert attempt(good, other)['text'] == text
    assert attempt(good, row('tone', text[:-1])) is source
    for bad in [dict(confidence=.7), dict(text='昨'+text[1:]), dict(error='fail'),
                dict(text=text+'下雪了'), dict(text=text+'1'), dict(boxes_count=2)]:
        assert attempt({**good, **bad}, other) is source
    reader = Mock()
    assert ocr_worker.check_han_width(source, Image.new('RGB', (190, 31)), mask(), reader) is source
    reader.assert_not_called()


@pytest.mark.parametrize('background', [0, 255])
def test_dim_row_far_below_is_not_silently_discarded(background):
    im = Image.new('L', (300, 70), background)
    pen = ImageDraw.Draw(im)
    for x in range(5, 290, 5):
        pen.line((x, 5, x, 22), fill=255-background)
        pen.line((x, 45, x, 54), fill=abs(26-background))
    assert screen_reader.faded_row(im)
    assert not screen_reader.faded_row(im.crop((0, 0, 300, 40)))

def test_long_chinese_line_checks_a_different_margin_and_preserves_punctuation():
    source = row('colour', '虚，你努回想，是怎么来到这的。', .999)
    recovered = '虚无，你努力回想，自己是怎么来到这里的。'
    image = Image.new("RGB", (399, 34))
    features = (image.convert('L'), 19, 17)
    reads = Mock(side_effect=[row('frame', recovered), row('margin', recovered)])
    out = ocr_worker.check_han_width(source, image, features, reads)
    assert out['text'] == recovered and out['label'] == 'colour'
    assert reads.call_args_list[0].args[1].size != reads.call_args_list[1].args[1].size
    for invalid in [recovered.replace('回', '后'), recovered.replace('，', '、', 1),
                    recovered+'字', recovered.replace('。', '！')]:
        reads = Mock(side_effect=[row('frame', invalid)])
        assert ocr_worker.check_han_width(source, image, features, reads) is source
    for invalid in [dict(confidence=True), dict(confidence=float('nan')), dict(screen_line=False),
                    dict(boxes_count=True), dict(label='frame'), dict(text=source['text'])]:
        reads = Mock(side_effect=[row('frame', recovered), {**row('margin', recovered), **invalid},
                                  row('tone', source['text'])])
        assert ocr_worker.check_han_width(source, image, features, reads) is source


def test_korean_two_gaps_keep_the_existing_word_boundary():
    from korean_spacing import add_korean_spaces
    im = Image.new('L', (178, 28), 255)
    pen = ImageDraw.Draw(im)
    x = 4
    for step in (2,8,2,2,2,8,2,0):
        pen.rectangle((x,4,x+17,23), fill=0)
        x += 18 + step
    f = (im,20,8)
    for check in (screen_reader.recover_spacing, add_korean_spaces):
        assert check('주간 프로젝트노트', 'ko', f) == '주간 프로젝트 노트'
        assert check('주 간프로젝트노트', 'ko', f) == '주 간프로젝트노트'
        assert check('주간 프로젝트 노트', 'ko', f) == '주간 프로젝트 노트'

def three_readings(words, scores=(.99, .995, .98)):
    return [row(label, text, score) for label, text, score in
            zip(('colour', 'tone', 'frame'), words, scores)]


@pytest.mark.parametrize('lang,words,expected', [
    ('zh', ['开始；保存进度']*3, '开始；保存进度'),
    ('zh', ['攻击(力量+3）', '攻击(力量+3)', '攻击（力量+3）'], '攻击（力量+3）'),
    ('zh', ['3月 27 日', '3月27日', '3月27 日'], '3月27日'),
    ('zh', ['2024 年度报告', '2024年度报告', '2024 年度报告'], '2024 年度报告'),
    ('ko', ['2025년']*3, '2025년'),
    ('ko', ['화면을 읽습니다.', '화면을 읽습니다.', '화면을 읽습니다'], '화면을 읽습니다.'),
])
def test_structured_line_preserves_an_observed_reading(lang, words, expected):
    votes = three_readings(words)
    answer, _ = screen_reader.rapid_consensus(votes, lang, mask())
    assert answer == expected
    assert answer in words


@pytest.mark.parametrize('lang,words', [
    ('zh', ['3月 2 7 日', '3月27日', '3月27 日']),
    ('zh', ['3月 27 日', '3月28日', '3月27 日']),
    ('zh', ['攻击(力量-3）', '攻击(力量+3)', '攻击（力量+3）']),
    ('zh', ['攻击(力量+3）', '攻击(力量+3)', '攻击（力量+3)']),
    ('ko', ['2025년','2026년','2025년']),
    ('ko', ['화면을 읽습니다.', '화면을 읽습니다.', '화면을 잃습니다']),
])
def test_structured_line_never_vouches_for_conflicting_values(lang, words):
    votes = three_readings(words)
    assert screen_reader._structured_line([(r['text'],r['confidence']) for r in votes], lang, mask()) is None


def test_bad_year_score_falls_back():
    votes = three_readings(['2025년']*3, scores=(.99,.99,.90))
    assert screen_reader.rapid_consensus(votes, 'ko', mask())[0] is None

def test_long_han_recovery_needs_ink_width_and_two_exact_extensions():
    text = '在今天这个特殊的，神十四号航天员也'
    full = '在今天这个特殊的日子里，神舟十四号航天员也'
    im = Image.new("L", (342, 24), 255)
    source = row('colour', text)
    original = im.convert('RGB')
    for width in (160, 324):
        ImageDraw.Draw(im).rectangle((8, 4, 8+width, 18), fill=0)
        reads = Mock(side_effect=[row('frame', text), row('wide', full), row('wider', full)])
        result = ocr_worker.check_han_width(source, original, (im, 15, 11), reads)
        assert result['text'] == (full if width == 324 else text)
        assert reads.call_count == (3 if width == 324 else 1)
    for result in [row('wider', text), row('wider', full, .96), row('wider', full.replace('，', '、'))]:
        reads = Mock(side_effect=[row('frame', text), row('wide', full), result])
        assert ocr_worker.check_han_width(source, original, (im, 15, 11), reads) is source
