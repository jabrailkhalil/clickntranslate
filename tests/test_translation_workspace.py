"""Exercise editable translation drafts and real Qt reflow, without network."""

import os
import threading
import time
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from types import SimpleNamespace
from unittest import mock

import pytest
from PyQt5 import QtCore, QtGui, QtWidgets, sip
from PyQt5.QtTest import QTest, QSignalSpy

import main
import translater
from qt_layout_test_support import ensure_layout_fonts
from window_appearance import install_window_appearance


@pytest.fixture
def app():
    application = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    application.setQuitOnLastWindowClosed(False)
    ensure_layout_fonts(application)
    return application


@pytest.fixture
def workspace(app, monkeypatch):
    monkeypatch.setattr(main, 'get_cached_config', lambda: dict(main.DEFAULT_CONFIG, translator_engine='Lingva'))
    monkeypatch.setattr(main, 'save_translation_history', mock.Mock())
    monkeypatch.setattr(main, 'save_copy_history', mock.Mock())
    monkeypatch.setattr(main.platform_support, 'copy_text', mock.Mock())
    dialog = main.TranslationResultDialog(None, 'Привет, мир', auto_copy=True, lang='ru',
                                         source_text='Hello world', source_lang='en', target_lang='ru')
    dialog.show()
    app.processEvents()
    yield dialog
    if not sip.isdeleted(dialog):
        dialog.close()
        dialog.deleteLater()
    app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    app.processEvents()


@pytest.fixture
def requests(monkeypatch):
    jobs = []
    monkeypatch.setattr(main.threading, 'Thread', lambda target, **kwargs: SimpleNamespace(start=lambda: jobs.append(target)))
    return jobs


def test_translate_uses_the_current_draft_and_selected_engine(workspace, requests, monkeypatch):
    translate = mock.Mock(return_value='Дополненный перевод')
    monkeypatch.setattr(translater, 'translate_text', translate)
    workspace.source_edit.setPlainText('A revised source\nwith another paragraph')
    assert not requests  # Typing alone must not send every edit to a server.
    workspace.translate_button.click()
    assert not workspace.translate_button.isEnabled()
    assert not workspace.source_edit.isReadOnly()
    assert not workspace.text_edit.isReadOnly()
    requests.pop()()
    args, kwargs = translate.call_args
    assert args == ('A revised source\nwith another paragraph', 'en', 'ru')
    assert kwargs['engine'] == 'lingva'
    assert callable(kwargs['cancel_callback'])
    assert workspace.source_edit.toPlainText() == args[0]
    assert workspace.text_edit.toPlainText() == 'Дополненный перевод'
    main.save_translation_history.assert_called_once_with(args[0], 'Дополненный перевод', 'ru')
    main.platform_support.copy_text.assert_called_once_with('Дополненный перевод')


def test_worker_thread_delivers_result_to_the_gui(app, workspace, monkeypatch):
    monkeypatch.setattr(translater, 'translate_text', mock.Mock(return_value='Ответ из рабочего потока'))
    responses = QSignalSpy(workspace._retranslated_signal)
    workspace.translate_button.click()
    deadline = time.monotonic() + 3
    # A fast worker may emit between a count check and QSignalSpy.wait().
    # Wait for the observed state rather than requiring another emission.
    while not responses and time.monotonic() < deadline:
        QTest.qWait(10)
    assert len(responses) == 1
    app.processEvents()
    assert workspace.text_edit.toPlainText() == 'Ответ из рабочего потока'
    assert workspace.translate_button.isEnabled()
    main.save_translation_history.assert_called_once()


@pytest.mark.parametrize('reply', ['Новый перевод', '', '   \n', RuntimeError('Provider unavailable')])
def test_typing_in_result_translates_that_draft_and_keeps_it_visible(workspace, requests, monkeypatch, reply):
    translate = mock.Mock(side_effect=reply) if isinstance(reply, Exception) else mock.Mock(return_value=reply)
    monkeypatch.setattr(translater, 'translate_text', translate)
    workspace.source_edit.clear()
    workspace.text_edit.selectAll()
    QTest.keyClicks(workspace.text_edit, 'My new draft')
    assert workspace.translate_button.isEnabled()
    workspace.translate_button.click()
    assert workspace.source_edit.toPlainText() == 'My new draft'
    assert workspace.text_edit.toPlainText() == 'My new draft'
    requests.pop()()
    assert translate.call_args.args == ('My new draft', 'en', 'ru')
    assert translate.call_args.kwargs['engine'] == 'lingva'
    assert workspace.source_edit.toPlainText() == 'My new draft'
    if reply == 'Новый перевод':
        assert workspace.text_edit.toPlainText() == reply
        workspace.text_edit.undo()
        assert workspace.text_edit.toPlainText() == 'My new draft'
    else:
        assert workspace.text_edit.toPlainText() == 'My new draft'
        assert workspace.status_label.text()
        main.save_translation_history.assert_not_called()


