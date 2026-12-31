from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from agent_kit import client as api_client
from agent_kit import settings
from agent_kit.tools import check_signatures, quantify_damages


def _provider_env(**overrides: str) -> dict[str, str]:
    env = dict(os.environ)
    for key in (
        "MODEL_PROVIDER",
        "MODEL_API_KEY",
        "MODEL_API_BASE_URL",
        "MODEL_API_MODEL",
        "MODEL_API_MODE",
        "NEBIUS_API_KEY",
        "GEMINI_API_KEY",
        "OPENAI_API_KEY",
        "TAVILY_API_KEY",
        "TAVILY_ENABLED",
    ):
        env.pop(key, None)
    env.update(overrides)
    return env

REPO_ROOT = Path(__file__).resolve().parents[2]


class MultiProviderClientTests(unittest.TestCase):
    def test_default_provider_is_meta(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=True):
            preset = api_client.resolve_provider()
            self.assertEqual("meta", preset.name)
            self.assertEqual("https://api.meta.ai/v1", preset.base_url)
            self.assertEqual("muse-spark-1.3", settings.model())

    def test_gemini_and_openai_presets_resolve_keys_and_defaults(self) -> None:
        with mock.patch.dict(
            os.environ, _provider_env(MODEL_PROVIDER="gemini", GEMINI_API_KEY="test-gem-key"), clear=True,
        ):
            self.assertEqual("gemini-2.5-flash", settings.model())
            c = api_client.make_client()
            self.assertIn("generativelanguage.googleapis.com", str(c.base_url))

        with mock.patch.dict(
            os.environ, _provider_env(MODEL_PROVIDER="openai", OPENAI_API_KEY="test-oai-key"), clear=True,
        ):
            self.assertEqual("gpt-4.1", settings.model())
            c = api_client.make_client()
            self.assertIn("api.openai.com", str(c.base_url))

    def test_ollama_works_without_api_key(self) -> None:
        with mock.patch.dict(os.environ, _provider_env(MODEL_PROVIDER="ollama"), clear=True):
            self.assertEqual("llama3.2-vision", settings.model())
            c = api_client.make_client()
            self.assertIn("127.0.0.1:11434", str(c.base_url))

    def test_invalid_provider_raises_value_error(self) -> None:
        with mock.patch.dict(os.environ, {"MODEL_PROVIDER": "unknown_xyz"}, clear=True):
            with self.assertRaises(ValueError):
                api_client.resolve_provider()


class FinancialSensitivityAndCsvTests(unittest.TestCase):
    def _make_ctx(self, root: Path) -> SimpleNamespace:
        facts = [
            {
                "id": "F1",
                "document_id": "NBI-00000086",
                "page": 4,
                "quote": "Aggregate liability shall not exceed fees paid of $4,187,500.",
            },
            {
                "id": "F2",
                "document_id": "NBI-00000593",
                "page": 2,
                "quote": "Total claimed ERP remediation damages equal $9,127,500.",
            },
        ]
        case = SimpleNamespace(
            data={"facts": facts},
            flagged=lambda doc_id: False,
        )
        return SimpleNamespace(root=root, run_id="run-sensitivity-test", case=case)

    def test_sensitivity_scenarios_breakdown_interest_and_csv(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ctx = self._make_ctx(root)
            result = quantify_damages.run(
                ctx,
                {
                    "contract_cap_usd": 4187500,
                    "uncapped_claim_usd": 9127500,
                    "cap_fact_ids": ["F1"],
                    "claim_fact_ids": ["F2"],
                    "direct_damages_usd": 5200000,
                    "annual_interest_rate_pct": 6.0,
                    "elapsed_years": 1.5,
                    "export_csv": True,
                },
            )
            self.assertTrue(result["calculable"])
            self.assertEqual("$5,200,000.00", result["damages_breakdown"]["direct_damages_usd"])
            self.assertEqual("$3,927,500.00", result["damages_breakdown"]["consequential_damages_usd"])
            self.assertEqual(3, len(result["sensitivity_scenarios"]))

            midpoint = result["sensitivity_scenarios"][1]
            self.assertEqual("$6,657,500.00", midpoint["principal_usd"])
            self.assertEqual("$599,175.00", midpoint["simple_interest_usd"])
            self.assertEqual("$7,256,675.00", midpoint["total_with_interest_usd"])

            csv_path = root / "workspace" / "runs" / "run-sensitivity-test" / "damages_reconciliation.csv"
            self.assertTrue(csv_path.is_file())
            with csv_path.open("r", encoding="utf-8") as handle:
                rows = list(csv.reader(handle))
            self.assertGreaterEqual(len(rows), 10)
            self.assertEqual("Section", rows[0][0])


class SignaturePreprocessingTests(unittest.TestCase):
    def test_preprocess_returns_bytes_and_metadata(self) -> None:
        pod_img = REPO_ROOT / "cases" / "meridian-invoice-audit" / "documents" / "pages" / "APEX-0003-p1.png"
        self.assertTrue(pod_img.is_file())
        raw, meta = check_signatures.preprocess_signature_image(
            pod_img, enhance_scan=False, region_hint="full"
        )
        self.assertGreater(len(raw), 0)
        self.assertFalse(meta["applied"])

        enhanced, meta2 = check_signatures.preprocess_signature_image(
            pod_img, enhance_scan=True, region_hint="signature_block"
        )
        self.assertGreater(len(enhanced), 0)
        self.assertTrue(meta2["enhance_scan_requested"])
        if meta2["applied"]:
            self.assertIn("output_size", meta2)
        else:
            self.assertEqual("pillow_unavailable_or_unreadable_image", meta2.get("fallback_reason"))
        self.assertEqual("signature_block", meta2["region_hint"])


class SecondCaseAndLiveAblationTests(unittest.TestCase):
    def test_meridian_case_and_ground_truth_exist(self) -> None:
        case_dir = REPO_ROOT / "cases" / "meridian-invoice-audit"
        self.assertTrue((case_dir / "objective.md").is_file())
        pdfs = sorted((case_dir / "documents").glob("*.pdf"))
        self.assertEqual(7, len(pdfs))
        gt_path = REPO_ROOT / "ground_truth" / "meridian-invoice-audit.json"
        gt = json.loads(gt_path.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(gt.get("items", [])), 5)

    def test_live_ablation_dry_run_outputs_valid_json(self) -> None:
        script = REPO_ROOT / "agent" / "benchmark" / "run_live_ablation.py"
        proc = subprocess.run(
            [sys.executable, str(script), "--dry-run"],
            capture_output=True,
            text=True,
            check=True,
        )
        payload = json.loads(proc.stdout)
        self.assertEqual("dry_run_offline_fixture", payload["mode"])
        self.assertEqual(1.0, payload["verification_on"]["citation_precision"])
        self.assertEqual(0, payload["verification_on"]["privilege_leaks"])


if __name__ == "__main__":
    unittest.main()
