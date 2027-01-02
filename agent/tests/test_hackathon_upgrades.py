from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from agent_kit import adversarial_audit, case_approval, client as api_client, run_report, second_reader
from agent_kit.tools import verify_external_source
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
from infra.nebius import audit_sink_nebius


class LicenseSpdxComplianceTests(unittest.TestCase):
    def test_root_license_is_clean_spdx_mit_without_trailing_disclaimer(self) -> None:
        text = (REPO_ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("MIT License\n"))
        self.assertIn("Copyright (c) 2026 Chloe Nguyen (chloee-ne)", text)
        self.assertIn("Copyright (c) Meta Platforms, Inc. and affiliates.", text)
        self.assertNotIn("Prototype & Non-Legal-Advice Notice", text)
        # Standard MIT with dual copyright is ~1,100 bytes (ensures >=90% licensee SPDX match)
        self.assertLess(len(text.encode("utf-8")), 1250)

    def test_license_status_documents_meta_mit_upstream(self) -> None:
        text = (REPO_ROOT / "LICENSE_STATUS.md").read_text(encoding="utf-8")
        self.assertIn("meta-models/legal-agent-workshop", text)
        self.assertIn("MIT License", text)
        self.assertIn("Prototype & Non-Legal-Advice Notice", text)


class NebiusHybridRoutingAndResilienceTests(unittest.TestCase):
    def test_hybrid_routing_uses_lightning_for_text_triage_and_super_vl_for_vision(self) -> None:
        self.assertEqual(
            api_client.NEBIUS_LIGHTNING_MODEL,
            api_client.select_nebius_model("privilege_screen", has_images=False),
        )
        self.assertEqual(
            api_client.NEBIUS_DEFAULT_MODEL,
            api_client.select_nebius_model("privilege_screen", has_images=True),
        )
        self.assertEqual(
            api_client.NEBIUS_DEFAULT_MODEL,
            api_client.select_nebius_model("contradiction_audit", has_images=False),
        )

    def test_dynamic_thinking_config_toggles_by_role(self) -> None:
        off_cfg = api_client.resolve_thinking_config("transcription")
        self.assertFalse(off_cfg["extra_body"]["chat_template_kwargs"]["enable_thinking"])
        self.assertEqual(0.6, off_cfg["temperature"])
        self.assertEqual(0.95, off_cfg["top_p"])

        on_cfg = api_client.resolve_thinking_config("contradiction_audit")
        self.assertTrue(on_cfg["extra_body"]["chat_template_kwargs"]["enable_thinking"])

    def test_cost_estimator_discounts_cached_prefix_tokens(self) -> None:
        uncached = api_client.estimate_nebius_cost_usd(
            api_client.NEBIUS_DEFAULT_MODEL,
            input_tokens=1_000_000,
            output_tokens=0,
            cached_input_tokens=0,
        )
        cached = api_client.estimate_nebius_cost_usd(
            api_client.NEBIUS_DEFAULT_MODEL,
            input_tokens=1_000_000,
            output_tokens=0,
            cached_input_tokens=1_000_000,
        )
        self.assertAlmostEqual(0.30, uncached, places=4)
        self.assertAlmostEqual(0.06, cached, places=4)

    def test_truncation_guard_retries_with_expanded_max_tokens_and_separates_reasoning(self) -> None:
        calls: list[dict] = []

        def fake_create(**kwargs):
            calls.append(dict(kwargs))
            if len(calls) == 1:
                return SimpleNamespace(
                    model="nvidia/Nemotron-3.5-Super-VL",
                    choices=[
                        SimpleNamespace(
                            finish_reason="length",
                            message=SimpleNamespace(content='{"partial":', reasoning_content="thinking..."),
                        )
                    ],
                    usage=SimpleNamespace(prompt_tokens=100, completion_tokens=16384, total_tokens=16484),
                )
            return SimpleNamespace(
                model="nvidia/Nemotron-3.5-Super-VL",
                choices=[
                    SimpleNamespace(
                        finish_reason="stop",
                        message=SimpleNamespace(
                            content='{"verdict": "ok"}',
                            reasoning_content="Verified line by line.",
                            tool_calls=[],
                        ),
                    )
                ],
                usage=SimpleNamespace(
                    prompt_tokens=100,
                    completion_tokens=40,
                    total_tokens=140,
                    prompt_tokens_details=SimpleNamespace(cached_tokens=60),
                    completion_tokens_details=SimpleNamespace(reasoning_tokens=15),
                ),
            )

        fake_raw = SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=fake_create))
        )
        wrapped = api_client.ChatCompletionsClient(fake_raw, provider_name="nebius")
        resp = wrapped.responses.create(
            model="nvidia/Nemotron-3.5-Super-VL",
            input="Verify totals",
            text={"format": {"type": "json_object"}},
            task_role="contradiction_audit",
        )
        self.assertEqual(2, len(calls))
        self.assertEqual(api_client.EXPANDED_MAX_TOKENS, calls[1]["max_tokens"])
        self.assertEqual({"verdict": "ok"}, json.loads(resp.output_text))
        self.assertEqual("Verified line by line.", resp.reasoning_text)
        self.assertEqual(60, resp.usage.cached_input_tokens)
        self.assertEqual(15, resp.usage.reasoning_tokens)

    def test_retries_distinctly_on_http_429_and_529(self) -> None:
        attempts = {"n": 0}

        class FakeApiErr(Exception):
            def __init__(self, status_code: int):
                super().__init__(f"HTTP {status_code}")
                self.status_code = status_code
                self.response = SimpleNamespace(headers={"Retry-After": "0.01"})

        def fake_create(**kwargs):
            attempts["n"] += 1
            if attempts["n"] == 1:
                raise FakeApiErr(429)
            if attempts["n"] == 2:
                raise FakeApiErr(529)
            return SimpleNamespace(
                model="nvidia/Nemotron-3.5-Super-VL",
                choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content="ok", tool_calls=[]))],
                usage=SimpleNamespace(prompt_tokens=10, completion_tokens=5, total_tokens=15),
            )

        fake_raw = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=fake_create)))
        wrapped = api_client.ChatCompletionsClient(fake_raw, provider_name="nebius")
        with mock.patch.object(api_client.time, "sleep"):
            resp = wrapped.responses.create(model="nvidia/Nemotron-3.5-Super-VL", input="hi")
        self.assertEqual("ok", resp.output_text)
        self.assertEqual(3, attempts["n"])

    def test_fetch_nebius_catalog_parses_verbose_models(self) -> None:
        fake_resp = SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "data": [
                    {
                        "id": "nvidia/Nemotron-3.5-Super-VL",
                        "context_length": 1048576,
                        "pricing": {"prompt": "0.0000003", "completion": "0.0000009"},
                    }
                ]
            },
        )
        with mock.patch.object(api_client.httpx, "get", return_value=fake_resp) as mget:
            cat = api_client.fetch_nebius_catalog(api_key="nb-test")
        self.assertIn("nvidia/Nemotron-3.5-Super-VL", cat)
        self.assertEqual("us-north1", cat["nvidia/Nemotron-3.5-Super-VL"]["region"])
        self.assertEqual({"verbose": "true"}, mget.call_args.kwargs["params"])


