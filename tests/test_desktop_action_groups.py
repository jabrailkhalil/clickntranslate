"""Visible desktop actions follow the active page and its contents."""
import pytest
from PyQt5 import QtCore

import main
from dialog_text import LANGUAGES
from engine_center import text as center_text
from radial_text import radial_text
from selection_options import TEXT
from settings_guide_content import guide_updates
from settings_window import language_manager_text
from settings_sections import PAGE_APPLICATION, PAGE_TRANSLATION, page_caption
from test_desktop_ux import app, window


@pytest.mark.parametrize('lang', LANGUAGES)
def test_settings_paths_in_help_use_current_visible_actions(lang):
    help_html = main.help_text(lang)
    app_page = page_caption(lang, PAGE_APPLICATION)
    arrow = ' ← ' if lang == 'ar' else ' → '
    assert arrow.join((app_page, radial_text(lang, 'title'))) in help_html
    updates = guide_updates(lang)
    selection_path = arrow.join((page_caption(lang, PAGE_TRANSLATION), TEXT[lang][4]))
    assert selection_path in updates['selection_behavior'][1]
    assert selection_path in help_html
    assert arrow.join((app_page, center_text(lang, 'title'))) in updates['api_connections'][0]
    assert 'PP-OCRv5' in help_html
    path = arrow.join((app_page, center_text(lang, 'title'), language_manager_text(lang, 'translation_section'), 'Argos'))
    assert path in main.ui_text(lang, 'install_argos_packages_hint')
    assert main.hotkey_language_text(lang, 'hotkey_section') in help_html


def test_document_actions_follow_draft_and_selection(window, app):
    dialog = main.DocumentTranslationDialog(window)
    try:
        dialog.show()
        app.processEvents()
        assert not dialog.remove_button.isEnabled()
        assert not dialog.translate_file_button.isEnabled()
        assert not dialog.translate_selected_button.isEnabled()
        dialog.original_view.setPlainText('Draft text')
        assert dialog.translate_file_button.isEnabled()
        assert dialog.remove_button.text() == main.doc_text(dialog.lang, 'clear_text')
        assert dialog.remove_button.isEnabled()
        assert not dialog.translate_selected_button.isEnabled()
        dialog.original_view.selectAll()
        assert dialog.translate_selected_button.isEnabled()
        cursor = dialog.original_view.textCursor()
        cursor.clearSelection()
        dialog.original_view.setTextCursor(cursor)
        assert not dialog.translate_selected_button.isEnabled()
        dialog.remove_button.click()
        assert not dialog.original_view.toPlainText()
        assert not dialog.remove_button.isEnabled()
        assert not dialog.translate_file_button.isEnabled()
    finally:
        dialog.close()
        dialog.deleteLater()


@pytest.mark.parametrize('lang', ['ru', 'ar'])
def test_result_swap_stays_between_the_language_fields(window, app, lang):
    window.set_interface_language(lang)
    dialog = main.TranslationResultDialog(
        window, 'Главный вход', False, lang, window.current_theme, 'Main entrance', 'en', 'ru')

    def bounds(widget):
        return QtCore.QRect(widget.mapTo(dialog, QtCore.QPoint()), widget.size())

    try:
        dialog.show()
        app.processEvents()
        for width in (740, 520, 740):
            dialog._resize_result_view(QtCore.QSize(width, 520))
            app.processEvents()
            source, swap, target = map(bounds, (dialog.source_combo, dialog.swap_button, dialog.target_combo))
            if width == 520:
                assert bounds(dialog.source_panel).bottom() < swap.top()
                assert swap.bottom() < bounds(dialog.result_panel).top()
            else:
                left, right = sorted((source, target), key=lambda r: r.left())
                assert left.right() < swap.left() < swap.right() < right.left()
                assert abs(source.center().y() - swap.center().y()) <= 1
                assert abs(target.center().y() - swap.center().y()) <= 1
        dialog.source_toggle.click()
        app.processEvents()
        assert not dialog.swap_button.isVisible() and dialog.target_combo.isVisible()
        dialog.source_toggle.click()
        app.processEvents()
        assert dialog.swap_button.isVisible()
    finally:
        dialog.close()
        dialog.deleteLater()


@pytest.mark.parametrize('copy_mode', [False, True])
def test_history_footer_matches_the_records_on_screen(window, app, copy_mode):
    window.show_settings()
    settings = window.settings_window
    if copy_mode:
        settings.show_copy_history_view()
        clear, count = settings.copy_history_clear_button, settings.copy_history_count_label
    else:
        settings.show_history_view()
        clear, count = settings.history_clear_button, settings.history_count_label
    for records in ([], [dict(text='Copy', original='Source', translated='Result', language='en')], []):
        settings._populate_history_cards(records, copy_mode=copy_mode)
        app.processEvents()
        assert clear.isVisible() == bool(records)
        assert count.isVisible() == bool(records)
