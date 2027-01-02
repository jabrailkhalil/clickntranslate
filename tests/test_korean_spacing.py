"""Synthetic ink-column tests for a post-recognition Hangul spacing pass."""
import pytest
from PIL import Image, ImageDraw

from korean_spacing import add_korean_spaces


def features(widths=(18,18,18,18), gaps=(2,10,2)):
    image = Image.new("L", (sum(widths)+sum(gaps)+8, 28), 255)
    x = 4
    for w, gap in zip(widths, (*gaps, 0)):
        ImageDraw.Draw(image).rectangle((x, 4, x+w-1, 23), fill=0)
        x += w+gap
    return image, 20, image.width-8


def test_geometric_break_and_idempotence():
    g = features()
    pixels = g[0].tobytes()
    q = add_korean_spaces("게임시작", "ko", g)
    assert q == "게임 시작"
    assert add_korean_spaces(q, "ko", g) == q
    assert g[0].tobytes() == pixels


@pytest.mark.parametrize('bad', [
    '게임 시작', '게 임시작', '게임  시작', '게임\n시작',
    '게임 버튼!', '스킬A1', 'B  12:34', ' 게임시작', '도전', '', '시'*33,
])
def test_existing_spacing_or_ambiguous_layout_survives(bad):
    assert add_korean_spaces(bad, 'ko', features()) == bad


def test_dont_split_number():
    g = features(widths=(18, 11, 11, 18), gaps=(2,8,2))
    assert add_korean_spaces("월12일", 'ko', g) == '월12일'


def test_allow_number_next_to_word():
    g = features(widths=(11,18,18,18,18), gaps=(2,8,2,2))
    assert add_korean_spaces("1번사용자", 'ko', g) == '1번 사용자'


@pytest.mark.parametrize('gaps', [(1,1,1), (2,24,2), (3,6,3), (6,6,6)])
def test_flat_extreme_or_conflicting_widths(gaps):
    assert add_korean_spaces("게임시작","ko",features(gaps=gaps)) == "게임시작"


@pytest.mark.parametrize('lang', ['ar', 'ja', 'en', 'ko-KR', None])
def test_explicit_korean_only(lang):
    assert add_korean_spaces("게임시작",lang,features()) == '게임시작'


def test_no_features_or_blank_ink():
    for g in (None, (Image.new('L', (90,28), 255), 20, 84)):
        assert add_korean_spaces('게임시작','ko',g) == '게임시작'


def test_narrow_syllable_is_not_a_break():
    assert add_korean_spaces("게임시작", "ko", features(gaps=(2, 8, 2))) == "게임시작"
    assert add_korean_spaces("번역기", "ko", features((10, 10, 10), (10, 1))) == "번역기"
