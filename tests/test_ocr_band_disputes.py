import unittest
from types import SimpleNamespace
from ocr_line_guard import adds_one_mark, confirm, adjudicate


def page(text, score):
    return dict(text=[text], conf=[score], line_text=text)


class Test(unittest.TestCase):
    def setUp(self):
        self.worker = SimpleNamespace(line_dispute=None)

    def test_marks(self):
        self.assertTrue(adds_one_mark("Citta", "Città"))
        self.assertTrue(adds_one_mark("apres", "après"))
        for a, b in [
            ("tệ", "tê"),
            ("hè", "hé"),
            ("voie", "vois"),
            ("a", "!"),
            ("a", ""),
            ("naïf", "naif"),
            ("a", "ââ"),
            ("te", "tề"),
        ]:
            self.assertFalse(adds_one_mark(a, b))

    def test_arbitration(self):
        self.assertIsNone(confirm(self.worker, "fr", "ecole", [94], [page("école", 96)]))
        self.assertEqual(adjudicate(self.worker.line_dispute, "e\u0301cole"), "e\u0301cole")
        for bad in ["vole", "ecole", "École", ""]:
            self.assertEqual(adjudicate(self.worker.line_dispute, bad), "ecole")

    def test_bad_evidence(self):
        for conf in [-2, 0, 20, 101, float("nan")]:
            self.assertEqual(confirm(self.worker, "fr", "ecole", [94], [page("école", conf)]), "ecole")
            self.assertIsNone(self.worker.line_dispute)

    def test_scripts(self):
        self.assertEqual(confirm(self.worker, "ko", "바다", [35], [page("아다", 98)]), "바다")
        self.assertEqual(confirm(self.worker, "ja", "山田", [95], [page("川田", 96)]), "山田")
        self.assertIsNone(confirm(self.worker, "zh", "木头", [43], [page("米头", 95)]))
        self.assertEqual(adjudicate(self.worker.line_dispute, "木瓜"), "木头")


if __name__ == "__main__":
    unittest.main()
