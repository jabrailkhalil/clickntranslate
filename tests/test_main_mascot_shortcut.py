"""The home mascot lives beside the title controls and opens its own settings."""
from unittest import mock

import pytest
from PyQt5 import QtCore, QtWidgets

import main
from assistant_text import assistant_text
from test_desktop_ux import app, window


@pytest.mark.parametrize('language', ('en', 'ru', 'es', 'de', 'fr', 'zh'))
@pytest.mark.parametrize('accept', (False, True))
def test_mascot_icon_and_real_prompt_navigate_only_after_accepting(window, app, language, accept):
    window.set_interface_language(language)
    window.show_main_screen()
    app.processEvents()
    preview = window.assistant_preview
    button = preview.button
    assert isinstance(button, main.ScaledIconButton)
    assert not button.text() and not button.icon().isNull()
    assert assistant_text(language, 'companion_settings') in button.accessibleName()
    assert button.toolTip() == button.accessibleName()
    assert button.size() == window.theme_button.size()
    assert button.styleSheet() == window.theme_button.styleSheet()
    assert window.ui_root.childAt(preview.geometry().center()) is button
    window.text_input.setPlainText('Unsent draft')
    button.click()
    app.processEvents()
    box = window._mascot_settings_prompt
    primary = next(button for button in box.findChildren(QtWidgets.QPushButton)
                   if box.buttonRole(button) == main.QMessageBox.AcceptRole)
    cancel = next(button for button in box.findChildren(QtWidgets.QPushButton)
                  if box.buttonRole(button) == main.QMessageBox.RejectRole)
    observed = dict(title=box.windowTitle(), visible=box.isVisible(),
                    primary=primary.text(), cancel=cancel.text(),
                    fits=primary.fontMetrics().horizontalAdvance(primary.text()) <= primary.width() - 12)
    # The prompt is optional: OCR selection must remain usable without a
    # modal input block or an OS error beep while it is visible.
    assert not box.isModal()
    assert box.windowModality() == QtCore.Qt.NonModal
    assert window.isEnabled()
    (primary if accept else cancel).click()
    app.processEvents()
    assert observed == dict(title=assistant_text(language, 'companion_section'), visible=True,
                           primary=assistant_text(language, 'preview_open_settings'),
                           cancel=main.hotkey_settings_prompt_text(language, 'cancel'), fits=True)
    assert assistant_text(language, 'preview_open_settings')
    if language == 'en':
        assert assistant_text(language, 'preview_open_settings') == 'Open companion settings'
        assert assistant_text(language, 'preview_hint') == 'Open companion settings'
    if accept:
        assert preview.isHidden()
        assert window.settings_window.settings_assistant_page.isVisible()
        target = window.settings_window.settings_assistant_page.mascot_preview.next_button
        if app.platformName() == 'cocoa' and not window.isActiveWindow():
            # A background Cocoa test process can lose its key window when the
            # sheet closes. Verify the proxy's focus before simulating return.
            assert window.ui_root.focusWidget() is target
            app.setActiveWindow(window)
        assert target.hasFocus()
    else:
        assert window.settings_window is None
        assert window.text_input.toPlainText() == 'Unsent draft'
        assert preview.isVisible()
    assert not preview.timer.isActive()


@pytest.mark.parametrize('mascot', ('click', 'orbit', 'pancake', 'mochi', 'bubu', 'momo'))
def test_home_companion_is_recognizable_without_animation_or_full_atlas_cache(window, app, mascot):
    preview = window.assistant_preview
    preview.show()
    preview.set_mascot(mascot)
    app.processEvents()
    icon = preview.button.icon()
    assert not icon.isNull()
    size = preview.button.iconSize()
    assert max(s.height() for s in icon.availableSizes()) >= 2 * size.height()
    assert preview.button.rect().contains(QtCore.QRect(QtCore.QPoint(), size))
    assert size == window.theme_button.iconSize()
    assert preview.height() == window.theme_button.height()
    assert preview.height() == preview.button.height()
    assert preview.rect().contains(preview.button.geometry())
    assert not preview.timer.isActive()


def test_closing_mascot_prompt_keeps_the_main_window(window, app):
    window.assistant_preview.button.click()
    app.processEvents()
    prompt = window._mascot_settings_prompt
    assert prompt is not None and prompt.isVisible()
    prompt.close()
    app.processEvents()
    assert window._mascot_settings_prompt is None
    assert window.settings_window is None