@pytest.mark.parametrize("field,code,pair,engine", [
    ("engine_combo", "google", ("en", "ru"), "google"),
    ("target_combo", "ja", ("en", "ja"), "lingva"),
    ("source_combo", "ru", ("ru", "en"), "lingva"),
])
def test_browsing_choices_does_not_send_or_move_an_edited_result(
        workspace, requests, monkeypatch, field, code, pair, engine):
    translate = mock.Mock(return_value="Translated on request")
    monkeypatch.setattr(translater, "translate_text", translate)
    workspace.translate_button.click()
    stale = workspace._request_id
    cancelled = workspace._cancel_event
    draft = "Личный черновик\n日本語\u00a0👩‍💻"
    workspace.text_edit.setPlainText(draft)
    assert cancelled.is_set()
    requests.pop()()
    assert translate.call_args.kwargs["cancel_callback"]()
    translate.reset_mock()
    combo = getattr(workspace, field)
    combo.setCurrentIndex(combo.findData(code))
    workspace._retranslated_signal.emit(stale, "Late reply", "")

    assert not requests
    assert workspace.source_edit.toPlainText() == "Hello world"
    assert main._translation_editor_text(workspace.text_edit) == draft
    assert workspace.translate_button.isEnabled()
    main.save_translation_history.assert_not_called()
    main.platform_support.copy_text.assert_not_called()

    workspace.translate_button.click()
    assert len(requests) == 1
    requests.pop()()
    assert translate.call_count == 1
    assert translate.call_args.args == (draft, *pair)
    assert translate.call_args.kwargs["engine"] == engine
    assert workspace.text_edit.toPlainText() == "Translated on request"
    main.save_translation_history.assert_called_once_with(draft, "Translated on request", pair[1])


@pytest.mark.parametrize("field,code,pair,engine", [
    ("engine_combo", "google", ("en", "ru"), "google"),
    ("target_combo", "ja", ("en", "ja"), "lingva"),
    ("source_combo", "ru", ("ru", "en"), "lingva"),
])
def test_source_draft_stays_local_until_submit_then_refreshes_normally(
        workspace, requests, monkeypatch, field, code, pair, engine):
    translate = mock.Mock(return_value="Translated on request")
    monkeypatch.setattr(translater, "translate_text", translate)
    workspace.translate_button.click()
    stale = workspace._request_id
    cancelled = workspace._cancel_event
    requests.pop()  # A previous response may already be queued for delivery.
    draft = "Личный черновик\n日本語\u00a0👩‍💻"
    workspace.source_edit.setPlainText(draft)
    combo = getattr(workspace, field)
    combo.setCurrentIndex(combo.findData(code))
    workspace._retranslated_signal.emit(stale, "Late reply", "")

    assert cancelled.is_set()
    assert not requests
    assert main._translation_editor_text(workspace.source_edit) == draft
    assert workspace.text_edit.toPlainText() == "Привет, мир"
    assert workspace.status_label.text().startswith(workspace.text["source_edited"][:8])
    main.save_translation_history.assert_not_called()
    main.platform_support.copy_text.assert_not_called()

    workspace.translate_button.click()
    assert len(requests) == 1
    requests.pop()()
    assert translate.call_args.args == (draft, *pair)
    assert translate.call_args.kwargs["engine"] == engine
    assert workspace.text_edit.toPlainText() == "Translated on request"
    workspace.target_combo.setCurrentIndex(workspace.target_combo.findData("de"))
    assert len(requests) == 1
    requests.pop()()
    assert translate.call_args.args == (draft, pair[0], "de")


def test_expanded_unsent_source_is_not_sent_on_provider_selection(app, requests, monkeypatch):
    import translation_availability

    monkeypatch.setattr(main, "get_cached_config", lambda: dict(main.DEFAULT_CONFIG, translator_engine="Google"))
    unavailable = mock.Mock(return_value=None)
    monkeypatch.setattr(translation_availability, "missing_provider", unavailable)
    dialog = main.TranslationResultDialog(None, "", auto_copy=False, source_text="Private draft",
                                         source_lang="en", target_lang="ru")
    try:
        dialog.engine_combo.setCurrentIndex(dialog.engine_combo.findData("lingva"))
        dialog.target_combo.setCurrentIndex(dialog.target_combo.findData("fr"))
        assert not requests
        unavailable.assert_not_called()
        assert dialog.translate_button.isEnabled()
        assert dialog.source_edit.toPlainText() == "Private draft"
        assert not dialog.text_edit.toPlainText()
    finally:
        dialog.close()
        dialog.deleteLater()


