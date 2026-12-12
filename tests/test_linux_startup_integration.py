import ast
import os
import shlex
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import linux_desktop  # noqa: E402
import main  # noqa: E402
import platform_support  # noqa: E402


class AutostartSyncTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='cnt_autostart_sync_')
        self.addCleanup(folder.cleanup)
        environment = mock.patch.dict(os.environ, {'XDG_CONFIG_HOME': folder.name})
        environment.start()
        self.addCleanup(environment.stop)
        self.window = mock.Mock(config={'autostart': True})

    def sync(self):
        with (mock.patch.object(platform_support, 'IS_LINUX', True),
              mock.patch.object(platform_support, 'IS_MAC', False),
              mock.patch.object(main.portable_paths, 'public_executable_path', return_value='/opt/new.AppImage')):
            return main.DarkThemeApp.sync_autostart_state(self.window, repair_stale=True)

    def test_new_login_entry_obeys_shadow_preference_and_menu_remains_visible(self):
        executable = '/opt/Release Candidate/ClicknTranslate.AppImage'
        self.assertTrue(linux_desktop.set_autostart(True, executable))
        login = Path(linux_desktop.autostart_path()).read_text(encoding='utf-8')
        menu = linux_desktop.desktop_entry_text(executable)
        for entry, shadow in ((login, True), (menu, False)):
            command = next(line[5:] for line in entry.splitlines() if line.startswith('Exec='))
            arguments = shlex.split(command)
            self.assertEqual(arguments[0], executable)
            with mock.patch.object(sys, 'argv', arguments):
                self.assertEqual(main._should_start_in_shadow_mode(True), shadow)
                self.assertFalse(main._should_start_in_shadow_mode(False))

    def test_existing_enabled_login_entry_gains_the_startup_argument(self):
        path = Path(linux_desktop.autostart_path())
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('[Desktop Entry]\nExec=/opt/new.AppImage\nOnlyShowIn=KDE;\n', encoding='utf-8')
        self.assertTrue(self.sync())
        lines = path.read_text(encoding='utf-8').splitlines()
        self.assertIn('Exec=/opt/new.AppImage --autostart', lines)
        self.assertIn('OnlyShowIn=KDE;', lines)

    def test_moved_appimage_repairs_enabled_entry_and_preserves_desktop_options(self):
        linux_desktop.set_autostart(True, '/opt/old.AppImage')
        path = Path(linux_desktop.autostart_path())
        with path.open('a', encoding='utf-8') as stream:
            stream.write('X-GNOME-Autostart-Delay=12\nOnlyShowIn=GNOME;\n')
        self.assertTrue(self.sync())
        content = path.read_text(encoding='utf-8')
        self.assertIn('Exec=/opt/new.AppImage', content)
        self.assertNotIn('old.AppImage', content)
        self.assertIn('X-GNOME-Autostart-Delay=12', content)
        self.assertIn('OnlyShowIn=GNOME;', content)

    def test_os_disabled_entry_is_not_reenabled_by_saved_settings(self):
        for marker in ('Hidden=true', 'X-GNOME-Autostart-enabled=false'):
            with self.subTest(marker=marker):
                path = Path(linux_desktop.autostart_path())
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('[Desktop Entry]\nExec=/opt/old.AppImage\n' + marker + '\n', encoding='utf-8')
                previous = path.read_bytes()
                self.assertFalse(self.sync())
                self.assertEqual(path.read_bytes(), previous)
                self.assertFalse(self.window.config['autostart'])
                self.window.config['autostart'] = True

    def test_missing_enabled_entry_is_restored(self):
        self.assertTrue(self.sync())
        self.assertIn('Exec=/opt/new.AppImage', Path(linux_desktop.autostart_path()).read_text())

    def test_missing_disabled_entry_stays_absent(self):
        self.window.config['autostart'] = False
        self.assertFalse(self.sync())
        self.assertFalse(Path(linux_desktop.autostart_path()).exists())

    def test_matching_entry_is_not_rewritten(self):
        linux_desktop.set_autostart(True, '/opt/new.AppImage')
        with mock.patch.object(linux_desktop, '_write_entry') as write:
            self.assertTrue(self.sync())
        write.assert_not_called()

    def test_failed_repair_preserves_existing_entry_and_does_not_stop_startup(self):
        linux_desktop.set_autostart(True, '/opt/old.AppImage')
        path = Path(linux_desktop.autostart_path())
        previous = path.read_bytes()
        import atomic_storage
        with mock.patch.object(atomic_storage.os, 'replace', side_effect=OSError('read-only directory')):
            self.assertTrue(self.sync())
        self.assertEqual(path.read_bytes(), previous)


class DesktopEntryInstallTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix="cnt_startup_")
        patcher = mock.patch.dict(
            os.environ,
            {"XDG_DATA_HOME": self.temp_dir, "XDG_CONFIG_HOME": self.temp_dir},
            clear=False,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_entry_is_written_on_first_run(self):
        with mock.patch.object(main.portable_paths, "public_executable_path", return_value="/opt/cnt"):
            with mock.patch.object(linux_desktop, "install_icon") as install_icon:
                main._install_linux_desktop_entry()

        path = linux_desktop.application_entry_path()
        self.assertTrue(os.path.isfile(path))
        with open(path, encoding="utf-8") as handle:
            self.assertIn("Exec=/opt/cnt", handle.read())
        install_icon.assert_called_once()

    def test_unchanged_entry_is_not_rewritten(self):
        with mock.patch.object(main.portable_paths, "public_executable_path", return_value="/opt/cnt"):
            with mock.patch.object(linux_desktop, "install_icon"):
                main._install_linux_desktop_entry()
                with mock.patch.object(linux_desktop, "install_desktop_entry") as install:
                    main._install_linux_desktop_entry()

        install.assert_not_called()

    def test_a_moved_executable_rewrites_the_entry(self):
        """A new AppImage lives at a new path; the launcher must follow it."""
        with mock.patch.object(linux_desktop, "install_icon"):
            with mock.patch.object(main.portable_paths, "public_executable_path", return_value="/opt/old.AppImage"):
                main._install_linux_desktop_entry()
            with mock.patch.object(main.portable_paths, "public_executable_path", return_value="/opt/new.AppImage"):
                main._install_linux_desktop_entry()

        with open(linux_desktop.application_entry_path(), encoding="utf-8") as handle:
            content = handle.read()
        self.assertIn("Exec=/opt/new.AppImage", content)
        self.assertNotIn("old.AppImage", content)

    def test_a_failure_never_stops_startup(self):
        with mock.patch.object(main.portable_paths, "public_executable_path", side_effect=OSError("no path")):
            main._install_linux_desktop_entry()  # must not raise


class IconConversionTest(unittest.TestCase):
    def test_ico_is_converted_to_png(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with mock.patch.dict(os.environ, {"XDG_DATA_HOME": temp_dir}, clear=False):
                target = linux_desktop.install_icon(str(ROOT / "src/icons" / "icon.ico"))

                self.assertTrue(target.endswith(".png"))
                from PIL import Image

                with Image.open(target) as image:
                    self.assertEqual(image.format, "PNG")
                    self.assertEqual(image.size, (256, 256))


class HighDpiTest(unittest.TestCase):
    def test_linux_enables_high_dpi_before_the_application_exists(self):
        source = (ROOT / "src/main.py").read_text(encoding="utf-8")
        scaling_at = source.index("AA_EnableHighDpiScaling")
        app_at = source.index("app = QApplication([])")

        self.assertLess(scaling_at, app_at)

    def test_desktop_file_name_is_set_for_the_dock_icon(self):
        source = (ROOT / "src/main.py").read_text(encoding="utf-8")
        self.assertIn("app.setDesktopFileName(", source)


class TrayFallbackTest(unittest.TestCase):
    def test_minimize_without_a_tray_keeps_the_window_reachable(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        import main

        window = SimpleNamespace(has_tray=lambda: False,
                                 minimize_to_taskbar=Mock(), hide=Mock())
        main.DarkThemeApp.minimize_to_tray(window)
        window.minimize_to_taskbar.assert_called_once_with()
        window.hide.assert_not_called()

    def test_closing_without_a_tray_quits_instead_of_vanishing(self):
        from types import SimpleNamespace
        # A desktop extension can appear while cleanup is in progress.
        window = SimpleNamespace(force_quit=False, has_tray=mock.Mock(side_effect=[False, True]),
                                 minimize_to_tray=mock.Mock(), save_config=mock.Mock())
        event = mock.Mock()
        with (mock.patch.object(main, 'QApplication') as qt,
              mock.patch('ocr_readiness.SERVICE.shutdown') as shutdown,
              mock.patch('mode_coordinator.stop_active_mode')):
            qt.instance.return_value.thread.return_value.loopLevel.return_value = 1
            main.DarkThemeApp.closeEvent(window, event)
        window.has_tray.assert_called_once_with()
        self.assertTrue(window.force_quit)
        window.minimize_to_tray.assert_not_called()
        window.save_config.assert_called_once_with()
        shutdown.assert_called_once_with()
        event.accept.assert_called_once_with()
        event.ignore.assert_not_called()
        qt.instance.return_value.quit.assert_called_once_with()

    def test_tray_close_uses_one_snapshot_and_keeps_background_services(self):
        from types import MethodType, SimpleNamespace
        window = SimpleNamespace(force_quit=False, has_tray=mock.Mock(side_effect=[True, False]),
                                 hide=mock.Mock(), minimize_to_taskbar=mock.Mock(),
                                 _set_macos_dock_visible=mock.Mock())
        window.minimize_to_tray = MethodType(main.DarkThemeApp.minimize_to_tray, window)
        event = mock.Mock()
        with (mock.patch.object(platform_support, 'IS_MAC', False),
              mock.patch.object(main, 'QApplication') as qt,
              mock.patch('ocr_readiness.SERVICE.shutdown') as shutdown):
            main.DarkThemeApp.closeEvent(window, event)
        window.has_tray.assert_called_once_with()
        self.assertFalse(window.force_quit)
        window.hide.assert_called_once_with()
        window.minimize_to_taskbar.assert_not_called()
        event.ignore.assert_called_once_with()
        shutdown.assert_not_called()
        qt.instance.return_value.quit.assert_not_called()


class StartupOrderTest(unittest.TestCase):
    def test_desktop_entry_is_installed_before_the_window(self):
        """The first run opens a modal welcome dialog; the launcher entry must
        not wait for the user to dismiss it."""
        tree = ast.parse((ROOT / "src/main.py").read_text(encoding="utf-8"))
        startup = next(node for node in tree.body if isinstance(node, ast.If)
                       and ast.unparse(node.test) == "__name__ == '__main__'")

        def calls_desktop_install(statement):
            return any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                       and node.func.id == "_install_linux_desktop_entry" for node in ast.walk(statement))

        install = next(statement for statement in startup.body if calls_desktop_install(statement))
        create = next(statement for statement in startup.body if isinstance(statement, ast.Assign)
                      and any(isinstance(target, ast.Name) and target.id == "window" for target in statement.targets))
        self.assertIsInstance(create.value, ast.Call)
        self.assertIsInstance(create.value.func, ast.Name)
        self.assertIn(create.value.func.id, ("DarkThemeApp", "_open_startup_main_window"))
        # Execute these startup steps in their real order. Looking for the
        # name in the source also matches its definition and misses moved calls.
        sequence = [statement for statement in startup.body if statement is install or statement is create]
        code = compile(ast.Module(body=sequence, type_ignores=[]), str(ROOT / "src/main.py"), "exec")
        events = []
        created_window = object()

        def open_window():
            events.append("window")
            return created_window

        mocked = {"platform_support": mock.Mock(IS_LINUX=True),
                  "_install_linux_desktop_entry": lambda: events.append("desktop"),
                  create.value.func.id: open_window}
        exec(code, mocked)
        self.assertEqual(events, ["desktop", "window"])
        self.assertIs(mocked["window"], created_window)


if __name__ == "__main__":
    unittest.main()
