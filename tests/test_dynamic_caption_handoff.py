"""Use controlled OCR and translation events, never the real desktop."""
from unittest import mock

import pytest
from PyQt5 import QtCore, QtGui

import game_mode
from test_desktop_ux import app
from test_dynamic_nested_capture import paired
from test_dynamic_session_boundaries import live_overlays
from text_direction import directional_text_flags, text_option


@pytest.mark.parametrize('height, smooth, lines, use_smaller_image', [
    (24, True, 1, True), (24, False, 1, False), (12, True, 1, False), (12, True, 2, False),
])
def test_windows_resampling_only_for_large_smoothed_single_lines(height, smooth, lines, use_smaller_image):
    frame = QtGui.QImage(240, 62, QtGui.QImage.Format_RGB32)
    frame.fill(QtCore.Qt.white)
    painter = QtGui.QPainter(frame)
    for row in range(lines):
        y = 12 + row * 22
        for x in range(25, 222, 30):
            painter.fillRect(x, y, 8, height, QtGui.QColor('#111111'))
            if smooth:
                painter.fillRect(x - 1, y, 1, height, QtGui.QColor('#999999'))
    painter.end()
    original = frame.copy()
    ordinary = game_mode._prepare_game_ocr_variants(frame)[0][1]
    windows = game_mode._prepare_game_ocr_variants(frame, windows_ocr=True)[0][1]
    assert ordinary.width > 3 * frame.width()
    assert (windows.width < 3 * frame.width()) == use_smaller_image
    assert frame == original


