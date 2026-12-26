import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from types import SimpleNamespace
from unittest import mock

import pytest
from PyQt5 import QtCore, QtGui, QtWidgets, sip

import main
from ui_scaling import BASE_SCALE
import platform_support
import translater
from window_appearance import install_window_appearance

_APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


@pytest.fixture
def appearance():
    app = _APP
    from qt_layout_test_support import ensure_layout_fonts
    ensure_layout_fonts(app)
    app.setQuitOnLastWindowClosed(False)
    manager = install_window_appearance(app, 100, 'Темная')
    with mock.patch.object(manager, 'available_geometry', return_value=QtCore.QRect(0, 0, 3840, 2160)):
        yield manager
    app.removeEventFilter(manager)
    del app._dialog_appearance
    app.setProperty('ui_theme', None)
    for window in list(manager._windows):
        if sip.isdeleted(window):
            continue
        window.close()
        window.deleteLater()
    manager.deleteLater()
    QtWidgets.QApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    app.processEvents()


@pytest.mark.parametrize('lang', ['ru', 'en', 'fr', 'de', 'ar', 'hi'])
def test_radial_setup_stays_in_scale_when_the_mouse_gesture_changes(appearance, lang):
    from radial_settings import RadialSettingsDialog
    from test_radial_menu import Owner

    owner = Owner(lang)
    if platform_support.IS_MAC:
        # This test covers a gesture that needs no new permission explanation.
        owner.controller.monitor = mock.Mock()
    dialog = RadialSettingsDialog(owner)
    try:
        dialog.show()
        for percent in (80, 160, 200, 125, 80):
            appearance.refresh(percent=percent)
            appearance.app.processEvents()
            before = (dialog.size(), dialog.preview.size())
            dialog.enabled.click()
            appearance.app.processEvents()
            assert (dialog.size(), dialog.preview.size()) == before, (lang, percent)
            assert dialog._scroll.horizontalScrollBar().maximum() == 0
            assert dialog.preview.isVisible()
            assert dialog.preview.width() == round(184 * percent / BASE_SCALE)
            for control in (dialog.time, dialog.enabled, *dialog.checks.values()):
                assert dialog._body.rect().contains(QtCore.QRect(
                    control.mapTo(dialog._body, QtCore.QPoint()), control.size()))
    finally:
        dialog.close()
        owner.controller.dispose()
        owner.deleteLater()


def result_dialog():
    return main.TranslationResultDialog(None, 'Hello', auto_copy=False, lang='ru',
                                        source_text='Hola', source_lang='es', target_lang='en')