def test_failed_manual_draft_is_not_retried_on_a_different_provider_without_submit(
        workspace, requests, monkeypatch):
    translate = mock.Mock(side_effect=[RuntimeError("Offline"), "Retry succeeded"])
    monkeypatch.setattr(translater, "translate_text", translate)
    workspace.text_edit.setPlainText("Private edit")
    workspace.translate_button.click()
    requests.pop()()
    workspace.engine_combo.setCurrentIndex(workspace.engine_combo.findData("google"))
    assert not requests
    assert workspace.source_edit.toPlainText() == "Private edit"
    assert workspace.text_edit.toPlainText() == "Private edit"
    workspace.translate_button.click()
    requests.pop()()
    assert translate.call_args.kwargs["engine"] == "google"
    assert workspace.text_edit.toPlainText() == "Retry succeeded"


def test_declining_a_missing_model_keeps_both_drafts_for_retry(workspace, requests, monkeypatch):
    import translation_availability

    workspace.set_window_engine("argos")
    workspace.text_edit.setPlainText("Unsaved result")
    issue = translation_availability.MissingProvider("argos", "en", "ru")
    monkeypatch.setattr(translation_availability, "missing_provider", lambda *_args: issue)
    recover = mock.Mock(return_value=None)
    monkeypatch.setattr(main, "_resolve_translation_provider", recover)
    workspace.translate_button.click()
    recover.assert_called_once()
    assert not requests
    assert workspace.source_edit.toPlainText() == "Hello world"
    assert workspace.text_edit.toPlainText() == "Unsaved result"
    assert workspace.translate_button.isEnabled()
    monkeypatch.setattr(translation_availability, "missing_provider", lambda *_args: None)
    translate = mock.Mock(return_value="Retry result")
    monkeypatch.setattr(translater, "translate_text", translate)
    workspace.translate_button.click()
    requests.pop()()
    assert translate.call_args.args == ("Unsaved result", "en", "ru")
    assert workspace.text_edit.toPlainText() == "Retry result"


def test_edits_made_while_choosing_another_provider_cancel_the_old_retry(workspace, requests, monkeypatch):
    import translation_availability

    workspace.set_window_engine("argos")
    workspace.text_edit.setPlainText("First edit")
    issue = translation_availability.MissingProvider("argos", "en", "ru")
    monkeypatch.setattr(translation_availability, "missing_provider", lambda *_args: issue)

    def choose(*_args):
        workspace.text_edit.setPlainText("New edit while choosing")
        return "google"

    monkeypatch.setattr(main, "_resolve_translation_provider", choose)
    workspace.translate_button.click()
    assert not requests
    assert workspace.source_edit.toPlainText() == "Hello world"
    assert workspace.text_edit.toPlainText() == "New edit while choosing"
    assert workspace.engine_combo.currentData() == "argos"
    assert workspace.translate_button.isEnabled()


def test_latest_source_edit_takes_priority_over_an_earlier_result_edit(workspace, requests, monkeypatch):
    translate = mock.Mock(return_value='Ответ')
    monkeypatch.setattr(translater, 'translate_text', translate)
    workspace.text_edit.setPlainText('Earlier result draft')
    workspace.source_edit.setPlainText('Latest source draft')
    workspace.translate_button.click()
    requests.pop()()
    assert translate.call_args.args[0] == 'Latest source draft'
    workspace.text_edit.undo()
    assert workspace.text_edit.toPlainText() == 'Earlier result draft'


def test_clearing_source_clears_result_and_disables_empty_requests(workspace, requests):
    workspace.source_edit.clear()
    workspace.translate_button.click()
    workspace._start_retranslate()  # The keyboard shortcut has the same guard.
    assert not requests
    assert not workspace.translate_button.isEnabled()
    assert not workspace.copy_button.isEnabled()
    assert workspace.text_edit.toPlainText() == ''


def test_empty_workspace_can_change_language_without_opening_offline_setup(workspace, requests, monkeypatch):
    import translation_availability

    workspace.source_edit.clear()
    workspace.set_window_engine('argos')
    unavailable = mock.Mock(return_value=translation_availability.MissingProvider('argos', 'en', 'de'))
    recovery = mock.Mock(return_value=None)
    monkeypatch.setattr(translation_availability, 'missing_provider', unavailable)
    monkeypatch.setattr(main, '_resolve_translation_provider', recovery)
    monkeypatch.setattr(workspace, '_remember_language_pair', mock.Mock())

    workspace.target_combo.setCurrentIndex(workspace.target_combo.findData('de'))

    assert workspace.target_code == 'de' and not workspace.translate_button.isEnabled()
    assert not requests
    recovery.assert_not_called()
    unavailable.assert_not_called()


