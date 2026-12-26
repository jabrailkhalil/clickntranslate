"""The wheel preview and the actual menu must use the same commands and order."""
import math
import sys
from unittest import mock

import pytest
from PyQt5 import QtCore, QtWidgets
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest

from assistant_text import assistant_action_text
from dialog_text import LANGUAGES
from radial_text import radial_text
from radial_menu import DEFAULT_ACTIONS, PANEL_ACTIONS, available_actions, preferences
from radial_settings import RadialSettingsDialog
from test_desktop_ux import app, window
from test_radial_menu import Owner, _image


@pytest.mark.parametrize('language', LANGUAGES)
def test_preview_tracks_available_actions_without_executing_them(app, language):
    owner = Owner(language, dark=language not in ('de', 'ar', 'es', 'fr'))
    form = RadialSettingsDialog(owner)
    try:
        form.show()
        app.processEvents()
        assert form.preview.actions == DEFAULT_ACTIONS
        assert set(PANEL_ACTIONS) <= form.checks.keys()
        for action, check in form.checks.items():
            label, hint = assistant_action_text(language, action)
            assert hint.strip() and hint != action + '_hint'
            assert check.text() == label and check.accessibleDescription() == hint
            check.setChecked(True)
        app.processEvents()
        assert form.preview.actions == available_actions()
        assert not form._scroll.horizontalScrollBar().maximum()
        assert form.frameGeometry().width() <= form.screen().availableGeometry().width()
        assert form.enabled.width() >= form.enabled.sizeHint().width()
        if form.shortcut is not None:
            assert form.shortcut.accessibleName() == radial_text(language, 'shortcut')
            assert form.shortcut.width() >= form.shortcut.minimumWidth()
            assert not form.shortcut.geometry().intersects(form.time.geometry())
            assert form.shortcut.mapTo(form, QtCore.QPoint(0, form.shortcut.height())).y() < form.save.mapTo(form, QtCore.QPoint()).y()
        wheel = form.preview
        if wheel.isVisible():
            for index, key in enumerate(wheel.actions):
                box = form.checks[key]
                angle = math.tau * index / len(wheel.actions)
                point = wheel.rect().center() + QtCore.QPoint(round(64 * math.sin(angle)),
                                                             -round(64 * math.cos(angle)))
                assert wheel.index_at(wheel.mapToGlobal(point)) == index
                QTest.mouseClick(wheel, Qt.LeftButton, pos=point)
                assert form.focusWidget() is box
                app.sendEvent(box, QtCore.QEvent(QtCore.QEvent.Enter))
                assert wheel.hover == index
                app.sendEvent(box, QtCore.QEvent(QtCore.QEvent.Leave))
                assert wheel.hover == -1
        assert owner.calls == []
        if language in ('ru', 'de', 'ar', 'en'):
            _image(form, 'wheel-options-' + language)
        form.save.click()
        assert preferences(owner.config)[0] == available_actions()
        assert owner.calls == ['save', 'sync']
    finally:
        form.close()
        form.deleteLater()
        owner.controller.dispose()
        owner.deleteLater()


def test_no_actions_is_not_saved_and_cancel_keeps_the_old_profile(app):
    owner = Owner()
    initial = owner.config.copy()
    form = RadialSettingsDialog(owner)
    try:
        for check in form.checks.values():
            check.setChecked(False)
        assert not form.save.isEnabled()
        assert not form.preview.actions
        form.checks['history'].click()
        assert form.preview.actions == ('history',)
        form.reject()
        assert owner.config == initial and not owner.calls
    finally:
        form.deleteLater()
        owner.controller.dispose()
        owner.deleteLater()


@pytest.mark.parametrize('language', ['ru', 'de', 'fr', 'ar'])
@pytest.mark.parametrize('width', [390, 640])
def test_shortcut_footer_fits_before_and_after_changes(app, language, width, monkeypatch):
    bounds = QtCore.QRect(0, 0, width, 380)
    monkeypatch.setattr('radial_settings.window_position_context', lambda *_: (bounds, bounds))
    owner = Owner(language)
    form = RadialSettingsDialog(owner)
    try:
        form.show()
        app.processEvents()
        saved = form.save.geometry()
        for checked in [True, False]:
            form.checks['history'].setChecked(checked)
            app.processEvents()
            assert form.width() <= width and form.height() <= bounds.height()
            assert form.save.geometry() == saved
            if form.shortcut is not None:
                assert form.shortcut.width() >= form.shortcut.minimumWidth()
                assert not form.shortcut.geometry().intersects(form.time.geometry())
            assert form.save.width() >= form.save.sizeHint().width()
            assert form._scroll.horizontalScrollBar().maximum() == 0
            if checked and language == 'ru':
                _image(form, f'radial-compact-{width}')
    finally:
        form.close()
        form.deleteLater()
        owner.controller.dispose()
        owner.deleteLater()


