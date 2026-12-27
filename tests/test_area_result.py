"""Area cards must not duplicate history or capture another display."""
from types import SimpleNamespace
from unittest import mock

import pytest
from PyQt5 import QtCore
from PyQt5.QtCore import Qt, QRect
from PyQt5.QtTest import QTest

import main
import ocr
import area_result
from capture_regions import encode_area
from combo_popup import CHECKED_ROLE
from test_capture_region_memory import capture
from test_desktop_ux import app, window


@pytest.fixture
def area(app):
    screen = app.primaryScreen()
    rect = QRect(20, 45, 277, 77).translated(screen.geometry().topLeft())
    yield encode_area(rect, screen)
    area_result.close_card()
    app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    app.processEvents()


@pytest.mark.parametrize('invalid', ('scale', 'other_screen', 'old_record', 'none'))
def test_repeat_needs_an_unambiguous_display_and_scale(capture, app, invalid):
    config, writes, captures, create = capture
    config['capture_area_memory_modes'] = []
    screen = app.primaryScreen()
    local = QRect(80, 320, 250, 90)
    value = encode_area(local.translated(screen.geometry().topLeft()), screen)
    if invalid == 'other_screen':
        value['screen']['name'] += 'other'
    elif invalid == 'scale':
        value['screen']['dpr'] *= 1.5
    elif invalid == 'old_record':
        value['screen'].pop('dpr')
    overlay = create(repeat=value)
    assert not writes
    if invalid == 'none':
        assert captures == [local]
        assert not overlay.capture_toolbar.isVisible()
    else:
        assert not captures
        assert overlay.capture_toolbar.isVisible()


def test_repeat_without_region_opens_selection_and_ignores_disabled_disk_memory(app, monkeypatch, area):
    import mode_coordinator
    call = mock.Mock()
    config = dict(last_translate_area=area, remember_translate_area=True, capture_area_memory_modes=[])
    monkeypatch.setattr(ocr, 'get_cached_ocr_config', lambda: config)
    monkeypatch.setattr(mode_coordinator, 'request_mode', lambda *_: True)
    monkeypatch.setattr(ocr, 'get_or_show_overlay', call)
    monkeypatch.setattr(app, '_last_translation_region', None, raising=False)
    ocr.run_screen_capture('translate', repeat=True)
    call.assert_called_once_with('translate', repeat=None)
    config['capture_area_memory_modes'] = ['translate']
    ocr.run_screen_capture('translate', repeat=True)
    call.assert_called_with('translate', repeat=area)
    app._last_translation_region = dict(area, rect=[12, 12, 180, 90])
    ocr.run_screen_capture('translate', repeat=True)
    call.assert_called_with('translate', repeat=app._last_translation_region)
    ocr.run_screen_capture('translate')
    call.assert_called_with('translate')


def test_expansion_preserves_the_request_and_does_not_copy_or_save_twice(app, area):
    config = dict(area_result_compact=True, copy_translated_text=True, interface_language='ar')
    output = 'الترجمة\nA second line'
    host = SimpleNamespace(_result_area=area, close=mock.Mock(), hide=mock.Mock())
    with (mock.patch.object(ocr, 'get_cached_ocr_config', return_value=config),
          mock.patch.object(ocr, 'save_translation_history') as history,
          mock.patch.object(main, 'show_translation_dialog') as show,
          mock.patch.object(main, 'copy_result_text', return_value=True) as copy):
        assert ocr.ScreenCaptureOverlay._present_area_translation(
            host, 'source', output, 'en', 'ar', engine='test')
        app.processEvents()
        card = app._area_result_card
        assert card.isVisible()
        assert card.body.toPlainText() == output
        assert card.layoutDirection() == Qt.RightToLeft
        assert card.body.document().firstBlock().textDirection() == Qt.RightToLeft
        assert card.body.document().lastBlock().textDirection() == Qt.LeftToRight
        show.assert_not_called()
        card.expand_button.click()
        assert app._area_result_card is None
        show.assert_called_once()
        assert show.call_args.kwargs['source_text'] == 'source'
        assert show.call_args.kwargs['source_lang'] == 'en'
        assert show.call_args.kwargs['target_lang'] == 'ar'
        assert show.call_args.kwargs['auto_copy'] is False
        show.return_value.set_window_engine.assert_called_once_with('test')
        copy.assert_called_once_with(output, config=config)
        history.assert_called_once_with('source', output, 'ar')


