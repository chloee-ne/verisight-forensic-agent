from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from agent_kit import client as api_client
from agent_kit import progress, settings, tools
from agent_kit.tools import check_signatures, verify_external_source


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


class NebiusTokenFactoryAdapterTests(unittest.TestCase):
    def test_nebius_preset_uses_direct_token_factory_and_nemotron_vl(self) -> None:
        with mock.patch.dict(
            os.environ, _provider_env(MODEL_PROVIDER="nebius", NEBIUS_API_KEY="nb-test-key"), clear=True,
        ):
            preset = api_client.resolve_provider()
            self.assertEqual("nebius", preset.name)
            self.assertEqual("https://api.tokenfactory.nebius.com/v1/", preset.base_url)
            self.assertEqual("nvidia/Nemotron-3.5-Super-VL", settings.model())
            c = api_client.make_client()
            self.assertTrue(getattr(c, "uses_chat_completions", False))
            self.assertIn("api.tokenfactory.nebius.com", str(c.base_url))

    def test_chat_completions_adapter_handles_multimodal_json_and_tool_calls(self) -> None:
        captured: list[dict] = []

        def fake_create(**kwargs):
            captured.append(kwargs)
            if "tools" in kwargs:
                return SimpleNamespace(
                    model="nvidia/Nemotron-3.5-Super-VL",
                    choices=[
                        SimpleNamespace(
                            message=SimpleNamespace(
                                content=None,
                                tool_calls=[
                                    SimpleNamespace(
                                        id="call_abc123",
                                        function=SimpleNamespace(
                                            name="verify_external_source",
                                            arguments='{"mode":"search","query":"Delaware legal interest rate"}',
                                        ),
                                    )
                                ],
                            )
                        )
                    ],
                    usage=SimpleNamespace(prompt_tokens=120, completion_tokens=30, total_tokens=150),
                )
            return SimpleNamespace(
                model="nvidia/Nemotron-3.5-Super-VL",
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            content='```json\n{"verdict": "consistent", "reason": "Matching cursive loops."}\n```',
                            tool_calls=[],
                        )
                    )
                ],
                usage=SimpleNamespace(prompt_tokens=200, completion_tokens=25, total_tokens=225),
            )

        fake_raw = SimpleNamespace(
            base_url="https://api.tokenfactory.nebius.com/v1/",
            chat=SimpleNamespace(completions=SimpleNamespace(create=fake_create)),
        )
        wrapped = api_client.ChatCompletionsClient(fake_raw, provider_name="nebius")

        # 1. Multimodal JSON call
        resp1 = wrapped.responses.create(
            model="nvidia/Nemotron-3.5-Super-VL",
            input=[
                {
                    "type": "message",
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": "Compare signatures."},
                        {"type": "input_image", "image_url": "data:image/png;base64,AAAA"},
                    ],
                }
            ],
            text={"format": {"type": "json_object"}},
        )
        self.assertEqual({"verdict": "consistent", "reason": "Matching cursive loops."}, json.loads(resp1.output_text))
        self.assertEqual(200, resp1.usage.input_tokens)
        self.assertEqual(25, resp1.usage.output_tokens)
        self.assertEqual({"type": "json_object"}, captured[0]["response_format"])
        sent_parts = captured[0]["messages"][0]["content"]
        self.assertEqual("image_url", sent_parts[1]["type"])
        self.assertEqual({"url": "data:image/png;base64,AAAA"}, sent_parts[1]["image_url"])

        # 2. Tool-calling turn + round-trip serialization with progress._plain
        resp2 = wrapped.responses.create(
            model="nvidia/Nemotron-3.5-Super-VL",
            instructions="You are VeriSight.",
            input=[
                {"role": "user", "content": "Check Delaware statutory interest."},
                {"type": "function_call", "call_id": "call_0", "name": "list_documents", "arguments": "{}"},
                {"type": "function_call_output", "call_id": "call_0", "output": '{"documents":[]}'},
            ],
            tools=[verify_external_source.DEFINITION],
            parallel_tool_calls=False,
        )
        self.assertEqual(1, len(resp2.output))
        self.assertEqual("function_call", resp2.output[0].type)
        self.assertEqual("verify_external_source", resp2.output[0].name)
        dumped = progress._plain(resp2.output)
        self.assertEqual("call_abc123", dumped[0]["call_id"])
        self.assertEqual("system", captured[1]["messages"][0]["role"])
        self.assertEqual("tool", captured[1]["messages"][3]["role"])
        self.assertEqual("function", captured[1]["tools"][0]["type"])
        self.assertEqual("verify_external_source", captured[1]["tools"][0]["function"]["name"])


