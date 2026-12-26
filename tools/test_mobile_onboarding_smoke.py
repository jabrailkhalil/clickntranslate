"""Replay the first-run UI observed by the Android 15 acceptance runner."""
import itertools
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from mobile_onboarding_smoke import Journey


class FirstRunFixture(Journey):
    def __init__(self, output, finish_enabled=True):
        super().__init__(SimpleNamespace(adb="adb", serial="emulator-5554",
                                        package="dev.clickn.translate.debug", output=output))
        self.step = 0
        self.tapped = []
        self.finish_enabled = finish_enabled

    def launch(self):
        pass

    def check_system_app_language(self, english_home):
        pass

    def run(self, *args):
        if args == ("shell", "getprop", "ro.kernel.qemu"):
            return b"1"
        if args == ("shell", "getprop", "ro.build.version.sdk"):
            return b"35"
        if args[:2] == ("shell", "dumpsys"):
            return b"  versionName=1.8.3\n"
        return b""

    def read_tree(self):
        titles = ("Interface language", "Choose a theme", "Choose your companion", "Languages and engines")
        index = self.step
        action = "Finish setup" if index == 3 else "Continue"
        tree = ET.Element("hierarchy")
        attrs = {"package": self.package, "bounds": "[8,14][120,62]"}
        for label in (f"Step {index + 1} of 4", titles[index]):
            ET.SubElement(tree, "node", {**attrs, "text": label})
        button = ET.SubElement(tree, "node", {**attrs, "clickable": "true", "enabled":
                               "false" if index == 3 and not self.finish_enabled else "true"})
        ET.SubElement(button, "node", {**attrs, "text": action})
        self.last_xml = ET.tostring(tree)
        return tree

    def tap(self, point):
        self.tapped.append(point)
        self.step += 1

    def screen(self, stage, *args, **kwargs):
        # Only the four first-run screen transitions use the fixture's real UI walk.
        if not stage.startswith("step-"):
            return
        return super().screen(stage, *args, **kwargs)


class OnboardingSmokeTest(unittest.TestCase):
    def test_journey_clicks_finish_on_the_current_fourth_screen(self):
        with TemporaryDirectory() as output, \
                patch("mobile_onboarding_smoke.time.monotonic", side_effect=itertools.count(step=10)), \
                patch("mobile_onboarding_smoke.time.sleep"):
            fixture = FirstRunFixture(Path(output))
            fixture.execute()
            self.assertEqual(fixture.stages, ["step-1", "step-2", "step-3", "step-4"])
            self.assertEqual(fixture.tapped, [(64, 38)] * 4)

    def test_journey_does_not_count_disabled_finish_as_success(self):
        with TemporaryDirectory() as output, \
                patch("mobile_onboarding_smoke.time.monotonic", side_effect=itertools.count(step=10)), \
                patch("mobile_onboarding_smoke.time.sleep"):
            fixture = FirstRunFixture(Path(output), finish_enabled=False)
            with self.assertRaisesRegex(RuntimeError, r"action 'Finish setup'"):
                fixture.execute()
            self.assertEqual(fixture.stages, ["step-1", "step-2", "step-3"])
            self.assertEqual(len(fixture.tapped), 3)
