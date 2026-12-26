"""A session owns its direction and its provider even during local recovery."""
import json
from unittest import mock

import pytest

import main
import translation_availability as availability
from test_document_session_recovery import document, open_session


@pytest.mark.parametrize("change", ["edit", "replace", "target", "close", "reject"])
def test_document_translation_waiting_on_provider_choice_cannot_start_late(document, change):
    document._populate_provider_combo("hymt")
    document._refresh_document_provider_languages()
    document.source_combo.setCurrentIndex(document.source_combo.findData("en"))
    document.target_combo.setCurrentIndex(document.target_combo.findData("ja"))

    def prompt(*_args):
        if change == "edit":
            document.original_view.setPlainText("New text")
        elif change == "replace":
            document.load_plain_text("New text")
        elif change == "target":
            document.target_combo.setCurrentIndex(document.target_combo.findData("de"))
        else:
            getattr(document, change)()
        return "lingva"

    with (mock.patch.object(main.threading, "Thread") as worker,
          mock.patch.object(availability, "offer_provider_recovery", side_effect=prompt) as choose):
        document.translate_file()
    choose.assert_called_once()
    worker.assert_not_called()
    assert not document.translation_running
    assert document._provider_engine() == "hymt"
    assert document.original_view.toPlainText() == ("New text" if change in {"edit", "replace"}
                                                    else "Existing draft")


@pytest.mark.parametrize("key,stored,expected", [
    ("provider_engine", "  Hy-MT  ", "hymt"),
    ("provider_engine", "DeepL API", "deepl"),
    ("provider_engine", "Claude", "anthropic"),
    ("provider", "Argos", "argos"),
    ("provider", "Hy-MT", "hymt"),
])
def test_reopened_document_uses_the_saved_provider_even_with_legacy_labels(
        document, tmp_path, key, stored, expected):
    path = tmp_path / "session.json"
    path.write_text(json.dumps({"original_text": "My document", key: stored}), encoding="utf-8")
    open_session(document, path)
    assert document._provider_engine() == expected
    document.refresh_language("ar")
    assert document._provider_engine() == expected


def test_unknown_document_provider_never_routes_to_an_online_default(document, tmp_path):
    path = tmp_path / "future.json"
    path.write_text(json.dumps({"original_text": "Local draft", "provider_engine": "future-local"}))
    open_session(document, path)
    assert document._provider_engine() == "future-local"
    assert document.original_view.toPlainText() == "Local draft"
    assert not document.translate_file_button.isEnabled()
    assert document.current_status == main.doc_text(document.lang, "provider_unavailable_title")
    with mock.patch.object(main.threading, "Thread") as worker:
        document.translate_file()
        worker.assert_not_called()
    document.provider_combo.setCurrentIndex(document.provider_combo.findData("lingva"))
    assert document._provider_engine() == "lingva"
    assert document.translate_file_button.isEnabled()
    assert document.current_status == main.doc_text(document.lang, "session_loaded")


def test_provider_installed_while_the_editor_was_open_never_maps_to_a_default(document):
    with mock.patch.object(main.translater, "argos_installed_translation_pairs_fast",
                           return_value={("en", "ja")}):
        document._populate_provider_combo("google")
    assert document.provider_combo.findData("hymt") == -1
    with (mock.patch.object(main.translater, "hymt_installed", return_value=True),
          mock.patch.object(availability, "offer_provider_recovery", return_value="hymt") as choose):
        document.provider_combo.setCurrentIndex(document.provider_combo.findData("argos"))
        choose.assert_called_once()
        assert document.provider_combo.currentData() == document._provider_engine() == "hymt"
        with mock.patch.object(main.threading, "Thread") as worker:
            document.translate_file()
            worker.return_value.start.assert_called_once()
        assert document._document_result_settings["provider_engine"] == "hymt"


@pytest.mark.parametrize("change", ["text", "session"])
def test_provider_choice_cannot_overwrite_a_draft_changed_while_the_prompt_was_open(
        document, tmp_path, change):
    with mock.patch.object(main.translater, "hymt_installed", return_value=True):
        document._populate_provider_combo("google")
    previous = document._provider_engine()
    path = tmp_path / "session.json"
    path.write_text(json.dumps({"original_text": "New session", "provider_engine": "argos"}))

    def prompt(*_args):
        if change == "text":
            document.original_view.setPlainText("New text")
        else:
            open_session(document, path)
        return "lingva"

    with mock.patch.object(availability, "offer_provider_recovery", side_effect=prompt) as choose:
        document.provider_combo.setCurrentIndex(document.provider_combo.findData("hymt"))
    choose.assert_called_once()
    assert document._provider_engine() == (previous if change == "text" else "argos")
    assert document.original_view.toPlainText() == ("New text" if change == "text" else "New session")


@pytest.mark.parametrize("installed", [set(), {("en", "ru")}, {("ja", "ru"), ("en", "ja")}])
def test_missing_session_direction_never_silently_translates_to_a_different_language(
        document, tmp_path, installed, monkeypatch):
    path = tmp_path / "session.json"
    path.write_text(json.dumps({"original_text": "Private text", "provider_engine": "argos",
                                "source_language": "ja", "target_language": "en"}))
    monkeypatch.setattr(main.translater, "argos_installed_translation_pairs_fast", lambda: installed)
    open_session(document, path)
    for locale in ("en", "ar", "de", "ru"):
        document.refresh_language(locale)
        assert document._provider_engine() == "argos"
        assert document.source_combo.currentData() == "ja"
        assert document.target_combo.currentData() == "en"
        assert document.language_arrow.isEnabled() is (("en", "ja") in installed)
    with (mock.patch.object(availability, "offer_provider_recovery", return_value=None) as prompt,
          mock.patch.object(main.threading, "Thread") as worker):
        document.translate_file()
        worker.assert_not_called()
        prompt.assert_called_once()
    issue = prompt.call_args.args[1]
    assert (issue.engine, issue.source, issue.target) == ("argos", "ja", "en")
    with (mock.patch.object(availability, "offer_provider_recovery", return_value="lingva"),
          mock.patch.object(main.threading, "Thread") as worker):
        document.translate_file()
        worker.return_value.start.assert_called_once()
    assert document._document_result_settings == {
        "provider_engine": "lingva", "source_language": "ja", "target_language": "en"}