@pytest.mark.parametrize('missing,hidden,copy_ok', [(True, False, True), (False, True, True), (False, True, False)])
def test_card_fallbacks_preserve_clipboard_and_normal_dialog(app, area, missing, hidden, copy_ok):
    if missing:
        area['screen']['name'] += 'disconnected'
    config = dict(area_result_compact=True, result_window_hidden_modes=['area'] if hidden else [])
    host = SimpleNamespace(_result_area=area, close=mock.Mock(), hide=mock.Mock())
    with (mock.patch.object(ocr, 'get_cached_ocr_config', return_value=config),
          mock.patch.object(ocr, 'save_translation_history') as history,
          mock.patch.object(main, 'show_translation_dialog') as show,
          mock.patch.object(main, 'copy_result_text', return_value=copy_ok) as copy):
        assert ocr.ScreenCaptureOverlay._present_area_translation(host, 'one', 'один', 'en', 'ru')
        assert getattr(app, '_area_result_card', None) is None
        assert copy.call_count == int(hidden)
        assert show.call_count == int(missing or not copy_ok)
        history.assert_called_once_with('one', 'один', 'ru')


@pytest.mark.parametrize('locale,theme,percent', [('ar','forest',125), ('ru','winter_forest',200), ('en','frost',80)])
def test_card_bounds_and_repeat_after_close(app, locale, theme, percent):
    bounds = QRect(-1040, -180, 1040, 620)
    anchor = QRect(-52, 388, 46, 40)
    seen = []
    card = area_result.AreaResultCard(
        'مرحبا ' * 400, dict(interface_language=locale, theme=theme, ui_scale_percent=percent),
        mock.Mock(), lambda: seen.append(card.isVisible()), anchor, bounds)
    card.show()
    try:
        app.processEvents()
        assert bounds.contains(card.geometry())
        assert card.body.verticalScrollBar().maximum() > 0
        for button in (card.copy_button, card.expand_button, card.repeat_button, card.close_button):
            assert button.toolTip() and button.accessibleName()
            assert card.rect().contains(QRect(button.mapTo(card, QtCore.QPoint()), button.size()))
        QTest.mouseClick(card.repeat_button, Qt.LeftButton)
        assert seen == [False]
    finally:
        card.close()


