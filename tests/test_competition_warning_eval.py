import unittest

from competition_demo.evaluate_warnings import (
    CHALLENGE_DATASET,
    DATASET,
    evaluate,
    load_cases,
)


class WarningEvaluationTest(unittest.TestCase):
    def test_development_set_has_30_unique_synthetic_cases(self):
        dataset = load_cases(DATASET)
        cases = dataset["cases"]
        self.assertEqual(len(cases), 30)
        self.assertEqual(len({case["id"] for case in cases}), 30)
        self.assertEqual(
            {case["category"] for case in cases},
            {"draft", "amended", "exception", "disputed", "none"},
        )
        self.assertIn("not_an_independent_holdout", dataset["dataset_status"])

    def test_evaluator_reports_per_kind_and_micro_metrics(self):
        result = evaluate(DATASET)
        self.assertEqual(result["case_count"], 30)
        self.assertIn("precision", result["micro"])
        self.assertIn("recall", result["micro"])
        self.assertIn("f1", result["micro"])
        self.assertEqual(
            set(result["by_kind"]),
            {"draft", "amended", "exception", "disputed"},
        )
        self.assertIsInstance(result["false_positives"], list)
        self.assertIsInstance(result["missed_warnings"], list)
        self.assertIn("not an independent holdout", result["interpretation"].lower())
        # Frozen development-fixture regression snapshot only.
        self.assertEqual(result["exact_case_matches"], 30)
        self.assertEqual(result["micro"]["tp"], 26)
        self.assertEqual(result["micro"]["fp"], 0)
        self.assertEqual(result["micro"]["fn"], 0)
        self.assertEqual(result["micro"]["precision"], 1.0)
        self.assertEqual(result["micro"]["recall"], 1.0)
        self.assertEqual(result["micro"]["f1"], 1.0)
        self.assertEqual(result["macro_f1"], 1.0)

    def test_challenge_set_is_separate_and_not_claimed_as_independent(self):
        dataset = load_cases(CHALLENGE_DATASET)
        cases = dataset["cases"]
        self.assertEqual(len(cases), 24)
        self.assertEqual(len({case["id"] for case in cases}), 24)
        self.assertEqual(
            {case["category"] for case in cases},
            {"draft", "amended", "exception", "disputed", "none"},
        )
        self.assertIn("not_independently_adjudicated", dataset["dataset_status"])
        self.assertNotEqual(
            {case["id"] for case in cases},
            {case["id"] for case in load_cases(DATASET)["cases"]},
        )

    def test_challenge_evaluator_reports_metrics_without_pinning_score(self):
        # This result is for inspection and error analysis. Do not tune rules
        # against this set and continue calling it a holdout.
        result = evaluate(CHALLENGE_DATASET)
        self.assertEqual(result["case_count"], 24)
        self.assertIn("precision", result["micro"])
        self.assertIn("recall", result["micro"])
        self.assertIn("f1", result["micro"])
        self.assertEqual(
            set(result["by_kind"]),
            {"draft", "amended", "exception", "disputed"},
        )
        self.assertIsInstance(result["false_positives"], list)
        self.assertIsInstance(result["missed_warnings"], list)
        self.assertIn("not an independent holdout", result["interpretation"].lower())

    def test_evaluation_is_deterministic(self):
        self.assertEqual(evaluate(DATASET), evaluate(DATASET))
        self.assertEqual(evaluate(CHALLENGE_DATASET), evaluate(CHALLENGE_DATASET))


if __name__ == "__main__":
    unittest.main()
