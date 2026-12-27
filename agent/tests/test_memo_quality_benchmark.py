"""Offline tests for cross-document conflict and fact-extraction benchmark."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from benchmark.evaluate_memo_quality import evaluate


class MemoQualityBenchmarkTest(unittest.TestCase):
    def setUp(self) -> None:
        fixture = Path(__file__).parents[1] / "benchmark" / "memo_quality_sample.json"
        self.data = json.loads(fixture.read_text(encoding="utf-8"))

    def test_synthetic_fixture_covers_all_required_dimensions(self) -> None:
        result = evaluate(self.data)
        self.assertEqual(
            {"date", "amount", "scope", "status", "responsibility"},
            set(result["by_dimension"]),
        )
        self.assertEqual(7, result["conflict_detection"]["examples_total"])
        self.assertEqual(5, result["fact_extraction"]["fields_total"])

    def test_conflict_metrics_count_abstentions_as_misses(self) -> None:
        metrics = evaluate(self.data)["conflict_detection"]
        self.assertEqual(6, metrics["examples_answered"])
        self.assertEqual(0.8571, metrics["coverage"])
        self.assertEqual(4, metrics["correct_labels"])
        self.assertEqual(0.5714, metrics["accuracy_including_abstentions_as_incorrect"])
        self.assertEqual(0.6667, metrics["contradiction_precision"])
        self.assertEqual(0.5, metrics["contradiction_recall"])

    def test_fact_extraction_uses_strict_value_matching(self) -> None:
        result = evaluate(self.data)["fact_extraction"]
        self.assertEqual(5, result["fields_total"])
        self.assertEqual(3, result["fields_exact_match"])
        self.assertEqual(2, result["fields_mismatch"])
        self.assertEqual(0.6, result["exact_match_rate"])

    def test_whitespace_and_case_are_normalized_but_units_and_punctuation_are_not(self) -> None:
        data = {
            **self.data,
            "fact_checks": [
                {
                    "id": "normalized",
                    "dimension": "amount",
                    "field": "amount",
                    "expected_value": " USD 125000 ",
                    "system_value": "usd   125000",
                },
                {
                    "id": "unit-mismatch",
                    "dimension": "amount",
                    "field": "amount",
                    "expected_value": "USD 125,000",
                    "system_value": "USD 125000",
                },
            ],
        }
        result = evaluate(data)["fact_extraction"]
        self.assertEqual(1, result["fields_exact_match"])
        self.assertEqual(0.5, result["exact_match_rate"])

    def test_duplicate_ids_are_rejected_across_examples_and_fact_checks(self) -> None:
        data = {
            **self.data,
            "fact_checks": [
                {
                    "id": self.data["examples"][0]["id"],
                    "dimension": "date",
                    "field": "approval_date",
                    "expected_value": "2026-03-03",
                    "system_value": "2026-03-03",
                }
            ],
        }
        with self.assertRaisesRegex(ValueError, "duplicate"):
            evaluate(data)

    def test_sources_must_come_from_two_distinct_documents(self) -> None:
        data = json.loads(json.dumps(self.data))
        data["examples"][0]["sources"][1]["document_id"] = data["examples"][0]["sources"][0]["document_id"]
        with self.assertRaisesRegex(ValueError, "two distinct documents"):
            evaluate(data)

    def test_invalid_dimension_is_rejected(self) -> None:
        data = json.loads(json.dumps(self.data))
        data["examples"][0]["dimension"] = "personality"
        with self.assertRaisesRegex(ValueError, "invalid dimension"):
            evaluate(data)

    def test_empty_benchmark_uses_null_ratios(self) -> None:
        empty = {
            "schema_version": 1,
            "scope": "cross_document_conflict_detection",
            "annotation_status": "synthetic_demo",
            "examples": [],
            "fact_checks": [],
        }
        result = evaluate(empty)
        self.assertIsNone(result["conflict_detection"]["accuracy_including_abstentions_as_incorrect"])
        self.assertIsNone(result["conflict_detection"]["contradiction_recall"])
        self.assertIsNone(result["fact_extraction"]["exact_match_rate"])


if __name__ == "__main__":
    unittest.main()
