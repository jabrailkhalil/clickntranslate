"""Check actual Qt signals on rejected profile edits, with no external input."""
import sys
from unittest import mock

import pytest

import main
from test_desktop_ux import app, window


@pytest.fixture
def failed_save(window, monkeypatch):
    errors = mock.Mock()
    monkeypatch.setattr(sys, "excepthook", errors)
    with (mock.patch.object(window._copy_notice, "show_message") as feedback,
          mock.patch.object(window, "save_config", side_effect=PermissionError("read-only"))):
        yield feedback
    errors.assert_not_called()
    feedback.assert_called_once()
    assert feedback.call_args.kwargs["success"] is False


@pytest.mark.parametrize("surface", ["inline", "editor"])
@pytest.mark.parametrize("mode", ["selection", "ocr"])
@pytest.mark.parametrize("edit", ["source", "target", "swap"])
def test_failed_language_edit_preserves_both_selectors_and_does_not_prepare_ocr(
        window, app, failed_save, monkeypatch, surface, mode, edit):
    source_key, target_key = main.HOTKEY_LANGUAGE_CONFIG_KEYS[mode]
    window.config.update({source_key: "ja", target_key: "en", "hotkey_language_editor_mode": mode})
    pairs = [("en", "ja"), ("ja", "en"), ("ja", "de")]
    monkeypatch.setattr(window, "_available_hotkey_translation_pairs", lambda mode: pairs)
    window._refresh_hotkey_language_controls()
    dialog = None
    if surface == "inline":
        source, target = window.hotkey_source_combo, window.hotkey_target_combo
        swap = window.hotkey_language_swap
    else:
        window.show_hotkey_language_dialog(mode=mode)
        dialog = window._hotkey_language_dialog
        source, target, swap = dialog.source_combo, dialog.target_combo, dialog.swap_button
    try:
        with mock.patch("ocr_readiness.selected") as selected:
            if edit == "swap":
                swap.click()
            elif edit == "source":
                source.setCurrentIndex(source.findData("en"))
            else:
                target.setCurrentIndex(target.findData("de"))
            app.processEvents()
            selected.assert_not_called()
        assert (window.config[source_key], window.config[target_key]) == ("ja", "en")
        assert (source.currentData(), target.currentData()) == ("ja", "en")
        assert (window.hotkey_source_combo.currentData(), window.hotkey_target_combo.currentData()) == ("ja", "en")
        assert swap.isEnabled()
    finally:
        if dialog is not None:
            dialog.close()


@pytest.mark.parametrize("initial,requested,expected", [
    ("hotkey", "automatic", "hotkey"),
    ("button", "automatic", "button"),
    ("hotkey", "button", "hotkey"),
    ("automatic", "button", "button"),
    ("automatic", "hotkey", "hotkey"),
    ("button", "hotkey", "hotkey"),
])
def test_refused_selection_trigger_change_can_still_turn_off_the_watcher(
        window, app, monkeypatch, failed_save, initial, requested, expected):
    from selection_options import SelectionTriggerControl

    window.config.update(selection_quick_translate_enabled=initial != "hotkey",
                         selection_quick_translate_mode="automatic" if initial == "automatic" else "button")
    monkeypatch.setattr(window, "ensure_mac_accessibility_for_selection", lambda: True)
    sync = mock.Mock()
    monkeypatch.setattr(window, "_sync_selection_quick_translate", sync)
    trigger = SelectionTriggerControl(window, window)
    trigger.combo.setCurrentIndex(trigger.combo.findData(requested))
    assert trigger.combo.currentData() == expected
    assert window.config["selection_quick_translate_enabled"] is (expected != "hotkey")
    assert window.config["selection_quick_translate_mode"] == ("automatic" if expected == "automatic" else "button")
    assert sync.called is (initial != expected)


def test_empty_trigger_does_not_enable_a_background_listener(window, monkeypatch):
    from selection_options import SelectionTriggerControl

    check, sync = mock.Mock(return_value=True), mock.Mock()
    monkeypatch.setattr(window, "ensure_mac_accessibility_for_selection", check)
    monkeypatch.setattr(window, "_sync_selection_quick_translate", sync)
    trigger = SelectionTriggerControl(window, window)
    trigger.combo.setCurrentIndex(-1)
    assert window.config["selection_quick_translate_enabled"] is False
    assert trigger.combo.currentData() == "hotkey"
    check.assert_not_called()
    sync.assert_not_called()


def test_refused_game_pair_change_restores_selection_and_does_not_prepare_ocr(window, app, failed_save):
    window.config.update(game_translate_source_language="ja", game_translate_target_language="en")
    with (mock.patch("ocr.installed_ocr_language_codes", return_value=["ja", "en"]),
          mock.patch("ocr_readiness.selected") as selected):
        window.show_settings()
        settings = window.settings_window
        settings._populate_game_language_controls()
        settings.game_swap_button.click()
        selected.assert_not_called()
        assert (settings.game_source_combo.currentData(), settings.game_target_combo.currentData()) == ("ja", "en")
        assert window.config["game_translate_source_language"] == "ja"
        assert window.config["game_translate_target_language"] == "en"
