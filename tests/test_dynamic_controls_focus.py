"""Owning the output toolbar is not evidence that the game is still active."""
from types import SimpleNamespace
from unittest import mock

import pytest
from PyQt5 import QtCore, QtGui, QtWidgets

import dynamic_workspace as workspace
import game_mode
import macos_desktop
from dynamic_templates import TemplateStore
from test_desktop_ux import app
from test_dynamic_session_boundaries import live_overlays, start_ocr


@pytest.fixture(params=["win", "mac"])
def panel(app, live_overlays, request, monkeypatch, tmp_path):
    source = QtCore.QRect(8, 8, 180, 64)
    overlay = workspace.PairedTranslationOverlay(source, 'en', 'ru', 43, output_region=source)
    overlay._timer.stop()
    overlay.config["game_pause_when_inactive"] = True
    monkeypatch.setattr(workspace, 'TemplateStore', lambda: TemplateStore(tmp_path / 'templates.json'))
    controls = workspace.OutputControls([overlay])
    control_active = mock.Mock(return_value=True)
    monkeypatch.setattr(controls, 'isActiveWindow', control_active)
    on_mac = request.param == "mac"
    monkeypatch.setattr(game_mode.platform_support, 'IS_MAC', on_mac)
    monkeypatch.setattr(game_mode.platform_support, 'IS_WINDOWS', not on_mac)
    target = SimpleNamespace(visible=True, foreground=99)
    monkeypatch.setattr(game_mode, '_foreground_window', lambda: target.foreground)
    monkeypatch.setattr(game_mode, '_window_is_minimized', lambda _: not target.visible)
    monkeypatch.setattr(macos_desktop, 'window_application_is_active',
                        lambda handle: target.visible and target.foreground == handle)
    grab = mock.Mock(return_value=QtGui.QPixmap())
    monkeypatch.setattr(overlay, '_grab_region', grab)
    monkeypatch.setattr(game_mode, '_start_macos_capture', grab)
    yield SimpleNamespace(owner=overlay, controls=controls, target=target, grab=grab, active=control_active)
    overlay.close()
    app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


@pytest.mark.parametrize("minimized", [False, True])
def test_focusing_toolbar_cannot_capture_another_application(panel, minimized):
    panel.target.visible = not minimized
    panel.owner._scan_once()
    panel.grab.assert_not_called()
    panel.owner.config["game_pause_when_inactive"] = False
    panel.owner._scan_once()
    panel.grab.assert_called_once()


def test_toolbar_can_edit_the_style_without_resuming_a_suspended_target(panel):
    panel.active.return_value = False
    panel.owner._scan_once()
    assert panel.owner._target_suspended
    panel.active.return_value = True
    panel.controls.font_size.setValue(27)
    panel.controls.opacity.setValue(71)
    assert panel.owner.output_style['font_size'] == 27
    assert panel.owner.output_style['opacity'] == 71
    panel.owner._scan_once()
    panel.grab.assert_not_called()
    panel.active.return_value = False
    panel.target.foreground = panel.owner.target_window
    panel.owner._scan_once()
    panel.grab.assert_called_once()


def test_focus_loss_during_recognition_does_not_forward_source_to_a_translator(panel):
    panel.target.foreground = panel.owner.target_window
    panel.owner._start_translation = mock.Mock()
    worker = start_ocr(panel.owner, False)
    panel.target.foreground = 99
    worker.result_ready.emit("Foreign frame")
    worker.finished.emit()
    panel.owner._start_translation.assert_not_called()
    assert not panel.owner._last_source_text


@pytest.mark.parametrize("auto_pause", [False, True])
def test_resume_respects_the_user_auto_pause_setting(panel, auto_pause):
    panel.owner.config["game_pause_when_inactive"] = auto_pause
    panel.controls.pause_button.click()
    assert panel.owner.paused
    panel.owner._scan_once()
    panel.grab.assert_not_called()
    panel.controls.pause_button.click()
    assert not panel.owner.paused
    panel.owner._scan_once()
    if auto_pause:
        panel.grab.assert_not_called()
        panel.active.return_value = False
        panel.target.foreground = panel.owner.target_window
        panel.owner._scan_once()
    panel.grab.assert_called_once()


