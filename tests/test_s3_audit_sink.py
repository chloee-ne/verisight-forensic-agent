from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from agent_kit.audit import AuditIntegrityError, AuditJournal, S3ObjectLockSink


BUCKET = "verisight-audit-test-bucket"
REGION = "us-east-1"
OWNER = "123456789012"
KMS_KEY = "arn:aws:kms:us-east-1:123456789012:key/11111111-2222-3333-4444-555555555555"
ZERO_HASH = "0" * 64


class FakeS3Error(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.response = {"Error": {"Code": code}}


class FakeS3Client:
    def __init__(
        self,
        *,
        versioning: str = "Enabled",
        lock_enabled: str = "Enabled",
        default_mode: str = "COMPLIANCE",
        retention_days: int = 30,
    ) -> None:
        self.versioning = versioning
        self.lock_enabled = lock_enabled
        self.default_mode = default_mode
        self.retention_days = retention_days
        self.objects: dict[str, list[dict]] = {}
        self.delete_markers: list[dict] = []
        self.raise_after_put = False

    def get_bucket_location(self, **kwargs):
        return {"LocationConstraint": REGION}

    def get_bucket_versioning(self, **kwargs):
        return {"Status": self.versioning}

    def get_object_lock_configuration(self, **kwargs):
        return {
            "ObjectLockConfiguration": {
                "ObjectLockEnabled": self.lock_enabled,
                "Rule": {
                    "DefaultRetention": {
                        "Mode": self.default_mode,
                        "Days": self.retention_days,
                    }
                },
            }
        }

    def put_object(self, **kwargs):
        key = kwargs["Key"]
        if key in self.objects:
            raise FakeS3Error("PreconditionFailed")
        version_id = f"version-{len(self.objects) + 1}"
        stored = {
            "Body": bytes(kwargs["Body"]),
            "VersionId": version_id,
            "LastModified": datetime.now(timezone.utc),
            "ObjectLockMode": kwargs["ObjectLockMode"],
            "ObjectLockRetainUntilDate": kwargs["ObjectLockRetainUntilDate"],
            "ServerSideEncryption": kwargs["ServerSideEncryption"],
            "SSEKMSKeyId": kwargs["SSEKMSKeyId"],
            "Metadata": dict(kwargs["Metadata"]),
        }
        self.objects[key] = [stored]
        if self.raise_after_put:
            self.raise_after_put = False
            raise FakeS3Error("RequestTimeout")
        return {"VersionId": version_id}

    def head_object(self, **kwargs):
        versions = self.objects.get(kwargs["Key"])
        if not versions:
            raise FakeS3Error("NoSuchKey")
        version_id = kwargs.get("VersionId")
        stored = next(
            (entry for entry in versions if entry["VersionId"] == version_id),
            None,
        ) if version_id is not None else versions[-1]
        if stored is None:
            raise FakeS3Error("NoSuchVersion")
        return {
            key: value
            for key, value in stored.items()
            if key != "Body"
        }

    def get_object(self, **kwargs):
        versions = self.objects.get(kwargs["Key"])
        if not versions:
            raise FakeS3Error("NoSuchKey")
        stored = next(
            (entry for entry in versions if entry["VersionId"] == kwargs["VersionId"]),
            None,
        )
        if stored is None:
            raise FakeS3Error("NoSuchVersion")
        return {"Body": io.BytesIO(stored["Body"])}

    def list_object_versions(self, **kwargs):
        prefix = kwargs["Prefix"]
        versions = []
        for key, entries in self.objects.items():
            if key.startswith(prefix):
                versions.extend(
                    {"Key": key, "VersionId": entry["VersionId"]}
                    for entry in entries
                )
        markers = [
            marker for marker in self.delete_markers
            if marker["Key"].startswith(prefix)
        ]
        return {
            "Versions": versions,
            "DeleteMarkers": markers,
            "IsTruncated": False,
        }


class S3ObjectLockAuditTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = FakeS3Client()
        self.sink = S3ObjectLockSink(
            run_id="matter-remote-1",
            bucket=BUCKET,
            region=REGION,
            prefix="verisight/audit",
            expected_bucket_owner=OWNER,
            kms_key_arn=KMS_KEY,
            retention_days=30,
            client=self.client,
        )

    @staticmethod
    def record(sequence: int = 1, previous_hash: str = ZERO_HASH) -> dict:
        return {
            "seq": sequence,
            "prev_hash": previous_hash,
            "event": {
                "at": datetime.now(timezone.utc).isoformat(),
                "actor": "https://id.example.test#reviewer-1",
                "action": "memo_reviewed",
                "detail_hash": "a" * 64,
            },
            "state_hash": "b" * 64,
            "event_hash": f"{sequence:064x}",
            "hmac_sha256": "c" * 64,
        }

    def test_bucket_region_must_match_configured_region(self) -> None:
        class WrongRegionClient(FakeS3Client):
            def get_bucket_location(self, **kwargs):
                return {"LocationConstraint": "us-west-2"}

        with self.assertRaisesRegex(AuditIntegrityError, "actual AWS region"):
            S3ObjectLockSink(
                run_id="x",
                bucket=BUCKET,
                region=REGION,
                prefix="audit",
                expected_bucket_owner=OWNER,
                kms_key_arn=KMS_KEY,
                retention_days=30,
                client=WrongRegionClient(),
            )

    def test_bucket_requires_versioning(self) -> None:
        client = FakeS3Client(versioning="Suspended")
        with self.assertRaisesRegex(AuditIntegrityError, "Versioning enabled"):
            S3ObjectLockSink(
                run_id="x",
                bucket=BUCKET,
                region=REGION,
                prefix="audit",
                expected_bucket_owner=OWNER,
                kms_key_arn=KMS_KEY,
                retention_days=30,
                client=client,
            )

    def test_bucket_requires_object_lock_compliance_and_exact_retention(self) -> None:
        cases = [
            (FakeS3Client(lock_enabled="Disabled"), "Object Lock enabled"),
            (FakeS3Client(default_mode="GOVERNANCE"), "COMPLIANCE retention"),
            (FakeS3Client(retention_days=90), "exactly match"),
        ]
        for client, message in cases:
            with self.subTest(message=message):
                with self.assertRaisesRegex(AuditIntegrityError, message):
                    S3ObjectLockSink(
                        run_id="x",
                        bucket=BUCKET,
                        region=REGION,
                        prefix="audit",
                        expected_bucket_owner=OWNER,
                        kms_key_arn=KMS_KEY,
                        retention_days=30,
                        client=client,
                    )

    def test_append_writes_unique_compliance_kms_object_and_verifies_it(self) -> None:
        record = self.record()
        self.sink.verify_entries([])
        self.sink.append(record)
        self.sink.verify_entries([record])
        self.assertEqual(1, len(self.client.objects))
        object_record = next(iter(self.client.objects.values()))[0]
        self.assertEqual("COMPLIANCE", object_record["ObjectLockMode"])
        self.assertEqual("aws:kms", object_record["ServerSideEncryption"])
        self.assertEqual(KMS_KEY, object_record["SSEKMSKeyId"])
        self.assertEqual(
            record["event_hash"], object_record["Metadata"]["event-hash"]
        )

    def test_lost_put_response_is_reconciled_by_exact_remote_readback(self) -> None:
        record = self.record()
        self.sink.verify_entries([])
        self.client.raise_after_put = True
        self.sink.append(record)
        self.assertEqual(1, len(self.client.objects))
        self.sink.verify_entries([record])

    def test_remote_body_tampering_is_detected(self) -> None:
        record = self.record()
        self.sink.verify_entries([])
        self.sink.append(record)
        key = next(iter(self.client.objects))
        self.client.objects[key][0]["Body"] = b'{"forged":true}'
        with self.assertRaisesRegex(AuditIntegrityError, "content does not match"):
            self.sink.verify_entries([record])

    def test_remote_delete_marker_is_detected(self) -> None:
        record = self.record()
        self.sink.verify_entries([])
        self.sink.append(record)
        self.client.delete_markers.append(
            {"Key": next(iter(self.client.objects)), "VersionId": "delete-marker-1"}
        )
        with self.assertRaisesRegex(AuditIntegrityError, "delete markers"):
            self.sink.verify_entries([record])

    def test_multiple_versions_for_one_event_are_detected(self) -> None:
        record = self.record()
        self.sink.verify_entries([])
        self.sink.append(record)
        key = next(iter(self.client.objects))
        self.client.objects[key].append(dict(self.client.objects[key][0], VersionId="version-forged"))
        with self.assertRaisesRegex(AuditIntegrityError, "multiple object versions"):
            self.sink.verify_entries([record])

    def test_extra_remote_event_fails_closed_against_local_chain(self) -> None:
        record = self.record()
        self.sink.verify_entries([])
        self.sink.append(record)
        with self.assertRaisesRegex(AuditIntegrityError, "unexpected event or sequence"):
            self.sink.verify_entries([])

    def test_remote_audit_requires_hmac_even_with_valid_secret(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            with patch.dict(
                os.environ,
                {
                    "AUDIT_REMOTE_REQUIRED": "on",
                    "AUDIT_LOG_HMAC_REQUIRED": "off",
                    "VERISIGHT_AUDIT_HMAC_KEY": "H" * 48,
                },
                clear=True,
            ):
                with self.assertRaisesRegex(
                    AuditIntegrityError, "AUDIT_LOG_HMAC_REQUIRED must also be on"
                ):
                    AuditJournal(Path(root), "matter-remote-without-hmac")

    def test_remote_required_configuration_fails_closed_when_incomplete(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            with patch.dict(
                os.environ,
                {
                    "AUDIT_REMOTE_REQUIRED": "on",
                    "AUDIT_LOG_HMAC_REQUIRED": "on",
                    "VERISIGHT_AUDIT_HMAC_KEY": "H" * 48,
                },
                clear=True,
            ):
                with self.assertRaisesRegex(AuditIntegrityError, "AUDIT_S3_BUCKET"):
                    AuditJournal(Path(root), "matter-missing-config")

    def test_audit_journal_requires_remote_configuration_when_enabled(self) -> None:
        with tempfile.TemporaryDirectory() as root:
            with patch.dict(
                os.environ,
                {
                    "AUDIT_REMOTE_REQUIRED": "on",
                    "AUDIT_LOG_HMAC_REQUIRED": "on",
                    "VERISIGHT_AUDIT_HMAC_KEY": "H" * 48,
                },
                clear=True,
            ):
                with self.assertRaisesRegex(AuditIntegrityError, "AUDIT_S3_BUCKET"):
                    AuditJournal(Path(root), "matter-required-remote")


if __name__ == "__main__":
    unittest.main()
