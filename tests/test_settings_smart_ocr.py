"""Smart OCR follows a durable, explicit choice in the desktop profile."""
import json
from unittest import mock

import pytest
from PyQt5 import QtCore, QtWidgets
from PyQt5.QtTest import QTest

import keyboard_navigation
import main
import portable_paths
import settings_window
import smart_ocr_config
from settings_categories import SMART_OCR_TEXT
from settings_sections import PAGE_OCR
from styled_dialogs import tooltip_text
from test_desktop_ux import app
from test_settings_reset_runtime import ResetMessages
from ui_operations import consume_steps


KEY = 'smart_ocr_enabled'


@pytest.mark.parametrize('bad', (None, 0, 1, 'true', 'false', [], {}))
def test_smart_ocr_requires_an_explicit_boolean(bad):
    profile = dict(main.fresh_config(), smart_ocr_enabled=bad, ocr_join_paragraphs=False)
    repaired, changed = main.merge_config_defaults(profile)
    assert repaired[KEY] is False and KEY in changed
    assert repaired['ocr_join_paragraphs'] is False
    assert KEY not in main.merge_config_defaults(repaired)[1]
    payload = settings_window.settings_export_payload(profile)
    imported = settings_window.validated_import_settings(payload, main.DEFAULT_CONFIG)
    assert KEY not in imported and imported['ocr_join_paragraphs'] is False


@pytest.fixture
def profile(app, tmp_path, monkeypatch):
    monkeypatch.setattr(portable_paths, 'portable_base_dir', lambda: str(tmp_path))
    monkeypatch.setattr(main, 'LAYOUT_EDITOR_MODE', True)
    monkeypatch.setattr(settings_window.SettingsWindow, '_ready_engine_inventory',
                        lambda self, refresh=False: ({'RapidOCR', 'Tesseract'}, {'google'}))
    path = tmp_path / 'data' / 'config.json'
    path.parent.mkdir(exist_ok=True)
    previous = dict(main.fresh_config(), ocr_engine='Tesseract', ocr_join_paragraphs=False)
    previous.pop(KEY)
    path.write_text(json.dumps(previous), encoding='utf-8')
    owner = main.DarkThemeApp(background_services=False)
    try:
        owner.show()
        owner.show_settings()
        owner.settings_window._set_settings_page(PAGE_OCR)
        app.processEvents()
        yield owner, owner.settings_window, path
    finally:
        owner.force_quit = True
        owner.close()
        owner.deleteLater()
        app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        app.processEvents()


def test_smart_ocr_toggle_persists_and_survives_live_language_changes(profile, app):
    owner, settings, path = profile
    check = settings.smart_ocr_checkbox
    assert not check.isChecked() and not smart_ocr_config.enabled(standalone=True)
    assert json.loads(path.read_text(encoding='utf-8'))[KEY] is False
    view = owner._ui_scale_controller
    QTest.mouseClick(view.view.viewport(), QtCore.Qt.LeftButton, pos=view.map_widget_to_view(check))
    app.processEvents()
    assert check.isChecked() and smart_ocr_config.enabled()
    saved = json.loads(path.read_text(encoding='utf-8'))
    assert saved[KEY] is True and saved['ocr_join_paragraphs'] is False
    assert saved['ocr_engine'] == 'Tesseract'
    smart_ocr_config.set_preference(False)
    owner.load_config()
    assert owner.config[KEY] is True and smart_ocr_config.enabled()
    assert set(SMART_OCR_TEXT) == set(main.INTERFACE_LANGUAGE_BY_CODE)
    with mock.patch.object(smart_ocr_config, 'set_preference') as changed:
        for language, (label, hint) in SMART_OCR_TEXT.items():
            owner.set_interface_language(language)
            app.processEvents()
            assert settings.settings_pages.currentIndex() == PAGE_OCR
            assert settings.smart_ocr_checkbox is check and check.isChecked()
            assert check.text() == label and check.isVisible()
            assert check.accessibleDescription() == hint and check.toolTip() == tooltip_text(hint)
            assert all(name in hint for name in ('RapidOCR', 'Tesseract', 'Windows'))
        changed.assert_not_called()
    check.setFocus(QtCore.Qt.TabFocusReason)
    QTest.keyClick(check, QtCore.Qt.Key_Space)
    assert not check.isChecked() and not smart_ocr_config.enabled()
    assert json.loads(path.read_text(encoding='utf-8'))[KEY] is False


