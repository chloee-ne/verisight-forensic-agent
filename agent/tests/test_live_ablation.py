"""The --live ablation path, end to end, against the offline scripted model."""

from __future__ import annotations

import os
import shutil
import unittest
from pathlib import Path
from unittest import mock

from benchmark import run_live_ablation as ablation
from tests.support import (
    CHECKLIST,
    FACT,
    INITIAL,
    MEMO,
    READ,
    make_root,
    scripted,
)

# A memo whose only quote is not in any document.
INVENTED_MEMO = (
    "submit_memo",
    {
        **MEMO[1],
        "findings": [
            {
                **MEMO[1]["findings"][0],
                "citations": [
                    {
                        "document_id": "DOC-MINUTES",
                        "page": 1,
                        "quote": "The vendor admitted the system would fail",
                    }
                ],
            }
        ],
    },
)


READ_ALL = (
    "analyze_document",
    {"document_ids": list(INITIAL), "request": "readiness and who said it"},
)
# With verification on, a request is only allowed once every document is read.
ASK = (
    "request_evidence",
    {"item": "timing", "need": "Internal assessments dated before the decision."},
)


class LiveAblationTest(unittest.TestCase):
    def setUp(self) -> None:
        environment = mock.patch.dict(os.environ)
        environment.start()
        self.addCleanup(environment.stop)
        self.root, self.tmp = make_root()
        self.addCleanup(self.tmp.cleanup)
        # A case folder under a temporary cases/ directory, with the tiny documents.
        self.case_dir = self.root / "cases" / "case"
        shutil.copytree(self.root / "workspace/inbox", self.case_dir / "documents")
        (self.case_dir / "objective.md").write_text("Was the system ready?")
        for name, value in (
            ("CASES_DIR", self.root / "cases"),
            ("AGENT_ROOT", self.root),
        ):
            patch = mock.patch.object(ablation, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def run_both(self, off_actions: list, on_actions: list) -> dict:
        fake = scripted(self.root, off_actions + on_actions)
        return ablation.run_live_ablation(
            self.case_dir, self.root / "out", fake.client, turns=10
        )

    def test_both_passes_run_and_report_memo_citations(self) -> None:
        payload = self.run_both(
            [CHECKLIST, READ, INVENTED_MEMO], [CHECKLIST, READ_ALL, FACT, ASK]
        )
        off, on = payload["verification_off"], payload["verification_on"]
        # Verification off files the memo unchecked; the benchmark still catches it.
        self.assertEqual("answered", off["status"])
        self.assertEqual((0, 1), (off["memo_citations_valid"], off["memo_citations"]))
        self.assertEqual(0.0, off["citation_precision"])
        # Verification on stops for a person, so there is no memo to score.
        self.assertEqual("needs_input", on["status"])
        self.assertIsNone(on["citation_precision"])
        self.assertEqual(1, on["facts_recorded"])
        self.assertEqual(1.0, on["checklist_coverage"])
        self.assertNotEqual(off["run_id"], on["run_id"])
        self.assertTrue((self.root / "out" / "results.json").is_file())
        self.assertIn("n/a (no memo)", ablation.format_markdown(payload))

    def test_quote_that_is_on_the_page_counts_as_valid(self) -> None:
        payload = self.run_both([CHECKLIST, READ, MEMO], [CHECKLIST, READ_ALL, FACT, ASK])
        self.assertEqual(1.0, payload["verification_off"]["citation_precision"])
        self.assertEqual(1, payload["verification_off"]["memo_findings_traceable"])

    def test_run_that_reads_nothing_is_not_reported_as_a_result(self) -> None:
        with self.assertRaises(ablation.AblationError):
            self.run_both([CHECKLIST, INVENTED_MEMO], [])

    def test_case_outside_cases_directory_is_refused(self) -> None:
        with self.assertRaises(ablation.AblationError):
            ablation.run_live_ablation(
                Path(self.tmp.name) / "case", self.root / "out", None, turns=1
            )

    def test_env_file_does_not_override_existing_variables(self) -> None:
        path = self.root / ".env"
        path.write_text("# c\nMODEL_PROVIDER=openai # note\nCASE_ID='x'\n")
        os.environ.pop("MODEL_PROVIDER", None)
        ablation.load_env_file(path)
        self.assertEqual("openai", os.environ["MODEL_PROVIDER"])
        self.assertEqual("isolated-test-case", os.environ["CASE_ID"])


if __name__ == "__main__":
    unittest.main()
