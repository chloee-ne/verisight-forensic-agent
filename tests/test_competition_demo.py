import unittest

from competition_demo.make_sample import HARD_PAGES, PAGES, build
from competition_demo.run_demo import SAMPLES, report, run


class CompetitionDemoTest(unittest.TestCase):
    def test_every_candidate_gets_the_expected_status(self):
        _, rows = run()
        for row in rows:
            with self.subTest(row["candidate_id"]):
                self.assertEqual(row["status"], row["expected"])

    def test_committed_pdf_matches_its_generator(self):
        self.assertEqual((SAMPLES / "case.pdf").read_bytes(), build(PAGES))

    def test_hard_case_gets_the_expected_statuses(self):
        pdf = SAMPLES / "hard_case.pdf"
        self.assertEqual(pdf.read_bytes(), build(HARD_PAGES))
        _, rows = run(pdf, SAMPLES / "hard_candidates.json")
        for row in rows:
            with self.subTest(row["candidate_id"]):
                self.assertEqual(row["status"], row["expected"])

    def test_report_distinguishes_text_match_from_claim_support(self):
        row = {
            "claim": "The cap is USD 48,000.",
            "page_number": 1,
            "quote": "Total liability shall not exceed USD 48,000.",
            "status": "exact_match",
        }
        html = report("0" * 64, [row])
        self.assertIn("Text match", html)
        self.assertIn("does not prove that the claim is supported", html)
        self.assertNotIn("Verified", html)

    def test_report_escapes_model_text(self):
        row = {"claim": "<script>", "page_number": 1, "quote": "q", "status": "not_found"}
        self.assertNotIn("<script>", report("0" * 64, [row]))