def test_in_place_background_softens_only_under_the_caption(app, paired):
    overlay, _ = paired
    frame = QtGui.QImage(overlay.region.size(), QtGui.QImage.Format_RGB32)
    frame.fill(QtCore.Qt.white)
    painter = QtGui.QPainter(frame)
    for x in range(0, frame.width(), 4):
        painter.fillRect(x, 0, 2, frame.height(), QtCore.Qt.black)
    painter.end()
    original = frame.copy()

    def contrast(rect, alpha):
        overlay.set_output_geometry(rect)
        overlay.change_style(opacity=alpha)
        overlay._consume_ocr_result(str(alpha) + str(rect.y()), 'A')
        app.processEvents()
        overlay._output_frame = frame
        result = overlay.grab().toImage()
        scale = result.devicePixelRatio()
        samples = [result.pixelColor(round(x * scale), result.height() // 2).lightness()
                   for x in range(75, 110)]
        return max(samples) - min(samples)

    assert contrast(overlay.region, 88) < 5
    assert contrast(overlay.region, 0) > 160
    assert contrast(overlay.region.translated(0, 60), 88) > 10
    assert frame == original


@pytest.fixture(params=['region', 'paired'])
def caption(request, live_overlays, monkeypatch):
    overlay = (live_overlays() if request.param == 'region'
               else request.getfixturevalue('paired')[0])
    monkeypatch.setattr(overlay, '_start_translation', mock.Mock())
    overlay._consume_ocr_result('Start', 'Начало')
    return overlay


@pytest.mark.parametrize('changed, gap, reply, expected', [
    (True, False, 'Запустить', 'Запустить'),
    (False, True, 'Запустить', 'Запустить'),
    (False, False, 'Запустить', 'Начало'),
    (True, False, ' Начало ', 'Начало'),
    (True, False, None, 'Начало'),
    (True, False, '  ', 'Начало'),
])
def test_same_caption_respects_scene_and_reply(caption, changed, gap, reply, expected):
    if gap:
        caption._consume_ocr_result('')
    caption._ocr_frame_changed = changed
    caption._consume_ocr_result('Start', reply)
    assert caption.card.isVisible()
    assert caption.translation_label.text() == expected
    caption._start_translation.assert_not_called()


def test_fast_change_never_unmaps_the_previous_caption(caption, app):
    area = caption.card.geometry()
    with mock.patch.object(caption.card, 'hide', wraps=caption.card.hide) as hide:
        caption._consume_ocr_result('Next')
        app.processEvents()
        assert caption.card.isVisible() and caption.translation_label.text() == 'Начало'
        assert caption._caption_deadline.isActive()
        caption._apply_translation(caption._revision, 'Next', 'Дальше', '')
        app.processEvents()
        hide.assert_not_called()
        assert caption.card.geometry() == area and caption.translation_label.text() == 'Дальше'
        assert not caption._caption_deadline.isActive()


def test_long_translation_cannot_extend_the_previous_caption_forever(caption):
    with mock.patch.object(caption._caption_deadline, 'start', wraps=caption._caption_deadline.start) as start:
        for source in ('One', 'Two', 'Three'):
            caption._consume_ocr_result(source)
        start.assert_called_once()
    assert 0 < caption._caption_deadline.interval() < caption.interval_ms
    caption._caption_deadline.timeout.emit()
    assert caption.card.isHidden() and not caption.translation_label.text()
    caption._apply_translation(caption._revision, 'Three', 'Три', '')
    assert not caption.card.isHidden() and caption.translation_label.text() == 'Три'


def test_one_missing_read_reuses_completed_text_but_two_clear_it(caption):
    caption._consume_ocr_result('')
    caption._consume_ocr_result('Start')
    caption._start_translation.assert_not_called()
    assert caption.card.isVisible() and caption.translation_label.text() == 'Начало'
    caption._consume_ocr_result('')
    caption._consume_ocr_result('')
    assert caption.card.isHidden() and not caption.translation_label.text()
    caption._consume_ocr_result('Start')
    caption._start_translation.assert_called_once_with('Start')


@pytest.mark.parametrize('translation, right_aligned', [('افتح الباب', True), ('Open', False)])
def test_output_leading_edge_follows_the_text_not_the_ui(app, paired, translation, right_aligned):
    overlay, _ = paired
    overlay.set_output_geometry(QtCore.QRect(8, 70, 300, 58))
    overlay.change_style(font_size=22, opacity=100)
    overlay._consume_ocr_result('Source', translation)
    app.processEvents()
    image = overlay.translation_label.grab().toImage()
    bright = [x for x in range(image.width())
              if any(image.pixelColor(x, y).lightness() > 160 for y in range(image.height()))]
    assert bright
    if right_aligned:
        assert min(bright) > image.width() // 2
    else:
        assert max(bright) < image.width() // 2


@pytest.mark.parametrize('interrupt', ['pause', 'focus', 'failure', 'close'])
def test_interrupts_end_in_flight_handoff_immediately(caption, monkeypatch, interrupt):
    caption._consume_ocr_result('Next')
    revision = caption._revision
    if interrupt == 'pause':
        caption._toggle_pause()
    elif interrupt == 'focus':
        monkeypatch.setattr(caption, '_target_is_active', lambda: False)
        assert not game_mode._game_target_available(caption)
    elif interrupt == 'failure':
        caption._apply_translation(revision, 'Next', '', 'failed')
    else:
        caption.close()
    assert not caption._caption_deadline.isActive()
    assert not caption.translation_label.isVisible() or not caption.translation_label.text()


@pytest.mark.parametrize('translation', ['Мы доберёмся до башни ночью.', 'توجّه إلى البوابة قبل شروق الشمس', 'unbrokenwordwithoutaspace'])
def test_paired_output_fits_long_text_and_restores_requested_size(app, paired, translation):
    overlay, _ = paired
    bounds = QtCore.QRect(8, 70, 180, 62)
    overlay.set_output_geometry(bounds)
    overlay.change_style(font_size=32)
    overlay._consume_ocr_result('Long', translation)
    app.processEvents()
    label = overlay.translation_label
    label.grab()
    fitted = label._fitted_font
    assert 10 <= fitted.pixelSize() < 32
    device = QtGui.QImage(label.size(), QtGui.QImage.Format_ARGB32)
    painter = QtGui.QPainter(device)
    painter.setFont(fitted)
    options = text_option(translation, directional_text_flags(translation) | QtCore.Qt.AlignAbsolute | QtCore.Qt.AlignTop)
    options.setWrapMode(QtGui.QTextOption.WrapAtWordBoundaryOrAnywhere)
    extent = painter.boundingRect(QtCore.QRectF(label.contentsRect()), translation, options)
    painter.end()
    assert extent.width() <= label.width() and extent.height() <= label.height()
    label.grab()
    assert fitted is label._fitted_font
    overlay._consume_ocr_result('Short', 'Да')
    app.processEvents()
    label.grab()
    assert label._fitted_font.pixelSize() == overlay.output_style['font_size'] == 32
    assert overlay.geometry() == bounds
