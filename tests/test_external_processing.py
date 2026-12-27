from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from agent_kit import settings
from legal_agent.loop import run_agent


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
