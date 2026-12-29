from __future__ import annotations

import json
import os
import unittest
from pathlib import Path
from unittest import mock

from agent_kit.settings import case_dir
from verification.verify_checklist import reference_path


AGENT_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = AGENT_ROOT.parent


class RepositoryLayoutTests(unittest.TestCase):
    def test_default_case_and_ground_truth_resolve_to_the_same_case_name(self) -> None:
        example = (AGENT_ROOT / ".env.example").read_text(encoding="utf-8")
        case_values = [
            line.split("=", 1)[1].strip()
            for line in example.splitlines()
            if line.startswith("CASE_DIR=")
        ]
        self.assertEqual(1, len(case_values), "Expected one CASE_DIR setting in .env.example.")

        with mock.patch.dict(
            os.environ,
            {"CASE_DIR": case_values[0], "GROUND_TRUTH_DIR": ""},
        ):
            selected_case = case_dir(AGENT_ROOT)
            selected_reference = reference_path(AGENT_ROOT)

        canonical_case = (REPOSITORY_ROOT / "cases" / "northbridge-v-caldera").resolve()
        canonical_reference = (
            REPOSITORY_ROOT / "ground_truth" / "northbridge-v-caldera.json"
        ).resolve()

        self.assertEqual(canonical_case, selected_case)
        self.assertTrue((selected_case / "objective.md").is_file())
        self.assertTrue((selected_case / "documents").is_dir())
        self.assertEqual(canonical_reference, selected_reference)
        self.assertTrue(selected_reference.is_file())

        reference = json.loads(selected_reference.read_text(encoding="utf-8"))
        self.assertIsInstance(reference.get("items"), list)
        self.assertGreater(len(reference["items"]), 0)


if __name__ == "__main__":
    unittest.main()
