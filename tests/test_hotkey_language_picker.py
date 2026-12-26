"""Language choices in the shortcut editor should reflect the effective engine inventory."""
from unittest import mock

import pytest
from PyQt5 import QtCore, QtGui, QtWidgets, sip
from PyQt5.QtTest import QTest

import main
from test_desktop_ux import app, window
from ui_scaling import widget_global_rect


def _open_language_search(window, location):
    if location == 'home':
        combo = window.source_lang
    elif location == 'inline':
        mode = window.hotkey_mode_combo
        mode.setCurrentIndex(mode.findData('selection'))
        window._refresh_hotkey_language_controls()
        combo = window.hotkey_source_combo
    else:
        anchor = None
        if location == 'settings':
            if window.settings_window is None:
                window.show_settings()
            settings = window.settings_window
            if not getattr(settings, 'hotkeys_mode', False):
                settings.show_hotkeys_screen()
            anchor = settings.selection_mode_button
        window.show_hotkey_language_dialog(anchor, mode='selection')
        combo = window._hotkey_language_dialog.source_combo
    QTest.qWait(40)
    combo.showPopup()
    QTest.qWait(40)
    assert combo.view().window().isVisible() and combo._language_search.isVisible()
    combo._language_search.setText('ja')
    QTest.qWait(40)
    return combo


@pytest.mark.parametrize('location', ['home', 'inline', 'editor', 'settings'])
def test_language_change_dismisses_search_before_replacing_its_anchor(window, app, location):
    from language_search import SEARCH_TEXT
    window.set_interface_language('en')
    old = _open_language_search(window, location)
    popup = old.view().window()
    dialog = getattr(window, '_hotkey_language_dialog', None)
    window.set_interface_language('ar')
    QTest.qWait(60)
    app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    assert sip.isdeleted(popup) or not popup.isVisible()
    assert dialog is None or sip.isdeleted(dialog) or not dialog.isVisible()
    assert getattr(app, '_cnt_open_combo', lambda: None)() is not old
    current = _open_language_search(window, location)
    try:
        assert current._language_search.placeholderText() == SEARCH_TEXT['ar'][0]
        assert current.view().layoutDirection() == QtCore.Qt.RightToLeft
    finally:
        current.hidePopup()
        dialog = getattr(window, '_hotkey_language_dialog', None)
        if dialog is not None:
            dialog.close()


def _assert_editor_anchor(dialog, bounds):
    ideal = widget_global_rect(dialog._anchor).center().x() - dialog.width() // 2
    expected = max(bounds.left() + 6, min(ideal, bounds.right() - 5 - dialog.width()))
    assert abs(dialog.x() - expected) <= 1
    assert bounds.contains(dialog.geometry())


