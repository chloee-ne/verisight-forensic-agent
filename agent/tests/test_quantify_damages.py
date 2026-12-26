"""Regression tests for evidence-linked, fail-closed damages arithmetic."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from agent_kit.tools import quantify_damages


class FakeCase:
    def __init__(self, facts: list[dict], privileged: set[str] | None = None) -> None:
        self.data = {"facts": facts}
        self.privileged = privileged or set()

    def flagged(self, document_id: str) -> bool:
        return document_id in self.privileged


class QuantifyDamagesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.facts = [
            {
                "id": "F1",
                "document_id": "DOC-CONTRACT",
                "page": 8,
                "quote": "Total fees actually paid under SOW 001: USD 1,000.00.",
            },
            {
                "id": "F2",
                "document_id": "DOC-SCHEDULE",
                "page": 1,
                "quote": "Total claimed amount: $2,500.00.",
            },
        ]
        self.ctx = SimpleNamespace(
            root=self.root,
            run_id="run-demo-123",
            case=FakeCase(self.facts),
        )
        self.args = {
            "contract_cap_usd": 1000,
            "uncapped_claim_usd": 2500,
            "cap_fact_ids": ["F1"],
            "claim_fact_ids": ["F2"],
        }

    def test_supported_inputs_use_decimal_arithmetic_and_keep_provenance(self) -> None:
        result = quantify_damages.run(self.ctx, self.args)

        self.assertTrue(result["calculable"])
        self.assertEqual("$1,000.00", result["contract_cap_amount_usd"])
        self.assertEqual("$2,500.00", result["claimed_amount_usd"])
        self.assertEqual("$1,500.00", result["claimed_minus_cap_usd"])
        self.assertEqual("$1,500.00", result["amount_above_cap_arithmetic_usd"])
        self.assertEqual("2.50x", result["claimed_to_cap_ratio"])
        self.assertEqual(["F1"], result["cap_fact_ids"])
        self.assertEqual(["F2"], result["claim_fact_ids"])
        self.assertEqual("run-demo-123", result["run_id"])
        self.assertEqual(3, result["schema_version"])
        self.assertEqual("$1,500.00", result["display"]["amount_above_cap_arithmetic"])
        self.assertEqual(
            [{"fact_id": "F1", "document_id": "DOC-CONTRACT", "page": "8"}],
            result["sources"]["contract_cap"],
        )
        saved_path = (
            self.root / "workspace" / "runs" / "run-demo-123"
            / "damages_quantification.json"
        )
        saved = json.loads(saved_path.read_text())
        self.assertEqual("arithmetic_only", saved["calculation_type"])

    def test_unlinked_or_non_currency_quotes_fail_closed_without_output(self) -> None:
        self.ctx.case.data["facts"][1]["quote"] = "The total is 2500."
        result = quantify_damages.run(self.ctx, self.args)

        self.assertFalse(result["calculable"])
        self.assertIn("explicitly contains USD", result["reason"])
        self.assertFalse(
            (self.root / "workspace" / "runs" / "run-demo-123"
             / "damages_quantification.json").exists()
        )

    def test_malformed_thousands_separator_does_not_match_source_amount(self) -> None:
        self.ctx.case.data["facts"][1]["quote"] = "Total claimed amount: $25,00.00."
        args = dict(self.args, uncapped_claim_usd=2500)
        result = quantify_damages.run(self.ctx, args)

        self.assertFalse(result["calculable"])
        self.assertIn("explicitly contains USD", result["reason"])
        self.assertFalse(
            (self.root / "workspace" / "runs" / "run-demo-123"
             / "damages_quantification.json").exists()
        )

    def test_missing_source_fact_ids_fail_closed(self) -> None:
        args = dict(self.args, claim_fact_ids=[])
        result = quantify_damages.run(self.ctx, args)

        self.assertFalse(result["calculable"])
        self.assertIn("at least one supporting fact ID", result["reason"])

    def test_unknown_fact_id_fails_closed(self) -> None:
        args = dict(self.args, cap_fact_ids=["F999"])
        result = quantify_damages.run(self.ctx, args)

        self.assertFalse(result["calculable"])
        self.assertIn("not a recorded evidence fact", result["reason"])

    def test_privileged_source_fact_is_rejected(self) -> None:
        self.ctx.case.privileged.add("DOC-SCHEDULE")
        result = quantify_damages.run(self.ctx, self.args)

        self.assertFalse(result["calculable"])
        self.assertIn("confidential/privileged", result["reason"])

    def test_negative_nan_and_boolean_inputs_are_rejected(self) -> None:
        for bad in (-1, float("nan"), float("inf"), True):
            with self.subTest(value=bad):
                args = dict(self.args, contract_cap_usd=bad)
                result = quantify_damages.run(self.ctx, args)
                self.assertFalse(result["calculable"])

    def test_amount_below_cap_does_not_report_negative_amount_above_cap(self) -> None:
        self.ctx.case.data["facts"][0]["quote"] = "Paid fees: $2,500.00."
        self.ctx.case.data["facts"][1]["quote"] = "Claimed total: $1,000.00."
        args = {
            "contract_cap_usd": 2500,
            "uncapped_claim_usd": 1000,
            "cap_fact_ids": ["F1"],
            "claim_fact_ids": ["F2"],
        }
        result = quantify_damages.run(self.ctx, args)

        self.assertTrue(result["calculable"])
        self.assertEqual("-$1,500.00", result["claimed_minus_cap_usd"])
        self.assertEqual("$0.00", result["amount_above_cap_arithmetic_usd"])
        self.assertEqual("0.40x", result["claimed_to_cap_ratio"])

    def test_zero_cap_has_no_invented_zero_x_ratio(self) -> None:
        self.ctx.case.data["facts"][0]["quote"] = "Contract cap: $0.00."
        args = dict(self.args, contract_cap_usd=0)
        result = quantify_damages.run(self.ctx, args)

        self.assertTrue(result["calculable"])
        self.assertIsNone(result["claimed_to_cap_ratio"])

    def test_duplicate_fact_ids_are_rejected(self) -> None:
        args = dict(self.args, cap_fact_ids=["F1", "F1"])
        result = quantify_damages.run(self.ctx, args)

        self.assertFalse(result["calculable"])
        self.assertIn("duplicate", result["reason"])


if __name__ == "__main__":
    unittest.main()
