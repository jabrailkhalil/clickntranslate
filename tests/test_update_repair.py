import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import hashlib
import zipfile


ROOT = Path(__file__).resolve().parents[1]


def _elevated_windows_session():
    if os.name != "nt":
        return False
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


@unittest.skipUnless(_elevated_windows_session(),
                     "The update repair tool needs an elevated Windows session")
class TestUpdateRepair(unittest.TestCase):
    def test_repair_installs_full_package_and_keeps_user_data(self):
        powershell = shutil.which("powershell.exe") or shutil.which("powershell")
        self.assertIsNotNone(powershell)
        system_exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "whoami.exe"

        with tempfile.TemporaryDirectory(prefix="update_repair_e2e_") as temporary:
            temporary_path = Path(temporary)
            build_path = temporary_path / "ClicknTranslate-Update-Repair.exe"
            package_path = temporary_path / "ClicknTranslate-v1.5.1-win64.zip"
            install_root = temporary_path / "ClicknTranslate"
            inner_root = install_root / "app"
            data_root = install_root / "data"
            inner_root.mkdir(parents=True)
            data_root.mkdir()

            payload_root = temporary_path / "payload" / "ClicknTranslate"
            (payload_root / "app").mkdir(parents=True)
            shutil.copy2(system_exe, payload_root / "ClicknTranslate.exe")
            shutil.copy2(system_exe, payload_root / "app" / "ClicknTranslateApp.exe")
            (payload_root / "README.md").write_text("new package", encoding="utf-8")
            (payload_root / "Components").mkdir()
            (payload_root / "Components/state.sqlite").write_bytes(b"must not replace installed engines")
            (payload_root / "Components/unexpected.bin").write_bytes(b"must not install")
            with zipfile.ZipFile(package_path, "w", zipfile.ZIP_DEFLATED) as archive:
                for item in payload_root.rglob("*"):
                    if item.is_file():
                        archive.write(item, item.relative_to(payload_root.parent))
            package_sha256 = hashlib.sha256(package_path.read_bytes()).hexdigest()

            build = subprocess.run(
                [
                    powershell,
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(ROOT / "tools" / "build_update_repair.ps1"),
                    "-Version",
                    "1.5.1.0",
                    "-OutputPath",
                    str(build_path),
                    "-PackageUrl",
                    package_path.as_uri(),
                    "-PackageSha256",
                    package_sha256,
                ],
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(build.returncode, 0, build.stderr)

            launcher_path = install_root / "ClicknTranslate.exe"
            shutil.copy2(system_exe, launcher_path)
            shutil.copy2(system_exe, inner_root / "ClicknTranslateApp.exe")
            shutil.copy2(system_exe, install_root / "unins000.exe")
            (install_root / "unins000.dat").write_text("uninstall metadata", encoding="utf-8")
            (data_root / "config.json").write_text("settings", encoding="utf-8")
            ocr_root = install_root / "ocr"
            translator_root = install_root / "translators"
            ocr_root.mkdir()
            translator_root.mkdir()
            (ocr_root / "language.bin").write_text("ocr package", encoding="utf-8")
            (translator_root / "model.bin").write_text("translation model", encoding="utf-8")
            store = install_root / "components"
            (store / "generations/one").mkdir(parents=True)
            (store / "state.sqlite").write_bytes(b"active model")
            (store / "generations/one/model.bin").write_bytes(b"managed model")
            (install_root / "README.md").write_text("old package", encoding="utf-8")
            repair_path = install_root / build_path.name
            shutil.copy2(build_path, repair_path)

            repaired = subprocess.run(
                [str(repair_path), "/silent"],
                cwd=install_root,
                capture_output=True,
                timeout=15,
            )

            self.assertEqual(repaired.returncode, 0)
            self.assertEqual(launcher_path.read_bytes(), system_exe.read_bytes())
            self.assertEqual((data_root / "config.json").read_text(encoding="utf-8"), "settings")
            self.assertEqual((ocr_root / "language.bin").read_text(encoding="utf-8"), "ocr package")
            self.assertEqual((store / "state.sqlite").read_bytes(), b"active model")
            self.assertEqual((store / "generations/one/model.bin").read_bytes(), b"managed model")
            self.assertFalse((store / "unexpected.bin").exists())
            self.assertEqual(
                (translator_root / "model.bin").read_text(encoding="utf-8"),
                "translation model",
            )
            self.assertEqual(
                (install_root / "unins000.dat").read_text(encoding="utf-8"),
                "uninstall metadata",
            )
            self.assertTrue((install_root / "unins000.exe").is_file())
            self.assertEqual((install_root / "README.md").read_text(encoding="utf-8"), "new package")
            self.assertTrue(repair_path.is_file())
            self.assertFalse(list(temporary_path.glob(".clickntranslate_repair_backup_*")))
            self.assertTrue(launcher_path.read_bytes().startswith(b"MZ"))

    def test_release_repair_keeps_installer_permissions(self):
        source = (ROOT / "tools" / "build_update_repair.ps1").read_text(encoding="utf-8")
        repair_source = (ROOT / "tools/launcher" / "ClicknTranslateUpdateRepair.cs").read_text(encoding="utf-8")
        repair_manifest = (ROOT / "tools/launcher" / "ClicknTranslateUpdateRepair.manifest").read_text(encoding="utf-8")
        self.assertIn("ClicknTranslateUpdateRepair.manifest", source)
        self.assertIn('level="requireAdministrator"', repair_manifest)
        self.assertIn('Verb = "runas"', repair_source)
        self.assertIn("CanWriteInstallRoot(installRoot)", repair_source)

    def test_release_repair_refuses_missing_digest_and_insecure_url_before_build(self):
        powershell = shutil.which("powershell.exe") or shutil.which("powershell")
        with tempfile.TemporaryDirectory(prefix="repair_validation_") as temporary:
            output = Path(temporary) / "repair.exe"
            cases = (
                ([], "Supply PackageSha256"),
                (["-PackageUrl", "https://example.com/release.zip"], "Supply PackageSha256"),
                (["-PackageUrl", "http://example.com/release.zip",
                  "-PackageSha256", "a" * 64], "HTTPS URL"),
            )
            for arguments, message in cases:
                with self.subTest(arguments=arguments):
                    result = subprocess.run(
                        [powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                         str(ROOT / "tools" / "build_update_repair.ps1"),
                         "-OutputPath", str(output), *arguments],
                        capture_output=True, encoding="oem", timeout=30,
                    )
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn(message, result.stderr)
                    self.assertFalse(output.exists())

    def test_checksum_failure_leaves_installed_version_untouched(self):
        powershell = shutil.which("powershell.exe") or shutil.which("powershell")
        self.assertIsNotNone(powershell)
        system_exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "whoami.exe"

        with tempfile.TemporaryDirectory(prefix="update_repair_checksum_") as temporary:
            temporary_path = Path(temporary)
            install_root = temporary_path / "ClicknTranslate"
            (install_root / "app").mkdir(parents=True)
            shutil.copy2(system_exe, install_root / "ClicknTranslate.exe")
            shutil.copy2(system_exe, install_root / "app" / "ClicknTranslateApp.exe")
            (install_root / "data").mkdir()
            (install_root / "data" / "config.json").write_text("keep me", encoding="utf-8")

            package_path = temporary_path / "invalid.zip"
            package_path.write_bytes(b"not a trusted update")
            repair_path = install_root / "ClicknTranslate-Update-Repair.exe"
            build = subprocess.run(
                [
                    powershell,
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(ROOT / "tools" / "build_update_repair.ps1"),
                    "-Version",
                    "1.5.1.0",
                    "-OutputPath",
                    str(repair_path),
                    "-PackageUrl",
                    package_path.as_uri(),
                    "-PackageSha256",
                    "0" * 64,
                ],
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(build.returncode, 0, build.stderr)

            launcher_before = (install_root / "ClicknTranslate.exe").read_bytes()
            repaired = subprocess.run([str(repair_path), "/silent"], timeout=15)

            self.assertEqual(repaired.returncode, 1)
            self.assertEqual((install_root / "ClicknTranslate.exe").read_bytes(), launcher_before)
            self.assertEqual(
                (install_root / "data" / "config.json").read_text(encoding="utf-8"),
                "keep me",
            )


if __name__ == "__main__":
    unittest.main()
