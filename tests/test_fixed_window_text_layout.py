"""Exercise the fixed viewport with real fonts, including Linux fallbacks."""

import io
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image, ImageChops
from PyQt5.QtCore import QBuffer, QEvent, QIODevice, QPoint, Qt
from PyQt5.QtGui import QFontDatabase, QFontMetricsF
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QLabel, QStyle, QStyleOptionComboBox

import main
from settings_window import OpticallyCenteredPushButton
from settings_sections import VISUAL_PAGE_ORDER
from qt_layout_test_support import ensure_layout_fonts


class FixedWindowTextLayoutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)
        ensure_layout_fonts(cls.app)
        if not QFontDatabase().families():
            raise unittest.SkipTest("Geometry checks require real installed fonts")

    def setUp(self):
        for patch in (
            mock.patch.object(main, "LAYOUT_EDITOR_MODE", True),
            mock.patch.object(main.DarkThemeApp, "save_config"),
            mock.patch.object(main.DarkThemeApp, "sync_autostart_state", return_value=False),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.window = main.DarkThemeApp()
        self.window.config.update(ocr_engine="Tesseract", translator_engine="libretranslate")
        cached = mock.patch.object(main, "get_cached_config", return_value=self.window.config)
        cached.start()
        self.addCleanup(cached.stop)
        self.window.show()

    def tearDown(self):
        self.window.force_quit = True
        self.window.close()
        self.window.deleteLater()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.app.processEvents()

    def settle(self):
        for _ in range(4):
            self.app.processEvents()

    @staticmethod
    def rect_in(root, widget):
        rect = widget.rect()
        rect.moveTopLeft(widget.mapTo(getattr(root, 'ui_root', root), QPoint()))
        return rect

    @staticmethod
    def shortcut_title_ink(label, height):
        """Return the shaped glyph raster, ignoring its position in the label."""
        previous_height, previous_style = label.height(), label.styleSheet()
        previous_minimum, previous_maximum = label.minimumHeight(), label.maximumHeight()
        try:
            # Paint the actual styled QLabel, keeping font, alignment, width
            # and shaping. Only contrast and the available height are varied.
            label.setStyleSheet(previous_style + "; color: white; background: black;")
            label.setFixedHeight(height)
            buffer = QBuffer()
            buffer.open(QIODevice.WriteOnly)
            assert label.grab().save(buffer, "PNG")
            with Image.open(io.BytesIO(bytes(buffer.data()))) as image:
                ink = image.convert("L")
                bbox = ink.getbbox()
                assert bbox is not None, "shortcut title did not render any glyphs"
                return ink.crop(bbox)
        finally:
            label.setStyleSheet(previous_style)
            label.setMinimumHeight(previous_minimum)
            label.setMaximumHeight(previous_maximum)
            label.resize(label.width(), previous_height)

    def assert_shortcut_title_ink_fits(self, label):
        height = label.height()
        actual = self.shortcut_title_ink(label, height)
        # Compare with ample space, not with sizeHint's fallback-font line box.
        unbounded = self.shortcut_title_ink(label, max(height, label.sizeHint().height()) + 16)
        self.assertEqual(actual.size, unbounded.size, "shortcut title glyphs were clipped")
        self.assertIsNone(ImageChops.difference(actual, unbounded).getbbox(),
                          "shortcut title glyphs were clipped")

    def test_shortcut_title_raster_check_detects_actual_clipping(self):
        self.window.current_interface_language = "ar"
        self.window.show_main_screen()
        self.settle()
        label = self.window.main_shortcut_section.findChild(QLabel, "mainShortcutSectionTitle")
        self.assert_shortcut_title_ink_fits(label)
        label.setFixedHeight(8)
        with self.assertRaisesRegex(AssertionError, "glyphs were clipped"):
            self.assert_shortcut_title_ink_fits(label)

    def test_main_reference_text_fits_with_the_longest_provider_name(self):
        for theme in ("Темная", "Светлая"):
            self.window.current_theme = theme
            for language in tuple(main.INTERFACE_LANGUAGE_BY_CODE):
                with self.subTest(theme=theme, language=language):
                    self.window.current_interface_language = language
                    self.window.show_main_screen()
                    self.settle()
                    self.assertEqual(self.window.ui_root.width(), 700)
                    self.assertGreaterEqual(self.window.ui_root.height(), self.window.main_layout.minimumSize().height())
                    self.assertEqual(self.rect_in(self.window, self.window.source_lang).left(),
                                     self.rect_in(self.window, self.window.hotkey_mode_combo).left())
                    self.assertEqual(self.rect_in(self.window, self.window.target_lang).right(),
                                     self.rect_in(self.window, self.window.hotkey_target_combo).right())
                    composer = self.rect_in(self.window, self.window.main_composer)
                    self.assertTrue(self.window.main_text_section.rect().contains(
                        self.rect_in(self.window.main_text_section, self.window.main_composer)))
                    for button in (self.window.translate_button, self.window.main_result_copy_button,
                                   self.window.main_result_expand_button):
                        self.assertTrue(self.window.main_composer.rect().contains(
                            self.rect_in(self.window.main_composer, button)))
                    language_bottom = max(
                        self.rect_in(self.window, widget).bottom()
                        for widget in (self.window.source_lang, self.window.target_lang)
                    )
                    self.assertGreaterEqual(composer.top() - language_bottom - 1, 6)
                    mode_bar = self.rect_in(self.window, self.window.hotkey_language_bar)
                    shortcuts = self.rect_in(self.window, self.window.main_hotkey_area)
                    self.assertGreaterEqual(shortcuts.top() - mode_bar.bottom() - 1, 6)
                    bar = self.window.hotkey_language_bar
                    controls = (self.window.hotkey_mode_combo, self.window.hotkey_source_combo,
                                self.window.hotkey_language_swap, self.window.hotkey_target_combo)
                    rects = [self.rect_in(bar, control) for control in controls]
                    self.assertEqual(len({rect.top() for rect in rects}), 1)
                    self.assertEqual(len({rect.height() for rect in rects}), 1)
                    for rect in rects:
                        self.assertTrue(bar.rect().contains(rect))
                    for left, right in zip(rects, rects[1:]):
                        self.assertLess(left.right(), right.left())
                    combo = self.window.hotkey_mode_combo
                    option = QStyleOptionComboBox()
                    combo.initStyleOption(option)
                    text_area = combo.style().subControlRect(QStyle.CC_ComboBox, option, QStyle.SC_ComboBoxEditField, combo)
                    for index in range(combo.count()):
                        self.assertLessEqual(combo.fontMetrics().horizontalAdvance(combo.itemText(index)), text_area.width(), combo.itemText(index))
                    for name in ("mainOcrSummary", "mainTranslatorSummary"):
                        label = self.window.main_footer.findChild(QLabel, name)
                        self.assertLessEqual(label.sizeHint().width(), label.width(), label.text())
                        self.assertLessEqual(label.sizeHint().height(), label.height(), label.text())
                    for caption in (self.window.main_input_caption, self.window.main_result_caption):
                        self.assertTrue(caption.isHidden(), 'Redundant headings stay off-layout')
                    rail = self.window.assistant_preview
                    self.assertTrue(rail.isVisible())
                    root = self.window.ui_root
                    portrait = self.rect_in(root, rail)
                    theme = self.rect_in(root, self.window.theme_button)
                    flag = self.rect_in(root, self.window.flag_button)
                    title = self.window.title_bar
                    self.assertTrue(title.geometry().contains(portrait))
                    self.assertEqual(portrait.left() - theme.right(), theme.left() - flag.right())
                    self.assertLess(portrait.right(), title.geometry().center().x() -
                                    title.fontMetrics().horizontalAdvance(title.text()) // 2)
                    self.assertLess(portrait.bottom(), self.rect_in(root, self.window.main_text_section).top())
                    self.assertTrue(self.window.text_input.accessibleName())
                    self.assertTrue(self.window.main_result_view.accessibleName())
                    for panel, name in ((self.window.main_shortcut_section, "mainShortcutSectionTitle"),):
                        label = panel.findChild(QLabel, name)
                        self.assertLessEqual(label.sizeHint().width(), label.width(), label.text())
                        if label.sizeHint().height() > label.height():
                            self.assert_shortcut_title_ink_fits(label)
                        self.assertEqual(label.alignment(), Qt.AlignCenter)
                        self.assertAlmostEqual(self.rect_in(self.window, label).center().x(), 349, delta=1)
                        picker = self.window.hotkey_mode_combo
                        self.assertGreaterEqual(self.rect_in(self.window, picker).top() -
                                                self.rect_in(self.window, label).bottom() - 1, 6)
                    footer = self.window.main_footer
                    action = self.rect_in(self.window, self.window.start_button)
                    self.assertAlmostEqual(action.center().x(), 349, delta=1)
                    left = self.rect_in(self.window, footer.findChild(QLabel, "mainTranslatorSummary"))
                    right = self.rect_in(self.window, footer.findChild(QLabel, "mainOcrSummary"))
                    self.assertLess(left.right(), action.left())
                    self.assertLess(action.right(), right.left())
                    area_in_shortcut_section = self.rect_in(self.window.main_shortcut_section, self.window.main_hotkey_area)
                    self.assertTrue(self.window.main_shortcut_section.rect().contains(area_in_shortcut_section))
                    area = self.window.main_hotkey_area
                    for pair in self.window.main_hotkey_references.values():
                        self.assertTrue(area.rect().contains(self.rect_in(area, pair)))
                        self.assertLess(pair.caption_label.geometry().right(), pair.value_label.geometry().left())
                        self.assertEqual(pair.caption_label.geometry().center().y(), pair.value_label.geometry().center().y())
                        for label in (pair.caption_label, pair.value_label):
                            if label.wordWrap():
                                self.assertLessEqual(label.heightForWidth(label.width()), label.height(), label.text())
                            else:
                                self.assertLessEqual(label.sizeHint().width(), label.width(), label.text())

    def test_multiline_input_keeps_the_expand_action_available_in_both_themes(self):
        for theme in ("Темная", "Светлая"):
            with self.subTest(theme=theme):
                self.window.current_theme = theme
                self.window.show_main_screen()
                self.settle()
                editor = self.window.text_input
                expand = self.window.main_result_expand_button
                editor.setFocus()
                for index, line in enumerate(("one", "two", "three", "four")):
                    if index:
                        QTest.keyClick(editor, Qt.Key_Return, Qt.ShiftModifier)
                    QTest.keyClicks(editor, line)
                self.settle()
                self.assertEqual(editor.toPlainText(), "one\ntwo\nthree\nfour")
                self.assertTrue(expand.isVisible())
                self.assertFalse(expand.icon().isNull())
                button_rect = self.rect_in(self.window.main_composer, expand)
                self.assertTrue(self.window.main_composer.rect().contains(button_rect))
                self.assertFalse(button_rect.intersects(
                    self.rect_in(self.window.main_composer, self.window.translate_button)
                ))
                with mock.patch.object(main, "show_translation_dialog") as opened:
                    QTest.mouseClick(expand, Qt.LeftButton)
                    self.assertEqual(opened.call_args.kwargs['source_text'], "one\ntwo\nthree\nfour")

                editor.setPlainText("A long paragraph with automatic line wrapping. " * 12)
                self.settle()
                self.assertEqual(editor.document().blockCount(), 1)
                self.assertTrue(expand.isVisible())
                self.assertTrue(expand.isEnabled())

                for text in ("one\ntwo", ""):
                    editor.setPlainText(text)
                    self.settle()
                    self.assertTrue(expand.isVisible())
                    self.assertTrue(expand.isEnabled())

    def test_main_panels_and_shadow_action_remain_visible_in_both_themes(self):
        def luminance(color):
            channels = [value / 255 for value in (color.red(), color.green(), color.blue())]
            linear = [value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4
                      for value in channels]
            return sum(value * weight for value, weight in zip(linear, (.2126, .7152, .0722)))

        def contrast(first, second):
            a, b = sorted((luminance(first), luminance(second)))
            return (b + .05) / (a + .05)

        self.window.show_main_screen()
        self.window.set_interface_language('ru')
        for theme in ("Светлая", "Темная", "Светлая"):
            if self.window.current_theme != theme:
                self.window.toggle_theme()
            self.settle()
            screenshot = self.window.ui_root.grab().toImage()
            scale = screenshot.devicePixelRatio()
            for label in (self.window.main_text_section_title, self.window.main_shortcut_section_title):
                origin = label.mapTo(self.window.ui_root, QPoint())
                left, top = round(origin.x() * scale), round(origin.y() * scale)
                width, height = round(label.width() * scale), round(label.height() * scale)
                surface = screenshot.pixelColor(left + 2, top + height // 2)
                text_contrast = max(contrast(screenshot.pixelColor(x, y), surface)
                                    for x in range(left + width // 3, left + 2 * width // 3)
                                    for y in range(top + 1, top + height - 1))
                self.assertGreaterEqual(text_contrast, 4.5, (theme, label.objectName()))
            for panel in (self.window.main_text_section, self.window.main_shortcut_section,
                          self.window.start_button):
                edge = panel.mapTo(self.window.ui_root, QPoint(0, panel.height() // 2))
                outside = screenshot.pixelColor(round((edge.x() - 2) * scale), round(edge.y() * scale))
                # A one-pixel logical border crosses physical pixel centres at
                # fractional DPI; sample its rasterized footprint, not one
                # rounded coordinate which can land just outside the stroke.
                border_contrast = max(contrast(screenshot.pixelColor(x, round(edge.y() * scale)), outside)
                                      for x in range(int(edge.x() * scale), round((edge.x() + 2) * scale) + 1))
                self.assertGreaterEqual(border_contrast, 2, (theme, panel.objectName()))
            button = self.window.start_button
            self.assertGreaterEqual(button.width(), button.sizeHint().width())
            fill = button.grab().toImage().pixelColor(button.width() // 2, 5)
            self.assertGreaterEqual(contrast(button.palette().buttonText().color(), fill), 4.5, theme)

    def test_settings_text_and_page_regions_fit_after_language_and_theme_changes(self):
        self.window.show_settings()
        settings = self.window.settings_window
        for theme in ("Темная", "Светлая"):
            self.window.current_theme = theme
            self.window.apply_theme()
            for language in tuple(main.INTERFACE_LANGUAGE_BY_CODE):
                with self.subTest(theme=theme, language=language):
                    self.window.current_interface_language = language
                    settings.update_language()
                    self.settle()
                    # A fractional Cocoa proxy edge rounds to either adjacent
                    # logical pixel; the body must still fit its fixed bounds.
                    self.assertLessEqual(abs(settings.width() - 672), 1)
                    self.assertEqual(settings.height(), 346)
                    navigation = self.rect_in(self.window, settings.settings_page_navigation)
                    self.assertEqual(navigation.top(), self.window.title_bar.geometry().bottom() + 1)
                    self.assertLessEqual(abs(navigation.center().x() - self.window.ui_root.rect().center().x()), 1)
                    image = self.window.ui_root.grab().toImage()
                    ratio = image.devicePixelRatio()
                    # The restored shelf joins the title bar's surface.
                    expected = image.pixelColor(
                        round(100 * ratio),
                        round(self.window.title_bar.geometry().center().y() * ratio),
                    ).name()
                    self.assertEqual(image.pixelColor(
                        round((navigation.left() + 12) * ratio),
                        round((navigation.top() + 1) * ratio),
                    ).name(), expected)
                    rows = (
                        (1, settings.copy_translated_checkbox, settings.translator_engine_label, settings.translator_combo),
                        (4, settings.ocr_join_paragraphs_checkbox, settings.ocr_engine_label, settings.ocr_engine_combo),
                    )
                    for page, checkbox, label, combo in rows:
                        settings._set_settings_page(page)
                        self.settle()
                        self.assertLessEqual(checkbox.sizeHint().width(), checkbox.width(), checkbox.text())
                        self.assertLessEqual(label.sizeHint().width(), label.width(), label.text())
                        box_rect, label_rect, combo_rect = [self.rect_in(settings, w) for w in (checkbox, label, combo)]
                        self.assertLess(label_rect.right(), combo_rect.left())
                        self.assertEqual(label_rect.center().y(), combo_rect.center().y())
                        self.assertAlmostEqual(box_rect.center().y(), combo_rect.center().y(), delta=1)
                    settings._set_settings_page(4)
                    self.settle()
                    self.assertTrue(settings.ocr_action_panel.isHidden())
                    self.assertTrue(settings.copy_notification_checkbox.isVisible())
                    viewport = settings.ocr_settings_scroll.viewport()
                    self.assertTrue(viewport.rect().contains(
                        self.rect_in(viewport, settings.copy_notification_checkbox)))
                    for page in VISUAL_PAGE_ORDER:
                        settings._set_settings_page(page)
                        self.settle()
                        self.assertEqual(settings.settings_general_page.isVisible(), page == 0)
                        current = settings.settings_pages.currentWidget()
                        page_rect = self.rect_in(settings, current)
                        footer = self.rect_in(settings, settings.settings_page_footer)
                        self.assertGreaterEqual(page_rect.top() - footer.bottom() - 1, 8)
                        for tab in settings.settings_page_tabs:
                            self.assertTrue(tab.text())
                            font, area = tab.label_layout()
                            self.assertLessEqual(QFontMetricsF(font).boundingRect(tab.text()).width(), area.width())
                        buttons = current.findChildren(OpticallyCenteredPushButton)
                        for button in buttons:
                            font, area = button.label_layout()
                            bounds = QFontMetricsF(font).boundingRect(button.text())
                            self.assertLessEqual(bounds.width(), area.width(), button.text())
                            self.assertLessEqual(bounds.height(), area.height(), button.text())
                            self.assertTrue(current.rect().contains(self.rect_in(current, button)))

    def test_dynamic_tab_explains_the_mode_and_launches_the_real_action(self):
        with (mock.patch("ocr.installed_ocr_language_codes", return_value={"en"}),
              mock.patch("ocr._translation_targets_for_source", return_value={"ru"})):
            self.window.show_settings()
            settings = self.window.settings_window
            settings.settings_page_tabs[2].click()
            self.settle()
        self.assertEqual(settings._settings_page_index, 2)
        self.assertTrue(settings.game_help_button.isVisible())
        self.assertTrue(settings.game_manual_output_checkbox.isVisible())
        self.assertTrue(settings.game_toolbar_checkbox.isVisible())
        self.assertTrue(settings.game_launch_button.isVisible())
        self.assertTrue(settings.game_launch_button.isEnabled())
        with mock.patch.object(self.window, 'show_dynamic_translation_help') as help_dialog:
            settings.game_help_button.click()
        help_dialog.assert_called_once_with()
        with mock.patch.object(self.window, 'launch_game_translate') as launch:
            settings.game_launch_button.click()
        launch.assert_called_once_with()

    def test_attached_navigation_does_not_change_main_screen_spacing(self):
        self.settle()
        original_composer = self.rect_in(self.window, self.window.main_composer)
        for visit_hotkeys in (False, True):
            self.window.show_settings()
            self.settle()
            settings = self.window.settings_window
            if visit_hotkeys:
                settings.show_hotkeys_screen()
                self.settle()
                settings.back_from_hotkeys()
                self.settle()
            navigation = self.rect_in(self.window, settings.settings_page_navigation)
            self.assertEqual(navigation.top(), self.window.title_bar.geometry().bottom() + 1)
            self.window.show_main_screen()
            self.settle()
            self.assertEqual(self.rect_in(self.window, self.window.main_composer), original_composer)
            self.assertFalse(settings.settings_page_navigation.isVisible())

    def test_tab_selection_changes_painted_text_accent_without_moving_the_strip(self):
        self.window.show_settings()
        settings = self.window.settings_window

        def text_ink(tab):
            image = self.window.ui_root.grab().toImage()
            ratio = image.devicePixelRatio()
            area = tab._label_area().translated(tab.mapTo(self.window.ui_root, QPoint()))
            surface = image.pixelColor(round(area.left() * ratio), round(area.top() * ratio)).getRgb()[:3]
            colors = [
                image.pixelColor(x, y).getRgb()[:3]
                for x in range(round(area.left() * ratio), round((area.right() + 1) * ratio))
                for y in range(round(area.top() * ratio), round((area.bottom() + 1) * ratio))
            ]
            distance = lambda color: sum(abs(a-b) for a, b in zip(color, surface))
            ink = max(colors, key=distance)
            self.assertGreater(distance(ink), 150)
            return ink

        for theme in ("Темная", "Светлая"):
            self.window.current_theme = theme
            self.window.apply_theme()
            settings.update_language()
            self.settle()
            tabs = settings.settings_page_tabs
            positions = [tab.geometry() for tab in tabs]
            tabs[0].click()
            tabs[0].clearFocus()
            self.settle()
            active_ink = text_ink(tabs[0])
            tabs[2].click()
            self.settle()
            inactive_ink = text_ink(tabs[0])
            # The reference uses purple text plus an underline. In the light
            # theme the active accent need not be darker than the grey label.
            self.assertGreater(sum(abs(a-b) for a, b in zip(active_ink, inactive_ink)), 30)
            self.assertEqual(positions, [tab.geometry() for tab in tabs])
        self.assertEqual([tab.isChecked() for tab in tabs], [False, False, True, False, False])

    def test_main_action_captions_use_full_words(self):
        self.window.current_interface_language = 'ru'
        self.window.show_main_screen()
        for action, pair in self.window.main_hotkey_references.items():
            self.assertEqual(pair.caption_label.text(), main.main_hotkey_compact_caption('ru', action))
            self.assertNotIn('.', pair.caption_label.text())
            self.assertFalse(pair.caption_label.wordWrap())
            self.assertIs(pair.caption_label.parentWidget(), pair.value_label.parentWidget())


if __name__ == "__main__":
    unittest.main()
