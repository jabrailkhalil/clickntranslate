"""Exercise the region UI and process policy without capturing the desktop."""
from unittest.mock import Mock, patch

import pytest
from PyQt5 import QtCore, QtGui

import argos_live
import background_tasks
import game_mode
import translater
from test_desktop_ux import app
from test_dynamic_session_boundaries import live_overlays


def _frame(text):
    frame = QtGui.QImage(1600, 400, QtGui.QImage.Format_RGB32)
    frame.fill(QtCore.Qt.black)
    painter = QtGui.QPainter(frame)
    font = QtGui.QFont("Segoe UI")
    font.setPixelSize(18)
    painter.setFont(font)
    painter.setPen(QtCore.Qt.white)
    painter.drawText(QtCore.QPoint(20, 60), text)
    painter.end()
    return frame


@pytest.mark.parametrize('before,after', [
    ('Time left: 05', 'Time left: 06'), ('Shield +10%', 'Shield -10%'),
    ('Cost: 2.50', 'Cost: 2.51'), ('Total ٣٥', 'Total ٣٦'), ('Level 11', 'End'),
])
def test_obsolete_number_never_bridges_new_request(live_overlays, before, after):
    ui = live_overlays()
    ui._consume_ocr_result(before, 'old')
    assert ui.translation_label.text() == 'old'
    ui._consume_ocr_result(after)
    assert ui.card.isHidden()
    assert not ui.translation_label.text()
    assert not ui._caption_deadline.isActive()
    ui._apply_translation(ui._revision, after, 'new', '')
    assert ui.translation_label.text() == 'new' and not ui.card.isHidden()


def test_numeric_change_while_waiting_for_another_caption(live_overlays):
    ui = live_overlays()
    ui._consume_ocr_result('Life 5', 'Жизнь 5')
    ui._consume_ocr_result('Lives left 5')
    assert ui._caption_deadline.isActive()
    ui._consume_ocr_result('Lives left 4')
    assert ui.card.isHidden()
    assert not ui._caption_deadline.isActive()


@pytest.mark.parametrize('before,after', [
    ('Time left: 05', 'Time left: 06'), ('Shield +10%', 'Shield -10%'),
    ('Level 10', 'Level 11'),
])
def test_small_offline_counter_refreshes_on_next_capture(live_overlays, before, after):
    ui = live_overlays()
    ui.config['translator_engine'] = 'Argos'
    ui._start_ocr = Mock()
    first, second = _frame(before), _frame(after)
    ui._process_frame(first)
    ui._consume_ocr_result(before, 'old')
    ui._process_frame(first)
    assert ui._start_ocr.call_count == 1
    ui._process_frame(second)
    assert ui._start_ocr.call_count == 2
    ui._process_frame(second)
    assert ui._start_ocr.call_count == 2
    ui._toggle_pause()
    assert ui._caption_sample is None


def test_small_word_edit_needs_confirmation_and_noise_is_ignored(live_overlays):
    ui = live_overlays()
    ui.config['translator_engine'] = 'Argos'
    ui._start_ocr = Mock()
    a = _frame('I have not reached the gate.')
    b = _frame('I have now reached the gate.')
    ui._process_frame(a)
    ui._consume_ocr_result('I have not reached the gate.', 'Старая строка')
    noisy = a.copy()
    noisy.setPixelColor(105, 50, QtGui.QColor('white'))
    for f in [noisy, a, b, a, b]:
        ui._process_frame(f)
        assert ui._start_ocr.call_count == 1
    ui._process_frame(b)
    assert ui._start_ocr.call_count == 2


@pytest.mark.parametrize('direct,translator', [(True,'Argos'), (False,'Google')])
def test_high_detail_path_never_bills_online_service(live_overlays, direct, translator):
    ui = live_overlays(direct=direct)
    ui.config['translator_engine'] = translator
    ui._start_ocr = Mock()
    with patch.object(game_mode, '_local_caption_sample', side_effect=AssertionError):
        ui._process_frame(_frame('Level 10'))
        ui._process_frame(_frame('Level 11'))


def test_cancelled_translation_cannot_overwrite_new_counter(live_overlays, monkeypatch):
    ui = live_overlays()
    ui.config['translator_engine'] = 'Argos'
    ui._start_translation = game_mode.GameTranslationOverlay._start_translation.__get__(ui)
    work = []
    monkeypatch.setattr(background_tasks.TRANSLATION_EXECUTOR, 'submit', lambda task: work.append(task) or True)
    translate = Mock(return_value='Уровень 12')
    monkeypatch.setattr(translater, 'translate_text', translate)
    ui._consume_ocr_result('Level 10', 'Уровень 10')
    ui._consume_ocr_result('Level 11')
    ui._consume_ocr_result('Level 12')
    work.pop(0)()
    assert not ui.translation_label.text()
    work.pop(0)()
    assert ui.translation_label.text() == 'Уровень 12'
    assert translate.call_count == 1 and translate.call_args.kwargs['live_region'] is True


@pytest.mark.parametrize('case', ['pressure', 'incompatible', 'cancel', 'failure'])
def test_resident_guards(tmp_path, monkeypatch, case):
    monkeypatch.setattr(argos_live, '_retry_at', 0)
    monkeypatch.setattr(argos_live, '_compatible', lambda *args: case != 'incompatible')
    monkeypatch.setattr(argos_live, 'memory_pressure_high', lambda: case == 'pressure')
    client = Mock()
    client.request.side_effect = OSError('unsupported')
    monkeypatch.setattr(argos_live, '_client', client)
    runtime = dict(command=['python', 'adapter'], folder=tmp_path, receipt={'generation': 'a'*32})
    msg = dict(action='translate', source_code='en', target_code='ru', text='test')
    store = Mock(root=tmp_path)
    if case == 'cancel':
        with pytest.raises(argos_live.WorkerCancelled):
            argos_live.translate(runtime, store, msg, lambda: True, 5)
    else:
        assert argos_live.translate(runtime, store, msg, None, 5) is None
        assert argos_live.translate(runtime, store, msg, None, 5) is None
    assert client.request.call_count == int(case == 'failure')
    if case == 'pressure':
        assert client.close.called
