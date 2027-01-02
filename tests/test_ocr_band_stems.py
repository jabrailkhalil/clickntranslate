"""Fast offscreen tests. No OCR engine, UI or network; run in a separate process."""

import unittest
from unittest.mock import patch


from PIL import Image
from PyQt5.QtWidgets import QApplication

import ocr_line_stems as ocr_stems


class TestConservativeRepairs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.image = Image.new("RGB", (192, 44), "black")
        self.vocal = "فَتَحَ الباب"

    def test_no_raster_for_excluded_cases(self):
        with patch.object(ocr_stems.raster, "_ink", side_effect=AssertionError):
            for text in (
                "",
                "الصورة على الشاشة",
                "مَكتوب هنا",
                "नया पाठ",
                "مرّة ثانية 123",
                "یک پیام",
                "قَصِير\nجِدًّا",
            ):
                self.assertEqual(ocr_stems.recover(self.image, text), text)
            self.assertEqual(ocr_stems.recover(self.image, self.vocal, lambda: True), self.vocal)
            self.image.info["transparency"] = (255, 0, 0)
            self.assertEqual(ocr_stems.recover(self.image, self.vocal), self.vocal)

    def test_flat_or_transparent_images_abstain(self):
        for image in (
            self.image,
            Image.new("L", (235, 44), 190),
            Image.new("RGBA", (235, 50), (25, 30, 40, 128)),
        ):
            before = image.tobytes()
            self.assertEqual(ocr_stems.recover(image, self.vocal), self.vocal)
            self.assertEqual(image.tobytes(), before)

    def test_only_real_gap_after_non_joiner(self):
        self.assertEqual(list(ocr_stems._splits("بعدغد", 2)), ["بعد غد"])
        self.assertEqual(list(ocr_stems._splits("بيت", 2)), [])
        self.assertEqual(list(ocr_stems._splits("بعد غد", 2)), ["بعد غد"])

    def test_unproven_candidate_does_not_replace_text(self):
        # Even if the vowel verifier returns its input, a new letter must
        # have strong, independent support before it can replace the source.
        ink = Image.new("L", self.image.size, 255)
        with (
            patch.object(ocr_stems.raster, "_ink", return_value=ink),
            patch.object(ocr_stems, "_fit", return_value=(0.20, 200)),
            patch.object(ocr_stems, "_forms", return_value=[self.vocal + "ل"]),
            patch.object(ocr_stems.raster, "verify", side_effect=lambda *a, **k: a[1]),
        ):
            self.assertEqual(ocr_stems.recover(self.image, self.vocal), self.vocal)

    def test_positive_requires_independent_confirmation(self):
        ink = Image.new("L", self.image.size, 255)
        proposal = "فَتَحَ البَاب"

        def validate(_image, candidate, metrics, cancel, native=False):
            metrics.update(fit=0.998, support=0.94, peak=23)
            return proposal

        with (
            patch.object(ocr_stems.raster, "_ink", return_value=ink),
            patch.object(ocr_stems, "_forms", return_value=["فَتَحَ الباب"]),
            patch.object(ocr_stems.raster, "verify", side_effect=validate),
        ):
            source = "فَتَحَ البباب"
            with patch.object(ocr_stems, "_fit", side_effect=[(0.84, 216), (0.998, 23)]):
                self.assertEqual(ocr_stems.recover(self.image, source), proposal)
            with patch.object(ocr_stems, "_fit", side_effect=[(0.84, 216), (0.998, 113)]):
                self.assertEqual(ocr_stems.recover(self.image, source), source)

    def test_cap_trials(self):
        ink = Image.new("L", self.image.size, 255)
        with (
            patch.object(ocr_stems.raster, "_ink", return_value=ink),
            patch.object(ocr_stems, "_fit", return_value=(0, 255)),
            patch.object(ocr_stems, "_forms", return_value=[self.vocal + ch for ch in "بتثجحخدذرز"]),
            patch.object(ocr_stems.raster, "verify", side_effect=lambda *a, **k: a[1]) as probe,
        ):
            self.assertEqual(ocr_stems.recover(self.image, self.vocal), self.vocal)
            self.assertEqual(probe.call_count, 6)


if __name__ == "__main__":
    unittest.main()