class TavilyExternalVerificationTests(unittest.TestCase):
    def _make_ctx(self, root: Path, privileged_ids: list[str] | None = None) -> SimpleNamespace:
        case = SimpleNamespace(
            data={"privileged": {doc_id: {"reason": "attorney-client"} for doc_id in (privileged_ids or [])}},
            flagged=lambda doc_id: doc_id in (privileged_ids or []),
        )
        return SimpleNamespace(root=root, run_id="run-tavily-test", case=case)

    def test_tool_is_gated_by_tavily_api_key(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertNotIn("verify_external_source", tools.names(True))
        with mock.patch.dict(os.environ, {"TAVILY_API_KEY": "tvly-test"}, clear=True):
            self.assertIn("verify_external_source", tools.names(True))
            self.assertIn("verify_external_source", tools.names(False))

    def test_search_and_extract_logs_audit_trail(self) -> None:
        def fake_post(url: str, *, headers: dict, json: dict, timeout: float):
            self.assertEqual("Bearer tvly-test-key", headers["Authorization"])
            if url == verify_external_source.TAVILY_SEARCH_URL:
                payload = {
                    "answer": "Delaware legal rate is 5% over Federal Reserve discount rate.",
                    "results": [
                        {
                            "title": "6 Del. C. § 2301",
                            "url": "https://delcode.delaware.gov/title6/c023/index.html",
                            "score": 0.96,
                            "content": "Legal rate of interest is 5% over the Federal Reserve discount rate.",
                        }
                    ],
                }
            else:
                self.assertEqual(verify_external_source.TAVILY_EXTRACT_URL, url)
                payload = {
                    "results": [
                        {
                            "url": "https://delcode.delaware.gov/title6/c023/index.html",
                            "raw_content": "# 6 Del. C. § 2301\nLegal rate of interest...",
                        }
                    ],
                    "failed_results": [],
                }
            return SimpleNamespace(raise_for_status=lambda: None, json=lambda: payload)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ctx = self._make_ctx(root)
            verify_external_source.approve_external_query(
                root,
                ctx.run_id,
                mode="search_and_extract",
                query="Delaware 6 Del C 2301 legal rate of interest",
            )
            with mock.patch.dict(os.environ, _provider_env(TAVILY_API_KEY="tvly-test-key"), clear=True):
                with mock.patch.object(verify_external_source.httpx, "post", side_effect=fake_post):
                    res = verify_external_source.run(
                        ctx,
                        {
                            "mode": "search_and_extract",
                            "query": "Delaware 6 Del C 2301 legal rate of interest",
                            "topic": "general",
                        },
                    )
            self.assertEqual("tavily", res["provider"])
            self.assertIn("https://delcode.delaware.gov/title6/c023/index.html", res["cited_urls"])
            self.assertEqual(1, len(res["extract"]["extracted"]))
            log_file = root / "workspace" / "runs" / "run-tavily-test" / "external_verifications.jsonl"
            self.assertTrue(log_file.is_file())
            logged = json.loads(log_file.read_text(encoding="utf-8").strip())
            self.assertEqual("search_and_extract", logged["mode"])

    def test_privacy_guardrail_blocks_flagged_document_id_and_long_queries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ctx = self._make_ctx(Path(tmp), privileged_ids=["NBI-00000442"])
            with mock.patch.dict(os.environ, {"TAVILY_API_KEY": "tvly-test-key"}, clear=True):
                blocked = verify_external_source.run(
                    ctx, {"mode": "search", "query": "check NBI-00000442 contract"}
                )
                self.assertIn("error", blocked)
                self.assertIn("privileged", blocked["error"].lower())

                too_long = verify_external_source.run(
                    ctx, {"mode": "search", "query": "x" * 450}
                )
                self.assertIn("error", too_long)
                self.assertIn("400", too_long["error"])

    def test_hitl_approval_blocks_unapproved_queries_and_allows_public_statutes_once_approved(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ctx = self._make_ctx(root)
            ctx.case.data["facts"] = [{"id": "F1", "document_id": "NBI-00000086"}]
            with mock.patch.dict(os.environ, _provider_env(TAVILY_API_KEY="tvly-test-key"), clear=True):
                with mock.patch.object(verify_external_source.httpx, "post") as mock_post:
                    # Unapproved private prose MUST pause for human review and never call Tavily
                    unapproved = verify_external_source.run(
                        ctx,
                        {"mode": "search", "query": "Northbridge claims Caldera concealed 21 open Sev-1 defects"},
                    )
                    self.assertEqual("needs_input", unapproved["status"])
                    self.assertTrue(unapproved["approval_required"])
                    mock_post.assert_not_called()

                    # URL containing confidential markers is rejected immediately
                    bad_url = verify_external_source.run(
                        ctx,
                        {"mode": "extract", "urls": ["https://example.com/confidential%20settlement%20offer"]},
                    )
                    self.assertIn("error", bad_url)
                    self.assertIn("confidential", bad_url["error"].lower())
                    mock_post.assert_not_called()

                    # Public statutory query containing a dollar threshold ($250,000) is NOT false-positive blocked
                    statutory_q = "New York CPLR 5004 prejudgment interest $250,000 threshold"
                    verify_external_source.approve_external_query(
                        root, ctx.run_id, mode="search", query=statutory_q
                    )
                    mock_post.return_value = SimpleNamespace(
                        raise_for_status=lambda: None,
                        json=lambda: {"answer": "9% per annum", "results": []},
                    )
                    ok = verify_external_source.run(ctx, {"mode": "search", "query": statutory_q})
                    self.assertEqual("tavily", ok["provider"])
                    mock_post.assert_called_once()

                # Internal document IDs and PII are always blocked
                res_id = verify_external_source.run(
                    ctx, {"mode": "search", "query": "lookup NBI-00000086 terms"}
                )
                self.assertIn("document id", res_id["error"].lower())
                res_email = verify_external_source.run(
                    ctx, {"mode": "search", "query": "counsel email alice@example.com"}
                )
                self.assertIn("personal", res_email["error"].lower())


class CaseApprovalNebiusBindingTests(unittest.TestCase):
    def test_case_approval_snapshot_binds_nebius_endpoint_without_base_url_override(self) -> None:
        from agent_kit import case_approval

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            case_dir = root / "case"
            (case_dir / "documents").mkdir(parents=True)
            (case_dir / "objective.md").write_text("Audit invoice.", encoding="utf-8")
            (case_dir / "documents" / "DOC-1.txt").write_text("hello", encoding="utf-8")
            inbox = root / "workspace" / "inbox"
            inbox.mkdir(parents=True)
            (inbox / "DOC-1.txt").write_text("hello", encoding="utf-8")

            fake_docs = [
                {
                    "id": "DOC-1",
                    "file": "DOC-1.txt",
                    "modality": "text",
                    "pages": 1,
                    "page_count_verified": True,
                }
            ]
            with mock.patch.dict(
                os.environ,
                _provider_env(
                    MODEL_PROVIDER="nebius",
                    NEBIUS_API_KEY="nb-test-key",
                    CASE_DIR=str(case_dir),
                    CASE_ID="matter-nebius-001",
                ),
                clear=True,
            ):
                with mock.patch("agent_kit.document_text.list_documents", return_value=fake_docs):
                    snap = case_approval.current_case_snapshot(root)
            self.assertEqual("https://api.tokenfactory.nebius.com/v1", snap["provider_base_url"])
            self.assertEqual("nvidia/Nemotron-3.5-Super-VL", snap["model"])


class DirectVlmSignatureScreeningTests(unittest.TestCase):
    def test_direct_vlm_mode_skips_sam_and_uses_vlm_for_nebius(self) -> None:
        pod_img = REPO_ROOT / "cases" / "meridian-invoice-audit" / "documents" / "pages" / "APEX-0003-p1.png"
        ref_img = REPO_ROOT / "cases" / "meridian-invoice-audit" / "documents" / "pages" / "MERIDIAN-0004-p1.png"
        self.assertTrue(pod_img.is_file() and ref_img.is_file())

        recorded: list[dict] = []
        fake_raw = SimpleNamespace(
            base_url="https://api.tokenfactory.nebius.com/v1/",
            chat=SimpleNamespace(
                completions=SimpleNamespace(
                    create=lambda **kwargs: SimpleNamespace(
                        model="nvidia/Nemotron-3.5-Super-VL",
                        choices=[
                            SimpleNamespace(
                                message=SimpleNamespace(
                                    content='{"verdict":"inconsistent","reason":"Stroke slant differs from reference."}',
                                    tool_calls=[],
                                )
                            )
                        ],
                        usage=SimpleNamespace(prompt_tokens=100, completion_tokens=20, total_tokens=120),
                    )
                )
            ),
        )
        client = api_client.ChatCompletionsClient(fake_raw, provider_name="nebius")
        ctx = SimpleNamespace(
            client=client,
            root=REPO_ROOT / "agent",
            run_id="run-vlm-sig",
            case=SimpleNamespace(
                flagged=lambda doc_id: False,
                add_signature_check=lambda entry: recorded.append(entry),
            ),
        )
        with mock.patch.dict(
            os.environ,
            {
                "MODEL_PROVIDER": "nebius",
                "NEBIUS_API_KEY": "nb-test-key",
                "EXTERNAL_DATA_PROCESSING_AUTHORIZED": "on",
                "CASE_APPROVAL_REQUIRED": "off",
            },
            clear=True,
        ):
            with mock.patch.object(
                check_signatures.document_text,
                "page_image",
                side_effect=[pod_img, ref_img],
            ):
                res = check_signatures.run(
                    ctx,
                    {
                        "document_id": "APEX-0003",
                        "page": 1,
                        "signer": "M. Reyes",
                        "reference_document_id": "MERIDIAN-0004",
                        "reference_page": 1,
                        "enhance_scan": True,
                        "region_hint": "signature_block",
                    },
                )
        self.assertEqual("inconsistent", res["verdict"])
        self.assertEqual("vlm_direct", res["screening_mode"])
        self.assertEqual(1, len(recorded))


if __name__ == "__main__":
    unittest.main()