class NebiusZdrAndResidencyGovernanceTests(unittest.TestCase):
    def test_eu_only_blocks_us_serverless_super_vl_without_dedicated_endpoint(self) -> None:
        with mock.patch.dict(
            os.environ,
            {"DATA_RESIDENCY": "EU_ONLY", "NEBIUS_ZDR_ATTESTED": "on"},
            clear=False,
        ):
            with self.assertRaises(case_approval.CaseApprovalError):
                case_approval.enforce_nebius_data_residency(
                    "nebius", "nvidia/Nemotron-3.5-Super-VL"
                )

    def test_eu_only_allows_eu_dedicated_endpoint_or_eu_lightning(self) -> None:
        with mock.patch.dict(
            os.environ,
            {
                "DATA_RESIDENCY": "EU_ONLY",
                "NEBIUS_DEDICATED_ENDPOINT_REGION": "eu-north1",
                "NEBIUS_ZDR_ATTESTED": "on",
            },
            clear=False,
        ):
            gov = case_approval.enforce_nebius_data_residency(
                "nebius", "nvidia/Nemotron-3.5-Super-VL"
            )
            self.assertEqual("eu-north1", gov["model_processing_region"])
            self.assertTrue(gov["nebius_zdr_attested"])


class LayoutAwareSecondReaderTests(unittest.TestCase):
    def test_catches_swapped_amounts_between_rows_on_same_page(self) -> None:
        invoice_layout = (
            "Base Retainer                $45,000.00\n"
            "Late Penalty Charge          $12,500.00\n"
            "Reimbursable Travel          $3,200.00\n"
        )
        # Valid line match
        self.assertIn(
            second_reader.compare("Late Penalty Charge: $12,500.00", invoice_layout),
            ("confirmed", "figures_confirmed"),
        )
        # Swapped-row hallucination: both numbers exist on page, but paired with wrong row!
        verdict = second_reader.compare("Late Penalty Charge: $45,000.00", invoice_layout)
        self.assertEqual("row_swap_mismatch", verdict)
        detail = second_reader.compare_with_layout("Base_Retainer: $12,500.00", invoice_layout)
        self.assertTrue(detail["row_swap_detected"])

    def test_parse_tsv_rows_groups_bounding_boxes_by_vertical_proximity(self) -> None:
        tsv = (
            "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
            "5\t1\t1\t1\t1\t1\t10\t100\t50\t20\t95\tRetainer\n"
            "5\t1\t1\t1\t1\t2\t200\t104\t70\t20\t95\t$45,000\n"
            "5\t1\t1\t1\t2\t1\t10\t180\t50\t20\t95\tPenalty\n"
            "5\t1\t1\t1\t2\t2\t200\t182\t70\t20\t95\t$12,500\n"
        )
        rows = second_reader.parse_tsv_rows(tsv)
        self.assertEqual(["Retainer $45,000", "Penalty $12,500"], rows)


