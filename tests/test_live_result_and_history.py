"""Exercise live result controls and history actions with only local test data."""
import json
from unittest import mock

import pytest
from PyQt5 import QtCore, QtGui, QtWidgets, sip
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest

import main
import image_input
import settings_window
from language_search import SEARCH_TEXT
from test_settings_profile_recovery import app, temporary_profile, write_profile


def settle(app):
    for _ in range(10):
        app.processEvents()


@pytest.fixture
def owner(app, temporary_profile, monkeypatch):
    path, launch = temporary_profile
    write_profile(path, dict(main.fresh_config('en'), translator_engine='google',
                             main_translation_source_language='en', main_translation_target_language='fr',
                             close_result_window_on_outside_click=False, auto_translate_enabled=False))
    monkeypatch.setattr(main.translater, 'translate_text', mock.Mock(return_value='Synthetic reply'))
    monkeypatch.setattr(main, 'save_translation_history', mock.Mock())
    monkeypatch.setattr(main, 'copy_result_text', mock.Mock(return_value=True))
    window = launch()
    window.show()
    settle(app)
    yield window
    for dialog in main._live_translation_result_dialogs():
        if not sip.isdeleted(dialog) and dialog.parentWidget() is window:
            dialog.close()
    settle(app)


def open_result(owner, app, mode):
    dialog = main.show_translation_dialog(
        owner, 'Deuxième', auto_copy=False, lang=owner.current_interface_language, theme=owner.current_theme,
        source_text='Second', source_lang='en', target_lang='fr', result_mode=mode)
    settle(app)
    return dialog


@pytest.mark.parametrize('kind', ['history', 'copy_history'])
@pytest.mark.parametrize('locale', ['en', 'ar'])
def test_unbroken_history_text_wraps_without_losing_actions(owner, app, tmp_path, monkeypatch, kind, locale):
    owner.set_interface_language(locale)
    body = 'https://example.test/' + 'A30x' * 87 + '-END'
    other = dict(text='Other', timestamp='2026-01-03T03:04:05')
    record = dict(timestamp='2026-01-03T05:06:07', language='de', text=body,
                  original=body, translated='Normal translation')
    path = tmp_path / 'records.json'
    path.write_text(json.dumps([other, record]), encoding='utf8')
    owner.show_settings()
    settings = owner.settings_window
    get_file = settings_window.get_data_file
    filename = 'translation_history.json' if kind == 'history' else 'copy_history.json'
    monkeypatch.setattr(settings_window, 'get_data_file',
                        lambda name: str(path) if name == filename else get_file(name))
    getattr(settings, 'show_' + kind + '_view')()
    settle(app)
    area = getattr(settings, kind + '_scroll_area')
    card = getattr(settings, kind + '_record_cards')[0]
    name = 'historyRecordOriginal' if kind == 'history' else 'historyRecordText'
    label = card.findChild(QtWidgets.QLabel, name)
    for _ in range(2):
        assert area.horizontalScrollBar().maximum() == 0
        assert label.text() == body
        document = label.findChild(QtGui.QTextDocument)
        assert document.size().width() <= label.contentsRect().width() + 1
        assert document.size().height() <= label.contentsRect().height() + 1
        assert document.firstBlock().layout().lineCount() >= 4
        for button in card.findChildren(QtWidgets.QPushButton):
            area.ensureWidgetVisible(button)
            settle(app)
            rect = QtCore.QRect(button.mapTo(area.viewport(), QtCore.QPoint()), button.size())
            assert area.viewport().rect().contains(rect)
        owner.toggle_theme()
        settle(app)
    copy = card.findChild(QtWidgets.QPushButton, 'historyCopyButton')
    area.ensureWidgetVisible(copy)
    settle(app)
    QTest.mouseClick(copy, Qt.LeftButton)
    main.copy_result_text.assert_called_once_with(body, record_history=False, config=owner.config)
    # A writer evicted an older entry. The action must still delete only the displayed record.
    path.write_text(json.dumps([record, other]), encoding='utf8')
    delete = card.findChild(QtWidgets.QPushButton, 'historyDeleteButton')
    QTest.mouseClick(delete, Qt.LeftButton)
    settle(app)
    assert json.loads(path.read_text(encoding='utf8')) == [other]
    assert getattr(settings, kind + '_count_label').text() == '1'
    QTest.mouseClick(getattr(settings, kind + '_clear_button'), Qt.LeftButton)
    settle(app)
    assert json.loads(path.read_text(encoding='utf8')) == []
    assert not getattr(settings, kind + '_clear_button').isVisible()
    assert area.findChild(QtWidgets.QLabel, 'historyEmptyState').isVisible()


