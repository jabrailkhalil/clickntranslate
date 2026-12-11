"""Shortcuts, settings and capture must translate in the same direction."""
from types import SimpleNamespace
from unittest import mock

import pytest
from PyQt5 import QtCore, QtGui, QtWidgets

import game_mode
import main
import ocr
from test_ocr_language_availability import DynamicHarness


@pytest.fixture
def capture(monkeypatch):
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    pixels = QtGui.QPixmap(160, 90)
    pixels.fill(QtCore.Qt.black)
    config = dict(interface_language='en', theme='Темная', translator_engine='Google',
                  ocr_engine='Tesseract', ocr_translate_source_language='ja',
                  ocr_translate_target_language='en', fullscreen_translate_from='ja',
                  fullscreen_translate_to='en', game_translate_source_language='ja',
                  game_translate_target_language='en')
    languages = ['de', 'en']
    directions = mock.Mock(return_value=set())
    writes = mock.Mock()
    monkeypatch.setattr(ocr, 'get_cached_ocr_config', lambda: config)
    monkeypatch.setattr(ocr, 'installed_ocr_language_codes', lambda **_: list(languages))
    monkeypatch.setattr(ocr, '_installed_argos_translation_pairs', directions)
    monkeypatch.setattr(ocr, '_write_ocr_config_updates', writes)
    monkeypatch.setattr(ocr, 'notify_current_activity', mock.Mock())
    monkeypatch.setattr(ocr, 'grab_screen_pixmap', lambda *args, **kwargs: pixels)
    monkeypatch.setattr(ocr.FullScreenTranslateOverlay, '_start_ocr', mock.Mock())
    monkeypatch.setattr(ocr.FullScreenTranslateOverlay, 'show', lambda _: None)
    monkeypatch.setattr(game_mode, '_show_dynamic_window', lambda *args, **kwargs: None)
    overlays = []

    def open_controls(mode):
        if mode == 'settings':
            settings = DynamicHarness()
            settings.parent.config = config
            settings._populate_game_language_controls()
            return settings, settings.game_source_combo, settings.game_target_combo
        if mode == 'game':
            widget = game_mode.GameRegionSelector()
            overlays.append(widget)
            return widget, widget.source_combo, widget.target_combo
        with mock.patch.object(QtCore.QTimer, 'singleShot'):
            widget = (ocr.ScreenCaptureOverlay('translate', defer_show=True) if mode == 'ocr'
                      else ocr.FullScreenTranslateOverlay())
        overlays.append(widget)
        if mode == 'fullscreen' and widget.lang_combo.currentData():
            widget._restart_translation_from_controls()
        return widget, widget.lang_combo, widget.target_lang_combo

    yield SimpleNamespace(config=config, languages=languages, directions=directions,
                          writes=writes, open=open_controls)
    for widget in overlays:
        widget.close()
        widget.deleteLater()
    app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


@pytest.mark.parametrize('mode', ['ocr', 'fullscreen', 'game', 'settings'])
@pytest.mark.parametrize('case,expected', [
    ('missing_source', ('de', 'en')),
    ('missing_route', ('de', 'en')),
    ('only_destination_installed', ('ja', 'en')),
])
def test_temporary_fallback_matches_shortcut_and_leaves_saved_pair_intact(capture, mode, case, expected):
    shortcut = mode if mode != 'settings' else 'game'
    source_key, target_key = main.HOTKEY_LANGUAGE_CONFIG_KEYS[shortcut]
    if case == 'missing_route':
        capture.languages.append('ja')
        capture.config['translator_engine'] = 'Argos'
        capture.directions.return_value = {('ja', 'ru'), ('de', 'en'), ('en', 'fr')}
    elif case == 'only_destination_installed':
        capture.languages[:] = ['ja']
        capture.config.update({source_key: 'en', target_key: 'ja'})
    pairs = main.DarkThemeApp._available_hotkey_translation_pairs(capture, shortcut)
    assert main.DarkThemeApp._configured_hotkey_translation_pair(capture, shortcut, pairs) == expected
    before = capture.config.copy()
    widget, source, target = capture.open(mode)
    assert (source.currentData(), target.currentData()) == expected
    assert capture.config == before
    capture.writes.assert_not_called()
    if mode == 'ocr' and case == 'missing_source':
        capture.languages.append('ja')
        widget._refresh_language_controls_from_config(capture.config)
        assert widget._current_translate_pair() == ('ja', 'en')
        capture.writes.assert_not_called()