class TavilyAuditGradeUpgradeTests(unittest.TestCase):
    def _ctx(self, root: Path) -> SimpleNamespace:
        return SimpleNamespace(
            root=root,
            run_id="run-tavily-upgrade",
            case=SimpleNamespace(data={"privileged": {}, "facts": []}),
        )

    def test_fail_fast_on_http_432_and_433_quota_errors(self) -> None:
        for code in (432, 433):
            with self.subTest(status_code=code):
                fake_resp = SimpleNamespace(status_code=code, text="quota limit")
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp)
                    ctx = self._ctx(root)
                    verify_external_source.approve_external_query(
                        root, ctx.run_id, mode="search", query="Delaware statutory interest"
                    )
                    with mock.patch.dict(os.environ, {"TAVILY_API_KEY": "tvly-key"}, clear=False):
                        with mock.patch.object(verify_external_source.httpx, "post", return_value=fake_resp):
                            res = verify_external_source.run(
                                ctx, {"mode": "search", "query": "Delaware statutory interest"}
                            )
                self.assertTrue(res.get("quota_exhausted"))
                self.assertEqual(code, res.get("http_status"))

    def test_domain_allowlist_usage_tracking_and_zero_result_structured_evidence(self) -> None:
        captured: dict = {}

        def fake_post(url: str, *, headers: dict, json: dict, timeout: float):
            captured["headers"] = headers
            captured["json"] = json
            return SimpleNamespace(
                status_code=200,
                raise_for_status=lambda: None,
                json=lambda: {"answer": "", "results": [], "usage": {"credits": 1}},
            )

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ctx = self._ctx(root)
            verify_external_source.approve_external_query(
                root, ctx.run_id, mode="search", query="Nonexistent statutory filing 99999"
            )
            with mock.patch.dict(
                os.environ,
                {"TAVILY_API_KEY": "tvly-key", "CASE_ID": "meridian-2026"},
                clear=False,
            ):
                with mock.patch.object(verify_external_source.httpx, "post", side_effect=fake_post):
                    res = verify_external_source.run(
                        ctx,
                        {
                            "mode": "search",
                            "query": "Nonexistent statutory filing 99999",
                            "prefer_authoritative_domains": True,
                        },
                    )
        self.assertEqual("verified_no_public_match", res["evidence_status"])
        self.assertEqual(1, res["credits_used"])
        self.assertTrue(captured["json"]["include_usage"])
        self.assertIn("delcode.delaware.gov", captured["json"]["include_domains"])
        self.assertEqual("meridian-2026", captured["headers"]["X-Project-ID"])
        self.assertEqual("run-tavily-upgrade", captured["headers"]["X-Session-Id"])

    def test_research_sse_streaming_collects_chunks_and_credits(self) -> None:
        sse_lines = [
            'data: {"delta": "Delaware 6 Del. C. 2301 "}',
            'data: {"delta": "sets 5% over Fed discount rate.", "sources": [{"url": "https://delcode.delaware.gov"}], "usage": {"credits": 8}}',
            "data: [DONE]",
        ]

        class FakeStreamCtx:
            status_code = 200
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def raise_for_status(self): return None
            def iter_lines(self): return iter(sse_lines)

        with mock.patch.object(verify_external_source.httpx, "stream", return_value=FakeStreamCtx()):
            res = verify_external_source.tavily_research_stream(
                "Delaware statutory interest", api_key="tvly-key"
            )
        self.assertEqual(8, res["credits_used"])
        self.assertIn("5% over Fed discount rate", res["report"])
        self.assertEqual(2, res["events_seen"])


