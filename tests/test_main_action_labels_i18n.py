"""Every localized action name must describe what its icon actually does."""
import ast
from pathlib import Path
import re
from unittest import mock

import pytest
from PyQt5 import QtCore, QtGui, QtTest, QtWidgets

import main
import settings_window
from test_desktop_ux import app, window


LANGUAGES = ('en', 'ru', 'es', 'de', 'fr', 'zh')


def tooltip(button):
    text = QtGui.QTextDocument()
    text.setHtml(button.toolTip())
    return text.toPlainText()


@pytest.mark.parametrize('lang', LANGUAGES)
def test_main_close_and_home_actions_keep_distinct_localized_hints(window, app, lang):
    window.set_interface_language(lang)
    window.refresh_interface_language_ui()
    for show in (window.show_main_screen, window.show_settings, window.show_main_screen):
        show()
        app.processEvents()
        close = main.ui_text(lang, 'close')
        assert window.close_button.text() == '×'
        assert tooltip(window.close_button) == window.close_button.accessibleName() == close
        expected = main.ui_text(lang, 'back' if window.settings_window is not None else 'settings')
        assert tooltip(window.settings_button) == window.settings_button.accessibleName() == expected
        assert expected != close
    action = 'theme_to_light' if main.is_dark_theme(window.current_theme) else 'theme_to_dark'
    assert tooltip(window.theme_button) == window.theme_button.accessibleName() == settings_window.settings_text(lang, action)
    for button, key in ((window.flag_button, 'choose_interface_language'),
                        (window.minimize_button, 'minimize'),
                        (window.help_button, 'help')):
        assert button.accessibleName() == main.ui_text(lang, key)
        if button is window.help_button:
            assert tooltip(button).splitlines()[0] == main.ui_text(lang, key)
            assert 'F1' in tooltip(button)
        else:
            assert tooltip(button) == main.ui_text(lang, key)
    for button in (window.main_language_swap, window.hotkey_language_swap):
        assert tooltip(button) == button.accessibleName() == main.hotkey_language_text(lang, 'swap')


@pytest.mark.parametrize('lang', LANGUAGES)
def test_small_close_icons_and_dynamic_swap_are_localized(window, app, lang):
    window.set_interface_language(lang)
    popup = main.HotkeyLanguageDialog(window)
    try:
        close = popup.findChild(QtWidgets.QToolButton, 'hotkeyLanguageClose')
        assert tooltip(close) == close.accessibleName() == main.ui_text(lang, 'close')
        assert tooltip(popup.swap_button) == popup.swap_button.accessibleName() == main.hotkey_language_text(lang, 'swap')
    finally:
        popup.close()
        popup.deleteLater()
    window.show_settings()
    settings = window.settings_window
    button = settings.game_swap_button
    assert tooltip(button) == button.accessibleName() == settings_window.settings_text(lang, 'game_swap_languages')
    # These assertions concern labels; do not start deferred runtime/network probes.
    with mock.patch('settings_window.QtCore.QTimer.singleShot'):
        manager = settings_window.OcrLanguageManagerDialog(settings)
        try:
            assert tooltip(manager.title_close_btn) == manager.title_close_btn.accessibleName() == main.ui_text(lang, 'close')
        finally:
            manager.close()
            manager.deleteLater()
    progress = settings_window.TesseractInstallProgressDialog(settings, title='Tesseract')
    try:
        assert progress.background_button.text() == settings_window.language_manager_text(lang, 'continue_background')
    finally:
        progress.close()
        progress.deleteLater()


@pytest.mark.parametrize('lang', LANGUAGES)
def test_invalid_hotkeys_and_manual_engine_hints_use_selected_language(window, app, lang):
    window.set_interface_language(lang)
    window.show_settings()
    settings = window.settings_window
    settings.show_hotkeys_screen()
    field = settings.copy_hotkey_input
    line = field.findChild(QtWidgets.QLineEdit)
    assert line.accessibleName() == settings.hotkey_labels[0].text()
    assert line.accessibleDescription() == settings._hotkey_edit_hint()
    with QtCore.QSignalBlocker(field):
        field.clear()
        assert line.placeholderText() == settings_window.settings_text(lang, 'hotkey_record_prompt')
    for windows in (True, False):
        with (mock.patch.object(field, 'hotkeyText', return_value='Ctrl+K, Ctrl+C'),
              mock.patch.object(settings_window.platform_support, 'IS_WINDOWS', windows)):
            assert settings._checked_hotkey('copy_hotkey') is None
        assert settings.hotkey_hint_label.text() == settings_window.settings_text(lang, 'invalid_hotkey_format')
    command = 'sudo apt install tesseract-ocr'
    with (mock.patch.object(settings_window, 'QMessageBox') as message_box,
          mock.patch.object(settings_window.platform_support, 'tesseract_install_hint', return_value=command)):
        settings._show_linux_tesseract_hint(lang)
        message_box.return_value.setText.assert_called_once_with(
            settings_window.engine_text(lang, 'linux_tesseract_hint', command=command))
    with mock.patch.object(settings_window, 'QMessageBox') as message_box:
        settings._show_manual_hymt_hint(lang)
        actual = message_box.return_value.setText.call_args.args[0]
        expected_template = settings_window.ENGINE_TEXT[lang]['manual_hymt_hint']
        assert actual.startswith(expected_template.split('{model}')[0])
        assert settings_window.HYMT_MODEL_FILE in actual
        assert '{' not in actual