def test_open_card_follows_preferences_without_recapturing(window, app, area):
    from theme_presets import chrome_tokens
    from test_ui_operations import wait_until
    from test_theme_presets import _select_theme

    window.set_interface_language("en")
    window.set_ui_scale_percent(100)
    window.show_settings()
    window.save_config.side_effect = lambda *a, **k: window.config.update(theme=window.current_theme)
    _select_theme(window, app, "forest")
    cfg = dict(window.config, area_result_compact=True, copy_translated_text=False,
               interface_language="en", theme="forest", translation_result_font_size="medium")
    host = SimpleNamespace(_result_area=area, close=mock.Mock(), hide=mock.Mock())
    with (mock.patch.object(ocr, 'get_cached_ocr_config', return_value=cfg),
          mock.patch.object(ocr, 'save_translation_history') as history,
          mock.patch.object(main, 'show_translation_dialog') as show,
          mock.patch.object(main, 'copy_result_text') as copy):
        text = "Keep this translation\n" * 24
        assert ocr.ScreenCaptureOverlay._present_area_translation(host, 'source', text, 'en', 'fr')
        card = app._area_result_card
        try:
            app.processEvents()
            cursor = card.body.textCursor()
            cursor.setPosition(4, cursor.KeepAnchor)
            card.body.setTextCursor(cursor)
            card._place(QtCore.QPoint(41, 52))
            pos = card.pos()
            window.theme_button.click()
            wait_until(app, lambda: not window._ui_operation.active)
            window.set_interface_language("ar")
            app.processEvents()
            assert card.layoutDirection() == Qt.RightToLeft
            assert card.repeat_button.accessibleName() == area_result.labels("ar")[2]
            assert chrome_tokens("winter_forest")["combo_popup_bg"] in card.body.parentWidget().styleSheet()
            assert card.pos() == pos
            window.set_ui_scale_percent(125)
            window.config["translation_result_font_size"] = "large"
            window._apply_translation_result_font_size()
            app.processEvents()
            assert card.property("ui_effective_scale") == 1.25
            assert card.copy_button.height() == 35
            assert f"{round(main.translation_result_font_px(window.config) * 1.25)}px" in card.body.styleSheet()
            assert card.display.availableGeometry().contains(card.geometry())
            assert card.body.textCursor().selectedText() == "Keep"
            assert card is app._area_result_card and card.isVisible()
            card.expand_button.click()
            assert show.call_args.kwargs["lang"] == "ar"
            assert show.call_args.kwargs["theme"] == "winter_forest"
            assert show.call_args.kwargs["source_text"] == "source"
            assert show.call_args.args[1] == text
            history.assert_called_once_with("source", text, "fr")
            copy.assert_not_called()
        finally:
            area_result.close_card()


@pytest.mark.parametrize("fraction", [0.4, 1.0])
def test_long_card_keeps_reading_position_after_layout_settles(app, fraction):
    text = "الإعدادات في Godot 4.3 متاحة الآن.\nOpen Settings — 123.\nافتح Project Settings لترى الخيارات.\n" * 50 + "Last line"
    config = dict(interface_language="en", theme="forest", ui_scale_percent=100)
    card = area_result.AreaResultCard(text, config, mock.Mock(), mock.Mock(),
                                      QRect(-70, 594, 317, 100), QRect(-1250, -20, 1250, 760))
    try:
        card.show()
        app.processEvents()
        scroll = card.body.verticalScrollBar()
        assert scroll.maximum() > 0
        scroll.setValue(round(scroll.maximum() * fraction))
        for lang, theme, scale in (("ar", "winter_forest", 137), ("de", "midnight", 200), ("ru", "sand", 80)):
            card.refresh_preferences(dict(interface_language=lang, theme=theme, ui_scale_percent=scale))
            QTest.qWait(15)
            assert abs(scroll.value() - round(fraction * scroll.maximum())) <= 1
            if fraction == 1.0:
                assert scroll.value() == scroll.maximum()
    finally:
        card.close()


def test_live_card_reflows_inside_a_smaller_work_area_without_losing_the_last_line(app):
    bounds = QRect(-1280, -50, 1280, 900)
    target = QRect(35, 0, 320, 220)
    text = 'الإعدادات في Godot 4.3 متاحة الآن.\nOpen Settings — 123.\nافتح Project Settings لترى الخيارات.'
    config = dict(interface_language="en", theme="forest", ui_scale_percent=200)
    card = area_result.AreaResultCard(text, config, mock.Mock(), mock.Mock(),
                                      QRect(-70, 594, 317, 100), bounds)
    card.show()
    try:
        app.processEvents()
        with mock.patch.object(main, 'copy_result_text', return_value=True) as copied:
            card.copy_button.click()
            card.available_geometry_changed(target)
            card.refresh_preferences(dict(config, interface_language="ar", ui_scale_percent=103))
            app.processEvents()
            assert target.adjusted(6, 6, -6, -6).contains(card.geometry())
            assert card.status.accessibleName() == main.TRANSLATION_RESULT_DIALOG_TEXT['ar']['copied']
            assert card.body.verticalScrollBar().maximum() == 0
            assert card.body.toPlainText() == text
            for child in (card.copy_button, card.expand_button, card.repeat_button, card.close_button, card.body):
                assert card.frame.contentsRect().contains(child.geometry())
            copied.assert_called_once()
            card.available_geometry_changed(QRect(200, 320, 320, 220))
            assert QRect(200, 320, 320, 220).contains(card.geometry())
            QTest.keyClick(card.body, Qt.Key_Escape)
            assert not card.isVisible()
    finally:
        card.close()


