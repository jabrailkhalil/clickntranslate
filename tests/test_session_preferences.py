"""In-memory choices must stay usable if the portable drive is read-only."""
import json
import sys
from contextlib import contextmanager
from unittest import mock

import pytest
from PyQt5 import QtCore

import main
from test_settings_profile_recovery import app, temporary_profile, write_profile


@contextmanager
def failed_save(window):
    with (mock.patch.object(main, "write_json", side_effect=PermissionError("read only")) as write,
          mock.patch.object(sys, "excepthook") as errors,
          mock.patch.object(window._copy_notice, "show_message") as feedback):
        yield
    errors.assert_not_called()
    feedback.assert_called_once()
    write.assert_called_once()
    assert feedback.call_args.kwargs["success"] is False


@pytest.mark.parametrize("operation", ["locale", "source", "result", "scale"])
def test_visible_controls_match_the_change_and_retry_it_on_close(
        temporary_profile, app, operation):
    path, launch = temporary_profile
    write_profile(path, dict(main.fresh_config("en"), main_translation_source_language="ja",
                             main_translation_target_language="en"))
    window = launch()
    window.text_input.setPlainText("Unsaved draft")
    before = path.read_bytes()
    if operation == "locale":
        with failed_save(window):
            window.set_interface_language("ar")
        assert window.layoutDirection() == QtCore.Qt.RightToLeft
        assert window.source_lang.currentText() == main.language_display_name("ja", "ar")
        expected = {"interface_language": "ar", "main_translation_source_language": "ja",
                    "main_translation_target_language": "en"}
    elif operation == "source":
        with failed_save(window):
            window.source_lang.setCurrentText(main.language_display_name("en", "en"))
        assert window.target_lang.currentText() == main.language_display_name("ja", "en")
        expected = {"main_translation_source_language": "en", "main_translation_target_language": "ja"}
    elif operation == "result":
        with (mock.patch.object(window, "_refresh_selection_pair_hint") as refresh,
              failed_save(window)):
            window._remember_translation_result_pair("en", "de", "selection")
        refresh.assert_called_once()
        expected = {"selection_translate_source_language": "en", "selection_translate_target_language": "de"}
    else:
        with (mock.patch("window_appearance.refresh_window_appearance") as refresh,
              failed_save(window)):
            window.set_ui_scale_percent(125)
        refresh.assert_called_once_with(percent=125)
        assert window._ui_scale_controller.requested_percent == 125
        expected = {"ui_scale_percent": 125}
    assert window.text_input.toPlainText() == "Unsaved draft"
    assert path.read_bytes() == before
    for key, value in expected.items():
        assert window.config[key] == value
    window.force_quit = True
    window.close()
    stored = json.loads(path.read_text(encoding="utf-8"))
    for key, value in expected.items():
        assert stored[key] == value


@pytest.mark.parametrize("starting", [True, False])
def test_guide_can_start_or_stop_on_a_read_only_profile(temporary_profile, starting):
    path, launch = temporary_profile
    write_profile(path, dict(main.fresh_config("en"), first_run_guide_pending=not starting,
                             first_run_guide_completed=starting))
    owner = launch()
    owner._maybe_start_first_run_guide = mock.Mock()
    owner._guide_active = not starting
    owner._guide_waiting_action = "language"
    owner._guide_step_timer.start(60000)
    with mock.patch.object(owner, "show_window_from_tray") as show, failed_save(owner):
        if starting:
            owner.start_first_run_guide()
            show.assert_called_once_with(force_show=True)
        else:
            owner.skip_first_run_guide()
            show.assert_not_called()
    assert not owner._guide_active
    assert not owner._guide_step_timer.isActive()
    assert owner._guide_waiting_action is None
    assert owner.config["first_run_guide_completed"] is not starting
    assert owner.config["first_run_guide_pending"] is starting


def test_delayed_guide_request_cannot_wake_a_closed_window(temporary_profile):
    path, launch = temporary_profile
    write_profile(path, dict(main.fresh_config("en"), first_run_guide_completed=True))
    owner = launch()
    owner.force_quit = True
    owner.close()
    owner._maybe_start_first_run_guide = mock.Mock()
    with (mock.patch.object(owner, "show_window_from_tray") as show,
          mock.patch.object(owner, "show_main_screen") as rebuild,
          mock.patch.object(owner, "save_config") as save):
        owner.start_first_run_guide()
    show.assert_not_called()
    rebuild.assert_not_called()
    save.assert_not_called()


def test_skipping_an_update_can_close_the_prompt_even_if_saving_fails(temporary_profile):
    path, launch = temporary_profile
    write_profile(path, main.fresh_config("en"))
    owner = launch()
    with (mock.patch.object(owner, "show_window_from_tray"),
          mock.patch.object(owner, "_settings_for_update", return_value=mock.Mock()),
          mock.patch.object(main.QApplication, "activeModalWidget", return_value=None),
          mock.patch("update_dialog.result"), mock.patch("update_dialog.dialog_for") as page):
        owner._on_launch_update_found("99.9.9")
        skip = page.return_value.set_skip.call_args.args[0]
        with failed_save(owner):
            skip()
        page.return_value.reject.assert_called_once()
        assert owner.config["skipped_update_version"] == "99.9.9"
