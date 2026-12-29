import json
import tempfile
import unittest
from pathlib import Path

from competition_demo.compare_warning_models import compare
from competition_demo.evaluate_warnings import CHALLENGE_DATASET, evaluate, load_cases


class WarningModelComparisonTest(unittest.TestCase):
    def test_compares_both_methods_on_every_challenge_case_and_preserves_raw_reply(self):
        prompts = []

        def fake_model(prompt):
            prompts.append(prompt)
            if "no party has signed this version" in prompt:
                return json.dumps([{
                    "kind": "draft",
                    "page_number": 2,
                    "quote": (
                        "Working copy for Section 4. Draft for review; "
                        "no party has signed this version."
                    ),
                }])
            return "[]"

        result = compare(CHALLENGE_DATASET, ask=fake_model, model_name="offline-test-model")

        self.assertEqual(len(prompts), 24)
        self.assertEqual(result["dataset"]["case_count"], 24)
        self.assertEqual(result["runtime"]["model"], "offline-test-model")
        self.assertEqual(
            result["summary"]["keyword_baseline"]["micro"],
            evaluate(CHALLENGE_DATASET)["micro"],
        )
        first = result["cases"][0]
        self.assertEqual(first["model_raw_response"], json.dumps([{
            "kind": "draft",
            "page_number": 2,
            "quote": (
                "Working copy for Section 4. Draft for review; "
                "no party has signed this version."
            ),
        }]))
        self.assertEqual(
            first["model_warnings_after_quote_validation"][0]["kind"], "draft"
        )
        self.assertTrue(first["model_validation"]["parse_succeeded"])
        self.assertEqual(result["summary"]["model_parse_failures"], 0)

    def test_unverifiable_model_quotes_are_rejected_and_diagnosed(self):
        raw = json.dumps([{
            "kind": "disputed",
            "page_number": 1,
            "quote": "This fabricated sentence is not on the page.",
        }])
        result = compare(
            CHALLENGE_DATASET,
            ask=lambda prompt: raw,
            model_name="offline-test-model",
        )
        first = result["cases"][0]
        self.assertEqual(first["model_raw_response"], raw)
        self.assertEqual(first["model_warnings_after_quote_validation"], [])
        self.assertEqual(
            first["model_validation"]["rejected_by_reason"]["quote_not_found_on_page"],
            1,
        )

    def test_malformed_warning_fields_are_rejected_without_crashing(self):
        raw = json.dumps([{
            "kind": [],
            "page_number": 1,
            "quote": "Some text",
        }])
        result = compare(
            CHALLENGE_DATASET,
            ask=lambda prompt: raw,
            model_name="offline-test-model",
        )
        first = result["cases"][0]
        self.assertEqual(first["model_warnings_after_quote_validation"], [])
        self.assertEqual(
            first["model_validation"]["rejected_by_reason"]["invalid_kind"], 1
        )

    def test_refuses_to_send_a_dataset_not_marked_synthetic(self):
        dataset = load_cases(CHALLENGE_DATASET)
        dataset["dataset_status"] = "unreviewed_external_documents"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "dataset.json"
            path.write_text(json.dumps(dataset), encoding="utf-8")
            called = []
            with self.assertRaisesRegex(ValueError, "Refusing to send"):
                compare(path, ask=lambda prompt: called.append(prompt) or "[]")
            self.assertEqual(called, [])


if __name__ == "__main__":
    unittest.main()
