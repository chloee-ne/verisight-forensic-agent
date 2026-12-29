import unittest

from competition_demo.make_sample import PAGES, build
from competition_demo.run_demo import SAMPLES, report, run


class CompetitionDemoTest(unittest.TestCase):
    def test_every_candidate_gets_the_expected_status(self):
        _, rows = run()
        for row in rows:
            with self.subTest(row["candidate_id"]):
                self.assertEqual(row["status"], row["expected"])

    def test_committed_pdf_matches_its_generator(self):
        self.assertEqual((SAMPLES / "case.pdf").read_bytes(), build(PAGES))

    def test_report_escapes_model_text(self):
        row = {"claim": "<script>", "page_number": 1, "quote": "q", "status": "not_found"}
        self.assertNotIn("<script>", report("0" * 64, [row]))
