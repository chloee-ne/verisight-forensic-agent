"""Tamper-evident, case-bound audit journal for local VeriSight runs.

The journal is a local JSONL chain. HMAC signing is enabled when a separate
secret is configured; production deployments should require it and inject the
secret from an external secret manager. This module does not claim WORM storage.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import stat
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


class AuditJournal:
    """Append and verify a per-case hash chain, optionally HMAC-authenticated."""

    ZERO_HASH = "0" * 64
    _RECORD_FIELDS = {
        "seq",
        "prev_hash",
        "event",
        "state_hash",
        "event_hash",
        "hmac_sha256",
    }

    def __init__(self, root: Path, run_id: str) -> None:
        self.directory = Path(root) / "workspace" / "audit"
        self.path = self.directory / f"{run_id}.jsonl"
        self.lock_path = self.directory / f"{run_id}.lock"
        self.hmac_required = _enabled(os.environ.get("AUDIT_LOG_HMAC_REQUIRED", "off"))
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
            if record.get("seq") != expected_seq:
                raise AuditIntegrityError(
                    f"audit journal sequence gap or reordering at record {expected_seq}"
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
            if not all(isinstance(event.get(key), str) and event[key] for key in (
                "at", "actor", "action", "detail_hash"
            )):
                raise AuditIntegrityError(
                    f"audit journal event {expected_seq} has invalid metadata"
                )
            state_hash = record.get("state_hash")
            if state_hash is not None and (
                not isinstance(state_hash, str) or len(state_hash) != 64
            ):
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
            if not isinstance(supplied_hash, str) or not hmac.compare_digest(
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
                if not isinstance(signature, str):
                    raise AuditIntegrityError(
                        f"audit journal HMAC is missing at record {expected_seq}"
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

    def verify(self) -> list[dict[str, Any]]:
        """Return verified entries or raise AuditIntegrityError."""
        with self._locked():
            return self._read_unlocked()

    def append(self, event: dict[str, str], state_hash: str | None) -> dict[str, Any]:
        """Append one event and fsync it before the case JSON is replaced."""
        if set(event) != {"at", "actor", "action", "detail_hash"}:
            raise AuditIntegrityError("audit event has an invalid shape")
        if not all(isinstance(value, str) and value for value in event.values()):
            raise AuditIntegrityError("audit event metadata must be non-empty strings")
        if state_hash is not None and (
            not isinstance(state_hash, str) or len(state_hash) != 64
        ):
            raise AuditIntegrityError("case state hash must be a SHA-256 hex digest")

        with self._locked():
            entries = self._read_unlocked()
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