def test_swap_exchanges_the_edited_texts_as_well_as_languages(workspace, requests, monkeypatch):
    workspace.source_edit.setPlainText('An edited original')
    workspace.text_edit.setPlainText('Отредактированный перевод')
    translate = mock.Mock(return_value='Back translation')
    monkeypatch.setattr(translater, 'translate_text', translate)
    workspace.swap_button.click()
    assert workspace.source_edit.toPlainText() == 'Отредактированный перевод'
    assert workspace.text_edit.toPlainText() == 'An edited original'
    assert (workspace.source_code, workspace.target_code) == ('ru', 'en')
    assert not requests
    workspace.translate_button.click()
    assert len(requests) == 1
    requests.pop()()
    assert translate.call_args.args == ('Отредактированный перевод', 'ru', 'en')
    assert workspace.text_edit.toPlainText() == 'Back translation'


@pytest.mark.parametrize("field", ["source_edit", "text_edit"])
def test_swapping_back_after_a_provider_change_keeps_unsent_edits_local(
        workspace, requests, monkeypatch, field):
    translate = mock.Mock(return_value="Translated on request")
    monkeypatch.setattr(translater, "translate_text", translate)
    if field == "source_edit":
        workspace.source_edit.clear()  # First swap has no previous result to translate.
    getattr(workspace, field).setPlainText("Private edit")
    before = workspace.source_edit.toPlainText(), workspace.text_edit.toPlainText()
    workspace.swap_button.click()
    assert not requests
    assert (workspace.source_edit.toPlainText(), workspace.text_edit.toPlainText()) == before[::-1]
    workspace.engine_combo.setCurrentIndex(workspace.engine_combo.findData("google"))
    workspace.swap_button.click()
    assert not requests
    assert (workspace.source_edit.toPlainText(), workspace.text_edit.toPlainText()) == before
    main.save_translation_history.assert_not_called()
    main.platform_support.copy_text.assert_not_called()
    workspace.translate_button.click()
    assert len(requests) == 1
    requests.pop()()
    assert translate.call_args.args == (before[0], "en", "ru")
    assert translate.call_args.kwargs["engine"] == "google"
    assert workspace.text_edit.toPlainText() == "Translated on request"


@pytest.mark.parametrize('field', ['source_edit', 'text_edit'])
def test_late_answer_cannot_overwrite_edits_or_copy_to_clipboard(workspace, requests, monkeypatch, field):
    cancelled = []
    translate = mock.Mock(side_effect=lambda *args, **kw: cancelled.append(kw['cancel_callback']()) or 'Stale answer')
    monkeypatch.setattr(translater, 'translate_text', translate)
    workspace.translate_button.click()
    old_request = workspace._request_id
    getattr(workspace, field).setPlainText('A new draft')
    requests.pop()()
    # Also cover a response that was already queued on the GUI thread.
    workspace._retranslated_signal.emit(old_request, 'Queued stale answer', '')
    assert cancelled == [True]
    assert getattr(workspace, field).toPlainText() == 'A new draft'
    assert workspace.text_edit.toPlainText() != 'Queued stale answer'
    main.platform_support.copy_text.assert_not_called()
    main.save_translation_history.assert_not_called()
    assert workspace.translate_button.isEnabled()


def test_new_language_request_wins_when_old_answer_arrives_last(workspace, requests, monkeypatch):
    translate = mock.Mock(side_effect=lambda text, source, target, **kw: {'de': 'Hallo Welt', 'ru': 'Старый ответ'}[target])
    monkeypatch.setattr(translater, 'translate_text', translate)
    workspace.translate_button.click()
    old_request = workspace._request_id
    workspace.target_combo.setCurrentIndex(workspace.target_combo.findData('de'))
    assert len(requests) == 2
    requests[1]()
    requests[0]()
    workspace._retranslated_signal.emit(old_request, 'An old queued answer', '')
    assert workspace.text_edit.toPlainText() == 'Hallo Welt'
    assert workspace.target_combo.currentData() == 'de'
    main.save_translation_history.assert_called_once_with('Hello world', 'Hallo Welt', 'de')
    main.platform_support.copy_text.assert_called_once_with('Hallo Welt')


def test_close_cancels_pending_translation_without_history_or_copy(workspace, requests, monkeypatch):
    monkeypatch.setattr(translater, 'translate_text', lambda *args, **kw: 'Late answer')
    workspace.translate_button.click()
    request_id = workspace._request_id
    workspace.close()
    requests.pop()()
    workspace._retranslated_signal.emit(request_id, 'Queued answer', '')
    main.platform_support.copy_text.assert_not_called()
    main.save_translation_history.assert_not_called()


def test_appearance_changes_do_not_cancel_an_active_translation(app, workspace, requests, monkeypatch):
    translate = mock.Mock(return_value='Ответ после смены оформления')
    monkeypatch.setattr(translater, 'translate_text', translate)
    workspace.translate_button.click()
    for theme in ['Светлая', 'Темная', 'Светлая']:
        workspace.refresh_theme(theme)
        for editor in (workspace.source_edit, workspace.text_edit):
            editor.zoomIn(1)
            editor.zoomOut(1)
        workspace.resize(440, 650)
        app.processEvents()
        assert not workspace.translate_button.isEnabled()
    requests.pop()()
    assert not translate.call_args.kwargs['cancel_callback']()
    assert workspace.text_edit.toPlainText() == 'Ответ после смены оформления'
    main.save_translation_history.assert_called_once()


