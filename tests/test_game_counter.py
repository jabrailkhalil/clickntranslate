"""Only admit fully supported, double-read single-line counters."""
from unittest.mock import Mock

import pytest
from PIL import Image, ImageDraw

import game_counter
import screen_reader


def field(*, sign=False, unit=False, two=False):
    im = Image.new("RGB", (380, 100), "white")
    paint = ImageDraw.Draw(im)
    for x in (20, 45, 70, 95, 120, 195, 220):
        paint.rectangle((x, 24, x+18, 68), fill="black")
    for y in (35, 57):
        paint.rectangle((145, y, 150, y+5), fill="black")
    if sign:
        paint.rectangle((160, 45, 180, 49), fill="black")
    if unit:
        paint.rectangle((245, 24, 264, 68), fill="black")
    if two:
        paint.rectangle((25, 82, 155, 91), fill="black")
    return im


@pytest.mark.parametrize('first,second,expected', [
    ('Score: 50','Score: 50',True),
    ('Score: 50','Score: 05',False),
    ('Score: 5','Score: 5',False),
    ('Score: 5O','Score: 5O',False),
    ('Score: 50%','Score: 50%',False),
    ('Scores: 50','Scores: 50',False),
])
def test_counter_needs_consensus_and_visible_columns(monkeypatch,first,second,expected):
    reader=Mock(side_effect=[[(None,s,.98)]for s in (first,second)])
    monkeypatch.setattr(screen_reader,'read_without_detection',reader)
    result=game_counter.read_game_counter(object(),field())
    assert bool(result)==expected
    if expected:
        assert result[0][1]==first
        assert reader.call_args_list[1].args[1].width < 380


@pytest.mark.parametrize('flags',[dict(sign=True),dict(unit=True),dict(two=True)])
def test_never_drop_sign_or_unit(monkeypatch,flags):
    monkeypatch.setattr(screen_reader,'read_without_detection',lambda *a: [(None,'Score: 50',.99)])
    assert game_counter.read_game_counter(object(),field(**flags)) is None


@pytest.mark.parametrize('value', [[],[(None,'Score: 50',.62)],RuntimeError('unsupported')])
def test_normal_path_preserved_when_unavailable(monkeypatch,value):
    monkeypatch.setattr(screen_reader,'read_without_detection',Mock(side_effect=[value]))
    assert game_counter.read_game_counter(object(),field()) is None