def test_card_option_is_exclusive_with_full_view_preserving_other_modes(window, app):
    window.show_settings()
    settings = window.settings_window
    settings._set_settings_page(1)
    window.move(0, 0)
    combo = settings.result_window_control
    assert not combo.compact_area
    combo.showPopup()
    try:
        app.processEvents()
        item = combo._item('area_card')
        view = combo.view()
        view.scrollTo(item.index())
        QTest.mouseClick(view.viewport(), Qt.LeftButton, pos=view.visualRect(item.index()).center())
        app.processEvents()
        assert item.data(CHECKED_ROLE) and not combo._item('area').data(CHECKED_ROLE)
        assert set(combo.checked_modes()) == set(main.RESULT_WINDOW_MODES)
        assert window.config['area_result_compact'] is True
        assert item.text() in combo.detail_text()
        view.setCurrentIndex(item.index())
        QTest.keyClick(view, Qt.Key_Space)
        assert window.config['result_window_hidden_modes'] == ['area']
        view.setCurrentIndex(combo._item('area').index())
        QTest.keyClick(view, Qt.Key_Return)
        assert not window.config['area_result_compact']
        assert not window.config['result_window_hidden_modes']
    finally:
        combo.hidePopup()
    window.set_interface_language('ar')
    app.processEvents()
    combo = window.settings_window.result_window_control
    assert combo._item('area_card').text() == area_result.labels('ar')[0]
    assert combo._item('area_card').toolTip() == area_result.labels('ar')[1]
    assert combo.itemText(0) == main.settings_text('ar', 'result_window_modes_header')


@pytest.mark.parametrize("language", main.INTERFACE_LANGUAGE_BY_CODE)
def test_repeat_shortcut_appears_only_when_assigned_and_preserves_center(window, app, language, monkeypatch):
    monkeypatch.setattr(main.platform_support, 'IS_LINUX', False)
    window.set_interface_language(language)
    window.show_main_screen()
    assert window.repeat_area_reference is None
    window.show_settings()
    window.config['repeat_area_hotkey'] = 'Ctrl+Shift+Alt+R'
    window.show_main_screen()
    app.processEvents()
    repeat = window.repeat_area_reference
    heading = window.mainShortcutSectionTitle
    section = window.main_shortcut_section
    assert repeat.isVisible() and section.rect().contains(repeat.geometry())
    assert not heading.geometry().intersects(repeat.geometry())
    assert abs(heading.geometry().center().x() - section.rect().center().x()) <= 1
    assert repeat.caption_label.width() >= repeat.caption_label.fontMetrics().horizontalAdvance(repeat.caption_label.text())
    with mock.patch.object(window, '_offer_hotkey_settings') as edit:
        repeat.click()
        edit.assert_called_once_with('repeat_area_hotkey', area_result.labels(language)[2])
    window.show_settings()
    window.config['repeat_area_hotkey'] = ''
    window.show_main_screen()
    assert window.repeat_area_reference is None


def test_failed_change_keeps_previous_delivery_and_presentation(window, app):
    window.config['result_window_hidden_modes'] = ['area']
    window.show_settings()
    combo = window.settings_window.result_window_control
    with (mock.patch.object(window, 'save_config', side_effect=PermissionError('locked')),
          mock.patch.object(window._copy_notice, 'show_message')):
        combo._toggle_pressed(combo._item('area_card').index())
    assert window.config['result_window_hidden_modes'] == ['area']
    assert window.config.get('area_result_compact') is not True
    assert not combo.compact_area and not combo.is_mode_checked('area')
