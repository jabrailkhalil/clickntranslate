import os
import sys
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PyQt5 import QtCore, QtGui, QtWidgets  # noqa: E402
from PyQt5.QtTest import QTest  # noqa: E402

import game_mode  # noqa: E402
import ocr  # noqa: E402
import mode_coordinator  # noqa: E402


class GameModeAlgorithmsTest(unittest.TestCase):
    def test_ocr_text_normalization_keeps_dialogue_lines(self):
        value = game_mode.normalize_game_ocr_text("  Hello   there  \n\n  General Kenobi! ")
        self.assertEqual(value, "Hello there\nGeneral Kenobi!")

    def test_small_ocr_jitter_is_skipped_but_new_dialogue_is_not(self):
        self.assertTrue(
            game_mode.game_texts_are_similar(
                "The gates are closed.",
                "The gates are cIosed.",
                threshold=0.90,
            )
        )
        self.assertFalse(
            game_mode.game_texts_are_similar(
                "The gates are closed.",
                "Meet me beyond the bridge.",
                threshold=0.90,
            )
        )

    def test_frame_fingerprint_avoids_ocr_for_an_identical_frame(self):
        black = QtGui.QImage(320, 90, QtGui.QImage.Format_RGB32)
        black.fill(QtGui.QColor("black"))
        white = QtGui.QImage(320, 90, QtGui.QImage.Format_RGB32)
        white.fill(QtGui.QColor("white"))

        first = game_mode.game_frame_fingerprint(black)
        same = game_mode.game_frame_fingerprint(black.copy())
        changed = game_mode.game_frame_fingerprint(white)

        self.assertFalse(game_mode.game_frames_are_different(first, same))
        self.assertTrue(game_mode.game_frames_are_different(first, changed))

    def test_overlay_cards_stay_inside_the_monitor(self):
        bounds = QtCore.QRectF(0, 0, 1920, 1080)
        source = QtCore.QRectF(1880, 1060, 35, 16)
        card = game_mode.game_overlay_block_geometry(bounds, source, 420, 80)
        self.assertTrue(bounds.contains(card))
        self.assertGreaterEqual(card.width(), source.width())
        self.assertGreaterEqual(card.height(), source.height())

    def test_bad_ocr_rectangle_cannot_create_a_huge_empty_card(self):
        bounds = QtCore.QRectF(0, 0, 1920, 1080)
        # A real failure seen with animated game text: OCR returns nearly a
        # quarter-screen rectangle although the recognized line is tiny.
        source = QtCore.QRectF(240, 300, 900, 320)
        card = game_mode.game_overlay_block_geometry(bounds, source, 82, 36)

        self.assertLessEqual(card.width(), 130)
        self.assertLessEqual(card.height(), 52)
        self.assertTrue(bounds.contains(card))

    def test_normal_ocr_rectangle_can_still_cover_the_source_line(self):
        bounds = QtCore.QRectF(0, 0, 1920, 1080)
        source = QtCore.QRectF(240, 300, 118, 28)
        card = game_mode.game_overlay_block_geometry(bounds, source, 112, 38)

        self.assertGreaterEqual(card.width(), source.width())
        self.assertGreaterEqual(card.height(), source.height())

    def test_every_supported_language_has_the_same_game_copy(self):
        expected = set(game_mode.GAME_TEXT["en"])
        for language, texts in game_mode.GAME_TEXT.items():
            self.assertEqual(set(texts), expected, language)
            self.assertTrue(all(str(value).strip() for value in texts.values()), language)


class GameModeWidgetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        from qt_layout_test_support import ensure_layout_fonts
        ensure_layout_fonts(cls.app)

    def setUp(self):
        mode_coordinator._reset_for_tests()

    def tearDown(self):
        game_mode.stop_game_mode()
        mode_coordinator._reset_for_tests()

    def _overlay(self, **updates):
        config = {
            "theme": "Темная",
            "interface_language": "en",
            "ocr_engine": "Windows",
            "translator_engine": "Google",
            "game_capture_interval_ms": 850,
            "game_text_similarity": 0.90,
            "history": False,
        }
        config.update(updates)
        with mock.patch.object(ocr, "get_cached_ocr_config", return_value=config), mock.patch.object(
            game_mode, "_exclude_from_windows_capture", return_value=True
        ):
            overlay = game_mode.GameTranslationOverlay(
                QtCore.QRect(100, 100, 400, 100), "en", "ru"
            )
        overlay._timer.stop()
        return overlay

    def _fullscreen_overlay(self, **updates):
        config = {
            "theme": "Темная",
            "interface_language": "en",
            "translator_engine": "Google",
            "game_capture_interval_ms": 850,
            "game_text_similarity": 0.90,
            "game_overlay_opacity": 88,
            "game_pause_when_inactive": True,
            "history": False,
        }
        config.update(updates)
        with mock.patch.object(ocr, "get_cached_ocr_config", return_value=config), mock.patch.object(
            game_mode, "_exclude_from_windows_capture", return_value=True
        ):
            overlay = game_mode.GameFullscreenOverlay("en", "ru")
        overlay._timer.stop()
        return overlay

    def test_fullscreen_close_cancels_the_initial_scan_before_deferred_delete(self):
        scans = []
        with mock.patch.object(game_mode.GameFullscreenOverlay, "_scan_once",
                               lambda overlay: scans.append(overlay)):
            previous = self._fullscreen_overlay()
            with mock.patch.object(previous, "deleteLater"):
                previous.close()
            active = self._fullscreen_overlay()
            try:
                QTest.qWait(350)
                self.assertEqual(scans, [active])
            finally:
                active.close()
                previous.deleteLater()

    def test_selected_area_overlay_replaces_the_same_region_and_is_click_through(self):
        overlay = self._overlay()
        try:
            self.assertEqual(overlay.geometry(), overlay.region)
            self.assertTrue(overlay.testAttribute(QtCore.Qt.WA_TransparentForMouseEvents))
            self.assertTrue(overlay.reselect_button.isHidden())
            self.assertTrue(overlay.pause_button.isHidden())
            self.assertTrue(overlay.close_button.isHidden())
        finally:
            overlay.close()

    def test_selected_area_mode_accepts_multiple_regions_before_starting(self):
        config = {
            "interface_language": "en",
            "translator_engine": "Google",
            "game_translate_source_language": "en",
            "game_translate_target_language": "ru",
        }
        with mock.patch.object(ocr, "get_cached_ocr_config", return_value=config), mock.patch.object(
            ocr, "installed_ocr_language_codes", return_value=["en", "ru"]
        ), mock.patch.object(
            ocr, "_translation_targets_for_source", side_effect=lambda source, _config: ["ru"] if source == "en" else ["en"]
        ), mock.patch.object(ocr, "_write_ocr_config_updates"):
            selector = game_mode.GameRegionSelector()
        try:
            first = QtCore.QRect(200, 200, 240, 90)
            second = QtCore.QRect(500, 300, 260, 100)
            selector._regions.extend((first, second))
            selector._update_selection_controls()
            self.assertEqual(len(selector._regions), 2)
            self.assertIn("(2)", selector.start_button.text())
            self.assertTrue(selector.start_button.isEnabled())
            QTest.keyClick(selector, QtCore.Qt.Key_Backspace)
            self.assertEqual(selector._regions, [first])
            # Enter must keep the selected bounds, including a monitor origin
            # left of the primary screen; it must never select fullscreen.
            selector.setGeometry(-1280, 40, 1280, 720)
            expected = first.translated(selector.geometry().topLeft())
            with mock.patch.object(selector, '_persist_pair'), \
                 mock.patch.object(game_mode, '_begin_game_session') as start_regions, \
                 mock.patch.object(game_mode, '_begin_fullscreen_game_session') as start_fullscreen:
                QTest.keyClick(selector, QtCore.Qt.Key_Return)
                self.assertEqual(start_regions.call_args.args[:3], ([expected], 'en', 'ru'))
                start_regions.assert_called_once()
                start_fullscreen.assert_not_called()
        finally:
            selector.close()

    def test_multiple_regions_create_independent_staggered_overlays(self):
        regions = [QtCore.QRect(10, 20, 220, 80), QtCore.QRect(300, 200, 240, 90)]
        created = []

        def build(region, source, target, target_window, start_delay_ms=0):
            overlay = mock.Mock()
            overlay.region = QtCore.QRect(region)
            created.append((overlay, source, target, target_window, start_delay_ms))
            return overlay

        game_mode._game_overlay_refs = []
        with mock.patch.object(game_mode, "GameTranslationOverlay", side_effect=build):
            result = game_mode._begin_game_session(regions, "en", "ru", 42)
        try:
            self.assertEqual(len(result), 2)
            self.assertEqual([item[4] for item in created], [0, 160])
            self.assertEqual([item[0].region for item in created], regions)
        finally:
            game_mode._game_overlay_refs = []

    def test_game_translation_never_changes_clipboard_and_honors_history_flag(self):
        clipboard = self.app.clipboard()
        clipboard.setText("sentinel")
        overlay = self._overlay(history=False)
        overlay._revision = 1
        try:
            with mock.patch.object(ocr, "save_translation_history") as save_history:
                overlay._apply_translation(1, "Hello", "Привет", "")
            self.assertEqual(overlay.translation_label.text(), "Привет")
            self.assertEqual(clipboard.text(), "sentinel")
            save_history.assert_not_called()
        finally:
            overlay.close()

    def test_region_mode_respects_original_text_and_focus_settings(self):
        overlay = self._overlay(
            game_show_original_text=False,
            game_pause_when_inactive=False,
        )
        overlay._revision = 1
        overlay.target_window = 123
        try:
            with mock.patch.object(game_mode, "_window_is_minimized", return_value=True):
                self.assertTrue(overlay._target_is_active())
            overlay._apply_translation(1, "Hello", "Привет", "")
            self.assertTrue(overlay.original_label.isHidden())
        finally:
            overlay.close()

    def test_pause_when_target_app_is_inactive_and_resume_on_return(self):
        overlay = self._overlay(game_pause_when_inactive=True)
        overlay.target_window = 123
        overlay._created_at = 0
        try:
            # Exercise the Windows handle-based focus branch explicitly; Mac
            # checks the owning application's activity instead. The same
            # test remains meaningful on the Linux release runner.
            with mock.patch.object(
                game_mode.platform_support, "IS_WINDOWS", True
            ), mock.patch.object(
                game_mode.platform_support, "IS_MAC", False
            ), mock.patch.object(game_mode, "_window_is_minimized", return_value=True):
                self.assertFalse(overlay._target_is_active())
            with mock.patch.object(
                game_mode.platform_support, "IS_WINDOWS", True
            ), mock.patch.object(
                game_mode.platform_support, "IS_MAC", False
            ), mock.patch.object(
                game_mode, "_window_is_minimized", return_value=False
            ), mock.patch.object(game_mode, "_foreground_window", return_value=999):
                self.assertFalse(overlay._target_is_active())
            with mock.patch.object(
                game_mode.platform_support, "IS_WINDOWS", True
            ), mock.patch.object(
                game_mode.platform_support, "IS_MAC", False
            ), mock.patch.object(
                game_mode, "_window_is_minimized", return_value=False
            ), mock.patch.object(game_mode, "_foreground_window", return_value=123):
                self.assertTrue(overlay._target_is_active())
        finally:
            overlay.close()

    def test_fullscreen_overlay_is_click_through_and_never_uses_clipboard(self):
        clipboard = self.app.clipboard()
        clipboard.setText("sentinel")
        overlay = self._fullscreen_overlay(history=False)
        try:
            self.assertTrue(overlay.testAttribute(QtCore.Qt.WA_TransparentForMouseEvents))
            overlay._revision = 1
            overlay._live.observe([(10.0, 20.0, 120.0, 28.0, 'Hello')], 0)
            with mock.patch.object(ocr, "save_translation_history") as save_history:
                overlay._apply_translation(
                    1,
                    [(10.0, 20.0, 120.0, 28.0, "Hello", "Привет")],
                    "",
                    False,
                )
            self.assertEqual(clipboard.text(), "sentinel")
            self.assertEqual(overlay._blocks[0][5], "Привет")
            self.assertTrue(overlay._has_shown_translation)
            self.assertTrue(overlay._translation_busy)
            overlay._apply_translation(
                1,
                [(10.0, 20.0, 120.0, 28.0, "Hello", "Привет")],
                "",
                True,
            )
            self.assertFalse(overlay._translation_busy)
            save_history.assert_not_called()

            overlay._last_layout_signature = ((1, 2, "hello"),)
            overlay._apply_translation(1, [], "rate limited", True)
            self.assertEqual(
                overlay._last_layout_signature,
                (),
                "a static screen must be eligible for retry after provider failure",
            )
        finally:
            overlay.close()

    def test_fullscreen_keeps_results_until_replacement_or_confirmed_empty_frame(self):
        overlay = self._fullscreen_overlay(
            history=False, game_capture_interval_ms=850
        )
        line = (100.0, 200.0, 180.0, 28.0, "Open the gate")
        try:
            previous = [(100, 200, 180, 28, "Open", "Открыть")]
            overlay._blocks = previous
            with mock.patch.object(overlay, "_start_block_translation") as start:
                with mock.patch.object(game_mode.time, 'monotonic', return_value=10.0):
                    overlay._on_position_ocr_result([line])
                start.assert_not_called()
                with mock.patch.object(game_mode.time, 'monotonic', return_value=10.2):
                    overlay._on_position_ocr_result([line])
                start.assert_called_once()
                self.assertEqual(overlay._blocks, [], 'old text must not cover a different paragraph')

            previous = [(100, 200, 180, 28, "Open the gate", "Открыть ворота")]
            overlay._blocks = previous
            overlay._on_position_ocr_result([])
            self.assertEqual(overlay._blocks, previous)
            overlay._on_position_ocr_result([])
            self.assertEqual(overlay._blocks, [])
        finally:
            overlay.close()

    def test_scan_interval_supports_a_ten_second_low_frequency_mode(self):
        region = self._overlay(game_capture_interval_ms=10000)
        fullscreen = self._fullscreen_overlay(game_capture_interval_ms=10000)
        try:
            self.assertEqual(region.interval_ms, 10000)
            self.assertEqual(fullscreen.interval_ms, 10000)
        finally:
            region.close()
            fullscreen.close()

    def test_fullscreen_text_rich_frame_is_published_as_one_coherent_screen(self):
        overlay = self._fullscreen_overlay(history=False)
        lines = [
            (float(index * 10), 20.0, 90.0, 24.0, f"Line {index}")
            for index in range(25)
        ]
        events = []
        overlay.translation_ready.connect(
            lambda revision, blocks, error, final: events.append(
                (revision, len(blocks), error, final)
            )
        )
        try:
            overlay._live.observe(lines, 0)
            with mock.patch.object(
                ocr,
                "_translate_screen_texts",
                side_effect=lambda texts, *_args: [f"T:{text}" for text in texts],
            ):
                overlay._start_block_translation(lines)
                for _ in range(100):
                    self.app.processEvents()
                    if events and events[-1][3]:
                        break
                    QTest.qWait(10)

            self.assertEqual([event[1] for event in events], [25])
            self.assertEqual([event[3] for event in events], [True])
            self.assertTrue(all(not event[2] for event in events))
        finally:
            overlay.close()

    def test_dynamic_fullscreen_reuses_the_ordinary_screen_replacement_renderer(self):
        import inspect

        source = inspect.getsource(game_mode.GameFullscreenOverlay.paintEvent)
        layout_source = inspect.getsource(game_mode.GameFullscreenOverlay._layout_translation_blocks)
        self.assertIn("FullScreenTranslateOverlay._translation_block_layout", layout_source)
        self.assertIn("FullScreenTranslateOverlay._paint_block", source)
        self.assertNotIn("drawRoundedRect(card", source)

    def test_scrolling_during_translation_does_not_cancel_or_restore_old_coordinates(self):
        import threading
        overlay = self._fullscreen_overlay()
        try:
            original = (10, 100, 160, 24, 'Open the gate')
            moved = (400, 200, 160, 24, 'Open the gate')
            overlay._live.observe([original], 0)
            overlay._translation_busy = True
            overlay._requested_texts = {'Open the gate'}
            overlay._translation_cancel = threading.Event()
            overlay._revision = 7
            overlay._on_position_ocr_result([moved])
            self.assertFalse(overlay._translation_cancel.is_set())
            overlay._apply_translation(7, [(*original, 'Открой ворота')], '', True)
            self.assertEqual(overlay._blocks, [(*moved, 'Открой ворота')])
            self.assertEqual(overlay._revision, 7)
        finally:
            overlay.close()

    def test_live_only_requests_uncached_text_once_using_the_selected_provider(self):
        overlay = self._fullscreen_overlay(translator_engine='DeepL')
        lines = [(10, 10, 160, 24, 'Settings'), (10, 100, 160, 24, 'New quest'),
                 (500, 100, 160, 24, 'New quest')]
        try:
            overlay._live.remember([('Settings', 'Настройки')])
            with mock.patch.object(overlay, '_scan_once'), mock.patch('translater.translate_text', return_value='Новое задание') as translate:
                with mock.patch.object(game_mode.time, 'monotonic', return_value=10):
                    overlay._on_position_ocr_result(lines)
                with mock.patch.object(game_mode.time, 'monotonic', return_value=10.2):
                    overlay._on_position_ocr_result(lines)
                for _ in range(100):
                    self.app.processEvents()
                    if not overlay._translation_busy:
                        break
                    QTest.qWait(5)
                translate.assert_called_once_with('New quest', 'en', 'ru', engine='DeepL',
                                                  request_config=overlay.config, cancel_callback=mock.ANY)
                self.assertEqual(len(overlay._blocks), 3)
                self.assertEqual([item[5] for item in overlay._blocks], ['Настройки', 'Новое задание', 'Новое задание'])
        finally:
            overlay.close()

    def test_live_pause_and_stop_controls_clear_the_surface_and_release_the_mode(self):
        overlay = self._fullscreen_overlay()
        game_mode._game_fullscreen_ref = overlay
        mode_coordinator.request_mode('game', game_mode.stop_game_mode)
        try:
            self.assertTrue(game_mode.game_mode_active())
            overlay._blocks = [(10, 10, 120, 24, 'Hello', 'Привет')]
            overlay.controls.pause_button.click()
            self.assertTrue(overlay.paused)
            self.assertFalse(overlay._blocks)
            with mock.patch.object(overlay, '_scan_once') as scan:
                overlay.controls.pause_button.click()
                self.assertFalse(overlay.paused)
                scan.assert_called_once()
            overlay.controls.stop_button.click()
            self.assertFalse(game_mode.game_mode_active())
            self.assertIsNone(mode_coordinator.active_mode())
        finally:
            game_mode.stop_game_mode()

    def test_region_picker_matches_mac_workflow_and_fits_small_screens(self):
        for language in game_mode.GAME_TEXT:
            for theme in ('Темная', 'Светлая'):
                with self.subTest(language=language, theme=theme):
                    config = {'interface_language': language, 'theme': theme, 'ui_scale_percent': 200,
                              'translator_engine': 'Google', 'game_translate_source_language': 'en',
                              'game_translate_target_language': 'ru'}
                    with mock.patch.object(ocr, 'get_cached_ocr_config', return_value=config), \
                         mock.patch.object(ocr, 'installed_ocr_language_codes', return_value=['en', 'ru']), \
                         mock.patch.object(ocr, '_translation_targets_for_source', return_value=['ru']), \
                         mock.patch.object(ocr, '_write_ocr_config_updates'):
                        selector = game_mode.GameRegionSelector()
                        try:
                            selector.resize(640, 480)
                            selector._layout_controls()
                            widgets = [selector.source_combo, selector.swap_button, selector.target_combo,
                                       selector.undo_button, selector.start_button]
                            for index, widget in enumerate(widgets):
                                self.assertTrue(selector.rect().contains(widget.geometry()))
                                for other in widgets[index + 1:]:
                                    self.assertFalse(widget.geometry().intersects(other.geometry()))
                            self.assertGreater(selector._caption_top, max(widget.geometry().bottom() for widget in widgets))
                            self.assertFalse(selector.start_button.isEnabled())
                            self.assertFalse(hasattr(selector, 'fullscreen_button'))
                            self.assertFalse(hasattr(selector, '_start_fullscreen'))
                            with mock.patch.object(game_mode, '_begin_fullscreen_game_session') as fullscreen, \
                                 mock.patch.object(game_mode, '_begin_game_session') as start:
                                QTest.keyClick(selector, QtCore.Qt.Key_Return)
                                start.assert_not_called()
                                selector._regions.extend([QtCore.QRect(40, 280, 180, 60), QtCore.QRect(300, 340, 200, 70)])
                                selector._update_selection_controls()
                                first = QtCore.QRect(selector._regions[0])
                                QTest.mousePress(selector, QtCore.Qt.LeftButton, pos=first.center())
                                QTest.mouseRelease(selector, QtCore.Qt.LeftButton, pos=first.center() + QtCore.QPoint(20, 5))
                                self.assertEqual(selector._regions[0], first.translated(20, 5))
                                QTest.keyClick(selector, QtCore.Qt.Key_Delete)
                                self.assertEqual(len(selector._regions), 1)
                                selector._regions.append(first)
                                QTest.mouseClick(selector, QtCore.Qt.LeftButton, pos=selector._remove_button_rect(first).center())
                                self.assertEqual(len(selector._regions), 1)
                                selector._regions.append(first)
                                selector._update_selection_controls()
                                expected = [rect.translated(selector.geometry().topLeft()) for rect in selector._regions]
                                selector.start_button.click()
                                self.assertEqual(start.call_args.args[:3], (expected, 'en', 'ru'))
                                start.assert_called_once()
                                fullscreen.assert_not_called()
                        finally:
                            selector.close()

    def test_capture_fallback_hides_both_translation_and_controls_and_restores_on_error(self):
        overlay = self._fullscreen_overlay()
        try:
            overlay._capture_excluded = overlay.controls._capture_excluded = False
            def failed_capture(*args):
                self.assertEqual(overlay.windowOpacity(), 0)
                self.assertEqual(overlay.controls.windowOpacity(), 0)
                raise RuntimeError('capture unavailable')
            with mock.patch.object(ocr, 'grab_screen_pixmap', side_effect=failed_capture), \
                 mock.patch.object(game_mode.platform_support, 'IS_WINDOWS', False):
                with self.assertRaisesRegex(RuntimeError, 'capture unavailable'):
                    overlay._grab_screen()
            self.assertEqual(overlay.windowOpacity(), 1)
            self.assertEqual(overlay.controls.windowOpacity(), 1)
        finally:
            overlay.close()

    def test_windows_capture_failure_never_blinks_or_captures_the_overlay(self):
        overlays = (self._overlay(), self._fullscreen_overlay())
        try:
            for overlay in overlays:
                overlay._capture_excluded = False
                capture = getattr(overlay, '_grab_region', None) or overlay._grab_screen
                with mock.patch.object(game_mode.platform_support, 'IS_WINDOWS', True), \
                     mock.patch.object(overlay, 'setWindowOpacity') as opacity, \
                     mock.patch.object(ocr, 'grab_screen_pixmap') as grab:
                    with self.assertRaisesRegex(RuntimeError, 'exclude'):
                        capture()
                    opacity.assert_not_called()
                    grab.assert_not_called()
        finally:
            for overlay in overlays:
                overlay.close()

    def test_windows_fullscreen_shape_follows_text_and_pause_leaves_no_monitor_sized_window(self):
        with mock.patch.object(game_mode.platform_support, 'IS_WINDOWS', True):
            overlay = self._fullscreen_overlay()
            try:
                overlay._status = ''
                overlay._has_shown_translation = True
                overlay._blocks = [(50, 70, 160, 25, 'Hello', 'Привет')]
                overlay.update()
                self.assertTrue(overlay.mask().contains(QtCore.QPoint(100, 80)))
                self.assertFalse(overlay.mask().contains(QtCore.QPoint(5, overlay.height()-5)))
                overlay._blocks = [(350, 70, 160, 25, 'Hello', 'Привет')]
                overlay.update()
                self.assertFalse(overlay.mask().contains(QtCore.QPoint(100, 80)))
                self.assertTrue(overlay.mask().contains(QtCore.QPoint(400, 80)))
                overlay._toggle_pause()
                self.assertTrue(overlay.mask().intersected(QtGui.QRegion(overlay.rect())).isEmpty())
                self.assertTrue(overlay.isVisible())
            finally:
                overlay.close()

    def test_one_entry_always_launches_selected_areas_and_second_press_stops(self):
        stale_fullscreen_config = {
            "game_capture_mode": "fullscreen",
            "game_translate_source_language": "en",
            "game_translate_target_language": "ru",
        }
        with mock.patch.object(game_mode, "game_mode_active", return_value=False), mock.patch.object(
            game_mode.platform_support, "IS_LINUX", False
        ), mock.patch.object(
            ocr, "get_cached_ocr_config", return_value=stale_fullscreen_config
        ), mock.patch.object(
            game_mode, "_foreground_window", return_value=321
        ), mock.patch.object(
            game_mode, "_window_belongs_to_this_process", return_value=False
        ), mock.patch.object(
            game_mode, "_show_game_selector", return_value="region"
        ) as show_region:
            self.assertEqual(game_mode.toggle_game_mode(), "region")
            show_region.assert_called_once_with(321)
            # The coordinator owns the toggle even while the selector factory
            # is mocked: the same hotkey must stop, never launch a second copy.
            self.assertIsNone(game_mode.toggle_game_mode())
            show_region.assert_called_once_with(321)

if __name__ == "__main__":
    unittest.main()