def test_error_preserves_both_fields_and_exposes_full_details(workspace, requests, monkeypatch):
    error = 'Service unavailable ' + 'detail ' * 300
    monkeypatch.setattr(translater, 'translate_text', mock.Mock(side_effect=RuntimeError(error)))
    size = workspace.size()
    workspace.translate_button.click()
    requests.pop()()
    assert workspace.source_edit.toPlainText() == 'Hello world'
    assert workspace.text_edit.toPlainText() == 'Привет, мир'
    assert error in workspace.status_label.toolTip()
    assert workspace.size() == size
    assert workspace.translate_button.isEnabled()
    main.platform_support.copy_text.assert_not_called()


def test_plain_enter_inserts_a_line_and_control_enter_translates(app, workspace, requests):
    workspace.activateWindow()
    workspace.source_edit.setFocus()
    workspace.source_edit.moveCursor(QtGui.QTextCursor.End)
    app.processEvents()
    QTest.keyClick(workspace.source_edit, QtCore.Qt.Key_Return)
    assert workspace.source_edit.toPlainText().endswith('\n')
    assert not requests
    QTest.keyClick(workspace.source_edit, QtCore.Qt.Key_Return, QtCore.Qt.ControlModifier)
    app.processEvents()
    assert len(requests) == 1


def test_source_and_translation_have_independent_undo_histories(workspace):
    source, result = workspace.source_edit.toPlainText(), workspace.text_edit.toPlainText()
    workspace.source_edit.insertPlainText('Source edit ')
    workspace.text_edit.insertPlainText('Result edit ')
    workspace.source_edit.undo()
    assert workspace.source_edit.toPlainText() == source
    assert workspace.text_edit.toPlainText() != result
    workspace.text_edit.undo()
    assert workspace.text_edit.toPlainText() == result


@pytest.mark.parametrize('theme', ['Темная', 'Светлая'])
@pytest.mark.parametrize('lang', ['ru', 'en', 'de', 'fr', 'es', 'zh'])
def test_both_editors_wrap_and_remain_accessible_after_reflow(app, monkeypatch, theme, lang):
    monkeypatch.setattr(main, 'get_cached_config', lambda: dict(main.DEFAULT_CONFIG))
    text = ('Long text without losing words. Длинный текст. 一段需要换行的文字。\n' + 'W' * 240 + '\n') * 15
    dialog = main.TranslationResultDialog(None, text, auto_copy=False, lang=lang, theme=theme,
                                         source_text=text, source_lang='en', target_lang='ru')
    dialog.show()
    try:
        for width, height, horizontal in [(900, 580, True), (420, 620, False), (760, 470, True)]:
            dialog.resize(width, height)
            for _ in range(3): app.processEvents()
            assert dialog._panel_orientation is horizontal
            assert not dialog.source_panel.geometry().intersects(dialog.result_panel.geometry())
            for editor in (dialog.source_edit, dialog.text_edit):
                assert editor.isVisible() and editor.toPlainText() == text
                assert editor.viewport().height() >= 60
                assert not editor.horizontalScrollBar().isVisible()
                assert editor.document().size().width() <= editor.viewport().width() + 1
                assert editor.verticalScrollBar().maximum() > 0
                editor.verticalScrollBar().setValue(editor.verticalScrollBar().maximum())
                rect = QtCore.QRect(editor.mapTo(dialog, QtCore.QPoint()), editor.size())
                assert dialog.rect().contains(rect)
            assert not dialog.close_button.isVisible()
            for button in (dialog.translate_button, dialog.copy_button):
                assert button.width() >= button.sizeHint().width(), (lang, button.text())
                rect = QtCore.QRect(button.mapTo(dialog, QtCore.QPoint()), button.size())
                assert dialog.rect().contains(rect)
            dialog.hide()
            dialog.show()
            app.processEvents()
            assert dialog.source_edit.toPlainText() == text
            assert dialog.text_edit.toPlainText() == text
    finally:
        dialog.close()
        dialog.deleteLater()
        app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


def test_scale_and_theme_changes_preserve_drafts_and_fit_a_small_screen(app, workspace):
    appearance = install_window_appearance(app, 100, 'Темная')
    drafts = (workspace.source_edit.toPlainText(), workspace.text_edit.toPlainText())
    try:
        for available in [QtCore.QRect(0, 0, 1920, 1080), QtCore.QRect(0, 0, 800, 600)]:
            with mock.patch.object(appearance, 'available_geometry', return_value=available):
                for theme in ['Светлая', 'Темная', 'Светлая']:
                    for percent in [80, 100, 150, 200, 80]:
                        appearance.refresh(percent, theme)
                        app.processEvents()
                        assert workspace.width() <= available.width()
                        assert workspace.height() <= available.height()
                        assert (workspace.source_edit.toPlainText(), workspace.text_edit.toPlainText()) == drafts
                        for editor in (workspace.source_edit, workspace.text_edit):
                            assert (editor.palette().color(QtGui.QPalette.Text).lightness() > 128) == (theme == 'Темная')
                            assert editor.isVisible()
    finally:
        workspace.close()
        app.processEvents()
        app.removeEventFilter(appearance)
        del app._dialog_appearance
        app.setProperty('ui_theme', None)
        appearance.deleteLater()


