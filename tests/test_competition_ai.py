import json
import unittest

from competition_demo.ai_run import parse, run
from competition_demo.run_demo import SAMPLES


def fake(*replies):
    queue = list(replies)
    return lambda prompt: queue.pop(0)


def item(page, quote):
    return {"claim": "c", "page_number": page, "quote": quote}


class CompetitionAiTest(unittest.TestCase):
    def test_wrong_page_is_retried_and_fixed(self):
        quote = "the shipment arrived on 19 May 2026."
        _, rows = run(fake(json.dumps([item(1, quote)]), json.dumps([item(2, quote)]), "[]"))
        self.assertEqual((rows[0]["status"], rows[0]["attempt"]), ("exact_match", 2))

    def test_warning_pass_accepts_kind_and_verbatim_evidence(self):
        warning = {
            "kind": "draft",
            "page_number": 4,
            "quote": "Draft Amendment No. 2. Unsigned and not in force.",
        }
        candidate = item(4, "The limit in Section 4 is raised to USD 84,000.")
        _, rows = run(
            fake(json.dumps([candidate]), json.dumps([warning])),
            pdf=SAMPLES / "hard_case.pdf",
        )
        self.assertEqual(rows[0]["status"], "exact_match")
        self.assertEqual(rows[0]["warnings"], [warning])

    def test_model_can_abstain(self):
        _, rows = run(fake(json.dumps([item(9, "made up")]), "[]"))
        self.assertEqual(rows[0]["status"], "no_evidence")

    def test_bad_types_do_not_crash(self):
        _, rows = run(fake(json.dumps([item("1", None)]), json.dumps([item(True, "x")])))
        self.assertEqual(rows[0]["status"], "invalid_candidate")

    def test_fenced_reply_is_parsed(self):
        self.assertEqual(parse('```json\n[{"a": 1}]\n```'), [{"a": 1}])

    def test_unreadable_replies_do_not_crash(self):
        self.assertIsNone(parse("I cannot help"))
        self.assertIsNone(parse('[{"a": 1},]'))
        self.assertEqual(parse('<think>[PAGE 3]</think> see [PAGE 1] [{"a": 1}]'), [{"a": 1}])

    def test_unreadable_retry_is_not_counted_as_abstaining(self):
        _, rows = run(fake(json.dumps([item(9, "made up")]), "sorry"))
        self.assertEqual(rows[0]["status"], "invalid_candidate")