def test_home_row_opens_configuration_and_preserves_a_draft(window, app):
    window.text_input.setPlainText('draft')
    opened = []
    run_dialog = RadialSettingsDialog.exec_

    def cancel(dialog):
        opened.append(dialog)
        QtCore.QTimer.singleShot(0, dialog.reject)
        return run_dialog(dialog)

    with mock.patch.object(RadialSettingsDialog, 'exec_', cancel):
        window.main_hotkey_references['radial'].click()
    assert len(opened) == 1
    form = opened[0]
    assert form.owner is window and (form.shortcut is None) == sys.platform.startswith('linux')
    assert window.text_input.toPlainText() == 'draft' and window.settings_window is None


@pytest.mark.skipif(sys.platform not in ('win32', 'darwin'), reason='Linux shortcuts use a desktop command')
def test_home_records_shortcut_and_actions_in_one_write(window, app, monkeypatch):
    window.text_input.setPlainText('draft')
    monkeypatch.setattr(window, '_hotkey_services_enabled', False)
    window.save_config.reset_mock()
    def edit(dialog):
        dialog.checks['history'].click()
        dialog.shortcut.setHotkeyText('Ctrl+Alt+R')
        dialog.save.click()
        return dialog.result()

    with mock.patch.object(RadialSettingsDialog, 'exec_', edit):
        window.main_hotkey_references['radial'].click()
    app.processEvents()
    assert 'history' in window.config['radial_menu_actions']
    assert window.settings_window is None
    assert window.text_input.toPlainText() == 'draft'
    assert window.main_hotkey_references['radial'].value_label.text() == 'Ctrl+Alt+R'
    window.save_config.assert_called_once_with(capture_languages=False)


@pytest.mark.skipif(sys.platform not in ('win32','darwin'), reason='Linux shortcuts use a desktop command')
def test_application_opens_menu_directly_and_does_not_save_a_conflicting_binding(window, app, monkeypatch):
    monkeypatch.setattr(window, '_hotkey_services_enabled', False)
    window.show_settings()
    settings = window.settings_window
    opened = []
    def edit(dialog):
        opened.append(True)
        dialog.show()
        dialog.checks['history'].click()
        dialog.shortcut.setHotkeyText(window.config['copy_hotkey'])
        dialog.save.click()
        assert dialog.isVisible() and dialog.save.isEnabled() and dialog.shortcut.isEnabled()
        assert window.config['copy_hotkey'] in dialog.intro.text()
        assert 'history' not in window.config['radial_menu_actions']
        dialog.shortcut.setHotkeyText('Ctrl+Alt+R')
        dialog.save.click()
        return dialog.result()
    with mock.patch.object(RadialSettingsDialog, 'exec_', edit):
        settings.radial_settings_button.click()
    app.processEvents()
    assert opened and settings.radial_settings_button.isVisible()
    assert 'history' in window.config['radial_menu_actions']
    settings.hotkeys_button.click()
    assert settings.radial_menu_hotkey_input.hotkeyText() == 'Ctrl+Alt+R'


