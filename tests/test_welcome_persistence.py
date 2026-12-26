"""First-run and announcement cards share one write, including the opt-out."""
import json
import sys
from unittest import mock

import pytest
from PyQt5 import QtCore, QtWidgets, sip
from PyQt5.QtTest import QTest

import main
from test_settings_profile_recovery import app, temporary_profile, write_profile


def _show(owner, mode):
    owner._maybe_start_first_run_guide = mock.Mock()
    if mode == "announcement":
        owner._maybe_show_startup_news()
        return owner._startup_news_dialog
    dialog = main.WelcomeDialog(owner)
    dialog.show()
    return dialog


def _dismiss(dialog, action):
    if action == "escape":
        QTest.keyClick(dialog, QtCore.Qt.Key_Escape)
    elif action == "system":
        dialog.close()
    elif action == "close":
        dialog.findChild(QtWidgets.QPushButton, "welcomeClose").click()
    elif action == "guide":
        dialog.guide_btn.click()
    else:
        dialog.skip_btn.click()


@pytest.mark.parametrize("mode", ["first", "announcement"])
@pytest.mark.parametrize("action", ["escape", "system", "close", "skip", "guide"])
def test_dismissed_card_does_not_open_again_on_next_launch(temporary_profile, app, mode, action):
    path, launch = temporary_profile
    write_profile(path, dict(main.fresh_config("en"), show_update_info=True,
                             last_seen_startup_news_id="", first_run_guide_completed=True))
    owner = launch()
    dialog = _show(owner, mode)
    app.processEvents()
    dialog.checkbox.setChecked(True)
    with mock.patch.object(main, "write_json", wraps=main.write_json) as write:
        _dismiss(dialog, action)
        write.assert_called_once()
    assert not dialog.isVisible()
    config = json.loads(path.read_text(encoding="utf-8"))
    assert config["show_update_info"] is False
    assert config["last_seen_startup_news_id"] == main.STARTUP_NEWS_ID
    assert config["last_seen_startup_news_version"] == main.APP_VERSION
    assert config["first_run_guide_pending"] is (action == "guide")
    assert config["first_run_guide_completed"] is (action != "guide")
    owner.close()
    reopened = launch()
    assert not reopened.config["show_update_info"]
    reopened._maybe_show_startup_news()
    assert reopened._startup_news_dialog is None


@pytest.mark.parametrize("mode", ["first", "announcement"])
def test_welcome_write_failure_still_dismisses_the_card_and_retries_on_close(
        temporary_profile, app, monkeypatch, mode):
    path, launch = temporary_profile
    write_profile(path, dict(main.fresh_config("en"), last_seen_startup_news_id=""))
    owner = launch()
    dialog = _show(owner, mode)
    app.processEvents()
    dialog.checkbox.setChecked(True)
    before = path.read_bytes()
    errors = mock.Mock()
    monkeypatch.setattr(sys, "excepthook", errors)
    with (mock.patch.object(main, "write_json", side_effect=PermissionError("read only")) as write,
          mock.patch.object(owner._copy_notice, "show_message") as feedback):
        _dismiss(dialog, "guide")
        errors.assert_not_called()
        feedback.assert_called_once()
        write.assert_called_once()
    assert not dialog.isVisible()
    assert path.read_bytes() == before
    assert owner._startup_news_dialog is None
    if mode == "announcement":
        app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        assert sip.isdeleted(dialog)
    owner._maybe_show_startup_news()
    assert owner._startup_news_dialog is None
    owner.force_quit = True
    owner.close()
    config = json.loads(path.read_text(encoding="utf-8"))
    assert config["show_update_info"] is False
    assert config["last_seen_startup_news_id"] == main.STARTUP_NEWS_ID
    assert config["first_run_guide_pending"] is True
    assert config["first_run_guide_completed"] is False


def test_skipping_an_announcement_cancels_an_earlier_pending_guide(temporary_profile, app):
    path, launch = temporary_profile
    write_profile(path, dict(main.fresh_config("en"), first_run_guide_pending=True,
                             first_run_guide_completed=False, last_seen_startup_news_id=""))
    owner = launch()
    dialog = _show(owner, "announcement")
    app.processEvents()
    dialog.skip_btn.click()
    config = json.loads(path.read_text(encoding="utf-8"))
    assert config["first_run_guide_pending"] is False
    assert config["first_run_guide_completed"] is True
