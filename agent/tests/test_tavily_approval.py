import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from agent_kit.tools import verify_external_source as v
from agent_kit.tools import quantify_damages as q


class TavilyApprovalTests(unittest.TestCase):
    def test_only_explicit_off_disables_approval(self):
        for value, expected in [("on", True), ("", True), ("onn", True), ("off", False), (" OFF ", False)]:
            with mock.patch.dict(os.environ, {"TAVILY_REQUIRE_QUERY_APPROVAL": value}):
                self.assertEqual(v.query_approval_required(), expected, value)

    def test_terminal_prompt(self):
        cases = [(True, False, "y", True), (True, False, "", False),
                 (False, False, "y", False), (True, True, "y", False)]
        for tty, auth, answer, expected in cases:
            with mock.patch.object(v.sys, "stdin") as stdin, \
                 mock.patch.object(v.sys, "stdout") as stdout, \
                 mock.patch.object(v, "reviewer_auth_required", return_value=auth), \
                 mock.patch("builtins.input", return_value=answer), mock.patch("builtins.print"):
                stdin.isatty.return_value = tty
                stdout.isatty.return_value = tty
                self.assertIs(v._ask_at_terminal("search", "public rate", []), expected)


class RateSourceTests(unittest.TestCase):
    def test_url_must_come_from_this_runs_log(self):
        url = "https://example.gov/rate"
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(ValueError):
                q._checked_rate_source(root, "run-1", url)
            run = Path(root) / "workspace" / "runs" / "run-1"
            run.mkdir(parents=True)
            (run / "external_verifications.jsonl").write_text(
                json.dumps({"cited_urls": [url]}) + "\n", encoding="utf-8"
            )
            self.assertEqual(q._checked_rate_source(root, "run-1", url), url)
            self.assertEqual(q._checked_rate_source(root, "run-1", None), "")


if __name__ == "__main__":
    unittest.main()