@pytest.mark.parametrize('mode', ['ocr', 'fullscreen', 'game'])
def test_choosing_the_target_as_source_reverses_the_current_capture_pair(capture, mode):
    capture.languages.append('ja')
    _, source, target = capture.open(mode)
    assert (source.currentData(), target.currentData()) == ('ja', 'en')
    capture.writes.reset_mock()
    source.setCurrentIndex(source.findData('en'))
    assert (source.currentData(), target.currentData()) == ('en', 'ja')
    keys = main.HOTKEY_LANGUAGE_CONFIG_KEYS[mode]
    assert tuple(capture.writes.call_args.args[0][key] for key in keys) == ('en', 'ja')


@pytest.mark.parametrize('mode', ['ocr', 'fullscreen', 'game', 'settings'])
def test_no_capture_direction_does_not_offer_an_unusable_target(capture, mode):
    capture.languages.clear()
    _, source, target = capture.open(mode)
    assert not source.isEnabled() and source.currentData() is None
    assert not target.isEnabled() and target.currentData() is None
    if mode != 'settings':
        assert source.accessibleDescription() == ocr.ocr_ui_text('en', 'no_installed_languages')
        assert source.accessibleDescription() in source.toolTip()
        assert target.accessibleDescription() and target.accessibleDescription() in target.toolTip()
    capture.writes.assert_not_called()


def test_temporary_fallback_survives_use_until_the_user_edits_the_direction(capture, monkeypatch):
    area, _, target = capture.open('ocr')
    game, _, game_target = capture.open('game')
    area._frozen_background = QtGui.QPixmap(200, 150)
    area._frozen_background.fill(QtCore.Qt.white)
    start = mock.Mock()
    monkeypatch.setattr(area, '_start_tesseract_worker', start)
    monkeypatch.setattr(area, 'get_ocr_engine', lambda: 'Tesseract')
    monkeypatch.setattr(area, '_grab_screenshot_region', mock.Mock(side_effect=AssertionError))
    area.capture_and_copy(QtCore.QRect(0, 0, 180, 130))
    assert start.call_args.args[1] == 'de'
    game._persist_pair()
    capture.writes.assert_not_called()
    target.setCurrentIndex(target.findData('es'))
    assert capture.writes.call_args.args[0]['ocr_translate_target_language'] == 'es'
    game_target.setCurrentIndex(game_target.findData('ru'))
    assert capture.writes.call_args.args[0]['game_translate_target_language'] == 'ru'


def test_dynamic_one_way_swap_cannot_redirect_to_a_third_language(capture):
    capture.languages.append('ja')
    capture.config['translator_engine'] = 'Argos'
    capture.directions.return_value = {('ja', 'en'), ('en', 'fr')}
    widget, source, target = capture.open('game')
    assert not widget.swap_button.isEnabled()
    widget._swap()
    assert (source.currentData(), target.currentData()) == ('ja', 'en')
    capture.writes.assert_not_called()


@pytest.mark.parametrize('mode', ['ocr', 'fullscreen', 'game', 'settings'])
def test_argos_does_not_rescan_package_directories_for_each_ocr_language(capture, mode):
    capture.config['translator_engine'] = 'Argos'
    capture.languages[:] = [language.code for language in main.APP_LANGUAGES]
    capture.directions.return_value = {('ja', 'en'), ('en', 'ja')}
    _, source, target = capture.open(mode)
    assert (source.currentData(), target.currentData()) == ('ja', 'en')
    assert capture.directions.call_count <= 3
