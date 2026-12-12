"""Use a disposable profile and a fake desktop companion, never a real tray."""
import json
import sys
from unittest import mock

import pytest
from PyQt5 import QtCore

import main
from assistant_text import assistant_text
from test_desktop_assistant import companion
from test_settings_profile_recovery import app, temporary_profile, write_profile


@pytest.mark.parametrize("source", ["panel", "settings", "tray", "hotkeys"])
def test_failed_hide_stays_hidden_and_retries_on_close(
        temporary_profile, app, monkeypatch, source):
    path, launch = temporary_profile
    initial = dict(main.fresh_config("de"), desktop_assistant_enabled=True,
                   main_assistant_visible=True)
    write_profile(path, initial)
    owner = launch()
    owner.show_assistant_settings()
    if source == "hotkeys":
        owner.settings_window.show_hotkeys_screen()
        app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    page = owner.settings_window.settings_assistant_page
    errors = mock.Mock()
    monkeypatch.setattr(sys, "excepthook", errors)
    with (mock.patch("desktop_assistant.DesktopAssistant") as factory,
          mock.patch.object(owner, "_background_services", True),
          mock.patch.object(owner, "tray_icon", create=True),
          mock.patch.object(owner._copy_notice, "show_message") as feedback):
        owner.update_tray_menu()
        owner._sync_desktop_assistant()
        assert factory.call_count == 1
        with mock.patch.object(main, "write_json", side_effect=PermissionError("read-only")):
            if source == "settings":
                page.toggle.click()
            elif source == "panel":
                owner.dismiss_desktop_assistant_until_restart()
            else:
                owner._tray_assistant_action.trigger()
            errors.assert_not_called()
            factory.return_value.dispose.assert_called_once()
            assert owner._desktop_assistant is None
            assert owner.config["desktop_assistant_enabled"] is False
            assert owner.config["main_assistant_visible"] is True
            assert owner._tray_assistant_action.text() == assistant_text("de", "tray_show")
            if page is not None:
                assert not page.toggle.isChecked()
            # A theme refresh must not resurrect the hidden mascot.
            owner._sync_desktop_assistant()
            assert factory.call_count == 1
            feedback.assert_called_once()
            assert feedback.call_args.kwargs["success"] is False
            assert json.loads(path.read_text(encoding="utf-8"))["desktop_assistant_enabled"] is True
    owner.close()
    assert json.loads(path.read_text(encoding="utf-8"))["desktop_assistant_enabled"] is False
    reopened = launch()
    with (mock.patch("desktop_assistant.DesktopAssistant") as factory,
          mock.patch.object(reopened, "_background_services", True)):
        reopened._sync_desktop_assistant()
        factory.assert_not_called()


@pytest.mark.parametrize("control", [
    "toggle", "main_visible", "topmost", "reactions", "size", "opacity", "mode", "mascot", "actions"])
@pytest.mark.parametrize("failure", [False, PermissionError("drive removed")], ids=["refused", "io"])
def test_failed_preference_is_not_applied_or_saved_on_the_next_change(
        temporary_profile, app, monkeypatch, control, failure):
    path, launch = temporary_profile
    initial = dict(main.fresh_config("en"), main_assistant_visible=False)
    write_profile(path, initial)
    owner = launch()
    owner.show_assistant_settings()
    page = owner.settings_window.settings_assistant_page
    errors = mock.Mock()
    monkeypatch.setattr(sys, "excepthook", errors)
    save = mock.Mock(return_value=failure, side_effect=failure or None)
    with (mock.patch.object(owner, "save_config", save),
          mock.patch.object(owner._copy_notice, "show_message") as feedback,
          mock.patch.object(owner, "_sync_desktop_assistant") as sync):
        if control == "mode":
            page.mode_combo.setCurrentIndex(page.mode_combo.findData("portrait"))
            assert page.mode_combo.currentData() == "animated"
        elif control == "mascot":
            page.cycle_mascot(1)
        elif control == "actions":
            page.configure_menu()
            dialog = page._actions_dialog
            try:
                dialog.checkboxes["open"].click()
                assert dialog.checkboxes["open"].isChecked()
            finally:
                dialog.close()
        elif control in ("size", "opacity"):
            field = page.values[control]
            old = field.value()
            field.setValue(old - 1)
            assert field.value() == old
        else:
            button = getattr(page, control)
            old = button.isChecked()
            button.click()
            assert button.isChecked() == old
        errors.assert_not_called()
        sync.assert_not_called()
        feedback.assert_called_once()
        save.assert_called_once()
    owner.save_config()
    stored = json.loads(path.read_text(encoding="utf-8"))
    for key in initial:
        if key.startswith("desktop_assistant_") or key == "main_assistant_visible":
            assert stored[key] == initial[key]


def test_failed_position_write_keeps_location_for_this_session(companion):
    owner = companion.owner
    owner._copy_notice = mock.Mock()
    companion.anchor.move(companion.anchor.screen().availableGeometry().center())
    target = companion.anchor.pos()
    with mock.patch.object(owner, "save_config", side_effect=PermissionError("read-only")):
        companion.save_position()
    assert owner.config["desktop_assistant_position"]["space"] == "screen"
    assert (companion.anchor.pos() - target).manhattanLength() <= 2
    owner._copy_notice.show_message.assert_called_once()
