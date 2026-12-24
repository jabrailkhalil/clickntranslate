"""Color theme presets select, persist, pair and relabel through the UI."""
from unittest import mock

import pytest
from PyQt5 import QtGui
from PyQt5.QtTest import QTest

import main
from classic_style import classic_palette
from settings_window import OcrLanguageManagerDialog, settings_text
from styled_dialogs import tooltip_text
from theme_presets import PRESET_ORDER, PRESETS
from test_desktop_ux import app, window
from test_language_package_manager import _AppParent, _ManagerOwner
from test_ui_operations import wait_until


def _select_theme(window, app, key):
    settings = window.settings_window
    combo = settings.theme_combo
    index = combo.findData(key)
    assert index >= 0, key
    combo.setCurrentIndex(index)
    app.processEvents()
    wait_until(app, lambda: not window._ui_operation.active)
    app.processEvents()


def test_every_preset_applies_to_main_and_settings_and_persists(window, app):
    saved = []

    def save(*_args, **_kwargs):
        saved.append(window.current_theme)
        window.config['theme'] = window.current_theme

    window.save_config.side_effect = save
    window.show_settings()
    settings = window.settings_window
    for key in PRESET_ORDER:
        _select_theme(window, app, key)
        assert window.current_theme == key
        assert window.config['theme'] == key
        assert saved[-1] == key
        assert app.property('ui_theme') == key
        assert settings._ui_theme == key
        assert settings.theme_combo.currentData() == key
        assert settings.theme_combo.currentText() == settings_text(
            window.current_interface_language, PRESETS[key]['label_key'])
        background = QtGui.QColor(main.THEMES[key]['background'])
        assert window._ui_scale_controller.scene.backgroundBrush().color() == background
        assert main.THEMES[key]['background'] in settings.styleSheet()
        # The visible title bar icon follows the selected preset's brightness.
        assert window.current_theme in window._theme_icons


@pytest.mark.parametrize('dark_key,light_key', [
    ('midnight', 'frost'),
    ('ember', 'sand'),
])
def test_theme_button_pairs_custom_presets(window, app, dark_key, light_key):
    window.save_config.side_effect = None
    window.save_config.side_effect = lambda *a, **k: window.config.update(theme=window.current_theme)
    window.show_settings()
    settings = window.settings_window
    _select_theme(window, app, dark_key)
    for expected in (light_key, dark_key):
        window.theme_button.click()
        app.processEvents()
        wait_until(app, lambda: not window._ui_operation.active)
        app.processEvents()
        assert window.current_theme == expected
        assert app.property('ui_theme') == expected
        assert settings.theme_combo.currentData() == expected
        background = QtGui.QColor(main.THEMES[expected]['background'])
        assert window._ui_scale_controller.scene.backgroundBrush().color() == background
        assert main.THEMES[expected]['background'] in settings.styleSheet()


def test_theme_picker_labels_follow_interface_language(window, app):
    window.config['theme'] = 'Темная'
    window.current_theme = 'Темная'
    window.show_settings()
    settings = window.settings_window
    for language in main.INTERFACE_LANGUAGE_BY_CODE:
        window.set_interface_language(language)
        app.processEvents()
        combo = settings.theme_combo
        assert combo.count() == len(PRESET_ORDER)
        assert [combo.itemText(i) for i in range(combo.count())] == [
            settings_text(language, PRESETS[key]['label_key']) for key in PRESET_ORDER]
        assert settings.theme_label.text() == settings_text(language, 'theme_label')
        hint = tooltip_text(settings_text(language, 'theme_tooltip'))
        assert combo.toolTip() == hint
        assert combo.accessibleDescription() == settings_text(language, 'theme_tooltip')


def test_language_manager_dialog_follows_selected_custom_theme_preset(app):
    parent = _AppParent()
    owner = _ManagerOwner(parent)
    parent.current_theme = 'ember'
    with (mock.patch.object(OcrLanguageManagerDialog, '_start_runtime_probe'),
          mock.patch.object(OcrLanguageManagerDialog, '_start_argos_catalog_refresh')):
        dialog = OcrLanguageManagerDialog(owner)
    dialog._initial_probe_timer.stop()
    dialog._initial_catalog_timer.stop()
    try:
        palette = classic_palette(True, theme='ember')
        assert dialog._theme_key() == 'ember'
        assert dialog._is_dark_theme() is True
        assert palette['background'] in dialog.styleSheet()
        assert palette['header'] in dialog.styleSheet()
    finally:
        dialog.close()
        dialog.deleteLater()
        owner.close()
        parent.close()