@pytest.mark.parametrize('location', ['home', 'inline', 'editor'])
def test_open_language_search_follows_moving_owner_without_losing_filter(window, app, location, tmp_path):
    if app.platformName().startswith('wayland'):
        pytest.skip('Wayland compositors control top-level window positions')
    bounds = app.primaryScreen().availableGeometry()
    window._ui_scale_controller.available_geometry.return_value = bounds
    window.set_ui_scale_percent(80)
    window.set_interface_language('en')
    window.move(bounds.topLeft() + QtCore.QPoint(8, 8))
    combo = _open_language_search(window, location)
    popup = combo.view().window()
    try:
        initial = window.pos()
        start = widget_global_rect(combo)
        before = widget_global_rect(popup)
        dialog = getattr(window, '_hotkey_language_dialog', None)
        destinations = [initial.x() + 42]
        if dialog is not None:
            # At 80% on Cocoa the 448px main window can be narrower than
            # the editor. First exercise its left clamp, then move clear of it.
            origin = dialog.pos()
            destinations.append(max(initial.x() + 90, bounds.center().x() - window.width() // 2))
        for x in destinations:
            window.move(x, initial.y())
            QTest.qWait(80)
            delta = window.pos() - initial
            assert not delta.isNull()
            assert popup.isVisible() and combo._language_search.text() == 'ja'
            if dialog is not None:
                _assert_editor_anchor(dialog, bounds)
                delta = dialog.pos() - origin
            assert (widget_global_rect(combo).topLeft() - start.topLeft() - delta).manhattanLength() <= 2
            assert (widget_global_rect(popup).topLeft() - before.topLeft() - delta).manhattanLength() <= 2
        assert widget_global_rect(popup).left() > before.left()
        assert popup.grab().save(str(tmp_path / f'{location}-moved.png'))
    finally:
        combo.hidePopup()
        dialog = getattr(window, '_hotkey_language_dialog', None)
        if dialog is not None:
            dialog.close()


@pytest.fixture
def scaled_picker(window, app):
    from window_appearance import install_window_appearance
    old = getattr(app, '_dialog_appearance', None)
    restore = (old.percent, old.theme) if old is not None else None
    original_scale = app.property('ui_scale_percent')
    original_theme = app.property('ui_theme')
    window._ui_scale_controller.available_geometry.return_value = app.primaryScreen().availableGeometry()
    window.set_interface_language('ar')
    window.current_theme = 'Светлая'
    window.set_ui_scale_percent(137)
    manager = install_window_appearance(app, 137, window.current_theme)
    try:
        window.apply_theme()
        QTest.qWait(60)
        yield window
    finally:
        dialog = getattr(window, '_hotkey_language_dialog', None)
        if dialog is not None and not sip.isdeleted(dialog):
            dialog.close()
        if restore is not None:
            manager.refresh(*restore)
        else:
            app.removeEventFilter(manager)
            del app._dialog_appearance
            manager.deleteLater()
            app.setProperty('ui_scale_percent', original_scale)
            app.setProperty('ui_theme', original_theme)


def test_open_language_editor_first_paint_matches_scaled_controls(scaled_picker, app, tmp_path):
    window = scaled_picker
    window.show_hotkey_language_dialog(mode='selection')
    dialog = window._hotkey_language_dialog
    QTest.qWait(70)
    scale = dialog.property('ui_effective_scale')
    initial = dialog.geometry()
    assert abs(initial.width() - 520 * scale) <= 1
    bounds = app.primaryScreen().availableGeometry()
    _assert_editor_anchor(dialog, bounds)
    for mode in ('selection', 'replace', 'selection'):
        dialog.mode_combo.setCurrentIndex(dialog.mode_combo.findData(mode))
        QTest.qWait(60)
        # A relayout of the owning canvas can still move the bar. The card
        # should stay anchored while keeping its dimensions across modes.
        _assert_editor_anchor(dialog, bounds)
        assert dialog.size() == initial.size() and dialog._card.geometry() == dialog.rect()
        for field in (dialog.mode_combo, dialog.source_combo, dialog.target_combo, dialog.selection_trigger.combo):
            if field.isVisible():
                assert field.height() >= field.fontMetrics().height() - 1
                assert field.visibleRegion().boundingRect().height() >= field.height() - 1
        assert abs(dialog.source_combo.iconSize().width() - 20 * scale) <= 1
        assert dialog.grab().save(str(tmp_path / f'{mode}.png'))
    dialog._load_mode(pairs=set())
    QTest.qWait(30)
    assert dialog.status_label.isVisible() and dialog.status_label.text()
    assert dialog.status_label.heightForWidth(dialog.status_label.width()) <= dialog.status_label.height() + 1


@pytest.mark.parametrize('location', ['home', 'editor'])
def test_open_language_search_retains_query_and_contrast_on_theme_switch(scaled_picker, app, location, tmp_path):
    from test_ui_operations import wait_until
    window = scaled_picker
    combo = _open_language_search(window, location)
    search, view = combo._language_search, combo.view()
    search.setCursorPosition(1)
    try:
        for dark in (True, False):
            window.theme_button.click()
            wait_until(app, lambda: not window._ui_operation.active)
            QTest.qWait(60)
            assert search.isVisible() and search.text() == 'ja' and search.cursorPosition() == 1
            assert sum(not view.isRowHidden(i) for i in range(combo.count())) == 1
            for widget in (search, view):
                palette = widget.palette()
                assert (palette.color(QtGui.QPalette.Base).lightness() < 128) == dark
                assert (palette.color(QtGui.QPalette.Text).lightness() >= 128) == dark
            assert view.window().grab().save(str(tmp_path / f'{location}-{dark}.png'))
    finally:
        combo.hidePopup()


@pytest.mark.parametrize('pairs', [set(), {('en', 'fr')}])
def test_open_and_mode_change_query_the_language_inventory_once(window, app, monkeypatch, pairs):
    window.config['hotkey_language_editor_mode'] = 'ocr'
    available = mock.Mock(return_value=pairs)
    monkeypatch.setattr(window, '_available_hotkey_translation_pairs', available)
    window.save_config.reset_mock()
    dialog = main.HotkeyLanguageDialog(window)
    try:
        assert available.call_args_list == [mock.call('ocr')]
        window.save_config.assert_not_called()
        assert dialog.mode_combo.accessibleName() == main.hotkey_language_text(window.current_interface_language, 'mode')
        available.reset_mock()
        dialog.mode_combo.setCurrentIndex(dialog.mode_combo.findData('game'))
        assert available.call_args_list == [mock.call('game')]
        window.save_config.assert_called_once()
        assert window.hotkey_mode_combo.currentData() == 'game'
        assert dialog.source_combo.isEnabled() == bool(pairs)
    finally:
        dialog.close()


def test_reverse_action_tracks_auto_source_and_one_way_language_pairs(window, monkeypatch):
    window.config['hotkey_language_editor_mode'] = 'selection'
    source_key, target_key = main.HOTKEY_LANGUAGE_CONFIG_KEYS['selection']
    window.config[source_key], window.config[target_key] = 'en', 'fr'
    pairs = {('auto', 'fr'), ('en', 'fr'), ('fr', 'en'), ('fr', 'de')}
    monkeypatch.setattr(window, '_available_hotkey_translation_pairs', lambda _mode: pairs)
    dialog = main.HotkeyLanguageDialog(window)
    try:
        dialog.source_combo.setCurrentIndex(dialog.source_combo.findData('auto'))
        assert dialog.target_combo.currentData() == 'fr'
        assert not dialog.swap_button.isEnabled()
        dialog.source_combo.setCurrentIndex(dialog.source_combo.findData('fr'))
        dialog.target_combo.setCurrentIndex(dialog.target_combo.findData('de'))
        assert not dialog.swap_button.isEnabled()
        dialog.target_combo.setCurrentIndex(dialog.target_combo.findData('en'))
        assert dialog.swap_button.isEnabled()
        dialog.swap_button.click()
        assert (dialog.source_combo.currentData(), dialog.target_combo.currentData()) == ('en', 'fr')
    finally:
        dialog.close()


def test_growing_shortcut_editor_keeps_done_button_on_anchor_screen(window, app, monkeypatch):
    window.config['hotkey_language_editor_mode'] = 'ocr'
    monkeypatch.setattr(window, '_available_hotkey_translation_pairs', lambda _mode: {('en', 'fr')})
    available = app.primaryScreen().availableGeometry()
    target_y = available.bottom() - 272
    origin = window.mapToGlobal(QtCore.QPoint(0, 60))
    window.move(window.x(), window.y() + target_y - origin.y())
    app.processEvents()
    window.show_hotkey_language_dialog()
    dialog = window._hotkey_language_dialog
    try:
        assert available.contains(dialog.frameGeometry())
        dialog.mode_combo.setCurrentIndex(dialog.mode_combo.findData('selection'))
        app.processEvents()
        assert available.contains(dialog.frameGeometry())
        done = dialog.findChild(QtWidgets.QPushButton, 'hotkeyLanguageDone')
        assert available.contains(widget_global_rect(done))
    finally:
        dialog.close()


def test_settings_opens_selection_at_its_button_and_persists_the_mode(window, app, monkeypatch):
    window.show_settings()
    settings = window.settings_window
    settings.show_hotkeys_screen()
    app.processEvents()
    point = widget_global_rect(settings.selection_mode_button).center()
    window.move(window.pos() + app.primaryScreen().availableGeometry().center() - point)
    app.processEvents()
    window.config['hotkey_language_editor_mode'] = 'game'
    available = mock.Mock(return_value={('en', 'fr')})
    monkeypatch.setattr(window, '_available_hotkey_translation_pairs', available)
    window.save_config.reset_mock()
    settings.selection_mode_button.click()
    dialog = window._hotkey_language_dialog
    try:
        app.processEvents()
        assert dialog.current_mode() == window.hotkey_mode_combo.currentData() == 'selection'
        assert dialog.selection_trigger.isVisible()
        assert dialog.mode_combo.toolTip()
        available.assert_called_once_with('selection')
        window.save_config.assert_called_once()
        anchor = widget_global_rect(settings.selection_mode_button)
        assert app.screenAt(anchor.center()).availableGeometry().contains(dialog.frameGeometry())
        assert dialog.geometry().left() <= anchor.center().x() <= dialog.geometry().right()
    finally:
        dialog.close()


def test_language_removed_while_editor_open_does_not_overwrite_the_saved_pair(window, monkeypatch):
    window.config['hotkey_language_editor_mode'] = 'selection'
    source_key, target_key = main.HOTKEY_LANGUAGE_CONFIG_KEYS['selection']
    window.config[source_key], window.config[target_key] = 'en', 'fr'
    pairs = {('en', 'fr'), ('fr', 'en')}
    probe = mock.Mock(return_value=pairs)
    monkeypatch.setattr(window, '_available_hotkey_translation_pairs', probe)
    dialog = main.HotkeyLanguageDialog(window)
    try:
        assert dialog.swap_button.isEnabled()
        pairs.clear()
        probe.reset_mock()
        dialog.swap_button.click()
        probe.assert_called_once_with('selection')
        assert not dialog.swap_button.isEnabled()
        assert not dialog.source_combo.isEnabled()
        assert dialog.status_label.text() == main.hotkey_language_text(window.current_interface_language, 'no_pairs')
        assert (window.config[source_key], window.config[target_key]) == ('en', 'fr')
    finally:
        dialog.close()


@pytest.mark.parametrize('locale', ['de', 'ar'])
def test_dense_desktop_fits_the_dialog_with_wrapped_instructions(window, app, monkeypatch, locale):
    bounds = QtCore.QRect(0, 0, 400, 300)
    monkeypatch.setattr(QtGui.QScreen, 'availableGeometry', lambda self: QtCore.QRect(bounds))
    window.set_interface_language(locale)
    window.config['hotkey_language_editor_mode'] = 'selection'
    monkeypatch.setattr(window, '_available_hotkey_translation_pairs', lambda _mode: set())
    window.show_hotkey_language_dialog()
    dialog = window._hotkey_language_dialog
    try:
        app.processEvents()
        assert bounds.contains(dialog.frameGeometry())
        for child in dialog.findChildren((QtWidgets.QLabel, QtWidgets.QAbstractButton, QtWidgets.QComboBox)):
            if child.isVisible():
                assert bounds.contains(widget_global_rect(child))
        body = dialog.findChild(QtWidgets.QLabel, 'hotkeyLanguageBody')
        text = body.fontMetrics().boundingRect(body.contentsRect(), int(body.alignment() | QtCore.Qt.TextWordWrap), body.text())
        assert text.height() <= body.contentsRect().height()
    finally:
        dialog.close()


def test_windows_shortcut_explains_single_ocr_source_and_keeps_selection_independent(
    window, monkeypatch
):
    """The Japanese OCR pack alone limits images, not selected text."""
    import ocr

    tags = ['ja-JP']
    monkeypatch.setattr(main.platform_support, 'supports_windows_ocr', lambda: True)
    monkeypatch.setattr(main.platform_support, 'available_ocr_engines', lambda: {'windows'})
    monkeypatch.setattr(ocr, '_get_available_windows_ocr_language_tags', lambda: tags)
    window.current_interface_language = 'en'
    window.config.update(
        hotkey_language_editor_mode='ocr',
        ocr_engine='Windows',
        translator_engine='Google',
        ocr_translate_source_language='ja',
        ocr_translate_target_language='en',
        selection_translate_source_language='en',
        selection_translate_target_language='ja',
    )
    dialog = main.HotkeyLanguageDialog(window)
    try:
        # Keep the existing valid pair; do not pretend English OCR is installed.
        assert (dialog.source_combo.currentData(), dialog.target_combo.currentData()) == ('ja', 'en')
        assert dialog.source_combo.findData('en') == -1
        assert 'Windows OCR' in dialog.status_label.text()
        assert 'Selection' in dialog.status_label.text()

        dialog.mode_combo.setCurrentIndex(dialog.mode_combo.findData('selection'))
        assert (dialog.source_combo.currentData(), dialog.target_combo.currentData()) == ('en', 'ja')
        assert dialog.status_label.text() == ''

        # An actually available English recognizer makes English selectable for images.
        tags.append('en-US')
        dialog.mode_combo.setCurrentIndex(dialog.mode_combo.findData('ocr'))
        assert dialog.status_label.text() == ''
        dialog.source_combo.setCurrentIndex(dialog.source_combo.findData('en'))
        dialog.target_combo.setCurrentIndex(dialog.target_combo.findData('ja'))
        assert window.config['ocr_translate_source_language'] == 'en'
        assert window.config['ocr_translate_target_language'] == 'ja'
    finally:
        dialog.close()
