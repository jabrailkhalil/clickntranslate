"""Choosing a replacement provider is scoped to the draft that failed."""
from unittest import mock

import pytest
from PyQt5 import QtCore

import main
import translation_availability as availability
from test_settings_profile_recovery import app, temporary_profile, write_profile


@pytest.fixture
def editor(temporary_profile, monkeypatch):
    path, launch = temporary_profile
    write_profile(path, dict(main.fresh_config("en"), translator_engine="argos",
                             main_translation_source_language="en",
                             main_translation_target_language="ja"))
    window = launch()
    window.text_input.setPlainText("Original")
    monkeypatch.setattr(main.translater, "hymt_installed", lambda: False)
    monkeypatch.setattr(main.translater, "argos_installed_translation_pairs_fast", lambda: set())
    return window


def _recover(editor, stage, prompt, worker):
    with mock.patch.object(availability, "offer_provider_recovery", side_effect=prompt):
        if stage == "argos":
            editor._confirm_argos_package_install("EN→JA")
        elif stage == "preflight":
            editor._start_main_translation("Original", "en", "ja", "hymt")
        else:
            editor._start_main_translation("Original", "en", "ja", "argos")
            worker.return_value.start.assert_called_once()
            worker.reset_mock()
            issue = availability.MissingProvider("argos", "en", "ja", component="runtime")
            editor._on_main_provider_unavailable(editor._main_provider_request_id, issue)


@pytest.mark.parametrize("stage", ["argos", "preflight", "worker"])
@pytest.mark.parametrize("error", [False, PermissionError("drive unavailable")])
def test_refused_provider_switch_cannot_route_text_or_change_the_next_save(editor, stage, error):
    with (mock.patch.object(main.threading, "Thread") as worker,
          mock.patch.object(editor, "save_config", return_value=False,
                            side_effect=error or None) as save,
          mock.patch.object(editor._copy_notice, "show_message") as feedback,
          mock.patch.object(editor, "translate_input_text") as retry):
        _recover(editor, stage, lambda *_args, **_kwargs: "lingva", worker)
        retry.assert_not_called()
        worker.assert_not_called()
        save.assert_called_once()
        feedback.assert_called_once()
        assert editor.config["translator_engine"] == "argos"
        assert editor.text_input.toPlainText() == "Original"
    editor.save_config()
    assert main.get_cached_config()["translator_engine"] == "argos"


@pytest.mark.parametrize("stage", ["argos", "preflight", "worker"])
@pytest.mark.parametrize("change", ["text", "target", "quit"])
def test_draft_changes_during_provider_prompt_prevent_retry_and_provider_switch(editor, stage, change):
    def prompt(*_args, **_kwargs):
        if change == "text":
            editor.text_input.setPlainText("Not submitted")
        elif change == "target":
            editor.target_lang.setCurrentText("German")
        else:
            editor.force_quit = True
        return "lingva"

    with (mock.patch.object(main.threading, "Thread") as worker,
          mock.patch.object(editor, "translate_input_text") as retry):
        _recover(editor, stage, prompt, worker)
        retry.assert_not_called()
        worker.assert_not_called()
        assert not editor._main_translation_running
        assert editor.config["translator_engine"] == "argos"
        assert editor.text_input.toPlainText() == ("Not submitted" if change == "text" else "Original")


@pytest.mark.parametrize("change", ["text", "target", "provider"])
def test_runtime_failure_never_offers_to_send_a_replacement_draft(editor, change):
    with (mock.patch.object(main.threading, "Thread"),
          mock.patch.object(availability, "offer_provider_recovery", return_value="lingva") as prompt,
          mock.patch.object(editor, "translate_input_text") as retry):
        editor._start_main_translation("Original", "en", "ja", "argos")
        if change == "text":
            editor.text_input.setPlainText("New text typed while the worker was running")
        elif change == "target":
            editor.target_lang.setCurrentText("German")
        else:
            editor.config["translator_engine"] = "hymt"
        issue = availability.MissingProvider("argos", "en", "ja", component="runtime")
        editor._on_main_provider_unavailable(editor._main_provider_request_id, issue)
    prompt.assert_not_called()
    retry.assert_not_called()
    assert not editor._main_translation_running
    assert editor.config["translator_engine"] == ("hymt" if change == "provider" else "argos")
    assert editor.translate_button.isEnabled()


@pytest.mark.parametrize("stage", ["argos", "preflight", "worker"])
def test_unchanged_draft_can_use_a_deliberately_chosen_provider(editor, stage):
    with mock.patch.object(main.threading, "Thread") as worker:
        _recover(editor, stage, lambda *_args, **_kwargs: "lingva", worker)
        worker.return_value.start.assert_called_once()
    assert editor.config["translator_engine"] == "lingva"
    assert editor._main_active_engine == "lingva"
    assert editor._main_active_request == ("Original", "en", "ja")


@pytest.mark.parametrize("stage", ["preflight", "worker"])
@pytest.mark.parametrize("pane", ["source_edit", "text_edit"])
def test_result_provider_prompt_cannot_send_new_edits(editor, app, stage, pane):
    dialog = main.TranslationResultDialog(editor, "Earlier result", auto_copy=False, lang="en",
                                         source_text="Original", source_lang="en", target_lang="ja")
    issue = availability.MissingProvider("argos", "en", "ja", component="runtime")

    def prompt(*_args, **_kwargs):
        getattr(dialog, pane).setPlainText("New draft")
        return "lingva"

    try:
        with (mock.patch.object(main.threading, "Thread") as worker,
              mock.patch.object(availability, "offer_provider_recovery", side_effect=prompt) as choose):
            if stage == "preflight":
                dialog._start_retranslate()
            else:
                dialog._pending_request = ("Original", "en", "ja")
                dialog._retranslating = True
                dialog._on_provider_unavailable(dialog._request_id, issue)
            choose.assert_called_once()
            worker.assert_not_called()
        assert getattr(dialog, pane).toPlainText() == "New draft"
        assert dialog.source_edit.toPlainText() == ("New draft" if pane == "source_edit" else "Original")
        assert not dialog._retranslating
        assert not dialog._engine_override
    finally:
        dialog.close()
        dialog.deleteLater()
        app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
