"""Unicode round trips through real Qt editors and a disposable history."""
import sys
from queue import Queue

import pytest
import pyperclip
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtTest import QTest

import history_storage
import main
import platform_support
from test_settings_profile_recovery import app, temporary_profile, write_profile
from test_ui_operations import wait_until


pytestmark = pytest.mark.skipif(sys.platform != 'linux', reason='models Linux PRIMARY in a private Qt clipboard')
_native_clipboard = QtGui.QGuiApplication.clipboard

SOURCE = 'سَلَامٌ، الموعد الساعة ١٢؛ 𠮷\nالسطر الثاني\t🌏'
RESULT = '译文：𠮷野家　你好 👩‍💻\n下一行\t(١٢): 結果'
PRESERVED_SOURCE = SOURCE.replace('الساعة ١٢', 'الساعة\u00a0١٢')
PRESERVED_RESULT = RESULT.replace('你好 👩', '你好\u00a0👩')
SENTINEL = 'Independent clipboard text'


@pytest.fixture
def local_qt_clipboard(app, isolated_clipboard, monkeypatch):
    # The offscreen Qt clipboard is process-local. Do not opt out of the
    # suite's clipboard protections on any window-system platform.
    if app.platformName() != 'offscreen':
        pytest.skip('requires a process-local Qt offscreen clipboard')
    clipboard = _native_clipboard()
    assert isinstance(clipboard, QtGui.QClipboard)
    # Qt offscreen has no PRIMARY; the isolated Qt facade supplies only that
    # mode. Actual Ctrl+V reads the real in-process Qt Clipboard in C++.
    monkeypatch.setattr(platform_support, '_copy_with_helper', lambda _text: False)
    monkeypatch.setattr(pyperclip, 'copy', clipboard.setText)
    monkeypatch.setattr(pyperclip, 'paste', clipboard.text)
    clipboard.clear()
    yield clipboard, isolated_clipboard
    clipboard.clear()


def _load(path):
    return history_storage.read_records(path)


def _clipboard_paste(editor, clipboard, text):
    clipboard.setText(text)
    editor.setFocus()
    QTest.keyClick(editor, QtCore.Qt.Key_V, QtCore.Qt.ControlModifier)


def _history_copy(card, field):
    next(button for button in card.findChildren(QtWidgets.QPushButton, 'historyCopyButton')
         if button.property('historyField') == field).click()


