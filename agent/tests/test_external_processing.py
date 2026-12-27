from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from agent_kit import settings
from agent_kit.case_record import CaseRecord
from agent_kit.progress import branch as branch_run, new_run, save_progress
from agent_kit.tools.submit_memo import run as submit_memo
from legal_agent.loop import drive, run_agent


class ExternalProcessingAuthorizationTests(unittest.TestCase):
    def test_external_processing_is_off_by_default(self) -> None:
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("EXTERNAL_DATA_PROCESSING_AUTHORIZED", None)
            self.assertFalse(settings.external_data_processing_authorized())

    def test_run_refuses_before_reading_or_creating_case_state_without_authorization(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.dict(
                os.environ,
                {"CASE_DIR": str(root / "case"), "EXTERNAL_DATA_PROCESSING_AUTHORIZED": "off"},
                clear=False,
            ):
                with self.assertRaisesRegex(PermissionError, "External case-data processing is disabled"):
                    run_agent(root=root, client=SimpleNamespace())

            self.assertFalse((root / "workspace" / "runs").exists())
            self.assertFalse((root / "workspace" / "case_records").exists())

    def test_workspace_privilege_flag_blocks_external_processing_from_any_run(self) -> None:
        from agent_kit.case_record import CaseRecord

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            case = CaseRecord(root, "synthetic-privileged-run")
            case.data["flags"].append({
                "kind": "privileged",
                "document_id": "DOC-PRIVILEGED",
                "review": "pending",
            })
            case._save("synthetic_privilege_flag", "test", {})

            with patch.dict(
                os.environ,
                {
                    "EXTERNAL_DATA_PROCESSING_AUTHORIZED": "on",
                    "CASE_APPROVAL_REQUIRED": "off",
                },
                clear=False,
            ):
                with self.assertRaisesRegex(PermissionError, "active privilege flag"):
                    settings.require_external_data_processing_authorized(
                        root,
                        purpose="document_analysis",
                        document_ids=["DOC-PRIVILEGED"],
                    )

    def test_case_record_scan_permission_error_fails_closed(self) -> None:
        from agent_kit.case_record import CaseRecord

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            case = CaseRecord(root, "synthetic-scan-error-run")
            case.data["flags"].append({
                "kind": "privileged",
                "document_id": "DOC-PRIVILEGED",
                "review": "pending",
            })
            case._save("synthetic_privilege_flag", "test", {})

            with patch.dict(
                os.environ,
                {
                    "EXTERNAL_DATA_PROCESSING_AUTHORIZED": "on",
                    "CASE_APPROVAL_REQUIRED": "off",
                },
                clear=False,
            ):
                # The registry exists, but the operating system refuses to enumerate it.
                with patch(
                    "agent_kit.case_record.os.scandir",
                    side_effect=PermissionError("synthetic permission denial"),
                ):
                    with self.assertRaisesRegex(
                        PermissionError, "case records cannot be safely enumerated"
                    ):
                        settings.require_external_data_processing_authorized(
                            root,
                            purpose="document_analysis",
                            document_ids=["DOC-PRIVILEGED"],
                        )

    def test_prior_run_is_blocked_before_replaying_history_after_cross_run_flag(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.dict(
                os.environ,
                {
                    "EXTERNAL_DATA_PROCESSING_AUTHORIZED": "on",
                    "CASE_APPROVAL_REQUIRED": "off",
                    "AUDIT_REMOTE_REQUIRED": "off",
                    "AUDIT_LOG_HMAC_REQUIRED": "off",
                },
                clear=False,
            ):
                prior_run_id = new_run(
                    root, instructions="synthetic", objective="synthetic prior run"
                )
                prior_run = CaseRecord(root, prior_run_id)
                prior_run.mark_read(["DOC-PRIVILEGED"])

                flagging_run = CaseRecord(root, "flagging-run")
                flagging_run.data["flags"].append({
                    "kind": "privileged",
                    "document_id": "DOC-PRIVILEGED",
                    "review": "pending",
                })
                flagging_run._save(
                    "synthetic_privilege_flag",
                    "test",
                    {"document_id": "DOC-PRIVILEGED"},
                )

                client = SimpleNamespace(
                    responses=SimpleNamespace(create=Mock())
                )
                result = drive(
                    client,
                    root,
                    prior_run_id,
                    [{"role": "assistant", "content": "Previously disclosed source excerpt"}],
                    1,
                    2,
                )
                self.assertEqual("paused", result["status"])
                self.assertIn("DOC-PRIVILEGED", result["note"])
                client.responses.create.assert_not_called()

    def test_submit_memo_blocks_cross_run_privileged_citations_before_verification(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.dict(
                os.environ,
                {
                    "EXTERNAL_DATA_PROCESSING_AUTHORIZED": "on",
                    "CASE_APPROVAL_REQUIRED": "off",
                    "AUDIT_REMOTE_REQUIRED": "off",
                    "AUDIT_LOG_HMAC_REQUIRED": "off",
                },
                clear=False,
            ):
                current_run = CaseRecord(root, "memo-run")
                flagging_run = CaseRecord(root, "flagging-run")
                flagging_run.data["flags"].append({
                    "kind": "privileged",
                    "document_id": "DOC-PRIVILEGED",
                    "review": "pending",
                })
                flagging_run._save(
                    "synthetic_privilege_flag",
                    "test",
                    {"document_id": "DOC-PRIVILEGED"},
                )
                ctx = SimpleNamespace(
                    root=root,
                    case=current_run,
                    verification=True,
                )
                memo_args = {
                    "conclusion": "Synthetic test only.",
                    "findings": [{
                        "item": "item_one",
                        "status": "proven",
                        "summary": "Synthetic citation.",
                        "citations": [{
                            "document_id": "DOC-PRIVILEGED",
                            "page": 1,
                            "quote": "synthetic quote",
                        }],
                        "claim_type": "fact",
                        "reasoning": "",
                        "counterevidence": [],
                        "counterevidence_assessment": "No counterevidence in this synthetic test.",
                    }],
                    "gaps": "",
                }

                with self.assertRaisesRegex(PermissionError, "active privilege flag"):
                    submit_memo(ctx, memo_args)

    def test_branch_blocks_source_history_with_active_privilege_flag(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.dict(
                os.environ,
                {
                    "EXTERNAL_DATA_PROCESSING_AUTHORIZED": "on",
                    "CASE_APPROVAL_REQUIRED": "off",
                    "AUDIT_REMOTE_REQUIRED": "off",
                    "AUDIT_LOG_HMAC_REQUIRED": "off",
                },
                clear=False,
            ):
                source_run_id = new_run(
                    root, instructions="synthetic", objective="synthetic source run"
                )
                source_case = CaseRecord(root, source_run_id)
                source_case.mark_read(["DOC-PRIVILEGED"])

                flagging_case = CaseRecord(root, "flagging-run")
                flagging_case.data["flags"].append({
                    "kind": "privileged",
                    "document_id": "DOC-PRIVILEGED",
                    "review": "pending",
                })
                flagging_case._save(
                    "synthetic_privilege_flag",
                    "test",
                    {"document_id": "DOC-PRIVILEGED"},
                )

                with self.assertRaisesRegex(PermissionError, "active privilege flag"):
                    branch_run(SimpleNamespace(), root, source_run_id)

                run_ids = {
                    path.name for path in (root / "workspace" / "runs").iterdir()
                }
                self.assertEqual({source_run_id}, run_ids)

    def test_branch_carries_source_document_references_into_new_case(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.dict(
                os.environ,
                {
                    "EXTERNAL_DATA_PROCESSING_AUTHORIZED": "on",
                    "CASE_APPROVAL_REQUIRED": "off",
                    "AUDIT_REMOTE_REQUIRED": "off",
                    "AUDIT_LOG_HMAC_REQUIRED": "off",
                },
                clear=False,
            ):
                source_run_id = new_run(
                    root, instructions="synthetic", objective="synthetic source run"
                )
                source_case = CaseRecord(root, source_run_id)
                source_case.mark_read(["DOC-TRACKED"])
                checklist_call = {
                    "type": "function_call",
                    "name": "set_checklist",
                    "call_id": "call-checklist",
                    "arguments": "{}",
                }
                save_progress(root, source_run_id, [checklist_call], status="answered")

                with patch("agent_kit.tools.run", return_value={"checklist": []}):
                    branched_run_id = branch_run(
                        SimpleNamespace(), root, source_run_id
                    )

                inherited_case = CaseRecord.load_read_only(root, branched_run_id)
                self.assertIn(
                    "DOC-TRACKED", inherited_case.referenced_document_ids()
                )

                flagging_case = CaseRecord(root, "later-flagging-run")
                flagging_case.data["flags"].append({
                    "kind": "privileged",
                    "document_id": "DOC-TRACKED",
                    "review": "pending",
                })
                flagging_case._save(
                    "synthetic_privilege_flag",
                    "test",
                    {"document_id": "DOC-TRACKED"},
                )
                client = SimpleNamespace(
                    responses=SimpleNamespace(create=Mock())
                )
                result = drive(
                    client,
                    root,
                    branched_run_id,
                    [],
                    0,
                    1,
                )
                self.assertEqual("paused", result["status"])
                self.assertIn("DOC-TRACKED", result["note"])
                client.responses.create.assert_not_called()

    def test_verification_defaults_on_and_can_be_explicitly_disabled(self) -> None:
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("VERIFICATION", None)
            self.assertTrue(settings.verification_enabled())
            os.environ["VERIFICATION"] = "off"
            self.assertFalse(settings.verification_enabled())
            os.environ["VERIFICATION"] = "on"
            self.assertTrue(settings.verification_enabled())


if __name__ == "__main__":
    unittest.main()