@pytest.mark.skipif(sys.platform not in ('win32', 'darwin'), reason='Linux shortcuts use a desktop command')
@pytest.mark.parametrize('outcome', ['success', 'cancel', 'taken', 'disk', 'pending'])
def test_menu_changes_are_committed_only_after_shortcut_confirmation(window, app, monkeypatch, outcome):
    class Listener:
        def __init__(self):
            self.hotkey_str = 'Ctrl+Alt+R'
            self.stop = mock.Mock()
            self.join = mock.Mock()
            self.activate = mock.Mock()

        def is_alive(self):
            return True

        def start_pending(self, callback):
            self.complete = callback

    key = 'radial_menu_hotkey'
    window.config[key] = 'Ctrl+Alt+F9'
    initial = window.config.copy()
    old = mock.Mock(hotkey_str=initial[key])
    old.is_alive.return_value = True
    candidate = Listener()
    monkeypatch.setattr(window, '_hotkey_services_enabled', True)
    monkeypatch.setattr(window, '_sync_radial_menu', mock.Mock())
    monkeypatch.setattr(window, 'radial_menu_hotkey_thread', old, raising=False)
    monkeypatch.setattr(window, 'HotkeyListenerThread', mock.Mock(return_value=candidate))
    pending = {key: candidate} if outcome == 'pending' else {}
    monkeypatch.setattr(window, '_pending_hotkey_replacements', pending, raising=False)
    window.save_config.reset_mock()
    form = RadialSettingsDialog(window)
    try:
        form.show()
        app.processEvents()
        form.checks['history'].click()
        form.shortcut.setHotkeyText(candidate.hotkey_str)
        form.save.click()
        window.save_config.assert_not_called()
        assert form.isVisible() and window.config == initial
        assert pending.get(key) is candidate
        if outcome == 'pending':
            assert form.save.isEnabled()
            form.close_button.click()
            assert pending.get(key) is candidate
            candidate.stop.assert_not_called()
            return
        assert not form.save.isEnabled()
        old.stop.assert_not_called()
        if outcome == 'cancel':
            form.close_button.click()
        if outcome == 'disk':
            window.save_config.return_value = False
        candidate.complete(outcome != 'taken')
        assert key not in pending
        if outcome == 'success':
            assert not form.isVisible()
            assert window.config[key] == candidate.hotkey_str
            assert 'history' in window.config['radial_menu_actions']
            window.save_config.assert_called_once_with(capture_languages=False)
            assert window.radial_menu_hotkey_thread is candidate
            old.stop.assert_called_once()
            candidate.activate.assert_called_once()
            window._sync_radial_menu.assert_called_once()
        else:
            assert window.config == initial
            assert window.radial_menu_hotkey_thread is old
            old.stop.assert_not_called()
            candidate.stop.assert_called_once()
            candidate.activate.assert_not_called()
            window._sync_radial_menu.assert_not_called()
            assert form.isVisible() == (outcome != 'cancel')
            if outcome != 'cancel':
                assert form.save.isEnabled() and form.shortcut.isEnabled()
    finally:
        form.close()
        form.deleteLater()


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows shortcut editor')
def test_recording_while_previous_page_finishes_saves_the_rest_of_the_menu(window, app, monkeypatch):
    monkeypatch.setattr(window, '_hotkey_services_enabled', False)
    window.config['radial_menu_hotkey'] = ''
    form = RadialSettingsDialog(window)
    try:
        form.show()
        form.shortcut.setFocus()
        app.processEvents()
        QTest.keyClick(form.shortcut, Qt.Key_R, Qt.ControlModifier | Qt.AltModifier)
        assert form.shortcut.hotkeyText() == 'Ctrl+Alt+R'
        window.config['radial_menu_hotkey'] = 'Ctrl+Alt+R'
        form.checks['history'].click()
        form.save.click()
        assert form.result() == form.Accepted
        assert window.config['radial_menu_hotkey'] == 'Ctrl+Alt+R'
        assert 'history' in window.config['radial_menu_actions']
    finally:
        form.close()
        form.deleteLater()


@pytest.mark.parametrize('action,method', [('history', 'show_history_view'),
                                           ('copy_history', 'show_copy_history_view'),
                                           ('engines', 'show_ocr_language_manager'),
                                           ('settings', None)])
def test_panel_action_restores_tray_window_without_toggling_off(app, action, method):
    owner = Owner()
    owner.settings_window = mock.Mock(spec=['show_history_view', 'show_copy_history_view',
                                            'show_ocr_language_manager'])
    owner.show_settings = mock.Mock()
    owner.show_window_from_tray = mock.Mock()
    try:
        owner.controller._dispatch(action, None)
        owner.show_window_from_tray.assert_called_once_with(force_show=True)
        owner.show_settings.assert_called_once_with()
        assert owner.settings_window.method_calls == ([getattr(mock.call, method)()] if method else [])
    finally:
        owner.controller.dispose()
        owner.deleteLater()


@pytest.mark.parametrize("theme", ["midnight", "frost", "ember", "sand"])
def test_wheel_settings_and_preview_follow_the_active_preset(app, theme):
    from button_styles import button_palette
    from classic_style import classic_palette
    from theme_presets import is_dark_theme
    previous = app.property("ui_theme")
    app.setProperty("ui_theme", theme)
    dark = is_dark_theme(theme)
    owner = Owner("ar" if not dark else "en", dark=dark)
    owner.current_theme = theme
    form = RadialSettingsDialog(owner)
    try:
        form.show()
        app.processEvents()
        assert form.preview.colors == button_palette(dark, theme=theme)
        _image(form, "settings-" + theme)
        card = form.findChild(QtWidgets.QFrame, "radialSettingsCard")
        assert classic_palette(dark, theme=theme)["background"] in card.styleSheet()
        assert not form._scroll.horizontalScrollBar().maximum()
    finally:
        form.reject()
        owner.close()
        app.setProperty("ui_theme", previous)
