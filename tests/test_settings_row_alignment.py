"""Settings geometry and text ink in the rendered, scaled application."""
import pytest
from PyQt5 import QtCore, QtGui

import main
from settings_sections import PAGE_APPLICATION, PAGE_OCR, PAGE_TRANSLATION
from test_desktop_ux import window, app


def in_page(widget, page):
    return QtCore.QRect(widget.mapTo(page, QtCore.QPoint()), widget.size())


@pytest.mark.parametrize('lang', main.INTERFACE_LANGUAGE_BY_CODE)
def test_settings_pairs_and_field_edges_are_stable(window, app, lang):
    window.set_interface_language(lang)
    window.show_settings()
    s = window.settings_window
    column = None
    for page_id, pairs in (
        (PAGE_APPLICATION, (
            (s.autostart_checkbox, s.theme_combo),
            (s.start_minimized_checkbox, s.ui_scale_control),
            (s.copy_history_checkbox, s.translation_font_control))),
        (PAGE_TRANSLATION, (
            (s.copy_translated_checkbox, s.translator_combo),
            (s.replace_select_all_checkbox, s.result_window_control),
            (s.restore_clipboard_checkbox, s.capture_memory_modes),
            (s.auto_translate_checkbox, s.auto_translate_delay_controls))),
        (PAGE_OCR, (
            (s.ocr_join_paragraphs_checkbox, s.ocr_engine_combo),
            (s.dim_screen_during_ocr_checkbox, s.ocr_dim_strength_control))),
    ):
        s._set_settings_page(page_id)
        app.processEvents()
        for checkbox, control in pairs:
            left, right = in_page(checkbox, s), in_page(control, s)
            if column is None:
                column = right.left(), right.right()
            assert (right.left(), right.right()) == column, (page_id, lang, control, right)
            assert abs(left.center().y() - right.center().y()) <= 1
            assert not left.intersects(right)
            assert s.rect().contains(right) and s.rect().contains(left)
    assert not in_page(s.translation_font_preview, s).intersects(in_page(s.button_tooltips_checkbox, s))


@pytest.mark.parametrize('percent', [80, 100, 125, 137, 160, 200])
def test_same_caption_ink_stays_aligned_in_the_proxy(window, app, percent):
    """Catch the one-pixel logical vs physical drift even with identical row rectangles."""
    window.set_interface_language('en')
    if window.current_theme != 'Светлая':
        window.toggle_theme()
    window.set_ui_scale_percent(percent)
    window.show_settings()
    s = window.settings_window
    s._set_settings_page(PAGE_TRANSLATION)
    checkbox, label, combo = s.copy_translated_checkbox, s.translator_engine_label, s.translator_combo
    checkbox.setText('HMX')
    label.setText('HMX')
    with QtCore.QSignalBlocker(combo):
        combo.setItemText(combo.currentIndex(), 'HMX')
    app.processEvents()
    c = window._ui_scale_controller
    image = c.view.viewport().grab().toImage()
    ratio = image.devicePixelRatio()
    def ink(widget, begin, end):
        start = c.map_widget_to_view(widget, QtCore.QPoint(begin, 2)) * ratio
        stop = c.map_widget_to_view(widget, QtCore.QPoint(end, widget.height()-2)) * ratio
        ys = [y for y in range(start.y(), stop.y())
              if any(QtGui.qGray(image.pixel(x, y)) < 130 for x in range(start.x(), stop.x()))]
        assert ys, (widget, start, stop)
        return min(ys), max(ys)
    strokes = [ink(checkbox, 25, checkbox.width()), ink(label, 0, label.width()),
               ink(combo, 5, combo.width()-30)]
    for edge in zip(*strokes):
        assert max(edge) - min(edge) <= 1, (percent, strokes)
