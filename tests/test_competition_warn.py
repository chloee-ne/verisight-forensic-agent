import json
import unittest

from competition_demo.run_demo import SAMPLES, run
from competition_demo.warn import model_warnings

PAGES = ["Section 4. The cap is USD 1.", "Draft. Unsigned."]
ROW = {"claim": "c", "page_number": 1, "quote": "The cap is USD 1."}


def reply(*items):
    return lambda prompt: json.dumps(list(items))


class CompetitionWarnTest(unittest.TestCase):
    def test_keyword_rules_flag_the_sample_traps(self):
        _, rows = run(SAMPLES / "hard_case.pdf", SAMPLES / "hard_candidates.json")
        kinds = {r["candidate_id"]: [w["kind"] for w in r.get("warnings", [])] for r in rows}
        self.assertEqual(kinds["h4"], ["draft", "exception"])
        self.assertEqual(kinds["h1"], [])
        self.assertEqual(kinds["h8"], ["draft", "exception"])

    def test_model_warning_needs_real_evidence(self):
        real = {"kind": "draft", "page_number": 2, "quote": "Unsigned."}
        fake = {"kind": "draft", "page_number": 2, "quote": "Cancelled."}
        self.assertEqual(model_warnings(reply(real, fake), PAGES, ROW), [real])

    def test_unreadable_reply_is_not_reported_as_clean(self):
        self.assertIsNone(model_warnings(lambda prompt: "sorry", PAGES, ROW))
