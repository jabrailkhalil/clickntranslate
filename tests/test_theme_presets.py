"""Color theme presets select, persist, pair and relabel through the UI."""
from unittest import mock

import pytest
from PyQt5 import QtCore, QtGui
from PyQt5.QtTest import QTest

import main
from classic_style import classic_palette
from settings_window import OcrLanguageManagerDialog, settings_text
from styled_dialogs import tooltip_text
from theme_presets import PRESET_ORDER, PRESETS, is_dark_theme, theme_choices, paired_theme
from test_desktop_ux import app, window
from test_language_package_manager import _AppParent, _ManagerOwner
from test_ui_operations import wait_until


def _select_theme(window, app, key):
    settings = window.settings_window
    combo = settings.theme_combo
    if is_dark_theme(window.current_theme) != is_dark_theme(key):
        window.theme_button.click()
        wait_until(app, lambda: not window._ui_operation.active)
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
    ('forest', 'winter_forest'),
])
def test_theme_button_pairs_custom_presets(window, app, dark_key, light_key):
    window.save_config.side_effect = None
    window.save_config.side_effect = lambda *a, **k: window.config.update(theme=window.current_theme)
    window.show_settings()
    settings = window.settings_window
    _select_theme(window, app, dark_key)
    name = settings.theme_combo.currentText()
    for expected in (light_key, dark_key):
        window.theme_button.click()
        app.processEvents()
        wait_until(app, lambda: not window._ui_operation.active)
        app.processEvents()
        assert window.current_theme == expected
        assert app.property('ui_theme') == expected
        assert settings.theme_combo.currentData() == expected
        assert settings.theme_combo.currentText() == name
        assert [settings.theme_combo.itemData(i) for i in range(settings.theme_combo.count())] == list(theme_choices(expected))
        assert window.theme_button.accessibleName() == settings_text(
            window.current_interface_language, 'theme_to_light' if is_dark_theme(expected) else 'theme_to_dark')
        background = QtGui.QColor(main.THEMES[expected]['background'])
        assert window._ui_scale_controller.scene.backgroundBrush().color() == background
        assert main.THEMES[expected]['background'] in settings.styleSheet()


@pytest.mark.parametrize("theme", ["forest", "winter_forest"])
def test_swap_arrows_use_active_palette_after_return_to_main(window, app, theme):
    window.show_settings()
    _select_theme(window, app, theme)
    window.show_main_screen()
    app.processEvents()
    accent = classic_palette(is_dark_theme(theme), theme=theme)["accent_text"]
    for button in (window.main_language_swap, window.hotkey_language_swap):
        icon = button.icon().pixmap(88, 64, QtGui.QIcon.Normal).toImage()
        assert any(icon.pixelColor(x, y).name() == accent
                   for y in range(icon.height()) for x in range(icon.width()))


def test_theme_picker_labels_follow_interface_language(window, app):
    window.config['theme'] = 'Темная'
    window.current_theme = 'Темная'
    window.show_settings()
    settings = window.settings_window
    for language in main.INTERFACE_LANGUAGE_BY_CODE:
        window.set_interface_language(language)
        app.processEvents()
        combo = settings.theme_combo
        choices = theme_choices(window.current_theme)
        assert combo.count() == len(choices) == 4
        assert [combo.itemText(i) for i in range(combo.count())] == [
            settings_text(language, PRESETS[key]['label_key']) for key in choices]
        assert len({combo.itemText(i) for i in range(combo.count())}) == combo.count()
        for row, key in enumerate(choices):
            assert not combo.itemIcon(row).isNull()
            assert PRESETS[key]['label_key'] == PRESETS[paired_theme(key)]['label_key']
            assert combo.fontMetrics().horizontalAdvance(combo.itemText(row)) < combo.width() - 54
        assert settings.theme_label.text() == settings_text(language, 'theme_caption')
        assert combo.accessibleName() == settings_text(language, 'theme_label')
        assert settings.theme_label.text()[-1] == settings.ui_scale_label.text()[-1]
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


@pytest.mark.parametrize("request_native", [False, True])
@pytest.mark.parametrize("language,percent,index,room", [("ru", 100, 2, 104), ("ar", 125, 3, 91)])
def test_theme_menu_at_screen_edge_shows_whole_rows(window, app, language, percent, index, room, request_native, monkeypatch):
    from ui_scaling import is_embedded_combo_popup, widget_global_rect
    window.set_interface_language(language)
    window.show_settings()
    window._ui_scale_controller.set_percent(percent)
    app.processEvents()
    combo = window.settings_window.theme_combo
    # The four families fit below the first row in a full canvas. Limit the
    # embedded menu here so it still exercises scrolling at the boundary.
    if not request_native:
        combo.setMaxVisibleItems(2)
    combo.setCurrentIndex(index)
    wait_until(app, lambda: not window._ui_operation.active)
    app.processEvents()
    anchor = widget_global_rect(combo)
    bounds = QtCore.QRect(anchor.x() - 900, anchor.y() - 500, 2200, 500 + anchor.height() + room)
    monkeypatch.setattr(combo, "_uses_native_popup", lambda: request_native)
    monkeypatch.setattr(combo, "_available_screen_rect", lambda: bounds)
    combo.showPopup()
    try:
        app.processEvents()
        QTest.qWait(20)
        view = combo.view()
        assert view.verticalScrollBar().maximum() > 0
        popup = view.window()
        assert popup.isVisible()
        if is_embedded_combo_popup(combo, popup):
            # A proxy is constrained by its canvas, in scene coordinates.
            proxy = popup.graphicsProxyWidget()
            root = combo.window()
            rect = proxy.mapRectToItem(root.graphicsProxyWidget(), proxy.boundingRect()).toAlignedRect()
            assert root.rect().contains(rect)
        else:
            assert bounds.contains(popup.geometry())
        viewport = view.viewport().rect()
        assert viewport.contains(view.visualRect(view.currentIndex()))
        for row in range(combo.count()):
            rect = view.visualRect(view.model().index(row, 0))
            assert rect.intersected(viewport).height() in (0, rect.height())
    finally:
        combo.hidePopup()