def test_smart_ocr_failed_save_keeps_checkbox_and_runtime_in_sync(profile):
    owner, settings, path = profile
    check = settings.smart_ocr_checkbox
    for before in (False, True):
        check.setChecked(before)
        saved = path.read_bytes()
        with (mock.patch.object(main, 'write_json', side_effect=PermissionError('locked')),
              mock.patch.object(owner._copy_notice, 'show_message') as notice,
              mock.patch.object(smart_ocr_config, 'set_preference') as changed):
            check.click()
            notice.assert_called_once()
            changed.assert_not_called()
        assert check.isChecked() is owner.config[KEY] is smart_ocr_config.enabled() is before
        assert path.read_bytes() == saved


@pytest.mark.parametrize('language', ('ru', 'ar'))
def test_tab_cue_leaves_ocr_labels_and_indicators_clear(profile, app, language):
    owner, settings, _ = profile
    owner.set_interface_language(language)
    app.processEvents()
    root = owner.ui_root
    stops = keyboard_navigation.tab_stops(root)
    for check in (settings.ocr_join_paragraphs_checkbox, settings.smart_ocr_checkbox):
        previous = stops[stops.index(check) - 1]
        keyboard_navigation.focus_control(previous)
        QTest.keyClick(previous, QtCore.Qt.Key_Tab)
        app.processEvents()
        assert root.focusWidget() is check
        ring = root._keyboard_focus_ring
        assert ring.isVisible()
        option = QtWidgets.QStyleOptionButton()
        check.initStyleOption(option)
        style = check.style()
        caption = style.subElementRect(style.SE_CheckBoxContents, option, check)
        indicator = style.subElementRect(style.SE_CheckBoxIndicator, option, check)
        origin = check.mapTo(root, QtCore.QPoint())
        bounds = QtCore.QRect(ring.mapTo(root, QtCore.QPoint()), ring.size())
        assert bounds.contains(caption.translated(origin).adjusted(-2, 0, 2, 0))
        assert not bounds.intersects(indicator.translated(origin))
        view = owner._ui_scale_controller
        QTest.mouseClick(view.view.viewport(), QtCore.Qt.LeftButton, pos=view.map_widget_to_view(check))
        app.processEvents()
        assert not ring.isVisible()


def test_smart_ocr_import_and_reset_update_the_rebuilt_control(profile, monkeypatch):
    owner, settings, path = profile
    monkeypatch.setattr(owner, 'set_autostart', lambda enabled: enabled)
    monkeypatch.setattr(owner, 'restart_all_hotkey_listeners', mock.Mock())
    monkeypatch.setattr(settings_window, 'QMessageBox', ResetMessages)
    monkeypatch.setattr(ResetMessages, 'count', 0)
    payload = settings_window.settings_export_payload(dict(owner.config, smart_ocr_enabled=True))
    result = consume_steps(settings._import_settings_steps(path, 'en', payload))
    assert result[0] == path
    assert settings.smart_ocr_checkbox.isChecked() and smart_ocr_config.enabled()
    assert json.loads(path.read_text(encoding='utf-8'))[KEY] is True
    settings.reset_settings()
    assert not settings.smart_ocr_checkbox.isChecked() and not smart_ocr_config.enabled()
    assert json.loads(path.read_text(encoding='utf-8'))[KEY] is False
