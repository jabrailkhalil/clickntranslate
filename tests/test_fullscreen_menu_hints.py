"""Paint generated fullscreen translations with the real Qt text metrics."""
from unittest.mock import Mock

import pytest
from PyQt5 import QtCore, QtGui

import ocr
from test_fullscreen_positioning import application, controlled_overlay


@pytest.mark.parametrize('lang, label', [('en', 'Apply'), ('ru', 'Готово'), ('ar', 'تطبيق'), ('pt', 'Aplicar')])
@pytest.mark.parametrize('width', [400, 1000])
def test_centered_labels_keep_their_anchor_and_hint_uses_free_space(controlled_overlay, monkeypatch, lang, label, width):
    overlay = controlled_overlay
    overlay.setFixedSize(width, 160)
    monkeypatch.setattr(ocr, 'get_cached_ocr_config', lambda: {'interface_language': lang})
    for control in (overlay.lang_combo, overlay.target_lang_combo, overlay.translate_arrow_label):
        control.hide()
    blocks = [(QtCore.QRectF(width / 2 - 70, 28, 140, 26), 'Settings', label),
              (QtCore.QRectF(width / 2 - 55, 80, 110, 22), 'Close', label)]
    if width == 1000:
        blocks.append((QtCore.QRectF(860, 20, 120, 26), 'Right corner', label))
    painted = ocr._layout_screen_translation_blocks(blocks, 160, overlay._translation_block_layout)
    canvas = QtGui.QImage(width, 160, QtGui.QImage.Format_ARGB32)
    canvas.fill(QtCore.Qt.transparent)
    painter = QtGui.QPainter(canvas)
    try:
        for rect, original, text, layout in painted:
            overlay._paint_block(painter, rect, original, text, layout, draw_background=False)
    finally:
        painter.end()
    for rect, *_ in blocks[:2]:
        area = rect.toAlignedRect()
        ink = [x for x in range(area.left(), area.right() + 1)
               if any(canvas.pixelColor(x, y).alpha() for y in range(area.top(), area.bottom() + 1))]
        assert ink and abs((min(ink) + max(ink)) / 2 - width / 2) <= 4
    recorder = Mock()
    recorder.fontMetrics.return_value = QtGui.QFontMetrics(QtGui.QFont('Segoe UI', 11))
    overlay._paint_hint(recorder, painted)
    recorder.drawText.assert_called_once()
    box, _, text = recorder.drawText.call_args.args
    assert text and QtCore.QRectF(overlay.rect()).contains(box)
    assert not any(box.intersects(layout[0]) for _, _, _, layout in painted)
    if width == 1000:
        assert text == ocr.ocr_ui_text(lang, 'fullscreen_hint')
        assert box.left() < width / 2


def test_no_hint_when_even_the_escape_key_would_cover_text(controlled_overlay):
    overlay = controlled_overlay
    painter = Mock()
    painter.fontMetrics.return_value = QtGui.QFontMetrics(QtGui.QFont('Segoe UI', 11))
    overlay._paint_hint(painter, [(None, None, None, (QtCore.QRectF(overlay.rect()),))])
    painter.drawText.assert_not_called()
