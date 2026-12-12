"""A failed write may not silently change the active engine or a later save."""
import sys
from unittest import mock

import pytest

import main
from test_desktop_ux import app, window


@pytest.fixture
def controls(window, app, monkeypatch):
    import settings_window

    window.config.update(ocr_engine="Tesseract", translator_engine="google", dim_screen_during_ocr=True)
    monkeypatch.setattr(settings_window.SettingsWindow, "_ready_engine_inventory",
                        lambda self, refresh=False: ({"Tesseract", "RapidOCR"}, {"google", "lingva"}))
    window.show_settings()
    errors = mock.Mock()
    monkeypatch.setattr(sys, "excepthook", errors)
    window._complete_guide_setting = mock.Mock()
    window._complete_guide_step = mock.Mock()
    with (mock.patch.object(window._copy_notice, "show_message") as feedback,
          mock.patch.object(window, "save_config", side_effect=PermissionError("read-only")) as write):
        yield window.settings_window
    errors.assert_not_called()
    feedback.assert_called_once()
    assert feedback.call_args.kwargs["success"] is False
    write.assert_called_once()
    window._complete_guide_setting.assert_not_called()
    window._complete_guide_step.assert_not_called()


@pytest.mark.parametrize("name,key", [
    ("copy_history", "copy_history"), ("history", "history"),
    ("button_tooltips", "button_tooltips_enabled"), ("copy_translated", "copy_translated_text"),
    ("replace_select_all", "replace_selection_select_all"), ("copy_notification", "notifications"),
    ("freeze_screen", "freeze_screen_on_ocr"), ("keep_visible", "keep_visible_on_ocr"),
    ("game_pause_inactive", "game_pause_when_inactive"), ("game_manual_output", "game_manual_output"),
    ("game_toolbar", "game_show_toolbar"), ("game_remember_template", "game_remember_template"),
    ("start_minimized", "start_minimized"), ("dim_screen_during_ocr", "dim_screen_during_ocr"),
    ("update_check_on_launch", "update_check_on_launch"), ("restore_clipboard", "restore_clipboard_after_selection"),
    ("close_result_on_outside_click", "close_result_window_on_outside_click"),
    ("ocr_join_paragraphs", "ocr_join_paragraphs")])
def test_refused_checkbox_uses_only_the_previous_value_and_side_effects(window, app, controls, name, key):
    checkbox = getattr(controls, name + "_checkbox")
    before = window.config[key]
    original_tooltips = app.property("buttonTooltipsEnabled")
    original_dimming = controls.ocr_dimming_options.isEnabled()
    with mock.patch.object(window, "_preview_copy_notification") as preview:
        if name == "replace_select_all" and main.platform_support.IS_LINUX:
            # Linux cannot replace another app's selected text. A user click
            # must be inert, while an imported/programmatic change can still
            # emit toggled and must roll back on a failed write.
            assert not checkbox.isEnabled()
            checkbox.click()
            assert checkbox.isChecked() is before
            window.save_config.assert_not_called()
            checkbox.setChecked(not before)
        else:
            assert checkbox.isEnabled()
            checkbox.click()
        assert checkbox.isChecked() is before
        assert window.config[key] is before
        assert window.start_minimized is window.config["start_minimized"]
        assert controls.ocr_dimming_options.isEnabled() is original_dimming
        assert app.property("buttonTooltipsEnabled") == original_tooltips
        preview.assert_not_called()


@pytest.mark.parametrize("name,key", [
    ("game_interval_controls", "game_capture_interval_ms"),
    ("game_opacity_controls", "game_overlay_opacity"),
    ("ocr_dim_strength_control", "ocr_dim_strength"),
    ("translation_font_control", "translation_result_font_size")])
def test_refused_stepper_matches_previous_preview(window, app, controls, name, key):
    field = getattr(controls, name)
    before, saved = field.value(), window.config[key]
    preview = controls.translation_font_preview.styleSheet()
    with mock.patch.object(window, "_apply_translation_result_font_size") as apply:
        field.increase.click()
        assert field.value() == before
        assert window.config[key] == saved
        assert controls.translation_font_preview.styleSheet() == preview
        apply.assert_not_called()


def test_refused_result_window_toggle_preserves_all_other_modes(window, controls):
    before = controls.result_window_control.checked_modes()
    saved = window.config["result_window_hidden_modes"]
    controls.result_window_control.toggle_mode("selection")
    assert controls.result_window_control.checked_modes() == before
    assert window.config["result_window_hidden_modes"] == saved


def test_autostart_keeps_the_actual_os_state_after_a_failed_profile_write(window, controls):
    window.autostart = window.config["autostart"] = True
    controls.autostart_checkbox.setChecked(True)
    with mock.patch.object(window, "set_autostart", return_value=False) as apply:
        controls.autostart_checkbox.click()
    apply.assert_called_once_with(False)
    assert not controls.autostart_checkbox.isChecked()
    assert window.autostart is window.config["autostart"] is False


@pytest.mark.parametrize("kind", ["ocr", "translator"])
def test_refused_engine_choice_does_not_change_provider_or_start_a_model(window, controls, kind):
    combo = controls.ocr_engine_combo if kind == "ocr" else controls.translator_combo
    key = kind + "_engine"
    initial = combo.currentData()
    assert initial == window.config[key]
    with (mock.patch.object(controls, "_rapidocr_runtime_installed", return_value=True),
          mock.patch("ocr_readiness.selected") as selected,
          mock.patch("provider_settings.refresh_provider_routing") as route):
        replacement = "RapidOCR" if kind == "ocr" else "lingva"
        index = combo.findData(replacement)
        assert index >= 0
        combo.setCurrentIndex(index)
        assert window.config[key] == initial
        assert combo.currentData() == initial
        selected.assert_not_called()
        route.assert_not_called()
