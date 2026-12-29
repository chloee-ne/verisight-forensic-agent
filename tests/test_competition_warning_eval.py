import unittest

from competition_demo.evaluate_warnings import DATASET, evaluate, load_cases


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
        # This is a regression snapshot for synthetic fixtures only, not a
        # quality, live-model, or independent-validation claim.
        self.assertEqual(result["exact_case_matches"], 30)
        self.assertEqual(result["micro"]["tp"], 26)
        self.assertEqual(result["micro"]["fp"], 0)
        self.assertEqual(result["micro"]["fn"], 0)
        self.assertEqual(result["micro"]["precision"], 1.0)
        self.assertEqual(result["micro"]["recall"], 1.0)
        self.assertEqual(result["micro"]["f1"], 1.0)
        self.assertEqual(result["macro_f1"], 1.0)

    def test_evaluation_is_deterministic(self):
        self.assertEqual(evaluate(DATASET), evaluate(DATASET))


if __name__ == "__main__":
    unittest.main()