@pytest.mark.parametrize('action', ['edit_source', 'edit_result', 'new_language', 'close', 'delete'])
def test_inflight_real_worker_cannot_overwrite_newer_user_state(app, workspace, monkeypatch, action):
    entered, release = threading.Event(), threading.Event()
    threads = []
    original_thread = threading.Thread
    def start_worker(*args, **kwargs):
        thread = original_thread(*args, **kwargs)
        threads.append(thread)
        return thread
    def translate(text, source, target, **kwargs):
        if target == 'de':
            return 'New answer'
        entered.set()
        assert release.wait(5)
        # A provider can already have received a chunk when cancellation occurs.
        kwargs['partial_callback']('Old partial', 1, 2)
        return 'Old final'
    monkeypatch.setattr(main.threading, 'Thread', start_worker)
    monkeypatch.setattr(translater, 'translate_text', translate)
    workspace.translate_button.click()
    try:
        assert entered.wait(5)
        if action.startswith('edit_'):
            field = workspace.source_edit if action == 'edit_source' else workspace.text_edit
            field.setPlainText('Newest draft')
        elif action == 'new_language':
            workspace.target_combo.setCurrentIndex(workspace.target_combo.findData('de'))
        else:
            workspace.close()
            if action == 'delete':
                workspace.deleteLater()
                app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
                assert sip.isdeleted(workspace)
    finally:
        release.set()
        for thread in threads:
            thread.join(5)
            assert not thread.is_alive()
    app.processEvents()
    if action.startswith('edit_'):
        assert field.toPlainText() == 'Newest draft'
        assert 'Old' not in workspace.text_edit.toPlainText()
    if action == 'new_language':
        assert workspace.text_edit.toPlainText() == 'New answer'
        main.save_translation_history.assert_called_once_with('Hello world', 'New answer', 'de')
        main.platform_support.copy_text.assert_called_once_with('New answer')
    else:
        main.save_translation_history.assert_not_called()
        main.platform_support.copy_text.assert_not_called()


def test_hiding_source_shrinks_window_and_restores_expanded_size(app, workspace, requests, monkeypatch):
    monkeypatch.setattr(QtGui.QScreen, 'availableGeometry', lambda self: QtCore.QRect(0, 0, 1280, 900))
    drafts = (workspace.source_edit.toPlainText(), workspace.text_edit.toPlainText())
    for width in (900, 420):
        workspace.resize(width, 620)
        app.processEvents()
        workspace._view_sizes.pop('collapsed_size', None)
        original_size = workspace.size()
        workspace.source_toggle.click()
        app.processEvents()
        assert not workspace.source_panel.isVisible()
        assert not workspace.swap_button.isVisible()
        assert workspace.result_panel.isVisible()
        assert workspace.result_panel.width() == workspace.editors.contentsRect().width()
        if width == 900:
            assert workspace.width() < original_size.width() * .7
        else:
            assert workspace.height() < original_size.height() * .8
        workspace.refresh_theme('Светлая')
        workspace.resize(width + 20, 640)
        app.processEvents()
        assert not workspace.source_panel.isVisible()
        assert workspace.source_toggle.text() == workspace.text['show_source']
        workspace.source_toggle.click()
        app.processEvents()
        assert workspace.size() == original_size
        assert workspace.source_panel.isVisible() and workspace.swap_button.isVisible()
        assert (workspace.source_edit.toPlainText(), workspace.text_edit.toPlainText()) == drafts
        assert not requests  # Changing the view never submits a new translation.


