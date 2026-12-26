"""Regression checks for the marketplace-oriented Agensi Skill package."""

from __future__ import annotations

import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / "integrations" / "agensi"
SKILL_FILE = SKILL_DIR / "SKILL.md"
CALCULATOR = SKILL_DIR / "scripts" / "calculate_exposure.py"


class AgensiSkillPackageTest(unittest.TestCase):
    def test_skill_has_valid_minimal_front_matter(self) -> None:
        content = SKILL_FILE.read_text(encoding="utf-8")
        self.assertTrue(content.startswith("---\n"))
        parts = content.split("---", 2)
        self.assertEqual(3, len(parts))
        front_matter = parts[1]

        name = re.search(r"^name:\s*([a-z0-9-]+)\s*$", front_matter, re.MULTILINE)
        description = re.search(
            r"^description:\s*(.+)$", front_matter, re.MULTILINE
        )
        self.assertIsNotNone(name)
        self.assertIsNotNone(description)
        self.assertEqual("verisight-case-evidence-review", name.group(1))
        self.assertGreater(len(description.group(1).strip()), 30)

    def test_all_referenced_package_files_exist(self) -> None:
        required = [
            SKILL_FILE,
            SKILL_DIR / "README.md",
            SKILL_DIR / "references" / "evidence-methodology.md",
            SKILL_DIR / "templates" / "evidence-ledger.md",
            SKILL_DIR / "templates" / "investigation-checklist.md",
            SKILL_DIR / "templates" / "investigation-memo.md",
            CALCULATOR,
        ]
        for path in required:
            with self.subTest(path=str(path.relative_to(ROOT))):
                self.assertTrue(path.is_file(), f"Missing package file: {path}")

    def test_skill_states_its_non_legal_advice_boundaries(self) -> None:
        content = SKILL_FILE.read_text(encoding="utf-8").lower()
        self.assertIn("not for legal advice", content)
        self.assertIn("do not decide liability", content)
        self.assertIn("human", content)
        self.assertIn("signature", content)

    def test_exposure_calculator_arithmetic_and_negative_inputs(self) -> None:
        spec = importlib.util.spec_from_file_location(
            "agensi_exposure_calculator", CALCULATOR
        )
        self.assertIsNotNone(spec)
        self.assertIsNotNone(spec.loader)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        self.assertEqual(75.0, module.calculate(100.0, 75.0))
        self.assertEqual(40.0, module.calculate(40.0, 75.0))
        self.assertEqual(0.0, module.calculate(0.0, 75.0))
        with self.assertRaises(ValueError):
            module.calculate(-1.0, 75.0)
        with self.assertRaises(ValueError):
            module.calculate(100.0, -1.0)


if __name__ == "__main__":
    unittest.main()
