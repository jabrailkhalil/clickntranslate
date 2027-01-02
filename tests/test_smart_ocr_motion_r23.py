from unittest.mock import Mock, patch

import pytest
import game_mode
from test_desktop_ux import app
from test_dynamic_cloud_requests import live_cloud, answer
from test_dynamic_session_boundaries import live_overlays
from test_dynamic_live_argos import _frame


def test_ignore_only_isolated_caret_and_keep_separated_strokes():
    start = (8, 24, bytes(8 * 24))
    for width in range(1, 4):
        data = bytearray(start[2])
        for i in range(5, 23):
            data[i*8:i*8 + width] = bytes([255]) * width
        end = (8, 24, bytes(data))
        assert game_mode._local_edit(start, end)
        assert not game_mode._local_edit(start, end, ignore_caret=True)
        data[8*12] = 0
        assert game_mode._local_edit(start, (8, 24, bytes(data)), ignore_caret=True)
    for bad in [None, (8, 24, b''), (4, 4, bytes(16))]:
        assert not game_mode._local_edit(start, bad, ignore_caret=True)


@pytest.mark.parametrize('engine,ocr,on,active', [
    ('HyMT', 'Tesseract', True, True), ('hymt', 'RapidOCR', True, True),
    ('HyMT', 'Tesseract', False, False), ('Google', 'RapidOCR', True, False),
    ('Argos', 'API', True, False), ('HyMT', 'API', True, False),
    ('Argos', 'Windows', False, True),
])
def test_local_change_gate(live_overlays, monkeypatch, engine, ocr, on, active):
    ui = live_overlays()
    ui.config.update(translator_engine=engine, ocr_engine=ocr)
    ui._start_ocr = Mock()
    monkeypatch.setattr('ocr._SMART_OCR', on)
    monkeypatch.setattr(game_mode, 'sys', Mock(platform='win32'))
    monkeypatch.setenv('CLICKNTRANSLATE_SMART_LIVE_OCR', '1')
    with patch.object(game_mode, '_local_caption_sample', wraps=game_mode._local_caption_sample) as sample:
        ui._process_frame(_frame('Level 10'))
        ui._consume_ocr_result('Level 10', 'old')
        ui._process_frame(_frame('Level 11'))
        assert sample.called == active
        if active:
            assert ui._start_ocr.call_count == 2


@pytest.mark.parametrize('width', [1, 2, 3])
@pytest.mark.parametrize('size', [(512, 192), (1024, 215)])
def test_six_to_eight_is_not_a_caret(live_overlays, monkeypatch, width, size):
    from PyQt5 import QtCore, QtGui
    w, h = size
    dx = w // 512
    a = QtGui.QImage(w, h, QtGui.QImage.Format_RGB32)
    a.fill(QtCore.Qt.black)
    painter = QtGui.QPainter(a)
    for y in (40, 52, 64):
        painter.fillRect(90 * dx, y, 12 * dx, 2, QtCore.Qt.white)
    painter.fillRect(90 * dx, 42, width * dx, 22, QtCore.Qt.white)
    painter.fillRect((102 - width) * dx, 54, width * dx, 10, QtCore.Qt.white)
    painter.end()
    b = a.copy()
    painter = QtGui.QPainter(b)
    painter.fillRect((102 - width) * dx, 42, width * dx, 10, QtCore.Qt.white)
    painter.end()
    one, two = map(game_mode._local_caption_sample, (a, b))
    assert game_mode._local_edit(one, two, ignore_caret=True)
    assert game_mode._local_edit(two, one, ignore_caret=True)
    ui = live_overlays()
    ui.config.update(translator_engine='hymt', ocr_engine='Tesseract')
    ui._start_ocr = Mock()
    monkeypatch.setattr(game_mode, '_smart_live_enabled', lambda: True)
    ui._process_frame(a)
    ui._consume_ocr_result('6', '6')
    ui._process_frame(b)
    assert ui._start_ocr.call_count == 2
