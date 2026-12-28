from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts.build_verisight_skill_zip import EXPECTED_FILES, build_skill_zip


ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / "integrations" / "agensi"
CALCULATOR = SKILL_DIR / "scripts" / "calculate_exposure.py"


class AgensiSkillPackageTests(unittest.TestCase):
    def test_required_frontmatter_preserves_skill_name(self) -> None:
        content = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(content.startswith("---\n"))
        frontmatter = content.split("---\n", 2)[1]
        self.assertIn("name: verisight-case-evidence-review", frontmatter)
        self.assertIn("description:", frontmatter)

    def test_standard_package_files_exist(self) -> None:
        for relative in EXPECTED_FILES:
            with self.subTest(path=relative):
                self.assertTrue((SKILL_DIR / relative).is_file())
        self.assertTrue((SKILL_DIR / "README.md").is_file())

    def test_skill_has_human_review_and_safety_boundaries(self) -> None:
        content = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8").lower()
        self.assertIn("not a legal opinion", content)
        self.assertIn("human", content)
        self.assertIn("signature", content)
        self.assertIn("provenance", content)
        self.assertIn("qualified human", content)
        self.assertIn("privileged", content)

    def test_skill_discloses_buyer_agent_data_flow_and_tool_free_default(self) -> None:
        content = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8").lower()
        self.assertIn("runs inside the buyer's connected ai agent", content)
        self.assertIn("does not require or configure any agensi tool", content)
        self.assertIn("model provider", content)
        self.assertIn("tool-free use does not mean local-only processing", content)
        self.assertIn("tool provider", content)
        script = (SKILL_DIR / "scripts" / "calculate_exposure.py").read_text(encoding="utf-8").lower()
        self.assertNotIn("requests.", script)
        self.assertNotIn("urllib.request", script)

    def test_pdf_page_mapping_and_scan_limits_are_explicit(self) -> None:
        content = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8").lower()
        rules = (SKILL_DIR / "references" / "evidence-rules.md").read_text(encoding="utf-8").lower()
        verification = (SKILL_DIR / "references" / "verification-rules.md").read_text(encoding="utf-8").lower()
        self.assertIn("page not verified", content)
        self.assertIn("one-based pdf page index", content)
        self.assertIn("printed page label", content)
        self.assertIn("scanned", content)
        self.assertIn("page not verified", rules)
        self.assertIn("ocr", rules)
        self.assertIn("page not verified", verification)

    def test_pdf_template_placeholders_allow_unverified_page_mapping(self) -> None:
        ledger = (SKILL_DIR / "templates" / "evidence-ledger.md").read_text(encoding="utf-8").lower()
        memo = (SKILL_DIR / "templates" / "forensic-memo.md").read_text(encoding="utf-8").lower()
        self.assertIn("page not verified", ledger)
        self.assertIn("printed label", ledger)
        self.assertIn("page not verified", memo)
        self.assertIn("extraction method", memo)

    def test_skill_explicitly_disclaims_legal_advice_and_signature_authentication(self) -> None:
        content = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8").lower()
        self.assertIn("does not provide legal advice", content)
        self.assertIn("does not authenticate signatures", content)

    def test_zip_is_flat_and_contains_only_the_eight_package_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "verisight-skill.zip"
            self.assertEqual(output, build_skill_zip(ROOT, output))
            with zipfile.ZipFile(output) as archive:
                self.assertIsNone(archive.testzip())
                self.assertEqual(set(EXPECTED_FILES), set(archive.namelist()))
                self.assertIn(
                    "name: verisight-case-evidence-review",
                    archive.read("SKILL.md").decode("utf-8"),
                )
                self.assertNotIn("README.md", archive.namelist())

    def test_scan_workflow_is_capability_first_and_no_unapproved_install(self) -> None:
        content = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8").lower()
        self.assertIn("no native text extracted", content)
        self.assertIn("local/offline pdf renderer", content)
        self.assertIn("do not install packages", content)
        self.assertIn("actual image/vision capability", content)
        self.assertIn("user-supplied screenshot observation", content)
        self.assertIn("cloud/external ocr", content)

    def test_extraction_provenance_distinguishes_agent_and_user_observations(self) -> None:
        rules = (SKILL_DIR / "references" / "evidence-rules.md").read_text(encoding="utf-8").lower()
        ledger = (SKILL_DIR / "templates" / "evidence-ledger.md").read_text(encoding="utf-8").lower()
        self.assertIn("local rendered page image inspected by agent", rules)
        self.assertIn("user-supplied screenshot observation", rules)
        self.assertIn("human transcription", rules)
        self.assertIn("inspection not completed", rules)
        self.assertIn("extraction / observation provenance", ledger)

    def test_final_output_integrity_gate_covers_citations_statuses_and_completeness(self) -> None:
        rules = (SKILL_DIR / "references" / "verification-rules.md").read_text(encoding="utf-8").lower()
        memo = (SKILL_DIR / "templates" / "forensic-memo.md").read_text(encoding="utf-8").lower()
        self.assertIn("final output integrity gate", rules)
        self.assertIn("page bounds", rules)
        self.assertIn("quotation fidelity", rules)
        self.assertIn("citation-to-claim mapping", rules)
        self.assertIn("output completeness", rules)
        self.assertIn("final output integrity self-check", memo)

    def test_checklist_and_memo_use_one_status_vocabulary(self) -> None:
        skill = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8").lower()
        checklist = (SKILL_DIR / "templates" / "investigation-checklist.md").read_text(encoding="utf-8").lower()
        memo = (SKILL_DIR / "templates" / "forensic-memo.md").read_text(encoding="utf-8").lower()
        statuses = ("open", "proven", "not_proven", "escalated")
        for token in statuses:
            with self.subTest(status=token):
                self.assertIn(f"`{token}`", skill)
                self.assertIn(f"`{token}`", checklist)
                self.assertIn(token, memo)
        self.assertIn("[open / proven / not_proven / escalated]", memo)
        self.assertNotIn("partly supported / proven / not proven", checklist)

    def run_calculator(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(CALCULATOR), *args],
            capture_output=True,
            check=False,
            text=True,
        )

    def test_claim_above_cap_returns_delta_and_multiple(self) -> None:
        result = self.run_calculator(
            "--cap", "4187500", "--claim", "9127500", "--currency", "USD"
        )
        self.assertEqual(0, result.returncode, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual("4940000.00", data["outputs"]["amount_above_cap_arithmetic"])
        self.assertEqual("2.18", data["outputs"]["claim_to_cap_multiple"])
        self.assertEqual(
            "arithmetic_only_not_independently_verified", data["status"]
        )
        self.assertTrue(
            any(
                "not a determination of legal exposure" in line.lower()
                for line in data["interpretation_limits"]
            )
        )

    def test_claim_below_cap_has_no_amount_above_cap(self) -> None:
        result = self.run_calculator("--cap", "100", "--claim", "75")
        self.assertEqual(0, result.returncode, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual("-25.00", data["outputs"]["claim_minus_cap_arithmetic"])
        self.assertEqual("0.00", data["outputs"]["amount_above_cap_arithmetic"])

    def test_zero_cap_is_handled_without_division_error(self) -> None:
        result = self.run_calculator("--cap", "0", "--claim", "25")
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIsNone(json.loads(result.stdout)["outputs"]["claim_to_cap_multiple"])

    def test_more_than_two_decimal_places_is_rejected(self) -> None:
        result = self.run_calculator("--cap", "1.001", "--claim", "20")
        self.assertNotEqual(0, result.returncode)
        self.assertIn("at most two decimal places", result.stderr)

    def test_malformed_grouping_and_out_of_range_amount_are_rejected(self) -> None:
        malformed = self.run_calculator("--cap", "1,000", "--claim", "20")
        self.assertNotEqual(0, malformed.returncode)
        oversized = self.run_calculator(
            "--cap", "1000000000000000000.00", "--claim", "20"
        )
        self.assertNotEqual(0, oversized.returncode)
        self.assertIn("supported amount range", oversized.stderr)

    def test_negative_amount_is_rejected(self) -> None:
        result = self.run_calculator("--cap", "-1", "--claim", "20")
        self.assertNotEqual(0, result.returncode)
        self.assertIn("cannot be negative", result.stderr)


if __name__ == "__main__":
    unittest.main()
