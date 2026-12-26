"""Choosing a new source changes the direction, never swaps editable text."""
import json
from unittest import mock

import pytest
from PyQt5 import QtCore

import main
from test_settings_profile_recovery import app, temporary_profile, write_profile


@pytest.mark.parametrize("old,new,expected", [
    ("ja", "en", "ja"), ("ja", "fr", "en"), ("auto", "en", "ru"), ("ja", "auto", "en")])
def test_source_change_saves_once_and_restores_the_choice_after_reopen(
        temporary_profile, app, old, new, expected):
    path, launch = temporary_profile
    initial = dict(main.fresh_config("de"), main_translation_source_language=old,
                   main_translation_target_language="en")
    write_profile(path, initial)
    window = launch()
    draft = "Keep this draft\n第二行"
    window.text_input.setPlainText(draft)
    with mock.patch.object(window, "save_config", wraps=window.save_config) as save:
        window.source_lang.setCurrentText(main.language_display_name(new, "de"))
        app.processEvents()
        save.assert_called_once()
    assert window.text_input.toPlainText() == draft
    assert window.target_lang.currentText() == main.language_display_name(expected, "de")
    disk = json.loads(path.read_text(encoding="utf-8"))
    assert (disk["main_translation_source_language"], disk["main_translation_target_language"]) == (new, expected)
    window.close()
    reopened = launch()
    assert reopened._configured_main_translation_pair() == (new, expected)
    assert reopened.target_lang.currentText() == main.language_display_name(expected, "de")


@pytest.mark.parametrize("draft", [False, True])
@pytest.mark.parametrize("new,expected", [("en", "ja"), ("fr", "en"), ("auto", "en")])
def test_result_source_change_does_not_promote_an_edited_result_to_input(
        temporary_profile, app, draft, new, expected):
    path, launch = temporary_profile
    write_profile(path, main.fresh_config("en"))
    owner = launch()
    dialog = main.TranslationResultDialog(owner, "Old result", auto_copy=False, lang="en",
                                         source_text="Original", source_lang="ja", target_lang="en")
    try:
        dialog.source_edit.setPlainText("Edited source")
        if draft:
            dialog.text_edit.setPlainText("Private edited result")
        with (mock.patch.object(main.threading, "Thread") as worker,
              mock.patch.object(owner, "save_config", wraps=owner.save_config) as save):
            dialog.source_combo.setCurrentIndex(dialog.source_combo.findData(new))
            assert (dialog.source_code, dialog.target_code) == (new, expected)
            assert dialog.source_edit.toPlainText() == "Edited source"
            assert dialog.text_edit.toPlainText() == ("Private edited result" if draft else "Old result")
            save.assert_called_once()
            if draft:
                # Only a deliberate translation should submit or move an edited result.
                worker.assert_not_called()
                assert dialog.translate_button.isEnabled()
                dialog.translate_button.click()
                assert dialog.source_edit.toPlainText() == "Private edited result"
            worker.return_value.start.assert_called_once()
    finally:
        dialog.close()
        dialog.deleteLater()
        app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


@pytest.mark.parametrize("engine,routes,new,expected", [
    ("google", set(), "en", "ja"),
    ("google", set(), "de", "en"),
    ("google", set(), "auto", "en"),
    ("argos", {("ja", "en"), ("en", "ja"), ("en", "de")}, "en", "ja"),
    ("argos", {("ja", "en"), ("en", "de"), ("en", "en"), ("en", "xx")}, "en", "de"),
])
def test_document_switch_only_uses_available_targets(
        temporary_profile, app, monkeypatch, engine, routes, new, expected):
    path, launch = temporary_profile
    initial = dict(main.fresh_config("en"), main_translation_source_language="ja",
                   main_translation_target_language="en", translator_engine=engine)
    write_profile(path, initial)
    monkeypatch.setattr(main.translater, "argos_installed_translation_pairs_fast", lambda: routes)
    owner = launch()
    dialog = main.DocumentTranslationDialog(owner)
    try:
        dialog._populate_provider_combo(engine)
        dialog._refresh_document_provider_languages()
        assert dialog._provider_engine() == engine
        dialog.load_plain_text("Document draft")
        assert (dialog.source_combo.currentData(), dialog.target_combo.currentData()) == ("ja", "en")
        with mock.patch.object(dialog, "_document_translation_pairs", wraps=dialog._document_translation_pairs) as probe:
            dialog.source_combo.setCurrentIndex(dialog.source_combo.findData(new))
            probe.assert_called_once()
        assert (dialog.source_combo.currentData(), dialog.target_combo.currentData()) == (new, expected)
        assert dialog.original_view.toPlainText() == "Document draft"
        dialog.refresh_language("ar")
        assert (dialog.source_combo.currentData(), dialog.target_combo.currentData()) == (new, expected)
        assert dialog.original_view.toPlainText() == "Document draft"
    finally:
        dialog.close()
        dialog.deleteLater()
        app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
