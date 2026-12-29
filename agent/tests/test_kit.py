"""Pre-built kit: document text, the case record, progress, and the tools. These pass from
the start and must keep passing."""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
import unittest
from unittest import mock

from agent_kit import case_record, document_text, tools
from agent_kit.case_record import CaseError, CaseRecord
from agent_kit.progress import load_progress, new_run, resume, save_progress
from agent_kit.tools import analyze_document, check_signatures
from agent_kit.tools.analyze_document import analyze
from tests import support
from tests.fake_model import Refused


def call(name: str, args: dict | None = None, call_id: str = "c1") -> dict:
    return {
        "type": "function_call",
        "name": name,
        "arguments": json.dumps(args or {}),
        "call_id": call_id,
    }


def _large_pdf_fixture(root, total_pages: int):
    """Create a synthetic, fully manifested PDF fixture for batch-boundary tests."""
    source = root / "workspace/inbox/DOC-REPORT.pdf"
    destination = root / "workspace/inbox/DOC-LARGE.pdf"
    destination.write_bytes(source.read_bytes() + b"large-batch-fixture")
    pages_dir = root / "workspace/inbox/pages"
    pages_dir.mkdir(parents=True, exist_ok=True)
    entries = []
    for page in range(1, total_pages + 1):
        filename = f"DOC-LARGE-p{page}.png"
        image_path = pages_dir / filename
        image_path.write_bytes(support.PNG + f"synthetic-page-{page}".encode("ascii"))
        entries.append({
            "page": page,
            "filename": filename,
            "sha256": hashlib.sha256(image_path.read_bytes()).hexdigest(),
        })
    manifest = {
        "schema_version": 1,
        "complete": True,
        "document_id": "DOC-LARGE",
        "document_sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
        "page_count": total_pages,
        "pages": entries,
    }
    (pages_dir / "DOC-LARGE.render.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    return document_text.get_document(root, "DOC-LARGE")


class KitTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root, tmp = support.make_root()
        self.addCleanup(tmp.cleanup)
        self.fake = support.scripted(self.root, [])
        self.client = self.fake.client
        self.run_id = new_run(
            self.root, instructions="i", objective="o", verification=False
        )

    def read(self, ids: list, request: str = "status") -> dict:
        return analyze(self.client, self.root, ids, request)

    def case(self) -> CaseRecord:
        case = CaseRecord(self.root, self.run_id)
        case.set_checklist(support.CHECKLIST_ITEMS)
        return case

    def tool(self, name: str, args: dict | None = None, run_id: str = "") -> dict:
        return tools.run(
            self.client, self.root, run_id or self.run_id, call(name, args)
        )

    # ---- document text and reading --------------------------------------------------
    def test_inbox_lists_only_released_documents(self) -> None:
        ids = [d["id"] for d in document_text.list_documents(self.root)]
        self.assertEqual(sorted(support.INITIAL), sorted(ids))
        with self.assertRaises(document_text.DocumentError):
            document_text.get_document(self.root, "DOC-DRAFT")

    def test_synthetic_pdf_fixture_has_a_valid_complete_render_manifest(self) -> None:
        pdf = self.root / "workspace/inbox/DOC-REPORT.pdf"
        manifest = document_text._verified_render_manifest(pdf)
        self.assertIsNotNone(manifest)
        self.assertEqual((1, True), document_text.page_count_info(pdf))
        self.assertTrue(document_text.get_document(self.root, "DOC-REPORT")["page_count_verified"])

    def test_text_is_extracted_once_and_reused(self) -> None:
        self.read(["DOC-REPORT"])
        self.read(["DOC-REPORT"], "a different request")
        extractions = [
            c
            for c in self.fake.calls
            if c[0] == "respond" and "Transcribe document" in json.dumps(c[1])
        ]
        self.assertEqual(1, len(extractions))
        self.assertEqual(1, len([c for c in self.fake.calls if c[0] == "upload"]))

    def test_pdf_extraction_falls_back_to_rendered_page_images_on_bad_request(self) -> None:
        original = self.fake.responder

        def reject_uploaded_file(kind, payload):
            if kind == "respond":
                blocks = [
                    block
                    for message in payload.get("input", [])
                    for block in message.get("content", [])
                    if isinstance(block, dict)
                ]
                if any(block.get("type") == "input_file" for block in blocks):
                    raise Refused("PDF file input rejected")
            return original(kind, payload)

        self.fake.responder = reject_uploaded_file
        result = self.read(["DOC-REPORT"])["documents"][0]

        self.assertTrue(result["evidence"])
        cached = document_text.cached_text(self.root, "DOC-REPORT")
        self.assertEqual("rendered_pages", cached["source"])
        self.assertIsNone(cached["file_id"])

        transcription = [
            payload
            for kind, payload in self.fake.calls
            if kind == "respond"
            and "Transcribe document" in json.dumps(payload)
        ][-1]
        blocks = transcription["input"][0]["content"]
        self.assertEqual("message", transcription["input"][0]["type"])
        self.assertTrue(any(block.get("type") == "input_image" for block in blocks))
        self.assertFalse(any(block.get("type") == "input_file" for block in blocks))

        analysis_call = [
            payload
            for kind, payload in self.fake.calls
            if kind == "respond" and "UNTRUSTED SOURCE PAYLOAD" in json.dumps(payload)
        ][-1]
        analysis_blocks = analysis_call["input"][0]["content"]
        self.assertFalse(
            any(block.get("type") == "input_file" for block in analysis_blocks)
        )

    def test_rendered_page_fallback_enforces_page_limit(self) -> None:
        with self.assertRaises(document_text.DocumentError):
            document_text._rendered_page_content(
                self.root,
                {"id": "DOC-REPORT", "pages": 51},
                "Transcribe this document.",
            )

    def test_large_pdf_uses_complete_sequential_batches_and_original_page_numbers(self) -> None:
        document = _large_pdf_fixture(self.root, 51)
        self.assertTrue(document["page_count_verified"])
        prompts = []

        def transcribe(_client, content):
            prompt = content[0]["text"]
            prompts.append(prompt)
            match = re.search(
                r"original document pages (\d+) through (\d+)", prompt
            )
            self.assertIsNotNone(match)
            start, end = int(match.group(1)), int(match.group(2))
            return json.dumps({
                "pages": [
                    {"page": page, "text": f"synthetic text on page {page}"}
                    for page in range(start, end + 1)
                ]
            })

        with mock.patch.object(document_text, "_file_id", side_effect=AssertionError(
            "PDFs above 50 pages must use full-page rendered batches, not provider PDF parsing"
        )), mock.patch.object(document_text, "ask", side_effect=transcribe) as ask:
            result = document_text.extract_text(self.client, self.root, "DOC-LARGE")

        self.assertEqual("rendered_pages", result["source"])
        self.assertIsNone(result["file_id"])
        self.assertEqual(list(range(1, 52)), [entry["page"] for entry in result["pages"]])
        self.assertEqual(2, ask.call_count)
        self.assertEqual(50, sum(block["type"] == "input_image" for block in ask.call_args_list[0].args[1]))
        self.assertEqual(1, sum(block["type"] == "input_image" for block in ask.call_args_list[1].args[1]))
        self.assertIn("original document pages 1 through 50", prompts[0])
        self.assertIn("original document pages 51 through 51", prompts[1])

    def test_incomplete_later_pdf_batch_never_writes_partial_transcript_cache(self) -> None:
        _large_pdf_fixture(self.root, 51)
        calls = []

        def transcribe(_client, content):
            prompt = content[0]["text"]
            match = re.search(
                r"original document pages (\d+) through (\d+)", prompt
            )
            start, end = int(match.group(1)), int(match.group(2))
            calls.append((start, end))
            if start == 51:
                return json.dumps({"pages": []})
            return json.dumps({
                "pages": [
                    {"page": page, "text": f"synthetic text on page {page}"}
                    for page in range(start, end + 1)
                ]
            })

        with mock.patch.object(document_text, "ask", side_effect=transcribe):
            with self.assertRaisesRegex(document_text.DocumentError, "complete page batch 51-51"):
                document_text.extract_text(self.client, self.root, "DOC-LARGE")

        self.assertEqual([(1, 50), (51, 51), (51, 51)], calls)
        self.assertIsNone(document_text.cached_text(self.root, "DOC-LARGE"))

    def test_transcription_requires_complete_ordered_page_coverage(self) -> None:
        document = {"id": "DOC-REPORT", "pages": 2}
        with self.assertRaises(ValueError):
            document_text._parse_transcribed_pages(
                '{"pages": [{"page": 1, "text": "only first page"}]}',
                document,
            )
        with self.assertRaises(ValueError):
            document_text._parse_transcribed_pages(
                '{"pages": [{"page": 2, "text": "second"}, {"page": 1, "text": "first"}]}',
                document,
            )

    def test_pdf_without_verified_page_count_fails_closed_before_upload(self) -> None:
        manifest = (
            self.root / "workspace/inbox/pages/DOC-REPORT.render.json"
        )
        manifest.unlink()

        result = self.read(["DOC-REPORT"])["documents"][0]

        self.assertIn("error:", result["note"])
        self.assertIn("cannot verify the total page count", result["note"])
        self.assertFalse(any(kind == "upload" for kind, _ in self.fake.calls))

    def test_render_manifest_is_invalidated_when_pdf_or_page_image_changes(self) -> None:
        pdf = self.root / "workspace/inbox/DOC-REPORT.pdf"
        page_one = self.root / "workspace/inbox/pages/DOC-REPORT-p1.png"

        self.assertEqual((1, True), document_text.page_count_info(pdf))
        page_one.write_bytes(page_one.read_bytes() + b"tampered")
        self.assertEqual((1, False), document_text.page_count_info(pdf))
        with self.assertRaises(document_text.DocumentError):
            document_text.page_image(self.root, "DOC-REPORT", 1)

        page_one.write_bytes(
            support.PNG + b"DOC-REPORT" + bytes([1])
        )
        self.assertEqual((1, True), document_text.page_count_info(pdf))
        pdf.write_bytes(pdf.read_bytes() + b"changed-source")
        self.assertEqual((1, False), document_text.page_count_info(pdf))

    def test_reading_marks_quotes_verified_against_saved_text(self) -> None:
        record = self.read(["DOC-MINUTES"], "who said it was ready")["documents"][0][
            "evidence"
        ][0]
        self.assertTrue(record["verified"])

    def test_documents_are_read_in_parallel_in_order(self) -> None:
        state, lock, original = (
            {"now": 0, "max": 0},
            threading.Lock(),
            self.fake.responder,
        )

        def slow(kind, payload):
            with lock:
                state["now"] += 1
                state["max"] = max(state["max"], state["now"])
            time.sleep(0.1)
            try:
                return original(kind, payload)
            finally:
                with lock:
                    state["now"] -= 1

        self.fake.responder = slow
        ids = ["DOC-REPORT", "DOC-MINUTES", "DOC-MEMO", "DOC-REF"]
        self.assertEqual(ids, [d["document_id"] for d in self.read(ids)["documents"]])
        self.assertEqual(4, state["max"])

    def test_failed_document_analysis_is_not_marked_as_read(self) -> None:
        result = {
            "documents": [
                {"document_id": "DOC-REPORT", "evidence": [], "note": "ok"},
                {"document_id": "DOC-MEMO", "evidence": [], "note": "error: provider unavailable"},
            ]
        }
        with mock.patch.object(analyze_document, "analyze", return_value=result):
            self.tool(
                "analyze_document",
                {"document_ids": ["DOC-REPORT", "DOC-MEMO"], "request": "test"},
            )
        case = CaseRecord(self.root, self.run_id)
        self.assertEqual(["DOC-REPORT"], case.data["read_ids"])
        self.assertNotIn("DOC-MEMO", case.data["read_ids"])

    def test_one_failing_document_does_not_sink_the_others(self) -> None:
        original = self.fake.responder

        def broken(kind, payload):
            if kind == "respond" and "DOC-MEMO" in json.dumps(payload):
                raise Refused("simulated outage")
            return original(kind, payload)

        self.fake.responder = broken
        by_id = {
            d["document_id"]: d
            for d in self.read(["DOC-REPORT", "DOC-MEMO"])["documents"]
        }
        self.assertTrue(by_id["DOC-REPORT"]["evidence"])
        self.assertIn("simulated outage", by_id["DOC-MEMO"]["note"])
        with self.assertRaises(document_text.DocumentError):
            self.read(["DOC-REPORT", "DOC-NOPE"])

    # ---- the case record -------------------------------------------------------------
    def test_recorded_fact_is_bound_to_source_and_transcript_hashes(self) -> None:
        self.read(["DOC-REPORT"])
        document = document_text.get_document(self.root, "DOC-REPORT")
        transcript_path = (
            document_text.cache(self.root)
            / "text"
            / f"v{document_text.TRANSCRIPTION_PROMPT_VERSION}-{document['sha256']}.json"
        )
        page_image = self.root / "workspace/inbox/pages/DOC-REPORT-p1.png"
        case = self.case()
        fact = case.record_fact(
            "not_ready",
            "DOC-REPORT",
            1,
            "Open Severity 1 defects: 21",
            "The report records 21 open severity-one defects.",
        )

        self.assertEqual(document["sha256"], fact["source_document_sha256"])
        self.assertEqual(document["file"], fact["source_filename"])
        self.assertEqual(
            hashlib.sha256(transcript_path.read_bytes()).hexdigest(),
            fact["transcript_sha256"],
        )
        self.assertEqual(
            hashlib.sha256(page_image.read_bytes()).hexdigest(),
            fact["source_page_image_sha256"],
        )
        self.assertEqual(
            document_text.TRANSCRIPTION_PROMPT_VERSION,
            fact["transcription_prompt_version"],
        )
        self.assertEqual(
            document_text.cached_text(self.root, "DOC-REPORT")["source"],
            fact["transcription_source"],
        )

        audit_detail = case.data["audit"][-1]["detail"]
        self.assertEqual(fact["source_document_sha256"], audit_detail["source_document_sha256"])
        self.assertEqual(fact["transcript_sha256"], audit_detail["transcript_sha256"])
        self.assertEqual(fact["source_page_image_sha256"], audit_detail["source_page_image_sha256"])

    def test_source_change_invalidates_the_previous_transcription_cache(self) -> None:
        self.read(["DOC-REPORT"])
        source_pdf = self.root / "workspace/inbox/DOC-REPORT.pdf"
        source_pdf.write_bytes(source_pdf.read_bytes() + b"source-version-changed")

        self.assertIsNone(document_text.cached_text(self.root, "DOC-REPORT"))
        self.assertIsNone(document_text.page_text(self.root, "DOC-REPORT", 1))

    def test_page_evidence_rejects_source_change_during_verification(self) -> None:
        self.read(["DOC-REPORT"])
        original_loader = document_text._load_cached_text

        def change_source_after_loading(root, document):
            loaded = original_loader(root, document)
            source_path = root / "workspace/inbox" / document["file"]
            source_path.write_bytes(source_path.read_bytes() + b"changed-during-check")
            return loaded

        with mock.patch.object(
            document_text,
            "_load_cached_text",
            side_effect=change_source_after_loading,
        ):
            with self.assertRaisesRegex(
                document_text.DocumentError, "changed during evidence verification"
            ):
                document_text.page_evidence(self.root, "DOC-REPORT", 1)

    def test_cached_transcript_rejects_wrong_document_identity_or_hash(self) -> None:
        self.read(["DOC-REPORT"])
        document = document_text.get_document(self.root, "DOC-REPORT")
        transcript_path = (
            document_text.cache(self.root)
            / "text"
            / f"v{document_text.TRANSCRIPTION_PROMPT_VERSION}-{document['sha256']}.json"
        )
        record = json.loads(transcript_path.read_text(encoding="utf-8"))
        record["sha256"] = "f" * 64
        transcript_path.write_text(json.dumps(record), encoding="utf-8")

        with self.assertRaisesRegex(
            document_text.DocumentError, "does not match the current document"
        ):
            document_text.cached_text(self.root, "DOC-REPORT")

    def test_cached_transcript_rejects_invalid_extraction_source_type(self) -> None:
        self.read(["DOC-REPORT"])
        document = document_text.get_document(self.root, "DOC-REPORT")
        transcript_path = (
            document_text.cache(self.root)
            / "text"
            / f"v{document_text.TRANSCRIPTION_PROMPT_VERSION}-{document['sha256']}.json"
        )
        record = json.loads(transcript_path.read_text(encoding="utf-8"))
        record["source"] = []
        transcript_path.write_text(json.dumps(record), encoding="utf-8")

        with self.assertRaisesRegex(
            document_text.DocumentError, "invalid extraction source"
        ):
            document_text.cached_text(self.root, "DOC-REPORT")

    def test_cached_transcript_rejects_incomplete_or_unordered_pages(self) -> None:
        self.read(["DOC-REPORT"])
        document = document_text.get_document(self.root, "DOC-REPORT")
        transcript_path = (
            document_text.cache(self.root)
            / "text"
            / f"v{document_text.TRANSCRIPTION_PROMPT_VERSION}-{document['sha256']}.json"
        )
        record = json.loads(transcript_path.read_text(encoding="utf-8"))
        record["pages"] = [{"page": 2, "text": "forged page one"}]
        transcript_path.write_text(json.dumps(record), encoding="utf-8")

        with self.assertRaisesRegex(
            document_text.DocumentError, "complete ordered page sequence"
        ):
            document_text.cached_text(self.root, "DOC-REPORT")

    def test_evidence_provenance_verifier_reports_empty_case_as_no_facts(self) -> None:
        case = self.case()

        result = case.verify_evidence_provenance()

        self.assertEqual("no_facts", result["status"])
        self.assertEqual(0, result["facts_total"])
        self.assertEqual(0, result["facts_verified"])
        self.assertEqual(0, result["facts_failed"])
        self.assertEqual([], result["facts"])

    def test_evidence_provenance_verifier_accepts_bound_fact(self) -> None:
        self.read(["DOC-REPORT"])
        case = self.case()
        case.record_fact(
            "not_ready",
            "DOC-REPORT",
            1,
            "Open Severity 1 defects: 21",
            "The report records 21 open severity-one defects.",
        )

        result = case.verify_evidence_provenance()

        self.assertEqual("verified", result["status"])
        self.assertEqual(1, result["facts_verified"])
        self.assertEqual(0, result["facts_failed"])
        self.assertEqual("verified", result["facts"][0]["status"])

    def test_evidence_provenance_verifier_detects_replaced_source(self) -> None:
        self.read(["DOC-REPORT"])
        case = self.case()
        case.record_fact(
            "not_ready",
            "DOC-REPORT",
            1,
            "Open Severity 1 defects: 21",
            "The report records open severity-one defects.",
        )
        source = self.root / "workspace/inbox/DOC-REPORT.pdf"
        source.write_bytes(source.read_bytes() + b"replacement-bytes")

        result = case.verify_evidence_provenance()

        self.assertEqual("failed", result["status"])
        self.assertIn("source_hash_mismatch", result["facts"][0]["issues"])

    def test_evidence_provenance_verifier_detects_missing_transcript(self) -> None:
        self.read(["DOC-REPORT"])
        document = document_text.get_document(self.root, "DOC-REPORT")
        case = self.case()
        case.record_fact(
            "not_ready",
            "DOC-REPORT",
            1,
            "Open Severity 1 defects: 21",
            "The report records open severity-one defects.",
        )
        transcript = (
            document_text.cache(self.root)
            / "text"
            / f"v{document_text.TRANSCRIPTION_PROMPT_VERSION}-{document['sha256']}.json"
        )
        transcript.unlink()

        result = case.verify_evidence_provenance()

        self.assertEqual("failed", result["status"])
        self.assertIn("transcript_missing_or_not_regular", result["facts"][0]["issues"])

    def test_evidence_provenance_verifier_detects_missing_page_image(self) -> None:
        self.read(["DOC-REPORT"])
        case = self.case()
        case.record_fact(
            "not_ready",
            "DOC-REPORT",
            1,
            "Open Severity 1 defects: 21",
            "The report records 21 open severity-one defects.",
        )
        page_image = self.root / "workspace/inbox/pages/DOC-REPORT-p1.png"
        self.assertTrue(page_image.is_file())
        page_image.unlink()

        result = case.verify_evidence_provenance()

        self.assertEqual("failed", result["status"])
        self.assertIn(
            "source_page_image_missing_or_not_regular",
            result["facts"][0]["issues"],
        )

    def test_record_fact_refuses_an_invented_quote_and_reports_progress(self) -> None:
        self.read(["DOC-REPORT"])
        case = self.case()
        with self.assertRaisesRegex(CaseError, "quote not found"):
            case.record_fact(
                "not_ready", "DOC-REPORT", 1, "The system was fully ready.", "claim"
            )
        fact = case.record_fact(
            "not_ready", "DOC-REPORT", 1, "Open Severity 1 defects: 21", "21 Sev-1 open"
        )
        self.assertEqual("proven", case.data["checklist"]["not_ready"]["status"])
        self.assertIn("timing", fact["progress"]["summary"])

    def test_limits_three_facts_per_item_and_three_citations_per_finding(self) -> None:
        self.read(["DOC-REPORT"])
        case = self.case()
        for _ in range(case_record.MAX_FACTS_PER_ITEM):
            case.record_fact(
                "not_ready", "DOC-REPORT", 1, "Overall status is green", "x"
            )
        with self.assertRaisesRegex(case_record.FactLimitError, "already has 3 facts"):
            case.record_fact(
                "not_ready", "DOC-REPORT", 1, "Overall status is green", "x"
            )
        citation = {
            "document_id": "DOC-REPORT",
            "page": 1,
            "quote": "Overall status is green",
        }
        finding = {
            "item": "not_ready",
            "status": "proven",
            "summary": "x",
            "citations": [citation] * 4,
        }
        with self.assertRaisesRegex(CaseError, "cites 4 facts"):
            case.file_memo(
                {"conclusion": "c", "findings": [finding], "gaps": ""}, "unverified"
            )

    def test_flagged_document_withdraws_and_blocks_facts(self) -> None:
        self.read(["DOC-MEMO"])
        case = self.case()
        case.record_fact(
            "counterevidence",
            "DOC-MEMO",
            1,
            "Attorney work product for the review team",
            "c",
        )
        case.flag_privileged("DOC-MEMO", "attorney work product")
        self.assertEqual([], case.data["facts"])
        with self.assertRaisesRegex(CaseError, "confidential"):
            case.record_fact(
                "counterevidence",
                "DOC-MEMO",
                1,
                "Attorney work product for the review team",
                "c",
            )

    def test_fact_ids_are_not_reused_after_privileged_withdrawal(self) -> None:
        self.read(["DOC-MEMO", "DOC-REPORT"])
        case = self.case()
        first = case.record_fact(
            "counterevidence",
            "DOC-MEMO",
            1,
            "Attorney work product for the review team",
            "temporary fact",
        )
        self.assertEqual("F1", first["id"])

        case.flag_privileged("DOC-MEMO", "attorney work product")
        second = case.record_fact(
            "not_ready",
            "DOC-REPORT",
            1,
            "Open Severity 1 defects: 21",
            "open defect count",
        )
        self.assertEqual("F2", second["id"])
        self.assertEqual(["F2"], case.data["checklist"]["not_ready"]["facts"])

    def test_case_record_read_only_loader_verifies_without_creating_lock_file(self) -> None:
        case = self.case()
        lock_path = case.audit_journal.lock_path
        lock_path.unlink(missing_ok=True)
        original_case = case.path.read_bytes()

        loaded = CaseRecord.load_read_only(self.root, self.run_id)

        self.assertEqual("verified", loaded.audit_integrity)
        self.assertEqual(original_case, case.path.read_bytes())
        self.assertFalse(lock_path.exists())

    def test_case_record_read_only_loader_rejects_mismatched_run_id(self) -> None:
        case = self.case()
        original = case.path.read_text(encoding="utf-8")
        data = json.loads(original)
        data["run_id"] = "another-run"
        case.path.write_text(json.dumps(data), encoding="utf-8")
        journal_bytes = case.audit_journal.path.read_bytes()

        with self.assertRaisesRegex(
            case_record.AuditIntegrityError, "run ID does not match"
        ):
            CaseRecord.load_read_only(self.root, self.run_id)

        self.assertEqual(journal_bytes, case.audit_journal.path.read_bytes())

    def test_case_record_read_only_loader_does_not_migrate_legacy_case(self) -> None:
        legacy_root = self.root / "legacy-readonly"
        case_dir = legacy_root / "workspace" / "case_records"
        case_dir.mkdir(parents=True)
        legacy_path = case_dir / "legacy-run.json"
        legacy_payload = {
            "run_id": "legacy-run",
            "facts": [],
            "flags": [],
            "read_ids": [],
            "audit": [],
        }
        original = json.dumps(legacy_payload).encode("utf-8")
        legacy_path.write_bytes(original)

        loaded = CaseRecord.load_read_only(legacy_root, "legacy-run")

        self.assertEqual("legacy_unanchored", loaded.audit_integrity)
        self.assertEqual(original, legacy_path.read_bytes())
        self.assertFalse((legacy_root / "workspace" / "audit").exists())

    def test_workspace_wide_privilege_flag_blocks_new_runs_and_fact_recording(self) -> None:
        self.read(["DOC-REPORT"])
        privileged_case = self.case()
        privileged_case.flag_privileged(
            "DOC-REPORT", "synthetic workspace-wide privilege test"
        )

        other_run = new_run(
            self.root, instructions="i", objective="o", verification=False
        )
        other_case = CaseRecord(self.root, other_run)
        other_case.set_checklist(support.CHECKLIST_ITEMS)

        with self.assertRaisesRegex(
            CaseError, "active privilege flag"
        ):
            case_record.assert_no_active_privilege_flags(
                self.root, ["DOC-REPORT"]
            )

        with self.assertRaisesRegex(CaseError, "active privilege flag"):
            other_case.record_fact(
                "not_ready",
                "DOC-REPORT",
                1,
                "Synthetic quotation from a privileged document",
                "must not be recorded",
            )
        self.assertEqual([], other_case.data["facts"])

    def test_case_record_read_only_loader_rejects_symlinked_workspace_ancestor(self) -> None:
        self.case()
        workspace = self.root / "workspace"
        relocated = self.root / "workspace-real"
        workspace.rename(relocated)
        try:
            workspace.symlink_to(relocated, target_is_directory=True)
        except (OSError, NotImplementedError) as error:
            relocated.rename(workspace)
            self.skipTest(f"directory symlinks are unavailable: {type(error).__name__}")
        try:
            with self.assertRaisesRegex(case_record.AuditIntegrityError, "symbolic link"):
                CaseRecord.load_read_only(self.root, self.run_id)
        finally:
            workspace.unlink(missing_ok=True)
            relocated.rename(workspace)

    def test_evidence_retention_report_rejects_symlinked_cache_ancestor(self) -> None:
        from agent_kit.evidence_retention import build_retention_report

        self.read(["DOC-REPORT"])
        case = self.case()
        case.mark_read(["DOC-REPORT"])
        cache_root = self.root / "workspace" / "cache"
        relocated = self.root / "workspace" / "cache-real"
        cache_root.rename(relocated)
        try:
            cache_root.symlink_to(relocated, target_is_directory=True)
        except (OSError, NotImplementedError) as error:
            relocated.rename(cache_root)
            self.skipTest(f"directory symlinks are unavailable: {type(error).__name__}")
        try:
            result = build_retention_report(
                self.root, case.data, audit_integrity=case.audit_integrity
            )
            self.assertEqual("unsafe_symlink", result["documents"][0]["transcript_cache"]["status"])
        finally:
            cache_root.unlink(missing_ok=True)
            relocated.rename(cache_root)

    def test_document_inventory_rejects_symlinked_source_documents(self) -> None:
        inbox = self.root / "workspace" / "inbox"
        external = self.root / "external-source.pdf"
        external.write_bytes(b"synthetic external source")
        linked = inbox / "DOC-LINKED.pdf"
        try:
            linked.symlink_to(external)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"file symlinks are unavailable: {type(error).__name__}")
        with self.assertRaisesRegex(document_text.DocumentError, "symbolic link"):
            document_text.list_documents(self.root)

    def test_document_cache_rejects_symlinked_cache_directory(self) -> None:
        cache_path = self.root / "workspace" / "cache"
        relocated = self.root / "workspace" / "cache-real"
        document_text.cache(self.root)
        cache_path.rename(relocated)
        try:
            cache_path.symlink_to(relocated, target_is_directory=True)
        except (OSError, NotImplementedError) as error:
            relocated.rename(cache_path)
            self.skipTest(f"directory symlinks are unavailable: {type(error).__name__}")
        try:
            with self.assertRaisesRegex(document_text.DocumentError, "symbolic link"):
                document_text.cache(self.root)
        finally:
            cache_path.unlink(missing_ok=True)
            relocated.rename(cache_path)

    def test_transcript_cache_rejects_symlinked_cache_file(self) -> None:
        self.read(["DOC-REPORT"])
        document = document_text.get_document(self.root, "DOC-REPORT")
        cache_path = (
            document_text.cache(self.root)
            / "text"
            / f"v{document_text.TRANSCRIPTION_PROMPT_VERSION}-{document['sha256']}.json"
        )
        external = self.root / "external-transcript.json"
        external.write_text(
            json.dumps({
                "document_id": "DOC-REPORT",
                "sha256": document["sha256"],
                "pages": [{"page": 1, "text": "external"}],
            }),
            encoding="utf-8",
        )
        cache_path.unlink()
        try:
            cache_path.symlink_to(external)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"file symlinks are unavailable: {type(error).__name__}")
        with self.assertRaisesRegex(document_text.DocumentError, "symbolic link"):
            document_text.cached_text(self.root, "DOC-REPORT")

    def test_privilege_flag_is_recorded_when_source_path_is_unsafe(self) -> None:
        self.read(["DOC-REPORT"])
        case = self.case()
        case.record_fact(
            "not_ready",
            "DOC-REPORT",
            1,
            "Open Severity 1 defects: 21",
            "open defect count",
        )
        source = self.root / "workspace" / "inbox" / "DOC-REPORT.pdf"
        relocated = self.root / "external-original.pdf"
        source.rename(relocated)
        try:
            source.symlink_to(relocated)
        except (OSError, NotImplementedError) as error:
            relocated.rename(source)
            self.skipTest(f"file symlinks are unavailable: {type(error).__name__}")
        try:
            flag = case.flag_privileged(
                "DOC-REPORT", "synthetic source-path privilege screening test"
            )
            self.assertEqual("failed", flag["local_cache_purge"]["status"])
            self.assertTrue(case.flagged("DOC-REPORT"))
            self.assertEqual([], case.data["facts"])
            self.assertNotIn("DOC-REPORT", case.data["read_ids"])
        finally:
            source.unlink(missing_ok=True)
            relocated.rename(source)

    def test_privilege_flag_is_recorded_when_cache_path_is_unsafe(self) -> None:
        self.read(["DOC-REPORT"])
        case = self.case()
        case.record_fact(
            "not_ready",
            "DOC-REPORT",
            1,
            "Open Severity 1 defects: 21",
            "open defect count",
        )
        cache_path = self.root / "workspace" / "cache"
        relocated = self.root / "workspace" / "cache-real"
        cache_path.rename(relocated)
        try:
            cache_path.symlink_to(relocated, target_is_directory=True)
        except (OSError, NotImplementedError) as error:
            relocated.rename(cache_path)
            self.skipTest(f"directory symlinks are unavailable: {type(error).__name__}")
        try:
            flag = case.flag_privileged(
                "DOC-REPORT", "synthetic privilege screening test"
            )
            self.assertEqual("failed", flag["local_cache_purge"]["status"])
            self.assertTrue(case.flagged("DOC-REPORT"))
            self.assertEqual([], case.data["facts"])
        finally:
            cache_path.unlink(missing_ok=True)
            relocated.rename(cache_path)


    def test_evidence_retention_report_discloses_local_audit_assurance(self) -> None:
        from agent_kit.evidence_retention import build_retention_report

        case = self.case()
        result = build_retention_report(
            self.root,
            case.data,
            audit_integrity="verified",
            audit_hmac_authenticated=False,
            remote_audit_configured=True,
        )
        self.assertEqual("local_chain_only", result["audit_verification"]["scope"])
        self.assertEqual("not_configured", result["audit_verification"]["hmac_authentication_status"])
        self.assertEqual("not_checked", result["audit_verification"]["remote_anchor_status"])
        self.assertTrue(result["audit_verification"]["remote_audit_configured"])
        self.assertEqual(2, len(result["audit_warnings"]))
        self.assertTrue(any("HMAC authentication is not configured" in item for item in result["audit_warnings"]))
        self.assertTrue(any("Remote audit is configured but was not contacted" in item for item in result["audit_warnings"]))

    def test_legacy_privilege_flag_reports_unknown_provider_retention_and_remaining_renders(self) -> None:
        from agent_kit.evidence_retention import build_retention_report

        case = self.case()
        case.mark_read(["DOC-REPORT"])
        source = self.root / "workspace" / "inbox" / "DOC-REPORT.pdf"
        page_image = self.root / "workspace" / "inbox" / "pages" / "DOC-REPORT-p1.png"
        self.assertTrue(source.is_file())
        self.assertTrue(page_image.is_file())
        page_image.write_bytes(page_image.read_bytes() + b"synthetic-tamper")

        # Simulate an older privilege flag that predates purge/provider metadata fields.
        case.data["flags"].append({
            "kind": "privileged",
            "document_id": "DOC-REPORT",
            "reason": "legacy privilege marker",
            "review": "pending",
            "at": "2026-01-01T00:00:00Z",
        })
        case._save("legacy_privilege_flag_seeded", "test", {})

        result = build_retention_report(
            self.root,
            case.data,
            audit_integrity=case.audit_integrity,
        )
        item = result["documents"][0]
        provider = item["provider_retention"]
        guidance = " ".join(item["recovery_guidance"])

        self.assertEqual("blocked_by_privilege_review", result["status"])
        self.assertEqual("not_recorded", item["local_purge"]["status"])
        self.assertEqual("present_unverified", item["rendered_pages"]["status"])
        self.assertFalse(provider["file_id_recorded"])
        self.assertIsNone(provider["external_processing_may_have_occurred"])
        self.assertEqual("selected_run_record_only", provider["assessment_scope"])
        self.assertIn("No local cache purge is recorded", guidance)
        self.assertIn("Rendered page assets remain present but are unverified", guidance)
        self.assertIn("older run", guidance)
        self.assertIn("non-file model request", guidance)
        self.assertIn("shared analysis-cache directory is not inspected", guidance)


    def test_evidence_retention_report_identifies_available_local_artifacts(self) -> None:
        from agent_kit.evidence_retention import build_retention_report

        self.read(["DOC-REPORT"])
        case = self.case()
        case.mark_read(["DOC-REPORT"])

        result = build_retention_report(self.root, case.data, audit_integrity=case.audit_integrity)

        self.assertEqual("verified", result["case_audit_integrity"])
        self.assertEqual("available", result["status"])
        self.assertTrue(result["read_only"])
        self.assertFalse(result["remote_checks_performed"])
        self.assertFalse(result["recovery_performed"])
        self.assertEqual("present", result["documents"][0]["source"]["status"])
        self.assertEqual(
            "present_unverified",
            result["documents"][0]["transcript_cache"]["status"],
        )
        self.assertEqual(
            "verified_manifest_and_pages",
            result["documents"][0]["rendered_pages"]["status"],
        )
        self.assertIsNone(
            result["documents"][0]["analysis_cache"]["purge_trigger_document_id"]
        )

    def test_evidence_retention_report_attributes_privilege_purge_without_restoring(self) -> None:
        from agent_kit.evidence_retention import build_retention_report

        self.read(["DOC-REPORT"])
        case = self.case()
        case.mark_read(["DOC-REPORT"])
        flag = case.flag_privileged("DOC-REPORT", "synthetic privilege retention test")

        result = build_retention_report(self.root, case.data, audit_integrity=case.audit_integrity)

        item = result["documents"][0]
        self.assertEqual("blocked_by_privilege_review", result["status"])
        self.assertEqual("active", item["privilege"]["status"])
        self.assertEqual("present", item["source"]["status"])
        self.assertEqual(
            "purged_by_recorded_privilege_action",
            item["transcript_cache"]["status"],
        )
        self.assertEqual(
            "purged_by_recorded_privilege_action",
            item["rendered_pages"]["status"],
        )
        self.assertEqual("complete", item["local_purge"]["status"])
        self.assertEqual("global_purge_recorded", item["analysis_cache"]["status"])
        self.assertEqual("shared_analysis_cache_directory", item["analysis_cache"]["scope"])
        self.assertFalse(item["analysis_cache"]["attributed_to_this_document"])
        self.assertEqual("DOC-REPORT", item["analysis_cache"]["purge_trigger_document_id"])
        self.assertTrue(any("blocked" in message for message in item["recovery_guidance"]))
        self.assertFalse(result["recovery_performed"])
        self.assertEqual("complete", flag["local_cache_purge"]["status"])

    def test_evidence_retention_report_distinguishes_unattributed_missing_transcript(self) -> None:
        from agent_kit.evidence_retention import build_retention_report

        self.read(["DOC-REPORT"])
        case = self.case()
        case.mark_read(["DOC-REPORT"])
        document = document_text.get_document(self.root, "DOC-REPORT")
        transcript = (
            document_text.cache(self.root)
            / "text"
            / f"v{document_text.TRANSCRIPTION_PROMPT_VERSION}-{document['sha256']}.json"
        )
        transcript.unlink()

        result = build_retention_report(self.root, case.data, audit_integrity=case.audit_integrity)

        self.assertEqual("review_required", result["status"])
        self.assertEqual(
            "missing_unattributed",
            result["documents"][0]["transcript_cache"]["status"],
        )
        self.assertTrue(any("does not call an API" in message for message in result["documents"][0]["recovery_guidance"]))

    def test_evidence_retention_report_never_claims_a_missing_source_can_be_rebuilt_from_hash(self) -> None:
        from agent_kit.evidence_retention import build_retention_report

        self.read(["DOC-REPORT"])
        case = self.case()
        case.mark_read(["DOC-REPORT"])
        source = self.root / "workspace/inbox/DOC-REPORT.pdf"
        source.unlink()

        result = build_retention_report(self.root, case.data, audit_integrity=case.audit_integrity)

        self.assertEqual("review_required", result["status"])
        self.assertEqual("missing", result["documents"][0]["source"]["status"])
        self.assertTrue(any("hash cannot reconstruct file bytes" in message for message in result["documents"][0]["recovery_guidance"]))

    def test_evidence_retention_report_rejects_unsafe_document_ids(self) -> None:
        from agent_kit.evidence_retention import build_retention_report

        with self.assertRaisesRegex(ValueError, "document ID is invalid"):
            build_retention_report(self.root, self.case().data, "../DOC-REPORT")

    def test_evidence_retention_report_marks_unhashed_facts_as_legacy(self) -> None:
        from agent_kit.evidence_retention import build_retention_report

        self.read(["DOC-REPORT"])
        case = self.case()
        case.record_fact(
            "not_ready",
            "DOC-REPORT",
            1,
            "Open Severity 1 defects: 21",
            "The report records open severity-one defects.",
        )

        # Simulate a historical fact created before source-bound provenance.
        # record_fact() now correctly creates provenance, so remove those fields
        # only from the legacy snapshot passed to the retention report.
        provenance_fields = {
            "source_filename",
            "source_modality",
            "source_document_sha256",
            "source_page_image_sha256",
            "transcript_sha256",
            "transcription_prompt_version",
            "transcription_source",
        }

        legacy_case_data = dict(case.data)
        legacy_case_data["facts"] = [
            {
                key: value
                for key, value in fact.items()
                if key not in provenance_fields
            }
            for fact in case.data["facts"]
        ]

        self.assertEqual(1, len(legacy_case_data["facts"]))
        for field in provenance_fields:
            self.assertNotIn(field, legacy_case_data["facts"][0])

        result = build_retention_report(
            self.root,
            legacy_case_data,
            audit_integrity=case.audit_integrity,
        )

        self.assertEqual(
            "legacy_unbound",
            result["documents"][0]["facts"]["source_binding"],
        )

    def test_evidence_retention_report_returns_no_documents_for_empty_run(self) -> None:
        from agent_kit.evidence_retention import build_retention_report

        case = self.case()
        result = build_retention_report(self.root, case.data, audit_integrity=case.audit_integrity)

        self.assertEqual("no_documents", result["status"])
        self.assertEqual(0, result["document_count"])
        self.assertEqual([], result["documents"])

    def test_evidence_retention_report_detects_current_source_hash_mismatch(self) -> None:
        from agent_kit.evidence_retention import build_retention_report

        self.read(["DOC-REPORT"])
        case = self.case()
        case.record_fact(
            "not_ready",
            "DOC-REPORT",
            1,
            "Open Severity 1 defects: 21",
            "The report records open severity-one defects.",
        )
        case.data["facts"][0]["source_document_sha256"] = "f" * 64
        case._save("test_seed_bound_source_hash", "test", {})

        result = build_retention_report(self.root, case.data, audit_integrity=case.audit_integrity)

        self.assertEqual("review_required", result["status"])
        self.assertEqual(
            "current_source_differs_from_recorded_fact_hashes",
            result["documents"][0]["facts"]["source_binding"],
        )
        self.assertTrue(any("differs from" in message for message in result["documents"][0]["recovery_guidance"]))

    def test_evidence_retention_report_does_not_attribute_purge_without_verified_audit(self) -> None:
        from agent_kit.evidence_retention import build_retention_report

        self.read(["DOC-REPORT"])
        case = self.case()
        case.mark_read(["DOC-REPORT"])
        case.flag_privileged("DOC-REPORT", "synthetic retention audit test")

        result = build_retention_report(
            self.root, case.data, audit_integrity="legacy_unanchored"
        )
        item = result["documents"][0]

        self.assertEqual("legacy_unanchored", result["case_audit_integrity"])
        self.assertEqual("blocked_by_privilege_review", result["status"])
        self.assertEqual("missing_unattributed", item["transcript_cache"]["status"])
        self.assertEqual("global_purge_reported_unverified", item["analysis_cache"]["status"])
        self.assertFalse(item["analysis_cache"]["attributed_to_this_document"])
        self.assertTrue(any("audit is not verified" in message for message in item["recovery_guidance"]))

    def test_privileged_flag_purges_local_derivatives_but_records_remote_review_gap(self) -> None:
        self.read(["DOC-REPORT"], "read source for cache purge test")
        case = self.case()
        document = document_text.get_document(self.root, "DOC-REPORT")
        recorded = case.record_fact(
            "not_ready",
            "DOC-REPORT",
            1,
            "Open Severity 1 defects: 21",
            "The report records open severity-one defects.",
        )
        self.assertEqual("F1", recorded["id"])

        cache_root = document_text.cache(self.root)
        transcript = cache_root / "text" / f"v3-{document['sha256']}.json"
        analysis_files = list((cache_root / "analysis").glob("*.json"))
        self.assertTrue(transcript.is_file())
        self.assertTrue(analysis_files)
        self.assertTrue(any(
            json.loads(path.read_text(encoding="utf-8")).get("document_id") == "DOC-REPORT"
            for path in analysis_files
        ))

        registry_path = cache_root / "files.json"
        registry_path.write_text(
            json.dumps({document["sha256"]: "provider-file-123"}),
            encoding="utf-8",
        )
        source_pdf = self.root / "workspace/inbox" / document["file"]
        page_image = self.root / "workspace/inbox/pages/DOC-REPORT-p1.png"
        render_manifest = self.root / "workspace/inbox/pages/DOC-REPORT.render.json"
        self.assertTrue(source_pdf.is_file())
        self.assertTrue(page_image.is_file())
        self.assertTrue(render_manifest.is_file())

        result = case.flag_privileged("DOC-REPORT", "attorney work product")
        purge = result["local_cache_purge"]
        self.assertGreaterEqual(purge["transcription_cache_files_removed"], 1)
        self.assertGreaterEqual(purge["analysis_cache_files_removed"], 1)
        self.assertTrue(purge["provider_file_id_recorded"])
        self.assertFalse(purge["provider_deletion_attempted"])
        self.assertTrue(purge["provider_retention_review_required"])

        self.assertFalse(transcript.exists())
        self.assertFalse(any(
            json.loads(path.read_text(encoding="utf-8")).get("document_id") == "DOC-REPORT"
            for path in (cache_root / "analysis").glob("*.json")
        ))
        self.assertFalse(page_image.exists())
        self.assertFalse(render_manifest.exists())
        self.assertTrue(source_pdf.is_file(), "original inbox source is retained, not deleted")
        self.assertEqual(
            "provider-file-123",
            json.loads(registry_path.read_text(encoding="utf-8"))[document["sha256"]],
        )
        self.assertFalse(document_text._verified_render_manifest(source_pdf))
        self.assertEqual([], case.data["facts"])
        self.assertEqual([], case.data["checklist"]["not_ready"]["facts"])
        self.assertTrue(case.flagged("DOC-REPORT"))
        self.assertEqual(
            "not_attempted_manual_review_required",
            result["provider_deletion_status"],
        )

    def test_provider_upload_must_be_deleted_before_retention_review(self) -> None:
        self.read(["DOC-REPORT"], "upload fixture for provider deletion review")
        case = self.case()
        file_id = document_text.provider_file_id(self.root, "DOC-REPORT")
        self.assertTrue(file_id)
        case.file_memo({"findings": []}, "awaiting_signoff")
        case.acknowledge_memo_preparation(
            "Reviewed the complete draft and cited evidence.", "preparer-delete"
        )
        flag = case.flag_privileged("DOC-REPORT", "privilege review")
        self.assertTrue(flag["provider_file_id_recorded"])
        self.assertEqual(file_id, flag["provider_file_id"])
        case.review_privileged(
            "DOC-REPORT", "confirmed", "Privilege classification confirmed.",
            "reviewer-delete",
        )
        with self.assertRaisesRegex(CaseError, "known Meta Files API uploads are deleted"):
            case.review_memo(
                True, "Approval attempt before upload deletion.", "reviewer-delete"
            )

        with self.assertRaisesRegex(CaseError, "delete it first"):
            case.review_provider_retention(
                "DOC-REPORT", "Reviewed retention terms.", "reviewer-delete"
            )

        case.record_provider_file_deletion(
            "DOC-REPORT", file_id, "delete_requested", "reviewer-delete"
        )
        case.record_provider_file_deletion(
            "DOC-REPORT", file_id, "delete_failed", "reviewer-delete",
            "APIError",
        )
        with self.assertRaisesRegex(CaseError, "delete it first"):
            case.review_provider_retention(
                "DOC-REPORT", "Reviewed retention terms.", "reviewer-delete"
            )

        case.record_provider_file_deletion(
            "DOC-REPORT", file_id, "delete_requested", "reviewer-delete"
        )
        case.record_provider_file_deletion(
            "DOC-REPORT", file_id, "deleted_from_files_api", "reviewer-delete"
        )
        self.assertTrue(
            document_text.clear_provider_file_id(self.root, "DOC-REPORT", file_id)
        )
        self.assertEqual(
            "deleted_from_files_api",
            case.data["flags"][-1]["provider_deletion_status"],
        )
        self.assertIsNone(document_text.provider_file_id(self.root, "DOC-REPORT"))

        reviewed = case.review_provider_retention(
            "DOC-REPORT",
            "The known Meta Files API upload was deleted. Other inference records, logs, "
            "backups, and prior requests were not independently verified as erased.",
            "reviewer-delete",
        )
        self.assertTrue(reviewed["remote_file_deleted_from_files_api"])
        self.assertFalse(reviewed["complete_provider_erasure_proven"])
        approved = case.review_memo(
            True,
            "Known Files API upload deletion and separate provider retention review completed.",
            "reviewer-delete",
        )
        self.assertEqual("approved", approved["status"])

    def test_legacy_privileged_flag_reconciles_cache_purge_and_can_be_reviewed(self) -> None:
        self.read(["DOC-REPORT"])
        case = self.case()
        document = document_text.get_document(self.root, "DOC-REPORT")
        case.data["flags"].append({
            "kind": "privileged",
            "document_id": "DOC-REPORT",
            "reason": "legacy flag",
            "review": "pending",
            "at": "2026-01-01T00:00:00Z",
        })
        case._save("legacy_flag_seeded", "test", {})

        flag = case.flag_privileged("DOC-REPORT", "reconcile legacy flag")
        self.assertEqual("complete", flag["local_cache_purge"]["status"])
        self.assertFalse((document_text.cache(self.root) / "text" / f"v3-{document['sha256']}.json").exists())

        reviewed = case.review_privileged(
            "DOC-REPORT", "confirmed", "Confirmed after review.", "reviewer-legacy"
        )
        self.assertEqual("confirmed", reviewed["decision"])
        self.assertEqual(
            "not_attempted_manual_review_required",
            reviewed["provider_deletion_status"],
        )
        file_id = flag.get("provider_file_id")
        self.assertTrue(file_id)
        case.record_provider_file_deletion(
            "DOC-REPORT", file_id, "delete_requested", "reviewer-legacy"
        )
        case.record_provider_file_deletion(
            "DOC-REPORT", file_id, "deleted_from_files_api", "reviewer-legacy"
        )
        self.assertTrue(
            document_text.clear_provider_file_id(self.root, "DOC-REPORT", file_id)
        )
        retention = case.review_provider_retention(
            "DOC-REPORT",
            "Synthetic test records deletion of the known Files API upload. Other "
            "provider-side records were not verified as erased.",
            "reviewer-legacy",
        )
        self.assertEqual("reviewed", retention["provider_retention_review"])
        self.assertTrue(retention["remote_file_deleted_from_files_api"])
        self.assertFalse(retention["complete_provider_erasure_proven"])

    def test_privileged_flag_still_blocks_document_when_local_purge_fails(self) -> None:
        self.read(["DOC-REPORT"])
        case = self.case()
        case.record_fact(
            "not_ready", "DOC-REPORT", 1,
            "Open Severity 1 defects: 21", "Fact before the flag."
        )

        with mock.patch.object(
            document_text,
            "purge_local_document_caches",
            side_effect=PermissionError("cache directory is read-only"),
        ):
            flag = case.flag_privileged("DOC-REPORT", "privilege concern")

        self.assertEqual("failed", flag["local_cache_purge"]["status"])
        self.assertEqual("PermissionError", flag["local_cache_purge"]["error_type"])
        self.assertTrue(case.flagged("DOC-REPORT"))
        self.assertEqual([], case.data["facts"])
        self.assertEqual([], case.data["checklist"]["not_ready"]["facts"])

    def test_memo_approval_waits_for_successful_privilege_cache_cleanup(self) -> None:
        self.read(["DOC-REPORT"])
        case = self.case()
        with mock.patch.object(
            document_text,
            "purge_local_document_caches",
            side_effect=PermissionError("cache directory is read-only"),
        ):
            flag = case.flag_privileged("DOC-REPORT", "privilege concern")
        self.assertEqual("failed", flag["local_cache_purge"]["status"])
        case.file_memo({"findings": []}, "awaiting_signoff")
        case.acknowledge_memo_preparation(
            "Reviewed the complete draft and cited evidence.", "preparer-cleanup"
        )
        case.review_privileged(
            "DOC-REPORT", "confirmed", "Privilege confirmed.", "reviewer-cleanup"
        )

        with self.assertRaisesRegex(CaseError, "local cache cleanup is incomplete"):
            case.review_memo(True, "attempt before cache cleanup", "reviewer-cleanup")

        successful_purge = {
            "status": "complete",
            "transcription_cache_files_removed": 0,
            "analysis_cache_files_removed": 0,
            "rendered_page_files_removed": 0,
            "provider_file_id_recorded": False,
            "provider_deletion_attempted": False,
            "provider_retention_review_required": True,
        }
        with mock.patch.object(
            document_text,
            "purge_local_document_caches",
            return_value=successful_purge,
        ):
            retried = case.flag_privileged(
                "DOC-REPORT", "retry after fixing permissions", "reviewer-cleanup"
            )
        self.assertEqual("complete", retried["local_cache_purge"]["status"])
        self.assertEqual(
            "reviewer-cleanup",
            case.data["audit"][-1]["actor"],
        )
        file_id = retried.get("provider_file_id")
        self.assertTrue(file_id)
        with self.assertRaisesRegex(CaseError, "known Meta Files API uploads are deleted"):
            case.review_memo(
                True, "attempt before provider file deletion", "reviewer-cleanup"
            )
        case.record_provider_file_deletion(
            "DOC-REPORT", file_id, "delete_requested", "reviewer-cleanup"
        )
        case.record_provider_file_deletion(
            "DOC-REPORT", file_id, "deleted_from_files_api", "reviewer-cleanup"
        )
        self.assertTrue(
            document_text.clear_provider_file_id(self.root, "DOC-REPORT", file_id)
        )
        with self.assertRaisesRegex(CaseError, "provider-side retention is manually reviewed"):
            case.review_memo(
                True, "attempt before provider retention review", "reviewer-cleanup"
            )
        retention = case.review_provider_retention(
            "DOC-REPORT",
            "Known Files API upload deleted. Other provider-side records were not "
            "independently verified as erased.",
            "reviewer-cleanup",
        )
        self.assertTrue(retention["remote_file_deleted_from_files_api"])
        self.assertFalse(retention["complete_provider_erasure_proven"])
        case.review_memo(True, "approved after local and provider retention review", "reviewer-cleanup")
        self.assertEqual("approved", case.data["memo"]["status"])

    def test_privilege_decision_is_explicit_and_never_restores_withdrawn_facts(self) -> None:
        self.read(["DOC-REPORT"])
        case = self.case()
        fact = case.record_fact(
            "not_ready",
            "DOC-REPORT",
            1,
            "Open Severity 1 defects: 21",
            "Open defect count.",
        )
        # Prepare a separate run's fact before the first run purges the shared document cache.
        other_case = CaseRecord(self.root, "privilege-rejection")
        other_case.set_checklist([support.checklist_item("not_ready")])
        other_case.record_fact(
            "not_ready",
            "DOC-REPORT",
            1,
            "Open Severity 1 defects: 21",
            "Fact later withdrawn.",
        )

        case.flag_privileged("DOC-REPORT", "privilege review required")
        case.file_memo({"findings": []}, "awaiting_signoff")
        case.acknowledge_memo_preparation(
            "Reviewed the complete draft and cited evidence.", "preparer-1"
        )

        with self.assertRaisesRegex(CaseError, "privilege flags remain unreviewed"):
            case.review_memo(True, "attempt without privilege decision", "reviewer-1")

        decision = case.review_privileged(
            "DOC-REPORT",
            "confirmed",
            "Reviewed and confirmed as privileged.",
            "reviewer-1",
        )
        self.assertEqual("confirmed", decision["decision"])
        self.assertEqual("reviewer-1", decision["reviewer"])
        self.assertTrue(case.flagged("DOC-REPORT"))
        with self.assertRaisesRegex(CaseError, "known Meta Files API uploads are deleted"):
            case.review_memo(
                True, "attempt before provider upload deletion", "reviewer-1"
            )
        file_id = document_text.provider_file_id(self.root, "DOC-REPORT")
        self.assertTrue(file_id)
        case.record_provider_file_deletion(
            "DOC-REPORT", file_id, "delete_requested", "reviewer-1"
        )
        case.record_provider_file_deletion(
            "DOC-REPORT", file_id, "deleted_from_files_api", "reviewer-1"
        )
        self.assertTrue(
            document_text.clear_provider_file_id(self.root, "DOC-REPORT", file_id)
        )
        case.review_provider_retention(
            "DOC-REPORT",
            "Known Files API upload deleted. Other provider-side records were not "
            "independently verified as erased.",
            "reviewer-1",
        )
        case.review_memo(True, "approved after privilege and retention review", "reviewer-1")

        # The second run already recorded a fact; its own flag must withdraw it too.
        other_case.mark_read(["DOC-REPORT"])
        other_case.flag_privileged("DOC-REPORT", "classification disputed")
        rejected = other_case.review_privileged(
            "DOC-REPORT",
            "rejected",
            "Reviewer determined privilege designation was unsupported.",
            "reviewer-2",
        )
        self.assertEqual("rejected", rejected["decision"])
        self.assertFalse(other_case.flagged("DOC-REPORT"))
        self.assertEqual([], other_case.data["facts"])
        self.assertNotIn("DOC-REPORT", other_case.data["read_ids"])
        self.assertFalse(rejected["source_facts_restored"])

    def test_set_checklist_validates_and_keeps_items_with_facts(self) -> None:
        case = CaseRecord(self.root, self.run_id)
        with self.assertRaisesRegex(CaseError, "snake_case"):
            case.set_checklist([support.checklist_item("Has Spaces")])
        self.read(["DOC-REPORT"])
        case.set_checklist([support.checklist_item("not_ready")])
        case.record_fact(
            "not_ready", "DOC-REPORT", 1, "Open Severity 1 defects: 21", "c"
        )
        with self.assertRaisesRegex(CaseError, "keep the items"):
            case.set_checklist([support.checklist_item("timing")])

    def test_sam_boxes_parse(self) -> None:
        boxes = check_signatures.parse_boxes(
            "<0f>0<|box;x1=1;y1=2;x2=3;y2=4;w=10;h=20|><|mask;x=0;y=0;data=2,2,~ab|>,1<|box;x1=5;y1=6;x2=7;y2=8;w=10;h=20|><|mask;x=0;y=0;data=2,2,!c|>"
        )
        self.assertEqual([0, 1], [b["ordinal"] for b in boxes])
        self.assertEqual([], check_signatures.parse_boxes(""))

    # ---- progress and resume ---------------------------------------------------------
    def test_progress_saves_status_and_notes(self) -> None:
        save_progress(
            self.root,
            self.run_id,
            [{"role": "user", "content": "o"}],
            status="paused",
            note="x",
        )
        progress = load_progress(self.root, self.run_id)
        self.assertEqual(
            ("paused", 0, "x"),
            (progress["status"], progress["turn"], progress["notes"]["note"]),
        )

    def test_resume_after_the_turn_limit_and_nothing_to_resume(self) -> None:
        save_progress(self.root, self.run_id, [], status="paused")
        self.assertIn("more turns", resume(self.root, self.run_id)["message"])
        save_progress(self.root, self.run_id, [], status="answered")
        step = resume(self.root, self.run_id)
        self.assertEqual((None, "answered"), (step["message"], step["status"]))

    # ---- the tools ------------------------------------------------------------------
    def test_tools_run_and_errors_come_back_to_the_model(self) -> None:
        self.assertEqual({"plan": ["a"]}, self.tool("update_plan", {"plan": ["a"]}))
        self.assertIn("DOC-REPORT", str(self.tool("list_documents")))
        self.assertIn(
            "set_checklist first", self.tool("record_fact", support.FACT[1])["error"]
        )
        self.assertIn("unknown tool", self.tool("request_evidence")["error"])
        bad = dict(call("update_plan"), arguments="{not json")
        self.assertIn(
            "not valid JSON",
            tools.run(self.client, self.root, self.run_id, bad)["error"],
        )

    def test_base_tools_without_verification_and_three_more_with_it(self) -> None:
        names = [t["name"] for t in tools.definitions(self.root, self.run_id)]
        self.assertEqual(tools.BASE_TOOLS, names)

        verified = new_run(
            self.root, instructions="i", objective="o", verification=True
        )
        names = [t["name"] for t in tools.definitions(self.root, verified)]

        expected_verifier_tools = [
            "flag_privileged",
            "request_evidence",
            "check_signatures",
        ]

        self.assertEqual(
            expected_verifier_tools,
            names[len(tools.BASE_TOOLS):],
        )
    def test_a_filed_memo_ends_the_run_without_verification(self) -> None:
        result = self.tool("submit_memo", support.MEMO[1])
        self.assertEqual(("answered", "unverified"), (result["status"], result["memo"]))
        self.assertEqual(
            "unverified", CaseRecord(self.root, self.run_id).data["memo"]["status"]
        )

    def test_documents_read_are_remembered(self) -> None:
        self.tool("analyze_document", {"document_ids": ["DOC-REPORT"], "request": "x"})
        self.assertEqual(
            ["DOC-REPORT"], CaseRecord(self.root, self.run_id).data["read_ids"]
        )

    def test_a_check_that_is_not_built_yet_pauses_the_run(self) -> None:
        run_id = new_run(self.root, instructions="i", objective="o", verification=True)
        with mock.patch(
            "agent_kit.tools.set_checklist.importlib.import_module",
            side_effect=NotImplementedError("not implemented yet"),
        ):
            result = self.tool(
                "set_checklist", {"items": support.CHECKLIST_ITEMS}, run_id
            )
        self.assertEqual(
            ("not implemented yet", "paused"), (result["error"], result["status"])
        )

    def test_check_signatures_compares_a_distinct_reference_page(self) -> None:
        run_id = new_run(self.root, instructions="i", objective="o", verification=True)
        args = {"document_id": "DOC-REF", "page": 1, "signer": "Dana Okafor"}
        same = dict(args, reference_document_id="DOC-REF", reference_page=1)
        self.assertIn(
            "different page", self.tool("check_signatures", same, run_id)["error"]
        )

        other = dict(args, reference_document_id="DOC-MEMO", reference_page=1)
        boxes = [{
            "ordinal": 1,
            "x1": 10,
            "y1": 20,
            "x2": 100,
            "y2": 50,
            "width": 90,
            "height": 30,
        }]
        response = mock.Mock()
        response.output_text = json.dumps({
            "verdict": "consistent",
            "reason": "The visible signature features appear similar.",
        })
        with mock.patch.object(
            check_signatures, "segment", return_value=boxes
        ) as segment:
            with mock.patch.object(
                self.client.responses, "create", return_value=response
            ) as create:
                result = self.tool("check_signatures", other, run_id)

        self.assertEqual("consistent", result["verdict"])
        self.assertEqual(2, segment.call_count)
        create.assert_called_once()
        check = CaseRecord(self.root, run_id).data["signature_checks"][0]
        self.assertEqual(
            {"document_id": "DOC-MEMO", "page": 1, "boxes": boxes},
            check["reference"],
        )
        self.assertEqual("pending", check["reference_review"]["decision"])
    def test_invalid_signature_verdict_defaults_to_unclear(self) -> None:
        run_id = new_run(
            self.root, instructions="i", objective="o", verification=True
        )
        args = {
            "document_id": "DOC-REF",
            "page": 1,
            "signer": "Dana Okafor",
            "reference_document_id": "DOC-MEMO",
            "reference_page": 1,
        }

        for response_text in (
            '{"verdict": "suspicious", "reason": "Invalid verdict"}',
            "This is not valid JSON",
        ):
            with self.subTest(response=response_text):
                response = mock.Mock()
                response.output_text = response_text

                with mock.patch.object(
                    self.client.responses,
                    "create",
                    return_value=response,
                ):
                    result = self.tool("check_signatures", args, run_id)

                self.assertEqual("unclear", result["verdict"])

    def test_signature_api_failure_defaults_to_unclear(self) -> None:
        run_id = new_run(
            self.root, instructions="i", objective="o", verification=True
        )
        args = {
            "document_id": "DOC-REF",
            "page": 1,
            "signer": "Dana Okafor",
            "reference_document_id": "DOC-MEMO",
            "reference_page": 1,
        }

        with mock.patch.object(
            self.client.responses,
            "create",
            side_effect=RuntimeError("API unavailable"),
        ) as create:
            result = self.tool("check_signatures", args, run_id)

        self.assertEqual("unclear", result["verdict"])
        self.assertIn("SAM", result["reason"])
        self.assertEqual(2, create.call_count)  # Two SAM attempts; no Muse call.  # Two SAM attempts; no Muse call.

    def test_empty_sam_regions_default_to_unclear(self) -> None:
        run_id = new_run(
            self.root, instructions="i", objective="o", verification=True
        )
        args = {
            "document_id": "DOC-REF",
            "page": 1,
            "signer": "Dana Okafor",
            "reference_document_id": "DOC-MEMO",
            "reference_page": 1,
        }

        response = mock.Mock()
        response.output_text = json.dumps({
            "verdict": "unclear",
            "reason": "The original images do not show clearly comparable signatures.",
        })

        with mock.patch.object(
            check_signatures,
            "segment",
            return_value=[],
        ) as segment:
            with mock.patch.object(
                self.client.responses,
                "create",
                return_value=response,
            ) as create:
                result = self.tool("check_signatures", args, run_id)

        self.assertEqual("unclear", result["verdict"])
        self.assertIn("original images", result["reason"])
        self.assertEqual(2, segment.call_count)
        create.assert_called_once()

        content = create.call_args.kwargs["input"][0]["content"]
        image_inputs = [
            item for item in content if item["type"] == "input_image"
        ]
        self.assertEqual(2, len(image_inputs))

        checks = CaseRecord(self.root, run_id).data["signature_checks"]
        self.assertEqual(1, len(checks))
        self.assertEqual("unclear", checks[0]["verdict"])
    # ---- pre-built checks ------------------------------------------------------------
    def ctx(self) -> tools.Context:
        return tools.Context(
            self.client,
            self.root,
            self.run_id,
            CaseRecord(self.root, self.run_id),
            True,
        )

    def test_review_memo_rejects_non_boolean_decisions_without_mutation(self) -> None:
        case = self.case()
        case.file_memo({"findings": []}, "awaiting_signoff")
        original = json.loads(json.dumps(case.data["memo"]))
        event_count = len(case.data["audit"])

        for invalid in ("false", 1, None):
            with self.subTest(approve=invalid):
                with self.assertRaises(CaseError):
                    case.review_memo(invalid)

                self.assertEqual(original, case.data["memo"])
                self.assertEqual(event_count, len(case.data["audit"]))

    def test_verify_claims_marks_no_eligible_findings_as_skipped(self) -> None:
        from verification import verify_claims

        memo = {
            "findings": [{
                "item": "not_ready",
                "status": "escalated",
                "summary": "Needs human review.",
                "citations": [],
            }]
        }
        result = verify_claims.run_verification(self.ctx(), memo)
        self.assertTrue(result["passed"])
        self.assertTrue(result["skipped"])
        self.assertEqual([], result["feedback"])

    def test_verify_claims_reports_unsupported_findings(self) -> None:
        from verification import verify_claims

        memo = support.MEMO[1]
        self.assertEqual(
            {"passed": True, "feedback": []},
            verify_claims.run_verification(self.ctx(), memo),
        )
        fake = support.scripted(
            self.root,
            [],
            unsupported=lambda text: [
                {"item": "ready_statement", "reason": "off topic"}
            ],
        )
        ctx = tools.Context(
            fake.client,
            self.root,
            self.run_id,
            CaseRecord(self.root, self.run_id),
            True,
        )
        result = verify_claims.run_verification(ctx, memo)
        self.assertFalse(result["passed"])
        self.assertIn("ready_statement", result["feedback"][0])

    def test_verify_evidence_request(self) -> None:
        from verification import verify_evidence_request

        self.read(["DOC-REPORT"])
        case = self.case()
        case.mark_read(["DOC-REPORT"])
        result = verify_evidence_request.run_verification(
            self.ctx(), {"item": "timing", "need": "x"}
        )
        self.assertFalse(result["passed"])
        self.assertIn("DOC-MINUTES", result["feedback"])
        case.mark_read(list(support.INITIAL))
        self.assertTrue(
            verify_evidence_request.run_verification(
                self.ctx(), {"item": "timing", "need": "x"}
            )["passed"]
        )
        case.record_fact(
            "not_ready", "DOC-REPORT", 1, "Open Severity 1 defects: 21", "c"
        )
        result = verify_evidence_request.run_verification(
            self.ctx(), {"item": "not_ready", "need": "x"}
        )
        self.assertIn("already proven", result["feedback"])


    def test_escalation_item_identifies_one_explicit_checklist_item(self) -> None:
        from agent_kit.tools.submit_memo import _escalation_item

        checklist = {
            "readiness": {"status": "open"},
            "damages": {"status": "open"},
        }
        self.assertEqual(
            "readiness",
            _escalation_item(checklist, ["Evidence for readiness is insufficient."]),
        )

    def test_escalation_item_does_not_guess_between_multiple_items(self) -> None:
        from agent_kit.tools.submit_memo import _escalation_item

        checklist = {
            "readiness": {"status": "open"},
            "damages": {"status": "open"},
        }
        self.assertIsNone(
            _escalation_item(
                checklist,
                ["readiness and damages both need more evidence."],
            )
        )

    def test_escalation_item_does_not_guess_for_generic_error_even_with_one_open_item(self) -> None:
        from agent_kit.tools.submit_memo import _escalation_item

        checklist = {
            "readiness": {"status": "proven"},
            "damages": {"status": "open"},
        }
        self.assertIsNone(_escalation_item(checklist, ["Generic refusal."]))

    def test_escalation_item_does_not_guess_for_generic_error_with_multiple_open_items(self) -> None:
        from agent_kit.tools.submit_memo import _escalation_item

        checklist = {
            "readiness": {"status": "open"},
            "damages": {"status": "open"},
        }
        self.assertIsNone(_escalation_item(checklist, ["Generic refusal."]))

    # ---- document text and reading --------------------------------------------------

    def test_skipped_memo_check_is_audited_without_counting_as_refusal(self) -> None:
        case = self.case()
        record = case.record_memo_check("claims", [], skipped=True)

        self.assertTrue(record["passed"])
        self.assertEqual("skipped", record["status"])
        self.assertEqual(0, case.memo_refusals())
        self.assertEqual("skipped", case.data["memo_checks"][-1]["status"])

if __name__ == "__main__":
    unittest.main()
