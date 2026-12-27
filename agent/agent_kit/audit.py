"""Case-bound local audit journal with an optional mandatory AWS S3 WORM anchor.

Local SHA-256/HMAC integrity is combined with per-event S3 Object Lock COMPLIANCE
objects when AUDIT_REMOTE_REQUIRED=on. The application never silently falls back
to local-only writes when remote storage is required.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import stat
from datetime import datetime, timedelta, timezone
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

try:
    import fcntl
except ImportError:  # pragma: no cover - exercised on Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - exercised on POSIX
    msvcrt = None


class AuditIntegrityError(RuntimeError):
    """The audit journal, case snapshot, or signing-key configuration is invalid."""


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _is_sha256_hex(value: object) -> bool:
    """Return True only for a canonical lowercase SHA-256 hexadecimal digest."""
    return isinstance(value, str) and _SHA256_RE.fullmatch(value) is not None


def _canonical_bytes(value: Any) -> bytes:
    try:
        encoded = json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
    except (TypeError, ValueError) as error:
        raise AuditIntegrityError("audit data is not canonical JSON") from error
    return encoded.encode("utf-8")


def canonical_hash(value: Any) -> str:
    """Return the SHA-256 digest of a deterministic JSON representation."""
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _enabled(value: str) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


class S3ObjectLockSink:
    """Append-only remote audit sink backed by versioned S3 Object Lock COMPLIANCE.

    Each event is a distinct immutable object version with a deterministic
    sequence key. The sink never updates or deletes objects. Bucket versioning,
    Object Lock, default COMPLIANCE retention, SSE-KMS, and expected bucket
    ownership are verified before use.
    """

    def __init__(
        self,
        *,
        run_id: str,
        bucket: str,
        region: str,
        prefix: str,
        expected_bucket_owner: str,
        kms_key_arn: str,
        retention_days: int,
        client: Any = None,
    ) -> None:
        self.bucket = bucket.strip()
        self.region = region.strip()
        self.prefix = prefix.strip("/")
        self.expected_bucket_owner = expected_bucket_owner.strip()
        self.kms_key_arn = kms_key_arn.strip()
        self.retention_days = retention_days
        case_digest = hashlib.sha256(run_id.encode("utf-8")).hexdigest()
        self.case_prefix = f"{self.prefix}/cases/{case_digest}/events/"

        if not (3 <= len(self.bucket) <= 63) or "/" in self.bucket:
            raise AuditIntegrityError("AUDIT_S3_BUCKET must be a valid general-purpose S3 bucket name")
        if not self.region:
            raise AuditIntegrityError("AUDIT_S3_REGION is required")
        if not self.prefix or ".." in self.prefix.split("/") or "\\" in self.prefix:
            raise AuditIntegrityError("AUDIT_S3_PREFIX must be a non-empty safe key prefix")
        if not re.fullmatch(r"\d{12}", self.expected_bucket_owner):
            raise AuditIntegrityError(
                "AUDIT_S3_EXPECTED_BUCKET_OWNER must be the 12-digit AWS account ID"
            )
        kms_parts = self.kms_key_arn.split(":")
        if (
            len(kms_parts) < 6
            or kms_parts[0] != "arn"
            or kms_parts[2] != "kms"
            or kms_parts[3] != self.region
            or not re.fullmatch(r"\d{12}", kms_parts[4])
            or not kms_parts[5].startswith("key/")
        ):
            raise AuditIntegrityError(
                "AUDIT_S3_KMS_KEY_ARN must be a full KMS key ARN in AUDIT_S3_REGION"
            )
        if isinstance(retention_days, bool) or not (1 <= retention_days <= 36500):
            raise AuditIntegrityError(
                "AUDIT_S3_RETENTION_DAYS must be between 1 and 36500"
            )

        if client is None:
            try:
                import boto3
            except ImportError as error:
                raise AuditIntegrityError(
                    "remote audit requires boto3; install the project's requirements"
                ) from error
            try:
                client = boto3.client("s3", region_name=self.region)
            except Exception as error:
                raise AuditIntegrityError(
                    f"could not initialize the AWS S3 client: {type(error).__name__}"
                ) from error
        self.client = client
        self._last_seq: int | None = None
        self._last_hash: str | None = None
        self._verified = False
        self._verify_bucket_configuration()

    @classmethod
    def from_environment(cls, run_id: str) -> "S3ObjectLockSink":
        required = (
            "AUDIT_S3_BUCKET",
            "AUDIT_S3_REGION",
            "AUDIT_S3_EXPECTED_BUCKET_OWNER",
            "AUDIT_S3_KMS_KEY_ARN",
            "AUDIT_S3_RETENTION_DAYS",
        )
        missing = [name for name in required if not os.environ.get(name, "").strip()]
        if missing:
            raise AuditIntegrityError(
                "AUDIT_REMOTE_REQUIRED is on; configure: " + ", ".join(missing)
            )
        try:
            retention_days = int(os.environ["AUDIT_S3_RETENTION_DAYS"].strip())
        except ValueError as error:
            raise AuditIntegrityError("AUDIT_S3_RETENTION_DAYS must be an integer") from error
        return cls(
            run_id=run_id,
            bucket=os.environ["AUDIT_S3_BUCKET"],
            region=os.environ["AUDIT_S3_REGION"],
            prefix=os.environ.get("AUDIT_S3_PREFIX", "verisight/audit"),
            expected_bucket_owner=os.environ["AUDIT_S3_EXPECTED_BUCKET_OWNER"],
            kms_key_arn=os.environ["AUDIT_S3_KMS_KEY_ARN"],
            retention_days=retention_days,
        )

    @staticmethod
    def _error_code(error: Exception) -> str | None:
        response = getattr(error, "response", None)
        if isinstance(response, dict):
            detail = response.get("Error")
            if isinstance(detail, dict):
                code = detail.get("Code")
                return str(code) if code is not None else None
        return None

    @staticmethod
    def _event_time(record: dict[str, Any]) -> datetime:
        try:
            value = str(record["event"]["at"])
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except (KeyError, TypeError, ValueError) as error:
            raise AuditIntegrityError("audit event timestamp is not valid ISO 8601") from error
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)

    def _verify_bucket_configuration(self) -> None:
        owner = self.expected_bucket_owner
        try:
            location = self.client.get_bucket_location(
                Bucket=self.bucket,
                ExpectedBucketOwner=owner,
            )
            actual_region = location.get("LocationConstraint") or "us-east-1"
            if actual_region != self.region:
                raise AuditIntegrityError(
                    "AUDIT_S3_REGION does not match the remote bucket's actual AWS region"
                )
            versioning = self.client.get_bucket_versioning(
                Bucket=self.bucket,
                ExpectedBucketOwner=owner,
            )
            if versioning.get("Status") != "Enabled":
                raise AuditIntegrityError(
                    "remote audit bucket must have S3 Versioning enabled"
                )
            lock = self.client.get_object_lock_configuration(
                Bucket=self.bucket,
                ExpectedBucketOwner=owner,
            )
        except AuditIntegrityError:
            raise
        except Exception as error:
            raise AuditIntegrityError(
                "could not verify S3 bucket versioning/Object Lock configuration: "
                + type(error).__name__
            ) from error

        configuration = lock.get("ObjectLockConfiguration") or {}
        if configuration.get("ObjectLockEnabled") != "Enabled":
            raise AuditIntegrityError("remote audit bucket does not have S3 Object Lock enabled")
        default = ((configuration.get("Rule") or {}).get("DefaultRetention") or {})
        if (
            default.get("Mode") != "COMPLIANCE"
            or default.get("Days") != self.retention_days
            or "Years" in default
        ):
            raise AuditIntegrityError(
                "S3 bucket default retention must exactly match the configured "
                "COMPLIANCE retention period in AUDIT_S3_RETENTION_DAYS"
            )

    def _key(self, sequence: int) -> str:
        return f"{self.case_prefix}{sequence:020d}.json"

    def _head(self, key: str, version_id: str | None = None) -> dict[str, Any]:
        request: dict[str, Any] = {
            "Bucket": self.bucket,
            "Key": key,
            "ExpectedBucketOwner": self.expected_bucket_owner,
        }
        if version_id is not None:
            request["VersionId"] = version_id
        return self.client.head_object(**request)

    def _get_body(self, key: str, version_id: str) -> bytes:
        response = self.client.get_object(
            Bucket=self.bucket,
            Key=key,
            VersionId=version_id,
            ExpectedBucketOwner=self.expected_bucket_owner,
        )
        body = response.get("Body")
        if body is None or not hasattr(body, "read"):
            raise AuditIntegrityError("S3 returned an invalid audit object body")
        try:
            return body.read()
        finally:
            close = getattr(body, "close", None)
            if callable(close):
                close()

    def _verify_object(
        self,
        *,
        key: str,
        version_id: str,
        expected_body: bytes,
        record: dict[str, Any],
    ) -> None:
        try:
            head = self._head(key, version_id)
            if head.get("VersionId") != version_id:
                raise AuditIntegrityError("S3 returned an unexpected audit object version")
            if head.get("ObjectLockMode") != "COMPLIANCE":
                raise AuditIntegrityError(
                    f"S3 audit object {record.get('seq')} is not in COMPLIANCE mode"
                )
            retain_until = head.get("ObjectLockRetainUntilDate")
            if not isinstance(retain_until, datetime):
                raise AuditIntegrityError(
                    f"S3 audit object {record.get('seq')} has no Object Lock retention date"
                )
            if retain_until.tzinfo is None:
                retain_until = retain_until.replace(tzinfo=timezone.utc)
            last_modified = head.get("LastModified")
            if not isinstance(last_modified, datetime):
                raise AuditIntegrityError(
                    f"S3 audit object {record.get('seq')} has no server-side LastModified timestamp"
                )
            if last_modified.tzinfo is None:
                last_modified = last_modified.replace(tzinfo=timezone.utc)
            expected_until = last_modified.astimezone(timezone.utc) + timedelta(days=self.retention_days)
            if retain_until.astimezone(timezone.utc) < expected_until - timedelta(minutes=2):
                raise AuditIntegrityError(
                    f"S3 audit object {record.get('seq')} has a shorter-than-required retention period"
                )
            if head.get("ServerSideEncryption") != "aws:kms":
                raise AuditIntegrityError(
                    f"S3 audit object {record.get('seq')} is not encrypted with SSE-KMS"
                )
            if head.get("SSEKMSKeyId") != self.kms_key_arn:
                raise AuditIntegrityError(
                    f"S3 audit object {record.get('seq')} uses an unexpected KMS key"
                )
            metadata = head.get("Metadata") or {}
            if (
                metadata.get("sequence") != str(record.get("seq"))
                or metadata.get("event-hash") != record.get("event_hash")
                or metadata.get("previous-hash") != record.get("prev_hash")
            ):
                raise AuditIntegrityError(
                    f"S3 audit object {record.get('seq')} metadata does not match the local chain"
                )
            body = self._get_body(key, version_id)
            if body != expected_body:
                raise AuditIntegrityError(
                    f"S3 audit object {record.get('seq')} content does not match the local chain"
                )
        except AuditIntegrityError:
            raise
        except Exception as error:
            raise AuditIntegrityError(
                f"could not verify S3 audit object {record.get('seq')}: "
                + type(error).__name__
            ) from error

    def _list_versions(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        versions: list[dict[str, Any]] = []
        delete_markers: list[dict[str, Any]] = []
        request: dict[str, Any] = {
            "Bucket": self.bucket,
            "Prefix": self.case_prefix,
            "ExpectedBucketOwner": self.expected_bucket_owner,
        }
        previous_markers: tuple[str | None, str | None] | None = None
        try:
            while True:
                page = self.client.list_object_versions(**request)
                versions.extend(page.get("Versions") or [])
                delete_markers.extend(page.get("DeleteMarkers") or [])
                if not page.get("IsTruncated"):
                    break
                key_marker = page.get("NextKeyMarker")
                version_marker = page.get("NextVersionIdMarker")
                markers = (key_marker, version_marker)
                if not key_marker or markers == previous_markers:
                    raise AuditIntegrityError("S3 audit version listing pagination did not advance")
                previous_markers = markers
                request["KeyMarker"] = key_marker
                if version_marker:
                    request["VersionIdMarker"] = version_marker
                else:
                    request.pop("VersionIdMarker", None)
        except AuditIntegrityError:
            raise
        except Exception as error:
            raise AuditIntegrityError(
                "could not list remote S3 audit versions: " + type(error).__name__
            ) from error
        return versions, delete_markers

    def verify_entries(self, entries: list[dict[str, Any]]) -> None:
        """Compare all immutable S3 versions against the complete local chain."""
        versions, delete_markers = self._list_versions()
        if delete_markers:
            raise AuditIntegrityError(
                "remote S3 audit prefix contains delete markers; investigate the bucket policy "
                "and restore the authoritative version inventory"
            )
        expected = {
            self._key(index): record
            for index, record in enumerate(entries, start=1)
        }
        actual_by_key: dict[str, list[dict[str, Any]]] = {}
        for version in versions:
            key = version.get("Key")
            if not isinstance(key, str) or key not in expected:
                raise AuditIntegrityError(
                    "remote S3 audit prefix contains an unexpected event or sequence"
                )
            actual_by_key.setdefault(key, []).append(version)
        if set(actual_by_key) != set(expected):
            raise AuditIntegrityError(
                "remote S3 audit event inventory does not match the local journal"
            )
        for key, record in expected.items():
            matching = actual_by_key.get(key) or []
            if len(matching) != 1:
                raise AuditIntegrityError(
                    f"remote S3 audit event {record.get('seq')} has multiple object versions"
                )
            version_id = matching[0].get("VersionId")
            if not isinstance(version_id, str) or not version_id:
                raise AuditIntegrityError(
                    f"remote S3 audit event {record.get('seq')} has no version ID"
                )
            self._verify_object(
                key=key,
                version_id=version_id,
                expected_body=_canonical_bytes(record),
                record=record,
            )
        self._last_seq = len(entries)
        self._last_hash = entries[-1]["event_hash"] if entries else AuditJournal.ZERO_HASH
        self._verified = True

    def ensure_entries(self, entries: list[dict[str, Any]]) -> None:
        """Avoid rescanning old objects on every event in this process."""
        local_seq = len(entries)
        local_hash = entries[-1]["event_hash"] if entries else AuditJournal.ZERO_HASH
        if (
            self._verified
            and self._last_seq == local_seq
            and self._last_hash == local_hash
        ):
            return
        self.verify_entries(entries)

    def _verify_existing(self, key: str, record: dict[str, Any]) -> str:
        head = self._head(key)
        version_id = head.get("VersionId")
        if not isinstance(version_id, str) or not version_id:
            raise AuditIntegrityError(
                f"S3 audit event {record.get('seq')} exists without a version ID"
            )
        self._verify_object(
            key=key,
            version_id=version_id,
            expected_body=_canonical_bytes(record),
            record=record,
        )
        return version_id

    def append(self, record: dict[str, Any]) -> None:
        """Create exactly one immutable, encrypted COMPLIANCE object per event."""
        sequence = record.get("seq")
        if (
            isinstance(sequence, bool)
            or not isinstance(sequence, int)
            or self._last_seq is None
            or sequence != self._last_seq + 1
        ):
            raise AuditIntegrityError("remote S3 audit sequence is not contiguous")
        if record.get("prev_hash") != self._last_hash:
            raise AuditIntegrityError("remote S3 audit previous hash does not match its head")

        key = self._key(sequence)
        body = _canonical_bytes(record)
        # Start retention when S3 receives this version, including legacy-event migration.
        retain_until = datetime.now(timezone.utc) + timedelta(days=self.retention_days)
        request = {
            "Bucket": self.bucket,
            "Key": key,
            "Body": body,
            "ContentType": "application/json",
            "Metadata": {
                "sequence": str(sequence),
                "event-hash": str(record["event_hash"]),
                "previous-hash": str(record["prev_hash"]),
            },
            "IfNoneMatch": "*",
            "ObjectLockMode": "COMPLIANCE",
            "ObjectLockRetainUntilDate": retain_until,
            "ServerSideEncryption": "aws:kms",
            "SSEKMSKeyId": self.kms_key_arn,
            "BucketKeyEnabled": False,
            "ExpectedBucketOwner": self.expected_bucket_owner,
        }
        try:
            response = self.client.put_object(**request)
            version_id = response.get("VersionId")
            if not isinstance(version_id, str) or not version_id:
                raise AuditIntegrityError(
                    "S3 did not return a version ID; verify that bucket versioning is enabled"
                )
            self._verify_object(
                key=key,
                version_id=version_id,
                expected_body=body,
                record=record,
            )
        except AuditIntegrityError:
            raise
        except Exception as error:
            # Handles a lost response after a successful conditional PUT. The
            # exact deterministic key may be reused only when its bytes and
            # immutable storage properties match this event exactly.
            try:
                self._verify_existing(key, record)
            except Exception as verify_error:
                raise AuditIntegrityError(
                    "remote S3 Object Lock write failed or could not be confirmed: "
                    + type(error).__name__
                    + "; verification: "
                    + type(verify_error).__name__
                ) from error

        self._last_seq = sequence
        self._last_hash = record["event_hash"]
        self._verified = True

class AuditJournal:
    """Append and verify a per-case chain, optionally anchored in remote S3 WORM storage."""

    ZERO_HASH = "0" * 64
    _RECORD_FIELDS = {
        "seq",
        "prev_hash",
        "event",
        "state_hash",
        "event_hash",
        "hmac_sha256",
    }

    def __init__(
        self, root: Path, run_id: str, create: bool = True, enable_remote: bool = True
    ) -> None:
        self.directory = Path(root) / "workspace" / "audit"
        self.path = self.directory / f"{run_id}.jsonl"
        self.lock_path = self.directory / f"{run_id}.lock"
        self.hmac_required = _enabled(os.environ.get("AUDIT_LOG_HMAC_REQUIRED", "off"))
        self.remote_required = (
            _enabled(os.environ.get("AUDIT_REMOTE_REQUIRED", "off"))
            if enable_remote else False
        )
        if self.remote_required and not self.hmac_required:
            raise AuditIntegrityError(
                "AUDIT_REMOTE_REQUIRED is on; AUDIT_LOG_HMAC_REQUIRED must also be on"
            )
        raw_key = os.environ.get("VERISIGHT_AUDIT_HMAC_KEY", "")
        self.key = raw_key.encode("utf-8") if raw_key else None
        if self.key is not None and len(self.key) < 32:
            raise AuditIntegrityError(
                "VERISIGHT_AUDIT_HMAC_KEY must contain at least 32 UTF-8 bytes"
            )
        if self.hmac_required and self.key is None:
            raise AuditIntegrityError(
                "AUDIT_LOG_HMAC_REQUIRED is on; inject VERISIGHT_AUDIT_HMAC_KEY "
                "from an external secret manager before opening a case"
            )
        self.remote_sink = (
            S3ObjectLockSink.from_environment(run_id)
            if self.remote_required
            else None
        )
        if create:
            self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
            try:
                os.chmod(self.directory, 0o700)
            except OSError:
                pass

    @contextmanager
    def _locked(self) -> Iterator[None]:
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        with self.lock_path.open("a+b") as lock_file:
            try:
                os.chmod(self.lock_path, 0o600)
            except OSError:
                pass
            if fcntl is not None:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
            elif msvcrt is not None:  # pragma: no cover - Windows
                lock_file.seek(0, os.SEEK_END)
                if lock_file.tell() == 0:
                    lock_file.write(b"\0")
                    lock_file.flush()
                lock_file.seek(0)
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_LOCK, 1)
                try:
                    yield
                finally:
                    lock_file.seek(0)
                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
            else:  # pragma: no cover - unusual Python platform
                raise AuditIntegrityError("no supported file-locking primitive is available")

    def _read_unlocked(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        if self.path.is_symlink():
            raise AuditIntegrityError("audit journal must not be a symbolic link")
        try:
            mode = self.path.stat().st_mode
            if not stat.S_ISREG(mode):
                raise AuditIntegrityError("audit journal is not a regular file")
            raw_lines = self.path.read_text(encoding="utf-8").splitlines()
        except OSError as error:
            raise AuditIntegrityError(
                f"audit journal cannot be read: {type(error).__name__}"
            ) from error

        entries: list[dict[str, Any]] = []
        previous_hash = self.ZERO_HASH
        for expected_seq, line in enumerate(raw_lines, start=1):
            try:
                record = json.loads(line)
            except json.JSONDecodeError as error:
                raise AuditIntegrityError(
                    f"audit journal contains invalid JSON on line {expected_seq}"
                ) from error
            if not isinstance(record, dict) or set(record) != self._RECORD_FIELDS:
                raise AuditIntegrityError(
                    f"audit journal record {expected_seq} has an invalid shape"
                )
            sequence = record.get("seq")
            if (
                isinstance(sequence, bool)
                or not isinstance(sequence, int)
                or sequence != expected_seq
            ):
                raise AuditIntegrityError(
                    f"audit journal sequence gap, invalid type, or reordering at record {expected_seq}"
                )
            if not _is_sha256_hex(record.get("prev_hash")):
                raise AuditIntegrityError(
                    f"audit journal previous hash is not a valid SHA-256 digest at record {expected_seq}"
                )
            if record.get("prev_hash") != previous_hash:
                raise AuditIntegrityError(
                    f"audit journal previous-hash mismatch at record {expected_seq}"
                )
            event = record.get("event")
            if not isinstance(event, dict) or set(event) != {
                "at",
                "actor",
                "action",
                "detail_hash",
            }:
                raise AuditIntegrityError(
                    f"audit journal event {expected_seq} has an invalid shape"
                )
            if not all(
                isinstance(event.get(key), str) and event[key]
                for key in ("at", "actor", "action")
            ) or not _is_sha256_hex(event.get("detail_hash")):
                raise AuditIntegrityError(
                    f"audit journal event {expected_seq} has invalid metadata or detail hash"
                )
            state_hash = record.get("state_hash")
            if state_hash is not None and not _is_sha256_hex(state_hash):
                raise AuditIntegrityError(
                    f"audit journal state hash is invalid at record {expected_seq}"
                )

            payload = {
                "seq": record["seq"],
                "prev_hash": record["prev_hash"],
                "event": event,
                "state_hash": state_hash,
            }
            expected_hash = canonical_hash(payload)
            supplied_hash = record.get("event_hash")
            if not _is_sha256_hex(supplied_hash) or not hmac.compare_digest(
                supplied_hash, expected_hash
            ):
                raise AuditIntegrityError(
                    f"audit journal hash mismatch at record {expected_seq}"
                )

            signature = record.get("hmac_sha256")
            if self.key is None:
                if signature is not None:
                    raise AuditIntegrityError(
                        "audit journal is HMAC-signed but VERISIGHT_AUDIT_HMAC_KEY is unavailable"
                    )
                if self.hmac_required:
                    raise AuditIntegrityError("audit journal is not HMAC-authenticated")
            else:
                if not _is_sha256_hex(signature):
                    raise AuditIntegrityError(
                        f"audit journal HMAC is missing or malformed at record {expected_seq}"
                    )
                expected_signature = hmac.new(
                    self.key, bytes.fromhex(expected_hash), hashlib.sha256
                ).hexdigest()
                if not hmac.compare_digest(signature, expected_signature):
                    raise AuditIntegrityError(
                        f"audit journal HMAC verification failed at record {expected_seq}"
                    )

            entries.append(record)
            previous_hash = expected_hash
        return entries

    def verify_read_only(self) -> list[dict[str, Any]]:
        """Verify the local chain without creating a lock file or contacting a remote sink."""
        if self.remote_sink is not None:
            raise AuditIntegrityError(
                "read-only audit verification refuses remote backends"
            )
        return self._read_unlocked()

    def verify(self) -> list[dict[str, Any]]:
        """Return verified entries or raise AuditIntegrityError."""
        with self._locked():
            entries = self._read_unlocked()
            if self.remote_sink is not None:
                self.remote_sink.verify_entries(entries)
            return entries

    def append(self, event: dict[str, str], state_hash: str | None) -> dict[str, Any]:
        """Append one event and fsync it before the case JSON is replaced."""
        if set(event) != {"at", "actor", "action", "detail_hash"}:
            raise AuditIntegrityError("audit event has an invalid shape")
        if not all(
            isinstance(event.get(key), str) and event[key]
            for key in ("at", "actor", "action")
        ):
            raise AuditIntegrityError("audit event metadata must be non-empty strings")
        if not _is_sha256_hex(event.get("detail_hash")):
            raise AuditIntegrityError("audit event detail_hash must be a SHA-256 hex digest")
        if state_hash is not None and not _is_sha256_hex(state_hash):
            raise AuditIntegrityError("case state hash must be a SHA-256 hex digest")

        with self._locked():
            entries = self._read_unlocked()
            if self.remote_sink is not None:
                self.remote_sink.ensure_entries(entries)
            previous_hash = entries[-1]["event_hash"] if entries else self.ZERO_HASH
            payload = {
                "seq": len(entries) + 1,
                "prev_hash": previous_hash,
                "event": event,
                "state_hash": state_hash,
            }
            event_hash = canonical_hash(payload)
            signature = (
                hmac.new(self.key, bytes.fromhex(event_hash), hashlib.sha256).hexdigest()
                if self.key is not None
                else None
            )
            record = dict(
                payload,
                event_hash=event_hash,
                hmac_sha256=signature,
            )
            encoded = json.dumps(
                record,
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
                allow_nan=False,
            ) + "\n"
            if self.remote_sink is not None:
                # Remote WORM acknowledgement comes first. A remote failure prevents
                # the local journal and case snapshot from being advanced.
                self.remote_sink.append(record)

            flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT
            flags |= getattr(os, "O_NOFOLLOW", 0)
            try:
                fd = os.open(self.path, flags, 0o600)
                with os.fdopen(fd, "a", encoding="utf-8", newline="\n") as stream:
                    stream.write(encoded)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.chmod(self.path, 0o600)
            except OSError as error:
                raise AuditIntegrityError(
                    f"audit journal append failed: {type(error).__name__}"
                ) from error
            return record

    def audit_status(self) -> dict[str, Any]:
        """Return a verified local and (when configured) remote audit status."""
        entries = self.verify()
        result = {
            "verified": True,
            "event_count": len(entries),
            "head_hash": entries[-1]["event_hash"] if entries else None,
            "hmac_protected": self.key is not None,
            "hmac_required": self.hmac_required,
            "storage": "local_jsonl",
            "remote_required": self.remote_required,
            "external_worm_anchor": False,
            "remote_verified_event_count": 0,
        }
        if self.remote_sink is not None:
            result.update(
                {
                    "storage": "local_jsonl+aws_s3_object_lock",
                    "external_worm_anchor": True,
                    "remote_backend": "aws_s3_object_lock",
                    "remote_bucket": self.remote_sink.bucket,
                    "remote_prefix": self.remote_sink.prefix,
                    "remote_retention_mode": "COMPLIANCE",
                    "remote_retention_days": self.remote_sink.retention_days,
                    "remote_verified_event_count": len(entries),
                    "remote_kms_encrypted": True,
                }
            )
        return result
