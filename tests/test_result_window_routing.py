"""Editable result windows share explicit choices, not background requests."""
import pytest
from PyQt5.QtCore import Qt

import main
from test_main_request_ownership import (
    _change_target, _finish, _saved_records, _start, app, editor, temporary_profile, wait_until,
)


def test_preview_pair_round_trip_retires_main_request_before_the_reply(app, editor):
    window, provider, history, warnings, path = editor
    old = _start(window, provider, 'First input')
    old.stream('First part')
    wait_until(app, lambda: window.main_result_view.toPlainText() == 'First part')
    preview = window._open_main_result_window()
    try:
        preview.source_edit.setPlainText('Private edit')
        for target in ('de', 'fr'):
            preview.target_combo.setCurrentIndex(preview.target_combo.findData(target))
            assert window._configured_main_translation_pair() == ('en', target)
            assert old.cancel() and window.translate_button.isEnabled()
            assert not window.main_result_view.toPlainText()
        _finish(app, old, 'Late reply')
        assert preview.source_edit.toPlainText() == 'Private edit'
        assert not window.main_result_view.toPlainText()
        assert history == _saved_records(path) == [] and not warnings
        assert app.clipboard().text() == 'Unchanged clipboard'
    finally:
        preview.close()


def test_automatic_preview_leaves_an_independent_main_request_alone(app, editor):
    window, provider, history, warnings, _ = editor
    window.config.update(auto_translate_enabled=True, close_result_window_on_outside_click=False)
    preview = window._open_main_result_window()
    try:
        _change_target(window, 'de')
        manual = _start(window, provider, 'Main text', target='de')
        preview.source_edit.setPlainText('Preview text')
        assert preview._auto_translate_timer.isActive()
        preview._run_auto_translation()
        automatic = provider.next(('Preview text', 'en', 'fr', 'google'))
        _finish(app, automatic, 'French preview')
        assert preview.text_edit.toPlainText() == 'French preview'
        assert window._configured_main_translation_pair() == ('en', 'de')
        _finish(app, manual, 'German answer')
        assert window.main_result_view.toPlainText() == 'German answer'
        assert history == [('Main text', 'German answer', 'de')] and not warnings
        assert app.clipboard().text() == 'German answer'
    finally:
        preview.close()


def test_window_provider_controls_detection_and_preserves_a_private_draft(app, editor):
    window, provider, history, _, _ = editor
    window.config['result_window_preferences'] = {'main': {'engine': 'MyMemory'}}
    dialog = window.open_text_translation()
    try:
        assert dialog.source_combo.findData('auto') < 0
        dialog.source_edit.setPlainText('Private draft')
        dialog.engine_combo.setCurrentIndex(dialog.engine_combo.findData('google'))
        dialog.source_combo.setCurrentIndex(dialog.source_combo.findData('auto'))
        assert dialog.source_code == 'auto' and not dialog.swap_button.isEnabled()
        dialog.target_combo.setCurrentIndex(dialog.target_combo.findData('en'))
        dialog.engine_combo.setCurrentIndex(dialog.engine_combo.findData('mymemory'))
        assert dialog.source_combo.findData('auto') < 0 and dialog.swap_button.isEnabled()
        source = dialog.source_combo.currentData()
        assert source != 'en' and dialog.target_combo.currentData() == 'en'
        assert dialog.target_combo.findData(source) < 0
        assert not provider.active and not history
        dialog.translate_button.click()
        job = provider.next(('Private draft', source, 'en', 'mymemory'))
        _finish(app, job, 'Manual translation')
        assert dialog.text_edit.toPlainText() == 'Manual translation'
    finally:
        dialog.close()


@pytest.mark.parametrize('locale', ['ru', 'ar'])
def test_live_language_change_relabels_the_existing_provider_menu(app, editor, locale):
    window, provider, _, _, _ = editor
    window.config['close_result_window_on_outside_click'] = False
    existing = window.open_text_translation()
    existing.source_edit.setPlainText('Private draft')
    existing.engine_combo.setCurrentIndex(existing.engine_combo.findData('lingva'))
    window.set_interface_language(locale)
    fresh = window._open_main_result_window()

    def labels(dialog):
        combo = dialog.engine_combo
        combo.showPopup()
        try:
            app.processEvents()
            bar = combo._provider_category_bar
            assert bar.isVisible() and combo.accessibleName() == main.ui_text(locale, 'translator')
            return ([bar.tabText(i) for i in range(bar.count())], combo.toolTip(),
                    combo.itemData(combo.findData('lingva'), Qt.ToolTipRole),
                    dialog.scale_value.toolTip(), dialog.scale_increase.toolTip(), dialog.scale_decrease.toolTip())
        finally:
            combo.hidePopup()

    try:
        assert labels(existing) == labels(fresh)
        existing.engine_combo.showPopup()
        bar = existing.engine_combo._provider_category_bar
        bar.setCurrentIndex(1)
        existing.refresh_language('en')
        assert bar.currentIndex() == 1 and bar.tabText(1) == 'Offline'
        existing.engine_combo.hidePopup()
        assert existing.engine_combo.currentData() == 'lingva'
        assert existing.source_edit.toPlainText() == 'Private draft'
        assert not provider.active
    finally:
        existing.close()
        fresh.close()