def test_result_view_preferences_survive_reopen_and_are_isolated_by_mode(app, monkeypatch):
    monkeypatch.setattr(QtGui.QScreen, 'availableGeometry', lambda self: QtCore.QRect(0, 0, 1600, 1200))
    owner = QtWidgets.QWidget()
    owner.config = dict(main.DEFAULT_CONFIG, translator_engine='Google')
    owner.save_config = mock.Mock()
    monkeypatch.setattr(main.TranslationResultDialog, '_start_retranslate',
                        mock.create_autospec(main.TranslationResultDialog._start_retranslate))
    dialogs = []
    def open_result(mode):
        dialog = main.TranslationResultDialog(owner, 'Перевод', auto_copy=False, result_mode=mode,
                                              source_text='Source', source_lang='en', target_lang='ru')
        dialogs.append(dialog)
        dialog.show()
        for _ in range(4):
            app.processEvents()
        return dialog
    try:
        area = open_result('area')
        area.resize(760, 480)
        app.processEvents()
        area.source_toggle.click()
        area._appearance_manager().set_window_percent(area, 110)
        app.processEvents()
        area.engine_combo.setCurrentIndex(area.engine_combo.findData('mymemory'))
        area.resize(470, 410)
        app.processEvents()
        compact_size = area.size()
        area.close()
        assert owner.config['translator_engine'] == 'Google'
        assert set(owner.config['result_window_preferences']) == {'ocr'}
        restored = open_result('ocr')
        assert restored._source_collapsed and restored.source_panel.isHidden()
        assert restored.property('ui_scale_override') == 110
        assert restored.window_engine == 'MyMemory'
        assert abs(restored.width()-compact_size.width()) <= 2
        assert abs(restored.height()-compact_size.height()) <= 2
        for mode in ('selection', 'main'):
            separate = open_result(mode)
            assert not separate._source_collapsed
            assert separate.property('ui_scale_override') is None
            assert separate.window_engine == 'Google'
    finally:
        for dialog in dialogs:
            dialog.close()
            dialog.deleteLater()
        owner.deleteLater()


def test_stacked_editors_stay_inside_their_frames_at_default_scale(app, workspace):
    appearance = install_window_appearance(app, 100, 'Светлая')
    try:
        workspace.resize(500, 620)
        for _ in range(5):
            app.processEvents()
        assert workspace._panel_orientation is False
        for panel, editor in ((workspace.source_panel, workspace.source_edit),
                              (workspace.result_panel, workspace.text_edit)):
            margins = panel.layout().contentsMargins()
            interior = panel.rect().adjusted(margins.left(), margins.top(),
                                             -margins.right(), -margins.bottom())
            assert interior.contains(editor.geometry()), (interior, editor.geometry())
        assert workspace.height() >= workspace.minimumSizeHint().height()
    finally:
        workspace.close()
        app.removeEventFilter(appearance)
        del app._dialog_appearance
        app.setProperty('ui_theme', None)
        appearance.deleteLater()


@pytest.mark.parametrize("enabled", [False, "true", 1, None])
def test_auto_translation_requires_an_explicit_opt_in(workspace, requests, monkeypatch, enabled):
    config = dict(main.DEFAULT_CONFIG, auto_translate_enabled=enabled, auto_translate_delay_ms=200)
    monkeypatch.setattr(main, "get_cached_config", lambda: config)
    workspace.source_edit.setPlainText("Private draft")
    assert not workspace._auto_translate_timer.isActive()
    workspace._run_auto_translation()
    assert not requests
    config["auto_translate_enabled"] = True
    workspace.source_edit.setPlainText("Not sent after opting out")
    assert workspace._auto_translate_timer.isActive()
    config["auto_translate_enabled"] = False
    workspace._run_auto_translation()
    assert not requests


def test_offline_source_edit_auto_translates_after_configured_delay(app, workspace, requests, monkeypatch):
    import translation_availability
    monkeypatch.setattr(main, 'get_cached_config', lambda: dict(
        main.DEFAULT_CONFIG, auto_translate_enabled=True, auto_translate_delay_ms=200))
    monkeypatch.setattr(translation_availability, 'missing_provider', lambda *args: None)
    workspace.set_window_engine('argos')
    translate = mock.Mock(return_value='Автоматический перевод')
    monkeypatch.setattr(translater, 'translate_text', translate)

    workspace.source_edit.setPlainText('Edited source for offline auto-translate')

    assert workspace._auto_translate_timer.isActive()
    assert workspace._auto_translate_timer.interval() == 200
    assert not requests
    QTest.qWait(400)
    app.processEvents()
    assert len(requests) == 1
    requests.pop()()
    args, kwargs = translate.call_args
    assert args == ('Edited source for offline auto-translate', 'en', 'ru')
    assert kwargs['engine'] == 'argos'
    assert workspace.text_edit.toPlainText() == 'Автоматический перевод'
    assert workspace.status_label.text() == workspace.text['ready']
    main.save_translation_history.assert_not_called()
    main.platform_support.copy_text.assert_not_called()


@pytest.mark.parametrize('engine,delay,expected', [
    ('argos', 200, 200),
    ('hymt', 350, 350),
    ('lingva', 200, 1000),
    ('google', 200, 1000),
    ('openai', 200, 1000),
    ('lingva', 1500, 1500),
    ('argos', 5000, 5000),
])
def test_auto_translate_interval_uses_setting_for_offline_and_one_second_floor_for_online(
        workspace, monkeypatch, engine, delay, expected):
    monkeypatch.setattr(main, 'get_cached_config', lambda: dict(
        main.DEFAULT_CONFIG, auto_translate_enabled=True, auto_translate_delay_ms=delay))
    workspace.set_window_engine(engine)
    assert workspace._auto_translate_interval_ms() == expected
    workspace.source_edit.setPlainText('Text to schedule')
    assert workspace._auto_translate_timer.isActive()
    assert workspace._auto_translate_timer.interval() == expected


