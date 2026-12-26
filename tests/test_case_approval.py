from __future__ import annotations

import json
import os
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from agent_kit import case_approval, settings
from agent_kit.case_approval import CaseApprovalError
from tests import support


class SignedCaseApprovalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root, self.tmp = support.make_root()
        self.addCleanup(self.tmp.cleanup)
        self.key_dir = Path(self.tmp.name) / "approval-keys"
        self.key_dir.mkdir()
        self.private_key = Ed25519PrivateKey.generate()
        self.public_path = self.key_dir / "public.pem"
        self.public_path.write_bytes(
            self.private_key.public_key().public_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            )
        )
        self.env = patch.dict(
            os.environ,
            {
                "CASE_ID": "northbridge-demo-001",
                "CASE_APPROVAL_REQUIRED": "on",
                "CASE_APPROVAL_PUBLIC_KEY_FILE": str(self.public_path),
                "CASE_APPROVAL_ISSUER": "https://identity.example.test",
                "CASE_APPROVAL_ALLOWED_ROLES": "case-admin,privacy-officer,legal-counsel",
                "CASE_APPROVAL_MAX_DAYS": "30",
                "EXTERNAL_DATA_PROCESSING_AUTHORIZED": "on",
            },
            clear=False,
        )
        self.env.start()
        self.addCleanup(self.env.stop)

    def approve(self, purposes: list[str] | None = None) -> dict:
        request = case_approval.create_approval_request(
            self.root,
            purposes or sorted(case_approval.ALLOWED_PURPOSES),
        )
        expiry = (case_approval._utc_now() + timedelta(days=5)).isoformat()
        envelope = case_approval.sign_approval_request(
            request,
            self.private_key,
            approver_sub="00u-admin-123",
            approver_name="Case Administrator",
            approver_role="case-admin",
            approver_issuer="https://identity.example.test",
            expires_at=expiry,
        )
        case_approval.write_signed_approval(self.root, envelope)
        return envelope

    def test_valid_signature_is_bound_to_current_case_and_document_inventory(self) -> None:
        self.approve()
        result = settings.require_external_data_processing_authorized(
            self.root,
            purpose="investigation",
            document_ids=["DOC-REPORT"],
        )
        self.assertEqual("northbridge-demo-001", result["case_id"])
        self.assertEqual("00u-admin-123", result["approver"]["sub"])
        self.assertEqual(len(support.INITIAL), result["documents"])

    def test_missing_approval_fails_closed_before_external_processing(self) -> None:
        with self.assertRaisesRegex(CaseApprovalError, "no valid signed case approval"):
            settings.require_external_data_processing_authorized(
                self.root, purpose="investigation"
            )

    def test_changed_document_invalidates_approval(self) -> None:
        self.approve()
        source = self.root / "workspace/inbox/DOC-REPORT.pdf"
        source.write_bytes(source.read_bytes() + b"changed-after-approval")
        with self.assertRaisesRegex(CaseApprovalError, "render manifest or page images are invalid|documents changed"):
            settings.require_external_data_processing_authorized(
                self.root, purpose="investigation"
            )

    def test_newly_released_document_invalidates_approval(self) -> None:
        self.approve()
        (self.root / "workspace/inbox/DOC-NEW.pdf").write_bytes(b"not-yet-approved")
        with self.assertRaisesRegex(CaseApprovalError, "documents changed"):
            settings.require_external_data_processing_authorized(
                self.root, purpose="investigation"
            )

    def test_source_document_change_that_is_not_copied_to_inbox_fails_closed(self) -> None:
        source_dir = self.root / "case/documents"
        source_dir.mkdir(exist_ok=True)
        source = source_dir / "DOC-REPORT.pdf"
        source.write_bytes((self.root / "workspace/inbox/DOC-REPORT.pdf").read_bytes())
        self.approve()
        source.write_bytes(source.read_bytes() + b"source-changed")
        with self.assertRaisesRegex(CaseApprovalError, "source case file and inbox copy differ"):
            settings.require_external_data_processing_authorized(
                self.root, purpose="investigation"
            )

    def test_modified_rendered_page_invalidates_approval(self) -> None:
        import hashlib

        self.approve()
        image_path = self.root / "workspace/inbox/pages/DOC-REPORT-p1.png"
        manifest_path = self.root / "workspace/inbox/pages/DOC-REPORT.render.json"
        image_path.write_bytes(image_path.read_bytes() + b"tampered-render")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["pages"][0]["sha256"] = hashlib.sha256(image_path.read_bytes()).hexdigest()
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(CaseApprovalError, "render manifest or page images are invalid|documents changed"):
            settings.require_external_data_processing_authorized(
                self.root, purpose="investigation"
            )

    def test_changed_case_objective_invalidates_approval(self) -> None:
        self.approve()
        objective = self.root / "case/objective.md"
        objective.write_text(objective.read_text() + "\nNew scope.")
        with self.assertRaisesRegex(CaseApprovalError, "objective_sha256 changed"):
            settings.require_external_data_processing_authorized(
                self.root, purpose="investigation"
            )

    def test_changed_provider_or_model_invalidates_approval(self) -> None:
        self.approve()
        with patch.dict(os.environ, {"MODEL_API_BASE_URL": "https://other-provider.example/v1"}):
            with self.assertRaisesRegex(CaseApprovalError, "provider_base_url changed"):
                settings.require_external_data_processing_authorized(
                    self.root, purpose="investigation"
                )

    def test_signature_tampering_is_rejected(self) -> None:
        envelope = self.approve()
        path = case_approval.approval_path(self.root)
        envelope["signature"] = ("A" if envelope["signature"][0] != "A" else "B") + envelope["signature"][1:]
        path.write_text(json.dumps(envelope), encoding="utf-8")
        with self.assertRaisesRegex(CaseApprovalError, "signature is invalid"):
            settings.require_external_data_processing_authorized(
                self.root, purpose="investigation"
            )

    def test_approval_does_not_grant_unlisted_purpose(self) -> None:
        self.approve(["investigation", "document_analysis"])
        with self.assertRaisesRegex(CaseApprovalError, "does not authorize purpose: verification"):
            settings.require_external_data_processing_authorized(
                self.root, purpose="verification"
            )

    def test_approval_does_not_grant_unlisted_document_id(self) -> None:
        self.approve()
        with self.assertRaisesRegex(CaseApprovalError, "not covered by the signed case approval"):
            settings.require_external_data_processing_authorized(
                self.root, purpose="document_analysis", document_ids=["DOC-UNKNOWN"]
            )

    def test_expired_approval_is_rejected(self) -> None:
        request = case_approval.create_approval_request(
            self.root, ["investigation"]
        )
        expiry = (case_approval._utc_now() + timedelta(days=1)).isoformat()
        envelope = case_approval.sign_approval_request(
            request,
            self.private_key,
            approver_sub="00u-admin-123",
            approver_name="Case Administrator",
            approver_role="case-admin",
            approver_issuer="https://identity.example.test",
            expires_at=expiry,
        )
        case_approval.write_signed_approval(self.root, envelope)
        future = case_approval._utc_now() + timedelta(days=2)
        with patch.object(case_approval, "_utc_now", return_value=future):
            with self.assertRaisesRegex(CaseApprovalError, "has expired"):
                case_approval.verify_case_approval(self.root, purpose="investigation")

    def test_signer_role_must_be_allowlisted(self) -> None:
        request = case_approval.create_approval_request(self.root, ["investigation"])
        expiry = (case_approval._utc_now() + timedelta(days=1)).isoformat()
        with self.assertRaisesRegex(CaseApprovalError, "not in CASE_APPROVAL_ALLOWED_ROLES"):
            case_approval.sign_approval_request(
                request,
                self.private_key,
                approver_sub="00u-user-456",
                approver_name="General User",
                approver_role="viewer",
                approver_issuer="https://identity.example.test",
                expires_at=expiry,
            )

    def test_approval_lifetime_is_bounded(self) -> None:
        request = case_approval.create_approval_request(self.root, ["investigation"])
        expiry = (case_approval._utc_now() + timedelta(days=31)).isoformat()
        with self.assertRaisesRegex(CaseApprovalError, "exceeds CASE_APPROVAL_MAX_DAYS"):
            case_approval.sign_approval_request(
                request,
                self.private_key,
                approver_sub="00u-admin-123",
                approver_name="Case Administrator",
                approver_role="case-admin",
                approver_issuer="https://identity.example.test",
                expires_at=expiry,
            )

    def test_case_approval_required_defaults_on(self) -> None:
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("CASE_APPROVAL_REQUIRED", None)
            self.assertTrue(settings.case_approval_required())


if __name__ == "__main__":
    unittest.main()