@pytest.mark.parametrize('lang', tuple(settings_window.SETTINGS_TEXT))
def test_ocr_shortcut_conflicts_name_the_same_actions_as_the_editor(window, app, lang):
    window.set_interface_language(lang)
    window.show_settings()
    settings = window.settings_window
    settings.show_hotkeys_screen()
    app.processEvents()
    copy, area = settings.hotkey_labels[:2]
    assert copy.isVisible() and area.isVisible()
    message = settings_window._shortcut_import_warning(lang, ('copy_hotkey', 'translate_hotkey'))
    assert copy.text() in message and area.text() in message, (lang, message)


@pytest.mark.parametrize('lang', tuple(settings_window.SETTINGS_TEXT))
def test_empty_hotkey_editor_localizes_its_prompt_and_rejects_ime_text(app, lang):
    host = QtWidgets.QWidget()
    layout = QtWidgets.QVBoxLayout(host)
    field = settings_window.ClearableKeySequenceEdit()
    other = QtWidgets.QPushButton('Next')
    layout.addWidget(field)
    layout.addWidget(other)
    prompt = settings_window.settings_text(lang, 'hotkey_record_prompt')
    action = settings_window.settings_text(lang, 'copy_hotkey_label').rstrip(':')
    hint = settings_window.settings_text(lang, 'remove_hotkey')
    field.set_recording_labels(action, hint, prompt)
    line = field.findChild(QtWidgets.QLineEdit)
    try:
        host.show()
        field.setFocus()
        app.processEvents()
        assert line.accessibleName() == field.accessibleName() == action
        assert line.accessibleDescription() == field.accessibleDescription() == hint
        assert line.placeholderText() == prompt
        if lang != 'en':
            assert prompt != settings_window.settings_text('en', 'hotkey_record_prompt')

        composed = QtGui.QInputMethodEvent()
        composed.setCommitString('مثال')
        app.sendEvent(line, composed)
        assert line.text() == field.hotkeyText() == ''

        QtTest.QTest.keyClick(field, QtCore.Qt.Key_G, QtCore.Qt.ControlModifier)
        assert field.hotkeyText() == 'Ctrl+G'
        other.setFocus(QtCore.Qt.TabFocusReason)
        app.processEvents()
        field.clear()
        assert line.text() == field.hotkeyText() == ''
        assert line.placeholderText() == prompt

        field.setHotkeyText('Shift, Shift')
        assert line.text() == 'Shift → Shift'
        QtTest.QTest.keyClick(field, QtCore.Qt.Key_Escape)
        assert line.text() == field.hotkeyText() == ''
        assert line.placeholderText() == prompt
    finally:
        host.close()
        host.deleteLater()


def test_document_language_change_refreshes_close_minimize_and_swap_hints(window, app):
    dialog = main.DocumentTranslationDialog(window)
    try:
        for lang in LANGUAGES:
            dialog.refresh_language(lang)
            assert tooltip(dialog.doc_close_button) == dialog.doc_close_button.accessibleName() == main.ui_text(lang, 'close')
            assert tooltip(dialog.doc_minimize_button) == dialog.doc_minimize_button.accessibleName() == main.ui_text(lang, 'minimize')
            assert tooltip(dialog.language_arrow) == dialog.language_arrow.accessibleName() == main.hotkey_language_text(lang, 'swap')
    finally:
        dialog.close()
        dialog.deleteLater()


@pytest.mark.parametrize('filename', ['src/main.py', 'src/settings_window.py'])
def test_complete_six_language_dictionaries_preserve_format_fields(filename):
    root = Path(__file__).resolve().parents[1]
    tree = ast.parse((root / filename).read_text(encoding='utf-8-sig'))
    checked = 0
    def fields(value):
        if isinstance(value, str):
            return sorted(re.findall(r'(?<!\{)\{([A-Za-z_]\w*)(?:[!:][^{}]*)?\}(?!\})', value))
        if isinstance(value, (tuple, list)):
            return [fields(part) for part in value]
        return None
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign) or not isinstance(node.value, ast.Dict):
            continue
        try:
            values = ast.literal_eval(node.value)
        except (ValueError, TypeError):
            continue
        if not all(lang in values and isinstance(values[lang], dict) for lang in LANGUAGES):
            continue
        for lang in LANGUAGES:
            assert set(values[lang]) == set(values['en']), (filename, node.lineno, lang)
            for key, value in values['en'].items():
                assert fields(values[lang][key]) == fields(value), (filename, node.lineno, lang, key)
        checked += 1
    assert checked >= 9


HOTKEY_WORD_TERMS = {
    'en': ('hotkey', 'shortcut'),
    'ru': ('горяч', 'сочетани', 'клавиш'),
    'es': ('atajo',),
    'de': ('kürzel', 'tastenk'),
    'fr': ('raccourci',),
    'zh': ('快捷键',),
    'pt': ('atalho',),
    'it': ('scorciatoia',),
    'ar': ('اختصار',),
    'tr': ('kısayol',),
    'hi': ('शॉर्टकट',),
    'id': ('pintasan',),
}


@pytest.mark.parametrize('lang', tuple(settings_window.SETTINGS_TEXT))
def test_configure_hotkeys_field_labels_do_not_repeat_the_hotkey_word(window, app, lang):
    window.set_interface_language(lang)
    window.show_settings()
    settings = window.settings_window
    settings.show_hotkeys_screen()
    app.processEvents()
    assert settings.hotkey_labels
    for label in settings.hotkey_labels:
        text = label.text()
        assert text.strip()
        assert label.isVisible(), (lang, text)
        folded = text.casefold()
        for term in HOTKEY_WORD_TERMS[lang]:
            assert term.casefold() not in folded, (lang, term, text)