@pytest.fixture
def editing(panel, monkeypatch):
    owner, controls, target = panel.owner, panel.controls, panel.target
    target.rect = QtCore.QRect(0, 0, 310, 260)
    target.covering = target.foreground = owner.target_window
    owner._bound_window_rect = QtCore.QRect(target.rect)
    owner._bound_offset = owner.region.topLeft()
    monkeypatch.setattr(game_mode, '_window_rect', lambda _: QtCore.QRect(target.rect))
    monkeypatch.setattr(game_mode, '_window_at_point', lambda _: target.covering)
    monkeypatch.setattr(macos_desktop, 'window_number_at_point',
                        lambda *_: target.covering if target.visible else 0)
    monkeypatch.setattr(QtWidgets.QApplication, 'applicationState', lambda: QtCore.Qt.ApplicationActive)
    owner._consume_ocr_result("Original", "Caption")
    owner._output_frame = QtGui.QImage(180, 64, QtGui.QImage.Format_RGB32)
    owner._output_frame.fill(QtCore.Qt.black)
    controls.gear.click()
    target.foreground = int(controls.winId())
    return panel


@pytest.mark.parametrize("action", [
    "closed", "left", "moved", "covered", "minimized", "unknown", "failure", "other_output", "hidden",
])
def test_only_the_edited_caption_can_be_previewed_and_only_over_the_same_target(
        editing, monkeypatch, action):
    owner, controls, target = editing.owner, editing.controls, editing.target
    owner._scan_once()
    assert owner._target_suspended and not owner.card.isHidden()
    assert owner._output_frame.isNull() and owner._source_frame.isNull()
    assert not owner._last_source_text and not owner.original_label.text()
    controls.font_size.setValue(28)
    owner._scan_once()
    assert not owner.card.isHidden() and owner.translation_label.text() == "Caption"
    if action == "closed":
        controls.gear.click()
    elif action == "left":
        editing.active.return_value = False
    elif action == "moved":
        target.rect.translate(20, 10)
    elif action == "covered":
        target.covering = 87
    elif action == "minimized":
        target.visible = False
    elif action == "unknown":
        target.covering = 0
    elif action == "other_output":
        controls.overlay = SimpleNamespace(output_style=dict(owner.output_style))
    elif action == "hidden":
        controls.set_toolbar_visible(False)
    else:
        monkeypatch.setattr(game_mode, '_window_rect', mock.Mock(side_effect=RuntimeError('gone')))
    owner._scan_once()
    controls.overlay = owner
    editing.grab.assert_not_called()
    assert owner.card.isHidden()
    assert not owner.original_label.text() and not owner.translation_label.text()


@pytest.mark.parametrize("auto_pause", [False, True])
def test_minimizing_during_a_manual_pause_respects_the_auto_pause_setting(editing, auto_pause):
    owner, controls, target = editing.owner, editing.controls, editing.target
    owner.config['game_pause_when_inactive'] = auto_pause
    target.foreground = owner.target_window
    controls.pause_button.click()
    owner._scan_once()
    assert owner.paused and not owner.card.isHidden()
    target.foreground = 99
    target.visible = False
    editing.active.return_value = False
    owner._scan_once()
    assert owner.card.isHidden() is auto_pause
    assert owner._output_frame.isNull() is auto_pause
    controls.pause_button.click()
    owner._scan_once()
    assert editing.grab.call_count == int(not auto_pause)


def test_return_to_target_ends_preview_before_a_new_capture(editing):
    owner = editing.owner
    owner._scan_once()
    assert owner._target_suspended and not owner.card.isHidden()
    editing.active.return_value = False
    editing.target.foreground = owner.target_window
    owner._scan_once()
    editing.grab.assert_called_once()
    assert not owner._target_suspended and owner.card.isHidden()
    assert not owner.translation_label.text()


def test_unbound_desktop_remains_available_with_the_toolbar_focused(panel):
    panel.owner.target_window = 0
    panel.owner._scan_once()
    panel.grab.assert_called_once()