class AdversarialAuditAndRunReportTests(unittest.TestCase):
    def test_integrity_cap_49_applied_when_signature_or_row_swap_unresolved(self) -> None:
        case_data = {
            "checklist": {
                "c1": {"status": "proven", "needs_signature_check": True, "facts": ["f1"]}
            },
            "facts": [{"id": "f1", "document_id": "APEX-0001"}],
            "flags": [{"document_id": "MERIDIAN-PRIV", "kind": "privileged"}],
            "read_ids": ["APEX-0001"],
        }
        audit = adversarial_audit.run_adversarial_audit(case_data, row_swap_blocks=1)
        self.assertTrue(audit["integrity_cap_applied"])
        self.assertLessEqual(audit["integrity_score"], 49)
        self.assertEqual(["MERIDIAN-PRIV"], audit["privileged_documents_withheld"])

    def test_write_run_report_creates_json_and_markdown_with_sha256_digest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_id = "run-report-test-001"
            run_dir = root / "workspace" / "runs" / run_id
            case_dir = root / "workspace" / "case_records"
            run_dir.mkdir(parents=True)
            case_dir.mkdir(parents=True)
            (run_dir / "progress.json").write_text(
                json.dumps({
                    "run_id": run_id,
                    "status": "completed",
                    "model": "nvidia/Nemotron-3.5-Super-VL",
                    "turns": [
                        {"input_tokens": 10000, "cached_input_tokens": 6000, "output_tokens": 500, "latency_ms": 1200},
                        {"input_tokens": 8000, "cached_input_tokens": 5000, "output_tokens": 400, "latency_ms": 1800},
                    ],
                }),
                encoding="utf-8",
            )
            (case_dir / f"{run_id}.json").write_text(
                json.dumps({
                    "run_id": run_id,
                    "facts": [{"id": "f1", "document_id": "APEX-0001"}],
                    "rejected_facts": [{"reason": "layout-aware second reader detected a possible row-swap"}],
                    "checklist": {"c1": {"status": "proven", "facts": ["f1", "f2"]}},
                    "flags": [],
                    "read_ids": ["APEX-0001"],
                }),
                encoding="utf-8",
            )
            json_path, md_path, report = run_report.write_run_report(root, run_id, openshell_policy_blocks=2)
            self.assertTrue(json_path.is_file())
            self.assertTrue(md_path.is_file())
            self.assertEqual(1, report["defense_telemetry"]["row_swap_blocks"])
            self.assertEqual(2, report["defense_telemetry"]["openshell_policy_blocks"])
            self.assertEqual(64, len(report["audit_digest_sha256"]))
            self.assertIn("VeriSight AI RunReport", md_path.read_text(encoding="utf-8"))


class OpenShellAndNebiusStorageInfraTests(unittest.TestCase):
    def test_openshell_policy_enforces_mode_and_contains_no_real_secrets(self) -> None:
        policy = (REPO_ROOT / "openshell" / "policy.yaml").read_text(encoding="utf-8")
        self.assertIn("enforcement_mode: enforce", policy)
        self.assertIn("default_egress: deny", policy)
        self.assertIn("api.tokenfactory.nebius.com", policy)
        self.assertIn("api.tavily.com", policy)
        self.assertIn("opaque_placeholder", policy)

    def test_nebius_s3_worm_sink_uploads_with_compliance_lock_and_sha256(self) -> None:
        captured: dict = {}

        class FakeS3:
            def put_object(self, **kwargs):
                captured.update(kwargs)
                return {"ETag": '"abc123"', "VersionId": "v1"}

        with tempfile.TemporaryDirectory() as tmp:
            artifact = Path(tmp) / "run_report.json"
            artifact.write_text('{"ok": true}', encoding="utf-8")
            res = audit_sink_nebius.upload_sealed_audit_artifact(
                artifact,
                bucket="verisight-audit-worm",
                object_key="runs/run-1/run_report.json",
                s3_client=FakeS3(),
            )
        self.assertEqual("COMPLIANCE", captured["ObjectLockMode"])
        self.assertEqual("COMPLIANCE", res["object_lock_mode"])
        self.assertEqual(64, len(res["sha256"]))


