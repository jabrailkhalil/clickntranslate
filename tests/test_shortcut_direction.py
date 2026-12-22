"""Reproduce the Japanese → English source switch from issue #16."""
import sys

import pytest
from PyQt5 import QtCore
from PyQt5.QtTest import QTest

import main
import ocr
from test_desktop_ux import app, window


def _show_pair(window, monkeypatch, source):
    monkeypatch.setattr("ocr_readiness.selected", lambda *_args, **_kwargs: None)
    window.config.update(
        ocr_engine="Windows", translator_engine="Google", hotkey_language_editor_mode="ocr",
        ocr_translate_source_language=source, ocr_translate_target_language="en",
        game_translate_source_language=source, game_translate_target_language="en",
    )
    window._refresh_hotkey_language_controls()


@pytest.mark.parametrize("entry", ["home", "editor", "dynamic"])
def test_choosing_the_target_as_source_keeps_the_old_source_as_destination(
        app, window, monkeypatch, entry):
    monkeypatch.setattr(ocr, "installed_ocr_language_codes", lambda **kwargs: ["ja", "en", "de", "ru"])
    _show_pair(window, monkeypatch, "ja")
    if entry == "editor":
        window.show_hotkey_language_dialog(mode="ocr")
        dialog = window._hotkey_language_dialog
        source, target = dialog.source_combo, dialog.target_combo
    elif entry == "dynamic":
        window.show_settings()
        settings = window.settings_window
        settings._set_settings_page(main.PAGE_DYNAMIC)
        settings._verify_game_language_controls()
        source, target = settings.game_source_combo, settings.game_target_combo
    else:
        source, target = window.hotkey_source_combo, window.hotkey_target_combo
    app.processEvents()
    assert (source.currentData(), target.currentData()) == ("ja", "en")
    keys = main.HOTKEY_LANGUAGE_CONFIG_KEYS["game" if entry == "dynamic" else "ocr"]
    for selected, expected in (("en", "ja"), ("de", "ja"), ("ja", "de")):
        source.setCurrentIndex(source.findData(selected))
        app.processEvents()
        assert (source.currentData(), target.currentData()) == (selected, expected)
        assert tuple(window.config[key] for key in keys) == (selected, expected)
    if entry == "editor":
        dialog.close()


@pytest.mark.skipif(sys.platform != "win32", reason="Uses the installed Windows OCR inventory")
@pytest.mark.parametrize("original_source", ["ja", "ar"])
def test_switch_source_with_registered_windows_recognizers(app, window, monkeypatch, original_source):
    # A Russian source would not catch the regression: Russian is the default
    # destination when English is selected, even without swapping the pair.
    tags = {tag.split("-")[0].lower() for tag in ocr._get_available_windows_ocr_language_tags()}
    if not {"en", original_source}.issubset(tags):
        pytest.skip(f"Requires Windows OCR packs for {original_source} and en")
    _show_pair(window, monkeypatch, original_source)
    source, target = window.hotkey_source_combo, window.hotkey_target_combo
    assert (source.currentData(), target.currentData()) == (original_source, "en")
    source.showPopup()
    app.processEvents()
    assert source.view().window().isVisible()
    row = source.model().index(source.findData("en"), source.modelColumn())
    assert row.isValid()
    source.view().setCurrentIndex(row)
    QTest.keyClick(source.view(), QtCore.Qt.Key_Return)
    app.processEvents()
    assert not source.view().window().isVisible()
    assert (source.currentData(), target.currentData()) == ("en", original_source)
    assert ocr._configured_ocr_translate_pair(window.config) == ("en", original_source)
