"""Live RandR tests only for the disposable Xorg server in qa_x11_two_displays.sh."""
import os
from pathlib import Path
import subprocess

import pytest
from PyQt5 import sip
from PyQt5.QtTest import QTest

import main
from test_hotkey_language_picker import _open_language_search
from test_startup_monitors import main_window, other_monitor
from ui_scaling import widget_global_rect


def change_virtual_output(*args):
    env = os.environ
    # Never reconfigure a developer display, including when someone explicitly
    # selects this module in their own test checkout.
    if not (env.get("GITHUB_ACTIONS") == "true" and env.get("CNT_RUNNER_ENVIRONMENT") == "github-hosted"
            and env.get("DISPLAY") == ":97" and env.get("CNT_QA_XORG_PID", "").isdigit()):
        pytest.skip("Private Xorg fixture required")
    command = (Path("/proc") / env["CNT_QA_XORG_PID"] / "cmdline").read_bytes().decode().split("\0")
    if (command[:2] != ["/usr/lib/xorg/Xorg", ":97"] or "-auth" not in command
            or command[command.index("-auth") + 1] != env.get("XAUTHORITY")):
        pytest.fail("Private Xorg server did not match the test display")
    subprocess.run(["xrandr", "--output", "DUMMY1", *args], check=True, timeout=8)
    QTest.qWait(250)


@pytest.mark.parametrize("stage", ["tray", "visible", "home", "settings", "welcome"])
def test_remove_the_display_with_an_open_window(main_window, stage, tmp_path):
    app, window = main_window
    remote = other_monitor(app)
    assert app.primaryScreen().name() == "DUMMY0" and remote.name() == "DUMMY1"
    window.set_interface_language("ar" if stage == "settings" else "en")
    window.set_ui_scale_percent(125)
    owner = main.WelcomeDialog(window) if stage == "welcome" else window
    owner.show()
    QTest.qWait(80)
    owner.move(remote.availableGeometry().center() - owner.rect().center())
    QTest.qWait(100)
    assert owner.screen() == remote
    if stage == "tray":
        window.hide()
    combo = _open_language_search(window, stage) if stage in ("home", "settings") else None
    popup = combo.view().window() if combo is not None else None
    try:
        change_virtual_output("--off")
        assert len(app.screens()) == 1
        bounds = app.primaryScreen().availableGeometry()
        if stage == "welcome":
            assert owner.grab().save(str(tmp_path / "welcome-after-disconnect.png"))
            assert owner.isVisible() and bounds.contains(owner.frameGeometry())
            owner.close()
        if stage in ("tray", "welcome"):
            window.show()
        QTest.qWait(100)
        assert window.grab().save(str(tmp_path / "after-disconnect.png"))
        assert window.isVisible() and bounds.contains(window.frameGeometry())
        editor = getattr(window, "_hotkey_language_dialog", None)
        if editor is not None and not sip.isdeleted(editor) and editor.isVisible():
            assert bounds.contains(editor.frameGeometry())
        if popup is not None and not sip.isdeleted(popup) and popup.isVisible():
            assert bounds.contains(widget_global_rect(popup))
            assert combo._language_search.text() == "ja"
    finally:
        if combo is not None and not sip.isdeleted(combo):
            combo.hidePopup()
        if owner is not window and not sip.isdeleted(owner):
            owner.close()
            owner.deleteLater()
        change_virtual_output("--mode", "1280x960", "--pos", "1920x120")
    assert len(app.screens()) == 2
    assert window.screen() == app.primaryScreen()
    assert window.grab().save(str(tmp_path / "after-reconnect.png"))