class GitHubPagesInstantReplayTests(unittest.TestCase):
    def test_docs_index_html_has_no_empty_zero_or_detecting_api_placeholders(self) -> None:
        html = (REPO_ROOT / "docs" / "index.html").read_text(encoding="utf-8")
        initial_dom = html.split("<script>", 1)[0]
        self.assertNotIn("DETECTING API...", initial_dom)
        self.assertNotIn('<option value="">Loading runs...</option>', initial_dom)
        self.assertNotIn('<div id="kpiProven" class="kpi-value">0 / 0</div>', initial_dom)
        self.assertNotIn('<option value="">No documents</option>', initial_dom)
        self.assertIn("tryLoadVerifiedLiveTrace", html)


if __name__ == "__main__":
    unittest.main()


def test_progress_records_latency_and_cached_reasoning_tokens(tmp_path):
    """save_progress must persist latency_ms, cached_input_tokens, reasoning_tokens, and model."""
    from types import SimpleNamespace
    from agent_kit.progress import load_progress, new_run, save_progress

    run_id = new_run(tmp_path, instructions="sys", objective="obj", verification=True)
    fake_resp = SimpleNamespace(
        model="nvidia/Nemotron-3.5-Super-VL",
        output=[],
        usage=SimpleNamespace(
            input_tokens=1200,
            output_tokens=300,
            input_tokens_details={"cached_tokens": 780},
            output_tokens_details={"reasoning_tokens": 120},
        ),
    )
    save_progress(
        tmp_path,
        run_id,
        [{"role": "user", "content": "obj"}],
        fake_resp,
        status="paused",
        latency_ms=842.67,
    )
    prog = load_progress(tmp_path, run_id)
    turn_entry = prog["turns"][-1]
    assert turn_entry["latency_ms"] == 842.7
    assert turn_entry["cached_input_tokens"] == 780
    assert turn_entry["reasoning_tokens"] == 120
    assert turn_entry["model"] == "nvidia/Nemotron-3.5-Super-VL"


def test_latest_replay_json_matches_ui_snapshot_schema():
    """docs/live_runs/latest_replay.json must match the top-level schema expected by docs/index.html."""
    import json

    repo_root = Path(__file__).resolve().parents[2]
    replay_path = repo_root / "docs" / "live_runs" / "latest_replay.json"
    assert replay_path.is_file()
    data = json.loads(replay_path.read_text(encoding="utf-8"))
    assert data.get("verified_nebius_live_trace") is True
    assert data.get("run_id")
    assert isinstance(data.get("documents"), list) and len(data["documents"]) > 0
    assert isinstance(data.get("checklist"), list) and len(data["checklist"]) > 0
    assert isinstance(data.get("checklist_summary"), dict)
    assert isinstance(data.get("facts"), list) and len(data["facts"]) > 0
    assert isinstance(data.get("trace"), list) and len(data["trace"]) > 0
    assert isinstance(data.get("run_report"), dict) and data["run_report"].get("audit_digest_sha256")


def test_row_swap_catches_shared_token_financial_rows():
    """Shared generic tokens like 'Income' must not mask a row swap between Operating Income and Net Income."""
    from agent_kit.second_reader import compare_with_layout

    page = (
        "Operating Income         $11,450.00    $12,810.00\n"
        "Net Income                $8,730.00     $9,640.00\n"
    )
    ok = compare_with_layout("Operating Income $11,450.00", page)
    swapped = compare_with_layout("Operating Income $8,730.00", page)
    assert ok["status"] in ("confirmed", "figures_confirmed")
    assert swapped["status"] == "row_swap_mismatch"
    assert swapped["row_swap_detected"] is True