def test_online_auto_translate_waits_one_second_between_dispatches(
        workspace, requests, monkeypatch):
    import translation_availability
    monkeypatch.setattr(main, 'get_cached_config', lambda: dict(
        main.DEFAULT_CONFIG, auto_translate_enabled=True, auto_translate_delay_ms=200))
    monkeypatch.setattr(translation_availability, 'missing_provider', lambda *args: None)
    workspace.set_window_engine('lingva')
    translate = mock.Mock(return_value='Полный перевод')
    monkeypatch.setattr(translater, 'translate_text', translate)

    workspace.source_edit.setPlainText('First online edit')
    assert workspace._auto_translate_timer.interval() == 1000

    workspace._auto_translate_last_dispatch = time.monotonic()
    workspace._run_auto_translation()
    assert not requests
    assert workspace._auto_translate_timer.isActive()
    assert 900 <= workspace._auto_translate_timer.interval() <= 1000

    workspace._auto_translate_last_dispatch = time.monotonic() - 1.1
    workspace._run_auto_translation()
    assert len(requests) == 1
    requests.pop()()
    assert workspace.text_edit.toPlainText() == 'Полный перевод'


def test_manual_translate_cancels_pending_auto_translation_without_a_duplicate(
        app, workspace, requests, monkeypatch):
    import translation_availability
    monkeypatch.setattr(main, 'get_cached_config', lambda: dict(
        main.DEFAULT_CONFIG, auto_translate_enabled=True, auto_translate_delay_ms=200))
    monkeypatch.setattr(translation_availability, 'missing_provider', lambda *args: None)
    workspace.set_window_engine('argos')
    translate = mock.Mock(return_value='Ручной перевод')
    monkeypatch.setattr(translater, 'translate_text', translate)

    workspace.source_edit.setPlainText('Manual immediate translation')
    assert workspace._auto_translate_timer.isActive()
    workspace.translate_button.click()
    assert not workspace._auto_translate_timer.isActive()
    assert len(requests) == 1
    requests.pop()()
    QTest.qWait(350)
    app.processEvents()
    assert not requests
    assert translate.call_count == 1
    assert workspace.text_edit.toPlainText() == 'Ручной перевод'
    main.save_translation_history.assert_called_once()
    main.platform_support.copy_text.assert_called_once_with('Ручной перевод')


@pytest.mark.parametrize('action', ['edit_result', 'clear_source', 'close'])
def test_user_action_cancels_pending_auto_translation(
        app, workspace, requests, monkeypatch, action):
    import translation_availability
    monkeypatch.setattr(main, 'get_cached_config', lambda: dict(
        main.DEFAULT_CONFIG, auto_translate_enabled=True, auto_translate_delay_ms=200))
    monkeypatch.setattr(translation_availability, 'missing_provider', lambda *args: None)
    workspace.set_window_engine('argos')
    monkeypatch.setattr(translater, 'translate_text', mock.Mock(return_value='Should not run'))

    workspace.source_edit.setPlainText('Pending automatic source')
    assert workspace._auto_translate_timer.isActive()
    if action == 'edit_result':
        workspace.text_edit.setPlainText('Edited result draft')
    elif action == 'clear_source':
        workspace.source_edit.clear()
    else:
        workspace.close()
    assert not workspace._auto_translate_timer.isActive()
    QTest.qWait(350)
    app.processEvents()
    assert not requests
    main.save_translation_history.assert_not_called()


def test_automatic_missing_provider_reports_status_without_recovery_dialog(
        app, workspace, requests, monkeypatch):
    import translation_availability
    issue = translation_availability.MissingProvider('argos', 'en', 'de')
    monkeypatch.setattr(main, 'get_cached_config', lambda: dict(
        main.DEFAULT_CONFIG, auto_translate_enabled=True, auto_translate_delay_ms=200))
    monkeypatch.setattr(translation_availability, 'missing_provider', lambda *args: issue)
    recovery = mock.Mock(return_value=None)
    monkeypatch.setattr(main, '_resolve_translation_provider', recovery)
    workspace.source_edit.clear()
    workspace.set_window_engine('argos')
    workspace.target_combo.setCurrentIndex(workspace.target_combo.findData('de'))
    assert not requests
    recovery.reset_mock()

    workspace.source_edit.setPlainText('Needs an offline package')
    QTest.qWait(400)
    app.processEvents()
    assert not requests
    recovery.assert_not_called()
    assert workspace._provider_issue is issue
    assert 'Argos' in workspace.status_label.text()
    main.save_translation_history.assert_not_called()