@pytest.mark.parametrize('mode,word', [('main', 'xyz1234'), ('ocr', 'de')])
def test_open_search_relabels_without_discarding_query(owner, app, mode, word):
    dialog = open_result(owner, app, mode)
    dialog.source_edit.setPlainText('Private draft')
    combo = dialog.target_combo
    combo.showPopup()
    settle(app)
    search = combo._language_search
    QTest.keyClicks(search, word)
    settle(app)
    for locale in ('ru', 'de', 'ar', 'en'):
        owner.set_interface_language(locale)
        settle(app)
        assert combo.view().isVisible()
        assert search.text() == word
        assert search.placeholderText() == search.accessibleName() == SEARCH_TEXT[locale][0]
        assert combo._language_empty.text() == SEARCH_TEXT[locale][1]
        assert combo._language_empty.isVisible() == (word != 'de')
        assert combo.currentData() == 'fr'
    QTest.keyClick(search, Qt.Key_Escape)
    settle(app)
    assert not combo.view().isVisible() and dialog.isVisible()
    combo.showPopup()
    settle(app)
    assert not search.text()
    QTest.keyClicks(search, 'de')
    QTest.keyClick(search, Qt.Key_Return)
    settle(app)
    assert combo.currentData() == 'de' and dialog.source_edit.toPlainText() == 'Private draft'
    main.translater.translate_text.assert_not_called()


@pytest.mark.parametrize('outcome', ['cancel', 'large', 'invalid', 'empty'])
def test_ocr_status_follows_locale_and_preserves_drafts(owner, app, outcome):
    dialog = open_result(owner, app, 'ocr')
    dialog.source_edit.setPlainText('Private draft')
    dialog.text_edit.setPlainText('Edited translation')
    with mock.patch.object(image_input.threading, 'Thread'):
        dialog.source_edit.image_requested.emit('synthetic.png')
    revision = dialog.image_importer._revision
    assert dialog.image_importer.busy and not dialog.translate_button.isEnabled()
    if outcome != 'cancel':
        with mock.patch.object(main.QMessageBox, 'warning'):
            dialog.image_importer._completed.emit(revision, ('', None, outcome))
    for locale in ('ru', 'ar', 'de'):
        owner.set_interface_language(locale)
        settle(app)
        message = image_input.image_text(locale, 'reading' if outcome == 'cancel' else outcome)
        assert dialog._status_message == message
        assert dialog.status_label.text() and message in dialog.status_label.toolTip()
    if outcome == 'cancel':
        assert dialog.image_cancel_button.isVisible()
        QTest.keyClick(dialog.source_edit, Qt.Key_Return, Qt.ControlModifier)
        QTest.mouseClick(dialog.image_cancel_button, Qt.LeftButton)
        dialog.image_importer._completed.emit(revision, ('Late', 'Obsolete result', ''))
    settle(app)
    assert not dialog.image_importer.busy
    assert dialog.source_edit.toPlainText() == 'Private draft'
    assert dialog.text_edit.toPlainText() == 'Edited translation'
    assert not dialog.source_edit.isReadOnly() and not dialog.text_edit.isReadOnly()
    assert dialog.translate_button.isEnabled()
    main.translater.translate_text.assert_not_called()
    main.save_translation_history.assert_not_called()
    main.copy_result_text.assert_not_called()
