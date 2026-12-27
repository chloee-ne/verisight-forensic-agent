from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agent_kit.audit import AuditIntegrityError, AuditJournal, canonical_hash
from agent_kit.case_record import CaseError, CaseRecord


class MakerCheckerAndAuditTest(unittest.TestCase):
    def setUp(self) -> None:
        self._env = patch.dict(
            os.environ,
            {
                "AUDIT_LOG_HMAC_REQUIRED": "off",
                "AUDIT_REMOTE_REQUIRED": "off",
                "VERISIGHT_AUDIT_HMAC_KEY": "",
            },
            clear=False,
        )
        self._env.start()
        self.addCleanup(self._env.stop)
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def _memo(self, run_id: str = "matter-1") -> CaseRecord:
        case = CaseRecord(self.root, run_id)
        case.file_memo(
            {"conclusion": "Draft conclusion", "findings": [], "gaps": ""},
            "awaiting_signoff",
        )
        return case

    def _write_validly_hashed_journal_record(
        self, run_id: str, *, sequence=1, detail_hash="d" * 64, state_hash=None
    ) -> AuditJournal:
        journal = AuditJournal(self.root, run_id)
        payload = {
            "seq": sequence,
            "prev_hash": AuditJournal.ZERO_HASH,
            "event": {
                "at": "2026-12-26T12:00:00+00:00",
                "actor": "runtime",
                "action": "created",
                "detail_hash": detail_hash,
            },
            "state_hash": state_hash,
        }
        record = dict(
            payload,
            event_hash=canonical_hash(payload),
            hmac_sha256=None,
        )
        journal.path.write_text(
            json.dumps(record, separators=(",", ":")) + "\n",
            encoding="utf-8",
        )
        return journal

    def test_remote_sink_failure_prevents_local_journal_append(self) -> None:
        class FailingRemote:
            bucket = "remote-audit-test"
            prefix = "verisight/audit"
            retention_days = 30

            def ensure_entries(self, entries):
                self.entries = entries

            def append(self, record):
                raise AuditIntegrityError("remote WORM write unavailable")

        remote = FailingRemote()
        with tempfile.TemporaryDirectory() as root:
            with patch.dict(
                os.environ,
                {
                    "AUDIT_REMOTE_REQUIRED": "on",
                    "AUDIT_LOG_HMAC_REQUIRED": "on",
                    "VERISIGHT_AUDIT_HMAC_KEY": "H" * 48,
                },
            ):
                with patch(
                    "agent_kit.audit.S3ObjectLockSink.from_environment",
                    return_value=remote,
                ):
                    journal = AuditJournal(Path(root), "remote-write-failure")
                    with self.assertRaisesRegex(AuditIntegrityError, "remote WORM write unavailable"):
                        journal.append(
                            {
                                "at": "2026-12-26T12:00:00+00:00",
                                "actor": "runtime",
                                "action": "created",
                                "detail_hash": "d" * 64,
                            },
                            state_hash="e" * 64,
                        )
            self.assertFalse(journal.path.exists())

    def test_audit_rejects_boolean_sequence_even_when_hash_is_recomputed(self) -> None:
        journal = self._write_validly_hashed_journal_record(
            "boolean-sequence", sequence=True
        )
        with self.assertRaisesRegex(AuditIntegrityError, "invalid type"):
            journal.verify()

    def test_audit_rejects_non_hex_detail_hash_even_when_event_hash_matches(self) -> None:
        journal = self._write_validly_hashed_journal_record(
            "invalid-detail-hash", detail_hash="z" * 64
        )
        with self.assertRaisesRegex(AuditIntegrityError, "detail hash"):
            journal.verify()

    def test_audit_rejects_non_hex_state_hash_even_when_event_hash_matches(self) -> None:
        journal = self._write_validly_hashed_journal_record(
            "invalid-state-hash", state_hash="g" * 64
        )
        with self.assertRaisesRegex(AuditIntegrityError, "state hash"):
            journal.verify()

    def test_audit_append_rejects_invalid_digest_fields(self) -> None:
        journal = AuditJournal(self.root, "invalid-append-digest")
        with self.assertRaisesRegex(AuditIntegrityError, "detail_hash"):
            journal.append(
                {
                    "at": "2026-12-26T12:00:00+00:00",
                    "actor": "runtime",
                    "action": "created",
                    "detail_hash": "not-a-digest",
                },
                state_hash=None,
            )

    def test_approval_requires_preparation_acknowledgement(self) -> None:
        case = self._memo()
        with self.assertRaisesRegex(CaseError, "preparer acceptance"):
            case.review_memo(True, "Approved", "issuer#checker")

    def test_preparer_cannot_approve_their_own_memo(self) -> None:
        case = self._memo()
        case.acknowledge_memo_preparation(
            "Reviewed the complete draft and cited evidence.", "issuer#maker"
        )
        with self.assertRaisesRegex(CaseError, "maker-checker violation"):
            case.review_memo(True, "Approved", "issuer#maker")

    def test_distinct_authenticated_principal_can_approve(self) -> None:
        case = self._memo()
        case.acknowledge_memo_preparation(
            "Reviewed the complete draft and cited evidence.", "issuer#maker"
        )
        result = case.review_memo(True, "Independent approval.", "issuer#checker")
        self.assertEqual("approved", result["status"])
        self.assertEqual("issuer#maker", result["preparation_review"]["preparer"])
        self.assertEqual("issuer#checker", result["review"]["reviewer"])

    def test_refiling_a_memo_invalidates_previous_preparation_ack(self) -> None:
        case = self._memo()
        case.acknowledge_memo_preparation(
            "Reviewed the first draft and its evidence.", "issuer#maker"
        )
        case.file_memo(
            {"conclusion": "Revised conclusion", "findings": [], "gaps": ""},
            "awaiting_signoff",
        )
        with self.assertRaisesRegex(CaseError, "preparer acceptance"):
            case.review_memo(True, "Approved", "issuer#checker")

    def test_case_state_tampering_is_detected(self) -> None:
        case = self._memo()
        case_path = case.path
        data = json.loads(case_path.read_text(encoding="utf-8"))
        data["memo"]["conclusion"] = "Silently changed"
        case_path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(AuditIntegrityError, "case state"):
            CaseRecord(self.root, "matter-1")

    def test_audit_chain_tampering_is_detected(self) -> None:
        case = self._memo()
        journal_path = case.audit_journal.path
        rows = journal_path.read_text(encoding="utf-8").splitlines()
        record = json.loads(rows[-1])
        record["event"]["action"] = "forged_action"
        rows[-1] = json.dumps(record)
        journal_path.write_text("\n".join(rows) + "\n", encoding="utf-8")
        with self.assertRaises(AuditIntegrityError):
            CaseRecord(self.root, "matter-1")

    def test_legacy_case_is_anchored_once_and_then_verified(self) -> None:
        path = self.root / "workspace" / "case_records" / "legacy-1.json"
        path.parent.mkdir(parents=True)
        legacy = {
            "run_id": "legacy-1",
            "created": "2026-01-01T00:00:00Z",
            "checklist": {},
            "checklist_checks": [],
            "memo_checks": [],
            "read_ids": [],
            "facts": [],
            "rejected_facts": [],
            "flags": [],
            "signature_checks": [],
            "requests": [],
            "memo": None,
            "audit": [
                {
                    "at": "2026-01-01T00:00:00Z",
                    "actor": "runtime",
                    "action": "created",
                    "detail": {},
                }
            ],
        }
        path.write_text(json.dumps(legacy), encoding="utf-8")
        case = CaseRecord(self.root, "legacy-1")
        status = case.audit_status()
        self.assertTrue(status["verified"])
        self.assertEqual(2, status["event_count"])
        self.assertFalse(status["hmac_protected"])

    def test_hmac_requirement_fails_closed_without_a_secret(self) -> None:
        with patch.dict(
            os.environ,
            {
                "AUDIT_LOG_HMAC_REQUIRED": "on",
                "VERISIGHT_AUDIT_HMAC_KEY": "",
            },
        ):
            with self.assertRaisesRegex(AuditIntegrityError, "inject VERISIGHT_AUDIT_HMAC_KEY"):
                CaseRecord(self.root, "hmac-missing")

    def test_wrong_hmac_secret_is_detected(self) -> None:
        with patch.dict(
            os.environ,
            {
                "AUDIT_LOG_HMAC_REQUIRED": "on",
                "VERISIGHT_AUDIT_HMAC_KEY": "A" * 48,
            },
        ):
            self._memo("hmac-case")
        with patch.dict(os.environ, {"VERISIGHT_AUDIT_HMAC_KEY": "B" * 48}):
            with self.assertRaisesRegex(AuditIntegrityError, "HMAC verification failed"):
                CaseRecord(self.root, "hmac-case")


if __name__ == "__main__":
    unittest.main()