def test_sand_primary_button_keeps_contrast_on_hover_and_press(appearance):
    from PyQt5.QtTest import QTest
    from button_styles import button_palette

    def luminance(color):
        linear = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
                  for v in color.getRgbF()[:3]]
        return sum(v * weight for v, weight in zip(linear, (.2126, .7152, .0722)))

    appearance.refresh(percent=150, theme='sand')
    dialog = result_dialog()
    dialog.show()
    button = dialog.translate_button
    colors = button_palette(False)
    for key in ('accent', 'accent_hover', 'accent_pressed'):
        if key == 'accent_pressed':
            QTest.mousePress(button, QtCore.Qt.LeftButton)
        else:
            event = QtCore.QEvent.Enter if key == 'accent_hover' else QtCore.QEvent.Leave
            appearance.app.sendEvent(button, QtCore.QEvent(event))
        appearance.app.processEvents()
        image = button.grab().toImage()
        w, h = image.width(), image.height()
        fill = image.pixelColor(w // 2, h // 6)
        assert fill.name() == colors[key]
        ink = max(luminance(image.pixelColor(x, y))
                  for x in range(w // 5, 4 * w // 5) for y in range(h // 4, 3 * h // 4))
        assert (ink + .05) / (luminance(fill) + .05) >= 4.5, key
    QTest.mouseRelease(button, QtCore.Qt.LeftButton, pos=QtCore.QPoint(-2, -2))


def test_engine_center_recolors_existing_tabs_and_cached_dialog(appearance, monkeypatch):
    from PyQt5.QtTest import QTest
    from button_styles import button_palette
    from settings_window import OcrLanguageManagerDialog
    from test_language_package_manager import _AppParent, _ManagerOwner
    from theme_presets import chrome_tokens

    def fill(widget):
        assert widget.isVisible()
        image = widget.grab().toImage()
        return image.pixelColor(image.width() // 3, image.height() // 6).name()

    parent = _AppParent()
    owner = _ManagerOwner(parent)
    dialog = OcrLanguageManagerDialog(owner)
    dialog._initial_probe_timer.stop()
    dialog._initial_catalog_timer.stop()
    table = dialog.tesseract_table
    try:
        dialog.show()
        dialog._engine_selectors[0].setCurrentIndex(dialog.ocr_tabs.indexOf(table.parentWidget()))
        parent.current_theme = 'ember'
        appearance.refresh(theme=parent.current_theme)
        appearance.app.processEvents()
        assert fill(table._package_missing_frame) == chrome_tokens('ember')['missing_card_bg']
        assert fill(table._package_missing_install_button) == button_palette(True)['accent']

        monkeypatch.setattr(dialog, '_tesseract_data_dirs', lambda: ('tesseract', []))
        dialog._refresh_engine_table(table)
        appearance.app.processEvents()
        QTest.mouseClick(table.viewport(), QtCore.Qt.LeftButton, pos=table.visualItemRect(table.item(0, 1)).center())
        dialog.close_btn.click()
        parent.current_theme = 'sand'
        appearance.refresh(theme=parent.current_theme)
        dialog.show()
        appearance.app.processEvents()
        assert fill(table.horizontalHeader()) == chrome_tokens('sand')['table_header_bg']
        install, remove = table._package_action_buttons
        assert install.isEnabled() and not remove.isEnabled()
        assert fill(install) == button_palette(False)['accent']
        assert fill(remove) == button_palette(False)['disabled_surface']
    finally:
        dialog.close()
        parent.deleteLater()


def test_dialogs_follow_global_scale_without_accumulating_changes(appearance):
    dialog = result_dialog()
    dialog.show()
    appearance.app.processEvents()
    baseline = appearance._windows[dialog]['size']
    for percent in (80, 100, 150, 100, 80):
        appearance.refresh(percent=percent)
        appearance.app.processEvents()
        expected = baseline * (percent / BASE_SCALE)
        assert abs(dialog.width() - expected.width()) <= 2
        assert abs(dialog.height() - expected.height()) <= 2
        assert dialog.text_edit.toPlainText() == 'Hello'
        assert dialog.scale_value.text() == f'{percent}%'
    assert dialog.title_close_button.size() == QtCore.QSize(32, 32) * (80 / BASE_SCALE)


def test_local_result_scale_keeps_global_setting_and_edits(appearance):
    dialog, other = result_dialog(), result_dialog()
    dialog.show()
    other.show()
    appearance.app.processEvents()
    original = other.size()
    dialog.text_edit.insertPlainText('Edited ')
    dialog.scale_value.setText('137')
    dialog.scale_value.editingFinished.emit()
    assert dialog.scale_value.text() == '137%'
    assert appearance.percent == 100
    assert other.size() == original
    assert dialog.text_edit.toPlainText() == 'Edited Hello'
    dialog.scale_increase.click()
    assert dialog.scale_value.text() == '138%'


def test_copy_uses_edited_result(appearance):
    dialog = result_dialog()
    dialog.show()
    dialog.text_edit.setPlainText('Дополненный перевод')
    with mock.patch.object(platform_support, 'copy_text') as copy, \
            mock.patch.object(main, 'save_copy_history'):
        dialog.copy_button.click()
    copy.assert_called_once_with('Дополненный перевод')


def test_source_can_be_extended_and_retranslated(appearance):
    dialog = result_dialog()
    dialog.show()
    dialog.source_edit.setPlainText('Hola mundo')
    assert dialog.translate_button.text() == 'Перевести'
    with mock.patch.object(main.threading, 'Thread', side_effect=lambda target, **kw: SimpleNamespace(start=target)), \
            mock.patch.object(main, 'save_translation_history'), \
            mock.patch.object(translater, 'translate_text', return_value='Hello world') as translate:
        dialog.translate_button.click()
    translate.assert_called_once_with('Hola mundo', 'es', 'en', engine=mock.ANY,
                                      cancel_callback=mock.ANY)
    assert dialog.text_edit.toPlainText() == 'Hello world'
    assert dialog.source_edit.isVisible() and dialog.text_edit.isVisible()
    assert not dialog.text_edit.isReadOnly()


def test_open_dialogs_and_hardcoded_surfaces_follow_light_theme(appearance):
    dialog = result_dialog()
    legacy = QtWidgets.QDialog()
    legacy.resize(500, 300)
    layout = QtWidgets.QVBoxLayout(legacy)
    label = QtWidgets.QLabel('Legacy title')
    label.setStyleSheet('color: #ffffff; background: #111216; font-size: 16px;')
    layout.addWidget(label)
    legacy.setStyleSheet('QDialog {background: #111216; color: #f5f2fb;}')
    dialog.show()
    legacy.show()
    appearance.refresh(theme='Светлая')
    appearance.app.processEvents()
    assert dialog.theme == 'Светлая'
    from classic_style import classic_palette
    assert classic_palette(False)['background'] in dialog.styleSheet()
    assert '#111216' not in legacy.styleSheet()
    assert '#ffffff' not in label.styleSheet()
    assert dialog.text_edit.palette().color(QtGui.QPalette.Text).lightness() < 100


def test_small_screen_limits_dialog_size_and_capture_widgets_are_untouched(appearance):
    capture = QtWidgets.QWidget()
    capture.setGeometry(0, 0, 1920, 1080)
    geometry = capture.geometry()
    dialog = result_dialog()
    with mock.patch.object(appearance, 'available_geometry', return_value=QtCore.QRect(0, 0, 800, 600)):
        dialog.show()
        appearance.refresh(percent=200)
        appearance.app.processEvents()
        assert dialog.width() <= 800
        assert dialog.height() <= 600
        assert capture.geometry() == geometry
    capture.close()


def test_tray_menu_keeps_native_size_and_position_at_every_window_scale(appearance):
    menu = QtWidgets.QMenu()
    for key in ('tray_open', 'tray_copy', 'tray_translate', 'tray_translate_screen', 'tray_game_translate', 'tray_exit'):
        menu.addAction(main.ui_text('en', key))
    available = appearance.app.primaryScreen().availableGeometry()
    baseline = None
    for theme in ('Светлая', 'Темная', 'Светлая'):
        for percent in (80, 100, 150, 200, 80):
            appearance.refresh(percent, theme)
            menu.popup(available.bottomRight())
            appearance.app.processEvents()
            if baseline is None:
                baseline = (menu.size(), menu.font(), [menu.actionGeometry(action) for action in menu.actions()])
            assert menu.size() == baseline[0]
            assert menu.font() == baseline[1]
            assert [menu.actionGeometry(action) for action in menu.actions()] == baseline[2]
            # Qt positions a tray popup above the taskbar and inside the monitor.
            assert available.contains(menu.geometry())
            assert (menu.palette().color(QtGui.QPalette.WindowText).lightness() > 128) == (theme == 'Темная')
            menu.hide()


@pytest.mark.parametrize('mode', ['copy', 'translate', 'fullscreen', 'game'])
def test_capture_controls_ignore_window_scale_and_keep_language_labels_visible(appearance, mode):
    import ocr
    import game_mode
    from qt_layout_test_support import ensure_layout_fonts
    ensure_layout_fonts(appearance.app)
    config = dict(main.DEFAULT_CONFIG, interface_language='en', translator_engine='Google',
                  ocr_translate_source_language='tr', ocr_translate_target_language='ru')
    shot = QtGui.QPixmap(appearance.app.primaryScreen().geometry().size())
    shot.fill(QtCore.Qt.black)
    with mock.patch.object(ocr, 'get_cached_ocr_config', return_value=config), \
            mock.patch.object(ocr, 'installed_ocr_language_codes', return_value=['en', 'ru', 'tr']), \
            mock.patch.object(ocr, '_translation_targets_for_source', return_value=['en', 'ru', 'tr']), \
            mock.patch.object(ocr, '_write_ocr_config_updates'), \
            mock.patch.object(ocr, 'grab_screen_pixmap', return_value=shot), \
            mock.patch.object(ocr.ScreenCaptureOverlay, '_force_topmost'), \
            mock.patch.object(ocr.ScreenCaptureOverlay, '_capture_frozen_background'), \
            mock.patch.object(ocr.FullScreenTranslateOverlay, '_restart_translation_from_controls'):
        baseline = None
        for theme in ('Светлая', 'Темная'):
            for percent in (80, 100, 150, 200):
                config.update(theme=theme, ui_scale_percent=percent)
                appearance.refresh(percent, theme)
                if mode == 'game':
                    overlay = game_mode.GameRegionSelector()
                    combos = [overlay.source_combo, overlay.target_combo]
                    swap = overlay.swap_button
                    controls = [*combos, swap, overlay.undo_button, overlay.start_button]
                else:
                    overlay = (ocr.FullScreenTranslateOverlay() if mode == 'fullscreen'
                               else ocr.ScreenCaptureOverlay(mode))
                    combos = [combo for combo in (overlay.lang_combo, overlay.target_lang_combo) if combo is not None]
                    swap = overlay.translate_arrow_label
                    controls = [*combos, *([swap] if swap is not None else [])]
                try:
                    appearance.app.processEvents()
                    geometry = [widget.geometry() for widget in controls]
                    if baseline is None:
                        baseline = geometry
                    assert geometry == baseline
                    assert overlay.geometry() == appearance.app.primaryScreen().geometry()
                    for widget in controls:
                        assert overlay.rect().contains(widget.geometry())
                        for other in controls:
                            if widget is not other:
                                assert not widget.geometry().intersects(other.geometry())
                    for combo in combos:
                        option = QtWidgets.QStyleOptionComboBox()
                        combo.initStyleOption(option)
                        edit = combo.style().subControlRect(QtWidgets.QStyle.CC_ComboBox, option,
                                                           QtWidgets.QStyle.SC_ComboBoxEditField, combo)
                        for row in range(combo.count()):
                            assert edit.width() >= combo.iconSize().width() + 4 + combo.fontMetrics().horizontalAdvance(combo.itemText(row))
                        assert (combo.palette().color(QtGui.QPalette.Text).lightness() > 128) == (theme == 'Темная')
                    if swap is not None:
                        assert not swap.icon().isNull()
                        # The middle button needs its own opaque surface: the
                        # screenshot underneath can have the same colour as its ink.
                        image = swap.grab().toImage()
                        assert image.pixelColor(image.width() // 2, 4).alpha() == 255
                finally:
                    overlay.close()
                    overlay.deleteLater()
                    appearance.app.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


def test_result_scale_steps_keep_the_arrow_under_the_pointer(appearance):
    from PyQt5.QtTest import QTest
    dialog = result_dialog()
    dialog.show()
    appearance.app.processEvents()
    dialog.move(800, 400)
    button = dialog.scale_increase
    point = button.mapToGlobal(button.rect().center())
    for value in (101, 102, 103, 104):
        QTest.mouseClick(button, QtCore.Qt.LeftButton, pos=button.mapFromGlobal(point))
        appearance.app.processEvents()
        assert dialog.scale_value.text() == f'{value}%'
        assert button.rect().contains(button.mapFromGlobal(point))


def test_light_language_popup_has_a_visible_outline(appearance):
    dialog = result_dialog()
    dialog.show()
    appearance.refresh(theme='Светлая')
    dialog.target_combo.showPopup()
    appearance.app.processEvents()
    popup = dialog.target_combo.view().window()
    image = popup.grab().toImage()
    edge = image.pixelColor(0, image.height() // 2)
    assert edge.lightness() < 175
    # The shared popup paints its antialiased frame, rather than a QSS border.
    for point in (QtCore.QPoint(0, image.height()//2), QtCore.QPoint(image.width()-1, image.height()//2),
                  QtCore.QPoint(image.width()//2, 0), QtCore.QPoint(image.width()//2, image.height()-1)):
        assert image.pixelColor(point).alpha() >= 240
        assert image.pixelColor(point).name() == dialog.target_combo.popup_colors()['border']
    dialog.target_combo.hidePopup()


def test_help_html_keeps_its_font_size_across_theme_and_scale_changes(appearance):
    dialog = QtWidgets.QDialog()
    dialog.resize(500, 350)
    layout = QtWidgets.QVBoxLayout(dialog)
    browser = QtWidgets.QTextBrowser(dialog)
    browser.setHtml('<p style="font-size:14pt; color:#ffffff">Help text</p>')
    layout.addWidget(browser)
    dialog.show()
    appearance.app.processEvents()
    for theme, percent in [('Светлая', 150), ('Темная', 80), ('Светлая', 100), ('Темная', 80)]:
        appearance.refresh(percent, theme)
        appearance.app.processEvents()
    cursor = browser.textCursor()
    cursor.movePosition(QtGui.QTextCursor.Start)
    cursor.movePosition(QtGui.QTextCursor.NextCharacter)
    assert cursor.charFormat().fontPointSize() == 14 * 80 / BASE_SCALE


@pytest.mark.parametrize('lang,direction', [('en', QtCore.Qt.LeftToRight), ('ru', QtCore.Qt.LeftToRight),
                                           ('ar', QtCore.Qt.RightToLeft)])
def test_faq_scales_authored_paragraphs_once_and_preserves_their_direction(appearance, monkeypatch, lang, direction):
    owner = QtWidgets.QWidget()
    owner.current_interface_language = lang
    owner.current_theme = 'Темная'
    owner._complete_guide_step = lambda _step: None

    def inspect(dialog):
        browser = dialog.findChild(QtWidgets.QTextBrowser)
        dialog.show()
        for scale, theme in [(80, 'Светлая'), (100, 'Темная'), (160, 'Светлая'), (200, 'Темная')]:
            appearance.refresh(scale, theme)
            appearance.app.processEvents()
            appearance.apply(dialog)
            appearance.app.processEvents()
            factor = dialog.property('ui_effective_scale')
            document = browser.document()
            intro = document.begin()
            version = intro.next()
            assert version.text() == f'V{main.APP_VERSION}'
            heading_cursor = document.find(main.HELP_CONTENT[lang][0][0])
            assert not heading_cursor.isNull()
            heading = heading_cursor.block()
            assert heading.blockFormat().headingLevel() == 3
            assert heading.isValid()
            body_style = intro.begin().fragment().charFormat()
            heading_style = heading.begin().fragment().charFormat()
            assert body_style.font().pixelSize() == round(13 * factor)
            assert body_style.font().pixelSize() < heading_style.font().pixelSize() <= round(18 * factor)
            assert heading_style.fontWeight() > body_style.fontWeight()
            assert intro.textDirection() == heading.textDirection() == direction
            expected_alignment = QtCore.Qt.AlignRight if direction == QtCore.Qt.RightToLeft else QtCore.Qt.AlignLeft
            assert intro.blockFormat().alignment() & expected_alignment
            assert browser.document().documentLayout().blockBoundingRect(heading).bottom() < browser.viewport().height()
        dialog.close()
        return QtWidgets.QDialog.Rejected

    monkeypatch.setattr(main.CenteredFramelessDialog, 'exec_', inspect)
    main.DarkThemeApp.show_help_dialog(owner)


def test_replacing_browser_document_content_keeps_new_link_and_original_text_scale(appearance):
    dialog = QtWidgets.QDialog()
    layout = QtWidgets.QVBoxLayout(dialog)
    browser = QtWidgets.QTextBrowser(dialog)
    browser.setStyleSheet('QTextBrowser { font-size: 13px; }')
    browser.setHtml('<p>Original</p>')
    layout.addWidget(browser)
    dialog.show()
    appearance.refresh(200)
    appearance.app.processEvents()
    url = 'https://example.org/help'
    browser.setHtml(f'<p><a href="{url}">Updated help</a></p>')
    for scale in (200, 80, 160):
        appearance.refresh(scale)
        appearance.app.processEvents()
        block = browser.document().begin()
        fragment = block.begin().fragment()
        assert fragment.text() == 'Updated help'
        assert fragment.charFormat().anchorHref() == url
        browser.document().documentLayout().blockBoundingRect(block)
        run = block.layout().glyphRuns(0, len(fragment.text()))[0]
        assert run.rawFont().pixelSize() == round(13 * dialog.property('ui_effective_scale'))
    dialog.close()


@pytest.mark.parametrize("initial", [QtCore.Qt.RightToLeft, QtCore.Qt.LeftToRight])
def test_document_panes_follow_dialog_language_independently_of_the_last_application_layout(appearance, tmp_path, initial):
    app = appearance.app
    old_direction = app.layoutDirection()
    app.setLayoutDirection(initial)
    try:
        dialog = main.DocumentTranslationDialog(None)
        dialog.show()
        for language in ('en', 'ar', 'de'):
            if language != 'en':
                dialog.refresh_language(language)
            app.processEvents()
            splitter = dialog.document_splitter
            assert dialog.grab().save(str(tmp_path / f'document-{language}.png'))
            expected = QtCore.Qt.RightToLeft if language == 'ar' else QtCore.Qt.LeftToRight
            assert dialog.layoutDirection() == splitter.layoutDirection() == expected
            assert (splitter.widget(0).x() > splitter.widget(1).x()) == (language == 'ar')
            assert app.layoutDirection() == initial
            hint = dialog.original_view.placeholderText()
            assert hint.rstrip("\u200e\u200f") == main.doc_text(language, 'drop_hint')
            assert dialog.original_view.toPlainText() == ""
        draft = "العربية · Original — 原文"
        dialog.original_view.setPlainText(draft)
        dialog.refresh_language("ar")
        assert dialog.original_view.toPlainText() == draft
    finally:
        app.setLayoutDirection(old_direction)


def test_document_layout_and_private_qt_fonts_do_not_accumulate_scale(appearance):
    appearance.refresh(80)
    dialog = main.DocumentTranslationDialog(None)
    dialog.show()
    appearance.app.processEvents()

    def container_fonts():
        # Do not retain these Python wrappers: Qt owns the native containers.
        return sorted((w.objectName(), w.font().pixelSize(), w.font().pointSizeF())
                      for w in dialog.findChildren(QtWidgets.QWidget)
                      if w.objectName() in ('qt_scrollarea_hcontainer', 'qt_scrollarea_vcontainer'))

    baseline = container_fonts()
    assert baseline
    for cycle in range(6):
        dialog.refresh_language(('de', 'ru', 'fr')[cycle % 3])
        for percent in (150, 200, 80):
            appearance.refresh(percent, 'Светлая' if cycle % 2 else 'Темная')
            appearance.app.processEvents()
            splitter = dialog.document_splitter
            left, right = splitter.widget(0), splitter.widget(1)
            assert right.x() - left.width() >= round(14 * percent / BASE_SCALE)
            assert left.y() == right.y() and left.height() == right.height()
        assert container_fonts() == baseline


def test_new_theme_icon_replaces_the_scaled_previous_icon(appearance):
    dialog = QtWidgets.QDialog()
    layout = QtWidgets.QVBoxLayout(dialog)
    icon = QtWidgets.QLabel(dialog)
    layout.addWidget(icon)
    def refresh(theme):
        pixmap = QtGui.QPixmap(20, 20)
        pixmap.fill(QtGui.QColor('white' if theme == 'Темная' else 'black'))
        icon.setPixmap(pixmap)
    dialog.refresh_theme = refresh
    refresh('Темная')
    dialog.show()
    appearance.refresh(theme='Светлая')
    assert icon.pixmap().toImage().pixelColor(0, 0) == QtGui.QColor('black')
    assert icon.pixmap().width() == round(20 * 100 / BASE_SCALE)