@pytest.mark.parametrize('flow', ['main', 'manual-window', 'selection'])
@pytest.mark.parametrize('source,result', [
    pytest.param(SOURCE, RESULT, id='mixed-arabic-cjk'),
    pytest.param(PRESERVED_SOURCE, RESULT, id='no-break-in-source'),
    pytest.param(SOURCE, PRESERVED_RESULT, id='no-break-in-result'),
])
def test_unicode_translation_copy_and_history_survive_reopen(
        app, temporary_profile, local_qt_clipboard, monkeypatch, flow, source, result):
    path, launch = temporary_profile
    clipboard, primary = local_qt_clipboard
    write_profile(path, dict(main.fresh_config('ar'), translator_engine='google',
                             main_translation_source_language='ar', main_translation_target_language='zh',
                             selection_translate_source_language='ar', selection_translate_target_language='zh',
                             history=True, copy_history=True, copy_translated_text=False, notifications=False))
    seen = Queue()

    def translate(text, from_lang, to_lang, **_options):
        seen.put((text, from_lang, to_lang))
        return result

    monkeypatch.setattr(main.translater, 'translate_text', translate)
    window = launch()
    window.show()
    app.processEvents()
    dialog = None
    if flow == 'main':
        _clipboard_paste(window.text_input, clipboard, source)
        assert window.translate_button.isEnabled()
        QTest.keyClick(window.text_input, QtCore.Qt.Key_Return)
        wait_until(app, window.main_result_copy_button.isEnabled)
        copy = window.main_result_copy_button
        output = window.main_result_view
    elif flow == 'manual-window':
        dialog = window.open_text_translation()
        _clipboard_paste(dialog.source_edit, clipboard, source)
        assert dialog.translate_button.isEnabled()
        dialog.translate_button.click()
        wait_until(app, dialog.copy_button.isEnabled)
        copy = dialog.copy_button
        output = dialog.text_edit
    else:
        clipboard.setText(SENTINEL)
        primary.setText(source, primary.Selection)
        window.launch_translate_selection()
        wait_until(app, lambda: any(w.parentWidget() is window for w in main._live_translation_result_dialogs()))
        dialog = next(w for w in main._live_translation_result_dialogs() if w.parentWidget() is window)
        assert dialog.result_mode == 'selection'
        assert primary.text(primary.Selection) == source
        copy = dialog.copy_button
        output = dialog.text_edit

    assert seen.get_nowait() == (source, 'ar', 'zh')
    assert seen.empty()
    # Qt exposes structural paragraph breaks as U+2029 in raw text.
    assert output.document().toRawText().replace('\u2029', '\n') == result
    assert clipboard.text() == (SENTINEL if flow == 'selection' else source)
    copy.click()
    assert clipboard.text() == result
    if dialog is not None:
        dialog.close()
    if flow == 'main':
        window.main_result_expand_button.click()
        preview = next(w for w in main._live_translation_result_dialogs() if w.parentWidget() is window)
        preview.copy_button.click()
        assert clipboard.text() == result
        preview.close()

    translations = path.with_name('translation_history.json')
    copies = path.with_name('copy_history.json')
    wait_until(app, lambda: len(_load(translations)) == 1 and len(_load(copies)) == 1)
    original_history = _load(translations)
    original_copies = _load(copies)
    assert [(r['original'], r['translated'], r['language']) for r in original_history] == [(source, result, 'zh')]
    assert [r['text'] for r in original_copies] == [result]
    window.force_quit = True
    assert window.close()
    main.invalidate_config_cache()
    reopened = launch()
    reopened.show()
    app.processEvents()
    # The Settings buttons reload the persisted files on a new app window,
    # not a copy of the previous window's list.
    reopened.settings_button.click()
    settings = reopened.settings_window
    settings.translation_history_btn.click()
    assert settings.history_count_label.text() == '1'
    record, = settings.history_record_cards
    assert record.findChild(QtWidgets.QLabel, 'historyRecordOriginal').text() == source
    assert record.findChild(QtWidgets.QLabel, 'historyRecordTranslated').text() == result
    clipboard.setText(SENTINEL)
    _history_copy(record, 'original')
    assert clipboard.text() == source
    _history_copy(record, 'translated')
    assert clipboard.text() == result
    settings.history_back_button.click()
    settings.copy_history_btn.click()
    assert settings.copy_history_count_label.text() == '1'
    record, = settings.copy_history_record_cards
    assert record.findChild(QtWidgets.QLabel, 'historyRecordText').text() == result
    clipboard.setText(SENTINEL)
    _history_copy(record, 'text')
    assert clipboard.text() == result
    assert _load(translations) == original_history and _load(copies) == original_copies


def test_a_no_break_space_edit_is_used_as_the_next_translation_draft(
        app, temporary_profile, local_qt_clipboard, monkeypatch):
    path, launch = temporary_profile
    clipboard, _primary = local_qt_clipboard
    write_profile(path, dict(main.fresh_config('ar'), translator_engine='google',
                             main_translation_source_language='ar', main_translation_target_language='zh',
                             copy_translated_text=False, history=True, copy_history=False, notifications=False))
    seen = Queue()
    answer = iter((RESULT, '翻译完成：𠮷\nالنتيجة'))

    def translate(text, _from_lang, _to_lang, **_options):
        seen.put(text)
        return next(answer)

    monkeypatch.setattr(main.translater, 'translate_text', translate)
    window = launch()
    window.show()
    dialog = window.open_text_translation()
    _clipboard_paste(dialog.source_edit, clipboard, SOURCE)
    dialog.translate_button.click()
    wait_until(app, dialog.copy_button.isEnabled)
    assert seen.get_nowait() == SOURCE
    dialog.text_edit.selectAll()
    _clipboard_paste(dialog.text_edit, clipboard, PRESERVED_RESULT)
    assert dialog.text_edit.document().toRawText().replace('\u2029', '\n') == PRESERVED_RESULT
    clipboard.setText(SENTINEL)
    dialog.copy_button.click()
    assert clipboard.text() == PRESERVED_RESULT
    dialog.translate_button.click()
    wait_until(app, lambda: not seen.empty())
    assert seen.get_nowait() == PRESERVED_RESULT
    translations = path.with_name('translation_history.json')
    wait_until(app, lambda: len(_load(translations)) == 2)
    assert _load(translations)[-1]['original'] == PRESERVED_RESULT
    dialog.close()
