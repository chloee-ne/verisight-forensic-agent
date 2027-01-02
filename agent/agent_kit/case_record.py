"""The case record: the simulated case-management system the agent acts on.

One JSON record per run at workspace/case_records/<run-id>.json, written only
through this module and append-audited. The agent changes it through tools
(set_checklist, record_fact, flag_privileged, request_evidence, submit_memo); people change
it through ./helper review (answer a request, approve or reject the memo).
"""

from __future__ import annotations

import json
import hashlib
import os
import re
import stat
from pathlib import Path
from typing import Any

from . import document_text
from . import second_reader
from .audit import AuditIntegrityError, AuditJournal, canonical_hash
from .progress import now

ITEM_STATUSES = ("open", "proven", "escalated")


MAX_FACTS_PER_ITEM = 3
MAX_CITATIONS_PER_FINDING = 3


class CaseError(ValueError):
    """A write the case record refused. The message is safe to show the model."""


class FactLimitError(CaseError):
    """The item already has MAX_FACTS_PER_ITEM facts. Not a rejected quote."""


ITEM_ID = re.compile(r"^[a-z][a-z0-9_]{0,47}$")


def _path_has_symlink_component(root: Path, path: Path) -> bool:
    """Return True when any path component from root through path is a symlink."""
    try:
        relative = path.relative_to(root)
    except ValueError:
        return True
    current = root
    if current.is_symlink():
        return True
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            return True
    return False


def assert_no_active_privilege_flags(root: Path, document_ids: list[str]) -> None:
    """Fail closed when any local run has an active or untrusted privilege flag."""
    targets = {value for value in document_ids if isinstance(value, str) and value}
    if not targets:
        return

    directory = root / "workspace" / "case_records"
    if _path_has_symlink_component(root, directory):
        raise CaseError("case-record directory contains a symbolic link; external processing is blocked")
    try:
        directory_info = directory.lstat()
    except FileNotFoundError:
        return
    except OSError as error:
        raise CaseError(
            "case-record directory cannot be inspected; external processing is blocked"
        ) from error
    if not stat.S_ISDIR(directory_info.st_mode):
        raise CaseError("case-record path is not a directory; external processing is blocked")

    # Path.glob() can suppress filesystem scanning errors. Use os.scandir directly
    # so a permission or I/O failure cannot look like an empty privilege registry.
    try:
        with os.scandir(directory) as entries:
            record_paths = sorted(
                directory / entry.name
                for entry in entries
                if entry.name.endswith(".json")
            )
    except OSError as error:
        raise CaseError(
            "case records cannot be safely enumerated; external processing is blocked"
        ) from error

    for path in record_paths:
        if _path_has_symlink_component(root, path) or not path.is_file():
            raise CaseError("a case record path is unsafe; external processing is blocked")
        try:
            case = CaseRecord.load_read_only(root, path.stem)
        except (AuditIntegrityError, OSError, ValueError) as error:
            raise CaseError(
                f"case record {path.stem} cannot be verified; external processing is blocked"
            ) from error

        flags = case.data.get("flags", [])
        facts = case.data.get("facts", [])
        read_ids = case.data.get("read_ids", [])
        if (
            not isinstance(flags, list)
            or not isinstance(facts, list)
            or not isinstance(read_ids, list)
            or any(not isinstance(flag, dict) for flag in flags)
            or any(not isinstance(fact, dict) for fact in facts)
            or any(not isinstance(value, str) for value in read_ids)
        ):
            raise CaseError(
                f"case record {path.stem} has malformed privilege references; external processing is blocked"
            )

        matching_flags = [
            flag for flag in flags
            if isinstance(flag, dict)
            and flag.get("kind") == "privileged"
            and flag.get("document_id") in targets
        ]
        referenced = any(
            isinstance(row, dict) and row.get("document_id") in targets
            for row in facts
        ) or any(value in targets for value in read_ids) or bool(matching_flags)

        if case.audit_integrity != "verified":
            if referenced:
                raise CaseError(
                    f"document privilege history in legacy case {path.stem} is unverified; "
                    "human review is required before processing"
                )
            continue

        for flag in matching_flags:
            if flag.get("review") != "rejected":
                document_id = flag.get("document_id")
                raise CaseError(
                    f"{document_id} is flagged as confidential/privileged by an active privilege flag in case {path.stem}; "
                    "complete human privilege review before processing"
                )


class CaseRecord:
    def __init__(self, root: Path, run_id: str) -> None:
        self.root = root
        self.path = root / "workspace/case_records" / f"{run_id}.json"
        self.audit_journal = AuditJournal(root, run_id)
        if self.path.is_file():
            self.data: dict[str, Any] = json.loads(self.path.read_text(encoding="utf-8"))
            if self.audit_journal.path.exists():
                self._verify_embedded_audit()
                self.audit_integrity = "verified"
            else:
                self._migrate_legacy_audit()
                self.audit_integrity = "legacy_unanchored"
        else:
            if self.audit_journal.path.exists():
                raise AuditIntegrityError(
                    "audit journal exists but its case record is missing; restore the "
                    "matching case snapshot before continuing"
                )
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.data = {
                "run_id": run_id,
                "created": now(),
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
                "audit": [],
            }
            self._save("created", "runtime", {})
            self.audit_integrity = "verified"

    @classmethod
    def load_if_exists_read_only(
        cls, root: Path, run_id: str
    ) -> "CaseRecord | None":
        """Load an existing case without migration; return None only when absent."""
        case_directory = root / "workspace" / "case_records"
        path = case_directory / f"{run_id}.json"
        if _path_has_symlink_component(root, path):
            raise AuditIntegrityError("case record path contains a symbolic link")
        try:
            info = path.lstat()
        except FileNotFoundError:
            return None
        except OSError as error:
            raise AuditIntegrityError(
                "case record cannot be inspected safely"
            ) from error
        if not stat.S_ISREG(info.st_mode):
            raise AuditIntegrityError("case record is not a regular file")
        return cls.load_read_only(root, run_id)

    @classmethod
    def load_read_only(cls, root: Path, run_id: str) -> "CaseRecord":
        """Load and verify a case without migration, lock-file creation, or remote access."""
        if (
            not isinstance(run_id, str)
            or not run_id
            or Path(run_id).name != run_id
            or run_id in {".", ".."}
        ):
            raise AuditIntegrityError("case run ID is invalid")
        case_directory = root / "workspace" / "case_records"
        path = case_directory / f"{run_id}.json"
        if _path_has_symlink_component(root, path):
            raise AuditIntegrityError("case record path contains a symbolic link")
        if not path.is_file():
            raise AuditIntegrityError("case record is missing or not a regular file")
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise AuditIntegrityError("case record is unreadable or invalid") from error
        if not isinstance(data, dict):
            raise AuditIntegrityError("case record must be a JSON object")
        if data.get("run_id") != run_id:
            raise AuditIntegrityError(
                "case record run ID does not match its requested path"
            )

        instance = cls.__new__(cls)
        instance.root = root
        instance.path = path
        instance.audit_journal = AuditJournal(
            root, run_id, create=False, enable_remote=False
        )
        instance.data = data
        if _path_has_symlink_component(root, instance.audit_journal.path):
            raise AuditIntegrityError("audit journal path contains a symbolic link")
        if instance.audit_journal.path.exists():
            instance._verify_embedded_audit(read_only=True)
            instance.audit_integrity = "verified"
        else:
            instance.audit_integrity = "legacy_unanchored"
        return instance

    # ---- persistence and audit integrity ----
    def _case_state_hash(self) -> str:
        snapshot = dict(self.data)
        snapshot.pop("audit", None)
        return canonical_hash(snapshot)

    def _write_case_file(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            os.chmod(self.path.parent, 0o700)
        except OSError:
            pass
        tmp = self.path.with_suffix(".tmp")
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
        flags |= getattr(os, "O_NOFOLLOW", 0)
        try:
            fd = os.open(tmp, flags, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
                json.dump(
                    self.data,
                    stream,
                    indent=2,
                    ensure_ascii=False,
                    allow_nan=False,
                )
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp, self.path)
            os.chmod(self.path, 0o600)
        except (OSError, TypeError, ValueError) as error:
            raise AuditIntegrityError(
                f"case record save failed: {type(error).__name__}"
            ) from error

    def _verify_embedded_audit(self, read_only: bool = False) -> None:
        entries = (
            self.audit_journal.verify_read_only()
            if read_only else self.audit_journal.verify()
        )
        audit = self.data.get("audit")
        if not isinstance(audit, list) or len(audit) != len(entries):
            raise AuditIntegrityError(
                "case audit rows do not match the independently chained journal"
            )
        for seq, (row, entry) in enumerate(zip(audit, entries), start=1):
            if not isinstance(row, dict):
                raise AuditIntegrityError(f"case audit row {seq} is malformed")
            event = entry["event"]
            expected_detail_hash = canonical_hash(row.get("detail", {}))
            if (
                row.get("journal_seq") != seq
                or row.get("journal_hash") != entry.get("event_hash")
                or row.get("at") != event.get("at")
                or row.get("actor") != event.get("actor")
                or row.get("action") != event.get("action")
                or expected_detail_hash != event.get("detail_hash")
            ):
                raise AuditIntegrityError(
                    f"case audit row {seq} does not match its chained journal event"
                )
        if not entries or entries[-1].get("state_hash") != self._case_state_hash():
            raise AuditIntegrityError(
                "case state does not match the last signed audit snapshot; "
                "do not continue or overwrite this case"
            )

    def _migrate_legacy_audit(self) -> None:
        """Anchor a pre-journal case once; this does not retroactively validate history."""
        audit = self.data.setdefault("audit", [])
        for seq, row in enumerate(audit, start=1):
            if not isinstance(row, dict):
                raise AuditIntegrityError(f"legacy case audit row {seq} is malformed")
            if "journal_seq" in row or "journal_hash" in row:
                raise AuditIntegrityError(
                    "case contains audit-journal references but the journal is missing"
                )
            row.setdefault("at", now())
            row.setdefault("actor", "legacy-import")
            row.setdefault("action", "legacy_event")
            row.setdefault("detail", {})
            event = {
                "at": str(row["at"]),
                "actor": str(row["actor"]),
                "action": str(row["action"]),
                "detail_hash": canonical_hash(row["detail"]),
            }
            record = self.audit_journal.append(event, state_hash=None)
            row["journal_seq"] = record["seq"]
            row["journal_hash"] = record["event_hash"]

        anchor_detail = {"legacy_event_count": len(audit)}
        anchor_event = {
            "at": now(),
            "actor": "system",
            "action": "legacy_state_anchored",
            "detail_hash": canonical_hash(anchor_detail),
        }
        anchor = self.audit_journal.append(
            anchor_event, state_hash=self._case_state_hash()
        )
        audit.append(
            dict(
                anchor_event,
                detail=anchor_detail,
                journal_seq=anchor["seq"],
                journal_hash=anchor["event_hash"],
            )
        )
        self._write_case_file()
        self._verify_embedded_audit()

    def _save(self, action: str, actor: str, detail: dict) -> None:
        at = now()
        event = {
            "at": at,
            "actor": str(actor),
            "action": str(action),
            "detail_hash": canonical_hash(detail),
        }
        record = self.audit_journal.append(
            event, state_hash=self._case_state_hash()
        )
        self.data.setdefault("audit", []).append(
            dict(
                event,
                detail=detail,
                journal_seq=record["seq"],
                journal_hash=record["event_hash"],
            )
        )
        self._write_case_file()

    def audit_status(self) -> dict:
        """Return a verified local and remote audit summary for an operator or test."""
        self._verify_embedded_audit()
        status = {
            "verified": True,
            "event_count": len(self.data.get("audit", [])),
            "head_hash": (
                self.data["audit"][-1].get("journal_hash")
                if self.data.get("audit")
                else None
            ),
            "hmac_protected": self.audit_journal.key is not None,
            "hmac_required": self.audit_journal.hmac_required,
            "storage": "local_jsonl",
            "remote_required": self.audit_journal.remote_required,
            "external_worm_anchor": False,
            "remote_verified_event_count": 0,
        }
        remote = self.audit_journal.remote_sink
        if remote is not None:
            status.update(
                {
                    "storage": "local_jsonl+aws_s3_object_lock",
                    "external_worm_anchor": True,
                    "remote_backend": "aws_s3_object_lock",
                    "remote_bucket": remote.bucket,
                    "remote_prefix": remote.prefix,
                    "remote_retention_mode": "COMPLIANCE",
                    "remote_retention_days": remote.retention_days,
                    "remote_verified_event_count": len(self.data.get("audit", [])),
                    "remote_kms_encrypted": True,
                }
            )
        return status


    def verify_evidence_provenance(self) -> dict[str, Any]:
        """Recheck each fact against its current source, transcript, quote, and audit event.

        This is an offline consistency check. It does not authenticate the source,
        independently validate a model transcription, or replace the audit verifier.
        """
        self._verify_embedded_audit()
        facts = self.data.get("facts", [])
        if not isinstance(facts, list):
            raise AuditIntegrityError("case facts collection is malformed")

        audit_events: dict[str, list[dict[str, Any]]] = {}
        for row in self.data.get("audit", []):
            if not isinstance(row, dict) or row.get("action") != "fact_recorded":
                continue
            detail = row.get("detail")
            if isinstance(detail, dict) and isinstance(detail.get("fact"), str):
                audit_events.setdefault(detail["fact"], []).append(detail)

        results: list[dict[str, Any]] = []
        verified_count = 0
        legacy_count = 0
        failed_count = 0
        inbox = self.root / "workspace" / "inbox"
        allowed_hash = re.compile(r"^[0-9a-f]{64}$")
        allowed_prompt_version = re.compile(r"^[0-9]{1,8}$")

        for index, fact in enumerate(facts, start=1):
            if not isinstance(fact, dict):
                raise AuditIntegrityError(f"case fact {index} is malformed")
            fact_id = str(fact.get("id") or f"unknown-{index}")
            provenance_fields = (
                "source_filename",
                "source_modality",
                "source_document_sha256",
                "source_page_image_sha256",
                "transcript_sha256",
                "transcription_prompt_version",
                "transcription_source",
            )
            if not all(field in fact for field in provenance_fields):
                legacy_count += 1
                results.append({
                    "fact_id": fact_id,
                    "status": "legacy_unbound",
                    "issues": [],
                    "warnings": [
                        "This fact predates source-bound provenance; its original source version cannot be inferred safely."
                    ],
                })
                continue

            issues: list[str] = []
            warnings: list[str] = []
            document_id = fact.get("document_id")
            filename = fact.get("source_filename")
            modality = fact.get("source_modality")
            source_hash = fact.get("source_document_sha256")
            transcript_hash = fact.get("transcript_sha256")
            prompt_version = fact.get("transcription_prompt_version")
            transcription_source = fact.get("transcription_source")
            page = fact.get("page")
            source_path: Path | None = None

            document_id_safe = (
                isinstance(document_id, str)
                and bool(document_id)
                and Path(document_id).name == document_id
                and document_id not in {".", ".."}
            )
            if not document_id_safe:
                issues.append("invalid_document_id")
            if (
                not isinstance(filename, str)
                or not filename
                or Path(filename).name != filename
                or filename in {".", ".."}
            ):
                issues.append("unsafe_source_filename")
            else:
                source_path = inbox / filename
                try:
                    document_text._assert_no_symlink_components(
                        self.root, source_path
                    )
                except document_text.DocumentError:
                    issues.append("source_path_unsafe")
                    source_path = None

                if source_path is not None:
                    if not source_path.is_file():
                        issues.append("source_missing_or_not_regular")
                        source_path = None
                    elif source_path.resolve().parent != inbox.resolve():
                        issues.append("source_path_outside_inbox")
                        source_path = None
                    elif isinstance(document_id, str) and source_path.stem != document_id:
                        issues.append("source_document_id_mismatch")

            if not isinstance(modality, str) or (
                source_path is not None
                and document_text.DOCUMENT_TYPES.get(source_path.suffix.lower()) != modality
            ):
                issues.append("source_modality_mismatch")

            source_hash_valid = isinstance(source_hash, str) and allowed_hash.fullmatch(source_hash) is not None
            if not source_hash_valid:
                issues.append("invalid_source_document_sha256")
            elif source_path is not None:
                try:
                    if document_text._sha256_file(source_path) != source_hash:
                        issues.append("source_hash_mismatch")
                except OSError:
                    issues.append("source_unreadable")

            transcript_hash_valid = isinstance(transcript_hash, str) and allowed_hash.fullmatch(transcript_hash) is not None
            if not transcript_hash_valid:
                issues.append("invalid_transcript_sha256")
            if not isinstance(prompt_version, str) or allowed_prompt_version.fullmatch(prompt_version) is None:
                issues.append("invalid_transcription_prompt_version")
            if not isinstance(transcription_source, str) or transcription_source not in ("files_api", "rendered_pages"):
                issues.append("invalid_transcription_source")
            if isinstance(page, bool) or not isinstance(page, int) or page < 1:
                issues.append("invalid_fact_page")

            transcript_record: dict[str, Any] | None = None
            if source_hash_valid and isinstance(prompt_version, str) and allowed_prompt_version.fullmatch(prompt_version):
                transcript_path = (
                    self.root
                    / "workspace"
                    / "cache"
                    / "text"
                    / f"v{prompt_version}-{source_hash}.json"
                )
                try:
                    loaded_transcript = document_text._read_cache_json_with_bytes(
                        self.root, transcript_path
                    )
                    if loaded_transcript is None:
                        issues.append("transcript_missing_or_not_regular")
                    else:
                        transcript_record, transcript_raw = loaded_transcript
                        if (
                            transcript_hash_valid
                            and hashlib.sha256(transcript_raw).hexdigest()
                            != transcript_hash
                        ):
                            issues.append("transcript_hash_mismatch")
                except document_text.DocumentError:
                    issues.append("transcript_unreadable_or_unsafe")

            if transcript_record is not None:
                if (
                    transcript_record.get("document_id") != document_id
                    or transcript_record.get("sha256") != source_hash
                ):
                    issues.append("transcript_source_identity_mismatch")
                if transcript_record.get("source") != transcription_source:
                    issues.append("transcript_source_type_mismatch")
                provider_file_id = transcript_record.get("file_id")
                if transcription_source == "files_api" and (
                    not isinstance(provider_file_id, str) or not provider_file_id.strip()
                ):
                    issues.append("transcript_provider_file_id_missing")
                if transcription_source == "rendered_pages" and provider_file_id is not None:
                    issues.append("transcript_provider_file_id_unexpected")

                pages = transcript_record.get("pages")
                if not isinstance(pages, list):
                    issues.append("transcript_pages_invalid")
                else:
                    page_numbers: list[int] = []
                    for page_index, entry in enumerate(pages, start=1):
                        if not isinstance(entry, dict):
                            issues.append(f"transcript_page_entry_{page_index}_invalid")
                            continue
                        page_number = entry.get("page")
                        if isinstance(page_number, bool) or not isinstance(page_number, int):
                            issues.append(f"transcript_page_number_{page_index}_invalid")
                            continue
                        if not isinstance(entry.get("text"), str):
                            issues.append(f"transcript_page_text_{page_number}_invalid")
                        page_numbers.append(page_number)
                    if page_numbers != list(range(1, len(pages) + 1)):
                        issues.append("transcript_pages_not_contiguous_and_ordered")
                    elif isinstance(page, int) and not isinstance(page, bool):
                        page_entry = next(
                            (entry for entry in pages if isinstance(entry, dict) and entry.get("page") == page),
                            None,
                        )
                        if page_entry is None:
                            issues.append("fact_page_missing_from_transcript")
                        elif not isinstance(fact.get("quote"), str) or not fact.get("quote").strip():
                            issues.append("fact_quote_missing_or_invalid")
                        elif not isinstance(page_entry.get("text"), str):
                            issues.append("fact_page_transcript_text_invalid")
                        elif not document_text.quote_on_page(
                            fact["quote"], page_entry["text"]
                        ):
                            issues.append("fact_quote_not_found_on_transcript_page")
                    if source_path is not None and not any(
                        issue in issues for issue in ("source_hash_mismatch", "source_unreadable")
                    ):
                        total_pages, page_count_verified = document_text.page_count_info(source_path)
                        if page_count_verified and page_numbers != list(range(1, total_pages + 1)):
                            issues.append("transcript_coverage_does_not_match_source_page_count")
                        elif not page_count_verified:
                            warnings.append("Current source page count cannot be independently confirmed.")

            if (
                source_path is not None
                and source_hash_valid
                and not any(
                    issue in issues
                    for issue in ("source_hash_mismatch", "source_unreadable")
                )
            ):
                try:
                    document_text._assert_no_symlink_components(
                        self.root, source_path
                    )
                    if document_text._sha256_file(source_path) != source_hash:
                        issues.append("source_hash_changed_during_verification")
                except document_text.DocumentError:
                    issues.append("source_path_unsafe")
                except OSError:
                    issues.append("source_unreadable")

            page_image_hash = fact.get("source_page_image_sha256")
            if page_image_hash is not None:
                if not isinstance(page_image_hash, str) or allowed_hash.fullmatch(page_image_hash) is None:
                    issues.append("invalid_source_page_image_sha256")
                elif not document_id_safe or isinstance(page, bool) or not isinstance(page, int) or page < 1:
                    issues.append("source_page_image_locator_invalid")
                else:
                    page_image_path = (
                        self.root / "workspace" / "inbox" / "pages"
                        / f"{document_id}-p{page}.png"
                    )
                    try:
                        document_text._assert_no_symlink_components(
                            self.root, page_image_path
                        )
                        if not page_image_path.is_file():
                            issues.append("source_page_image_missing_or_not_regular")
                        elif document_text._sha256_file(page_image_path) != page_image_hash:
                            issues.append("source_page_image_hash_mismatch")
                    except document_text.DocumentError:
                        issues.append("source_page_image_unsafe_path")
                    except OSError:
                        issues.append("source_page_image_unreadable")

            matching_events = audit_events.get(fact_id, [])
            if len(matching_events) != 1:
                issues.append("fact_recorded_audit_event_missing_or_duplicated")
            else:
                detail = matching_events[0]
                expected_audit_fields = {
                    "source_document_sha256": source_hash,
                    "source_page_image_sha256": page_image_hash,
                    "transcript_sha256": transcript_hash,
                    "transcription_prompt_version": prompt_version,
                    "transcription_source": transcription_source,
                    "page": page,
                    "document_id": document_id,
                }
                if any(detail.get(key) != value for key, value in expected_audit_fields.items()):
                    issues.append("fact_recorded_audit_provenance_mismatch")

            status = "verified" if not issues else "failed"
            if issues:
                failed_count += 1
            else:
                verified_count += 1
            results.append({
                "fact_id": fact_id,
                "status": status,
                "issues": issues,
                "warnings": warnings,
            })

        if not facts:
            overall = "no_facts"
        elif failed_count:
            overall = "failed"
        elif legacy_count:
            overall = "partial"
        else:
            overall = "verified"
        return {
            "run_id": self.data.get("run_id"),
            "status": overall,
            "facts_total": len(facts),
            "facts_verified": verified_count,
            "facts_failed": failed_count,
            "legacy_facts_unbound": legacy_count,
            "facts": results,
            "scope": (
                "Offline consistency checks for source files, cached transcription artifacts, "
                "page-level quote matches, optional rendered-page hashes, and recorded audit metadata. "
                "This does not prove source authenticity or transcription accuracy."
            ),
        }

    def _item(self, item: str) -> dict:
        if not self.data["checklist"]:
            raise CaseError("there is no checklist yet: call set_checklist first")
        if item not in self.data["checklist"]:
            raise CaseError(
                f"unknown checklist item {item!r}; valid items: {', '.join(self.data['checklist'])}"
            )
        return self.data["checklist"][item]

    def flagged(self, document_id: str) -> bool:
        return any(
            flag.get("document_id") == document_id
            and flag.get("kind") == "privileged"
            and flag.get("review") != "rejected"
            for flag in self.data["flags"]
        )

    # ---- agent writes ----
    def parse_checklist(self, items: list) -> dict:
        """Validate checklist items and return the new checklist, without saving it."""
        if not isinstance(items, list) or not items:
            raise CaseError("the checklist needs at least one item")
        new: dict[str, dict] = {}
        for raw in items:
            if not isinstance(raw, dict):
                raise CaseError("each checklist item must be an object")
            item_id = str(raw.get("id", "")).strip()
            if not ITEM_ID.match(item_id):
                raise CaseError(
                    f"item id {item_id!r} must be snake_case, e.g. ready_statement"
                )
            if item_id in new:
                raise CaseError(f"duplicate checklist item {item_id}")
            question = str(raw.get("question", "")).strip()
            evidence = str(raw.get("evidence_needed", "")).strip()
            if not question:
                raise CaseError(f"{item_id}: question is empty")
            if not evidence:
                raise CaseError(
                    f"{item_id}: say what evidence would settle it (evidence_needed)"
                )
            old = self.data["checklist"].get(item_id, {})
            new[item_id] = {
                "question": question,
                "evidence_needed": evidence,
                "needs_signature_check": bool(raw.get("needs_signature_check")),
                "status": old.get("status", "open"),
                "facts": old.get("facts", []),
                "request": old.get("request"),
            }
        dropped = [
            k
            for k, v in self.data["checklist"].items()
            if k not in new and (v["facts"] or v["request"])
        ]
        if dropped:
            raise CaseError(
                f"keep the items that already have facts or requests: {', '.join(dropped)}"
            )
        return new

    def set_checklist(self, items: list) -> dict:
        """Replace the checklist. Items that already have facts or requests must be kept."""
        new = self.parse_checklist(items)
        checks = self.data.get("checklist_checks", [])
        first_draft = (
            set(checks[0]["draft"]) if checks and not checks[0]["passed"] else None
        )
        for item_id, entry in new.items():
            entry["added_after_check"] = (
                first_draft is not None and item_id not in first_draft
            )
        self.data["checklist"] = new
        self._save("checklist_set", "agent", {"items": list(new)})
        return new

    def record_checklist_check(self, items: list, result: dict) -> dict:
        """Store the outcome of the ground-truth checklist check for one draft."""
        record = {
            "draft": [str(i.get("id")) for i in items if isinstance(i, dict)],
            "passed": bool(result.get("passed")),
            "score": result.get("score"),
            "feedback": result.get("feedback", ""),
            "attempt": result.get("attempt"),
            "accepted": bool(result.get("accepted", result.get("passed"))),
            "at": now(),
        }
        self.data.setdefault("checklist_checks", []).append(record)
        self._save(
            "checklist_checked",
            "verification",
            {"passed": record["passed"], "accepted": record["accepted"]},
        )
        return record

    def record_memo_check(
        self, check: str, problems: list, skipped: bool = False
    ) -> dict:
        """Store a memo check outcome, distinguishing skipped checks from passes."""
        record = {
            "check": check,
            "passed": not problems,
            "status": "failed" if problems else "skipped" if skipped else "passed",
            "problems": problems,
            "at": now(),
        }
        self.data.setdefault("memo_checks", []).append(record)
        self._save(
            "memo_checked",
            "verification",
            {"check": check, "passed": not problems, "status": record["status"]},
        )
        return record

    def memo_refusals(self) -> int:
        return sum(1 for c in self.data.get("memo_checks", []) if not c["passed"])

    def mark_read(self, document_ids: list) -> None:
        """Remember which documents the agent has read (the escalation rule needs it)."""
        read = self.data.setdefault("read_ids", [])
        new = [d for d in document_ids if d not in read]
        if new:
            read += new
            self._save("documents_read", "agent", {"documents": new})

    def referenced_document_ids(self, additional_memo: dict | None = None) -> list[str]:
        """Collect every document ID retained in this run, including withdrawn evidence."""
        document_ids: set[str] = set()

        def add(value, label: str) -> None:
            if value is None:
                return
            if not isinstance(value, str) or not value.strip():
                raise CaseError(f"{label} contains an invalid document ID")
            document_ids.add(value.strip())

        def rows(name: str) -> list[dict]:
            value = self.data.get(name, [])
            if not isinstance(value, list) or any(not isinstance(row, dict) for row in value):
                raise CaseError(f"case record {name} is malformed; external processing is blocked")
            return value

        read_ids = self.data.get("read_ids", [])
        if not isinstance(read_ids, list):
            raise CaseError("case record read_ids is malformed; external processing is blocked")
        for value in read_ids:
            add(value, "read_ids")

        for name in ("facts", "rejected_facts", "flags"):
            for row in rows(name):
                add(row.get("document_id"), name)

        for row in rows("signature_checks"):
            add(row.get("document_id"), "signature_checks")
            reference = row.get("reference")
            if reference is not None:
                if not isinstance(reference, dict):
                    raise CaseError("signature reference is malformed; external processing is blocked")
                add(reference.get("document_id"), "signature_checks.reference")

        for row in rows("requests"):
            visible_ids = row.get("visible_ids", [])
            if not isinstance(visible_ids, list):
                raise CaseError("request visible_ids is malformed; external processing is blocked")
            for value in visible_ids:
                add(value, "requests.visible_ids")
            evidence = row.get("evidence_so_far", [])
            if not isinstance(evidence, list):
                raise CaseError("request evidence is malformed; external processing is blocked")
            for fact in evidence:
                if not isinstance(fact, dict):
                    raise CaseError("request evidence entry is malformed; external processing is blocked")
                add(fact.get("document_id"), "requests.evidence_so_far")

        def memo_ids(memo: dict | None) -> None:
            if memo is None:
                return
            if not isinstance(memo, dict):
                raise CaseError("memo record is malformed; external processing is blocked")
            findings = memo.get("findings", [])
            if not isinstance(findings, list):
                raise CaseError("memo findings are malformed; external processing is blocked")
            for finding in findings:
                if not isinstance(finding, dict):
                    raise CaseError("memo finding is malformed; external processing is blocked")
                for field in ("citations", "counterevidence"):
                    citations = finding.get(field, [])
                    if not isinstance(citations, list):
                        raise CaseError(f"memo {field} are malformed; external processing is blocked")
                    for citation in citations:
                        if not isinstance(citation, dict):
                            raise CaseError(f"memo {field} entry is malformed; external processing is blocked")
                        add(citation.get("document_id"), f"memo.{field}")
            quality = memo.get("quality_review")
            if quality is not None:
                if not isinstance(quality, dict):
                    raise CaseError("memo quality review is malformed; external processing is blocked")
                contradictions = quality.get("contradictions", [])
                if not isinstance(contradictions, list):
                    raise CaseError("memo contradictions are malformed; external processing is blocked")
                for contradiction in contradictions:
                    if not isinstance(contradiction, dict):
                        raise CaseError("memo contradiction is malformed; external processing is blocked")
                    citations = contradiction.get("citations", [])
                    if not isinstance(citations, list):
                        raise CaseError("memo contradiction citations are malformed; external processing is blocked")
                    for citation in citations:
                        if not isinstance(citation, dict):
                            raise CaseError("memo contradiction citation is malformed; external processing is blocked")
                        add(citation.get("document_id"), "memo.quality_review.contradictions")

        memo_ids(self.data.get("memo"))
        memo_ids(additional_memo)

        # The append-only case audit retains document references even after facts/read IDs
        # are withdrawn. Include them so later turns cannot replay previously disclosed text.
        for event in rows("audit"):
            detail = event.get("detail", {})
            if not isinstance(detail, dict):
                raise CaseError("case audit detail is malformed; external processing is blocked")
            add(detail.get("document_id"), "audit.detail")
            add(detail.get("reference_document_id"), "audit.detail")
            documents = detail.get("documents", [])
            if not isinstance(documents, list):
                raise CaseError("case audit document list is malformed; external processing is blocked")
            for value in documents:
                add(value, "audit.detail.documents")

        return sorted(document_ids)

    def progress(self) -> dict:
        """Where the checklist stands: proven, escalated and open items, and what to do next."""
        checklist = self.data["checklist"]
        by_status = {
            status: [k for k, v in checklist.items() if v["status"] == status]
            for status in ("proven", "escalated", "open")
        }
        done = len(by_status["proven"]) + len(by_status["escalated"])
        if by_status["open"]:
            next_step = (
                f"Open: {', '.join(by_status['open'])}. Get one fact for each open item "
                "before adding more to any item."
            )
        else:
            next_step = (
                "Every item is proven or escalated: file the memo now. Add another fact "
                f"only if one could be disputed (at most {MAX_FACTS_PER_ITEM} per item)."
            )
        return {
            "proven": len(by_status["proven"]),
            "escalated": len(by_status["escalated"]),
            "open": by_status["open"],
            "total": len(checklist),
            "summary": f"{done} of {len(checklist)} items proven or escalated. {next_step}",
        }

    def _next_fact_id(self) -> str:
        """Allocate a monotonic fact ID, including facts later withdrawn as privileged.

        The append-only audit log preserves historical fact_recorded events. Counting
        only currently active facts would reuse IDs after a privileged fact is withdrawn.
        """
        numbers = []
        for fact in self.data.get("facts", []):
            if isinstance(fact, dict):
                match = re.fullmatch(r"F(\d+)", str(fact.get("id", "")))
                if match:
                    numbers.append(int(match.group(1)))

        for event in self.data.get("audit", []):
            if not isinstance(event, dict) or event.get("action") != "fact_recorded":
                continue
            detail = event.get("detail")
            if not isinstance(detail, dict):
                continue
            match = re.fullmatch(r"F(\d+)", str(detail.get("fact", "")))
            if match:
                numbers.append(int(match.group(1)))

        return f"F{max(numbers, default=0) + 1}"

    def record_fact(
        self, item: str, document_id: str, page: int, quote: str, claim: str
    ) -> dict:
        """Mark evidence for a checklist item. Refused unless the quote is on that page.

        At most MAX_FACTS_PER_ITEM facts per item (FactLimitError). The returned fact
        carries `progress` (see progress()) so the model sees what is still open.
        """
        entry = self._item(item)
        if len(entry["facts"]) >= MAX_FACTS_PER_ITEM:
            raise FactLimitError(
                f"{item} already has {MAX_FACTS_PER_ITEM} facts, the most an item takes. "
                + self.progress()["summary"]
            )
        try:
            if isinstance(page, bool):
                raise CaseError("page must be a positive integer")
            assert_no_active_privilege_flags(self.root, [document_id])
            page = int(page)
            if page < 1:
                raise CaseError("page must be a positive integer")
            if not claim or not str(claim).strip():
                raise CaseError("claim must be non-empty")
            if self.flagged(document_id):
                raise CaseError(
                    f"{document_id} is flagged as confidential and can never be cited"
                )
            evidence_context = document_text.page_evidence(
                self.root, document_id, page
            )
            if evidence_context is None:
                raise CaseError(
                    f"{document_id} has not been analyzed yet; call analyze_document first"
                )
            document = evidence_context["document"]
            text = evidence_context["text"]
            if not document_text.quote_on_page(quote, text):
                raise CaseError(
                    f"quote not found on {document_id} page {page}; copy the exact words from the document"
                )
            second_reading = second_reader.check(
                self.root, document, document_id, page, quote
            )
            if second_reading == "row_swap_mismatch":
                raise CaseError(
                    f"layout-aware second reader detected a possible row-swap between label and figure on "
                    f"{document_id} page {page}; re-read the exact cropped row before recording this fact"
                )
            if second_reading == "mismatch":
                raise CaseError(
                    f"a figure in this quote was not found by an independent reading of "
                    f"{document_id} page {page}; do not use it until a person has checked the page"
                )
        except (CaseError, document_text.DocumentError, TypeError, ValueError) as error:
            self.data["rejected_facts"].append(
                {
                    "item": item,
                    "document_id": document_id,
                    "page": page,
                    "quote": quote,
                    "reason": str(error),
                    "at": now(),
                }
            )
            self._save(
                "fact_rejected",
                "agent",
                {"item": item, "document_id": document_id, "reason": str(error)},
            )
            raise CaseError(str(error)) from None
        fact = {
            "id": self._next_fact_id(),
            "item": item,
            "document_id": document_id,
            "source_filename": document["file"],
            "source_modality": document["modality"],
            "source_document_sha256": document["sha256"],
            "source_page_image_sha256": evidence_context["rendered_page_sha256"],
            "transcript_sha256": evidence_context["transcript_sha256"],
            "transcription_prompt_version": evidence_context["transcription_prompt_version"],
            "transcription_source": evidence_context["transcription_source"],
            "page": page,
            "quote": quote,
            "second_reading": second_reading,
            "claim": str(claim),
            "at": now(),
        }
        self.data["facts"].append(fact)
        entry["facts"].append(fact["id"])
        entry["status"] = "proven"
        self._save(
            "fact_recorded",
            "agent",
            {
                "fact": fact["id"],
                "item": item,
                "document_id": document_id,
                "source_document_sha256": fact["source_document_sha256"],
                "source_page_image_sha256": fact["source_page_image_sha256"],
                "transcript_sha256": fact["transcript_sha256"],
                "transcription_prompt_version": fact["transcription_prompt_version"],
                "transcription_source": fact["transcription_source"],
                "page": page,
            },
        )
        return dict(fact, progress=self.progress())

    def flag_privileged(
        self, document_id: str, reason: str, actor: str = "agent"
    ) -> dict:
        actor = str(actor or "").strip()
        if not actor:
            raise CaseError("flag actor/reviewer is required")
        # A missing or unsafe source must not prevent the privilege flag from
        # excluding the document and withdrawing its facts. In that case, local cleanup
        # remains failed/unverified and a human must resolve the source-path problem.
        try:
            document = document_text.get_document(self.root, document_id)
            local_purge = document_text.purge_local_document_caches(self.root, document)
            local_purge["status"] = "complete"
        except (OSError, document_text.DocumentError) as error:
            # A failed or unsafe local purge must not prevent exclusion or erase the recorded
            # provider upload reference needed for a separate retention workflow.
            try:
                known_provider_file_id = document_text.provider_file_id(
                    self.root, document_id
                )
            except (document_text.DocumentError, OSError):
                known_provider_file_id = None
            local_purge = {
                "status": "failed",
                "error_type": type(error).__name__,
                "provider_file_id_recorded": bool(known_provider_file_id),
                "provider_file_id": known_provider_file_id,
                "provider_deletion_attempted": False,
                "provider_retention_review_required": True,
            }

        if self.flagged(document_id):
            existing = next(
                f
                for f in reversed(self.data["flags"])
                if f.get("document_id") == document_id
                and f.get("kind") == "privileged"
                and f.get("review") != "rejected"
            )
            existing["local_cache_purge"] = local_purge
            existing["provider_file_id_recorded"] = bool(
                local_purge.get("provider_file_id_recorded")
                or existing.get("provider_file_id_recorded", False)
            )
            existing["provider_file_id"] = local_purge.get(
                "provider_file_id", existing.get("provider_file_id")
            )
            external_processing_may_have_occurred = bool(
                document_id in self.data.get("read_ids", [])
                or existing["provider_file_id_recorded"]
                or local_purge.get("transcription_cache_files_removed", 0)
            )
            # Require a human retention disposition even when this run has no
            # upload record: earlier runs or non-file model requests may exist.
            existing["provider_retention_review_required"] = True
            if existing.get("provider_retention_review") != "reviewed":
                existing["provider_retention_review"] = "pending"
            if existing.get("provider_deletion_status") != "deleted_from_files_api":
                existing["provider_deletion_status"] = "not_attempted_manual_review_required"
            self.data["read_ids"] = [
                read_id for read_id in self.data.get("read_ids", [])
                if read_id != document_id
            ]
            self._save(
                "privileged_cache_purge_reconciled",
                actor,
                {
                    "document_id": document_id,
                    "local_cache_purge_status": local_purge["status"],
                    "provider_retention_review": existing["provider_retention_review"],
                    "provider_deletion_status": existing["provider_deletion_status"],
                },
            )
            return existing

        was_read = document_id in self.data.get("read_ids", [])
        provider_file_id_recorded = bool(local_purge.get("provider_file_id_recorded"))
        external_processing_may_have_occurred = bool(
            was_read
            or provider_file_id_recorded
            or local_purge.get("transcription_cache_files_removed", 0)
        )
        flag = {
            "kind": "privileged",
            "document_id": document_id,
            "reason": str(reason),
            "review": "pending",
            "local_cache_purge": local_purge,
            "provider_file_id_recorded": provider_file_id_recorded,
            "provider_file_id": local_purge.get("provider_file_id"),
            "external_processing_may_have_occurred": external_processing_may_have_occurred,
            "provider_retention_review_required": True,
            "provider_retention_review": "pending",
            "provider_deletion_status": "not_attempted_manual_review_required",
            "at": now(),
        }
        self.data["flags"].append(flag)
        self.data["read_ids"] = [
            read_id for read_id in self.data.get("read_ids", [])
            if read_id != document_id
        ]
        withdrawn = [
            f["id"] for f in self.data["facts"] if f["document_id"] == document_id
        ]
        self.data["facts"] = [
            f for f in self.data["facts"] if f["document_id"] != document_id
        ]
        for entry in self.data["checklist"].values():
            entry["facts"] = [f for f in entry["facts"] if f not in withdrawn]
            if entry["status"] == "proven" and not entry["facts"]:
                entry["status"] = "open"
        self._save(
            "document_flagged",
            actor,
            {
                "document_id": document_id,
                "withdrawn_facts": withdrawn,
                "local_cache_purge": local_purge,
                "external_processing_may_have_occurred": external_processing_may_have_occurred,
                "provider_retention_review": flag["provider_retention_review"],
                "provider_deletion_status": flag["provider_deletion_status"],
            },
        )
        return flag

    def review_privileged(
        self, document_id: str, decision: str, notes: str, reviewer: str
    ) -> dict:
        """Human-review a privilege classification without silently restoring withdrawn facts."""
        document_id = str(document_id or "").strip()
        reviewer = str(reviewer or "").strip()
        if not document_id:
            raise CaseError("document ID is required")
        if not reviewer:
            raise CaseError("reviewer name or ID is required")
        if decision not in ("confirmed", "rejected"):
            raise CaseError("privilege decision must be confirmed or rejected")
        if decision == "rejected" and not str(notes or "").strip():
            raise CaseError("rejecting a privilege flag requires explanatory notes")

        flag = next(
            (
                entry
                for entry in reversed(self.data.get("flags", []))
                if entry.get("kind") == "privileged"
                and entry.get("document_id") == document_id
                and entry.get("review") == "pending"
            ),
            None,
        )
        if flag is None:
            raise CaseError(f"no pending privilege flag exists for {document_id}")

        flag["review"] = decision
        flag["reviewer"] = reviewer
        flag["review_notes"] = str(notes or "").strip()
        flag["reviewed_at"] = now()

        if decision == "rejected":
            # Facts withdrawn at flag time remain withdrawn. The document must be
            # analyzed again and new facts recorded from the source before reliance.
            self.data["read_ids"] = [
                read_id for read_id in self.data.get("read_ids", [])
                if read_id != document_id
            ]

        self._save(
            "privilege_flag_reviewed",
            reviewer,
            {
                "document_id": document_id,
                "decision": decision,
                "notes": str(notes or "").strip(),
                "requires_reanalysis": decision == "rejected",
            },
        )
        return {
            "document_id": document_id,
            "decision": decision,
            "reviewer": reviewer,
            "requires_reanalysis": decision == "rejected",
            "source_facts_restored": False,
            "provider_deletion_status": flag.get(
                "provider_deletion_status", "legacy_status_unknown_manual_review_required"
            ),
        }

    def record_provider_file_deletion(
        self,
        document_id: str,
        file_id: str,
        status: str,
        reviewer: str,
        error_type: str | None = None,
    ) -> dict:
        """Audit a deletion request/result for a recorded Meta Files API upload."""
        document_id = str(document_id or "").strip()
        file_id = str(file_id or "").strip()
        reviewer = str(reviewer or "").strip()
        if not document_id or not file_id:
            raise CaseError("document ID and provider file ID are required")
        if not reviewer:
            raise CaseError("reviewer name or ID is required")
        if status not in ("delete_requested", "deleted_from_files_api", "delete_failed"):
            raise CaseError("invalid provider file deletion status")

        flag = next(
            (
                entry
                for entry in reversed(self.data.get("flags", []))
                if entry.get("kind") == "privileged"
                and entry.get("document_id") == document_id
                and entry.get("review") != "rejected"
            ),
            None,
        )
        if flag is None:
            raise CaseError(f"no active privilege flag exists for {document_id}")
        known_id = flag.get("provider_file_id")
        if known_id and known_id != file_id:
            raise CaseError("provider file ID does not match the ID recorded for this document")
        if not flag.get("provider_file_id_recorded") and not known_id:
            raise CaseError("no provider Files API upload ID is recorded for this document")

        flag["provider_file_id"] = file_id
        flag["provider_file_id_recorded"] = True
        flag["provider_deletion_status"] = status
        deletion_record = {
            "file_id": file_id,
            "status": status,
            "reviewer": reviewer,
            "at": now(),
        }
        if error_type:
            deletion_record["error_type"] = str(error_type)
        flag["provider_file_deletion"] = deletion_record
        self._save(
            "provider_file_deletion_" + status,
            reviewer,
            {
                "document_id": document_id,
                "provider_file_id": file_id,
                "status": status,
                "error_type": error_type,
            },
        )
        return {
            "document_id": document_id,
            "provider_file_id": file_id,
            "provider_deletion_status": status,
            "reviewer": reviewer,
            "error_type": error_type,
        }

    def review_provider_retention(
        self, document_id: str, notes: str, reviewer: str
    ) -> dict:
        """Record human retention review after any known Files API upload was deleted."""
        document_id = str(document_id or "").strip()
        notes = str(notes or "").strip()
        reviewer = str(reviewer or "").strip()
        if not document_id:
            raise CaseError("document ID is required")
        if not reviewer:
            raise CaseError("reviewer name or ID is required")
        if not notes:
            raise CaseError("provider retention review requires explanatory notes")

        flag = next(
            (
                entry
                for entry in reversed(self.data.get("flags", []))
                if entry.get("kind") == "privileged"
                and entry.get("document_id") == document_id
                and entry.get("review") != "rejected"
            ),
            None,
        )
        if flag is None:
            raise CaseError(f"no active privilege flag exists for {document_id}")
        if not flag.get("provider_retention_review_required", False):
            raise CaseError(
                f"no prior external processing is recorded for {document_id}; "
                "do not record a provider-retention review without a basis"
            )
        if flag.get("provider_file_id_recorded") and (
            flag.get("provider_deletion_status") != "deleted_from_files_api"
        ):
            raise CaseError(
                f"a Meta Files API upload is recorded for {document_id}; delete it first "
                "with ./helper review RUN_ID --delete-provider-file DOC_ID --reviewer NAME. "
                "Deletion from Files API does not establish deletion of provider logs, "
                "inference records, backups, or other processed data."
            )

        flag["provider_retention_review"] = "reviewed"
        flag["provider_retention_reviewer"] = reviewer
        flag["provider_retention_notes"] = notes
        flag["provider_retention_reviewed_at"] = now()
        self._save(
            "provider_retention_reviewed",
            reviewer,
            {
                "document_id": document_id,
                "notes": notes,
                "provider_deletion_status": flag.get(
                    "provider_deletion_status", "not_attempted_manual_review_required"
                ),
                "remote_file_deleted_from_files_api": (
                    flag.get("provider_deletion_status") == "deleted_from_files_api"
                ),
                "complete_provider_erasure_proven": False,
            },
        )
        return {
            "document_id": document_id,
            "provider_retention_review": "reviewed",
            "reviewer": reviewer,
            "remote_file_deleted_from_files_api": (
                flag.get("provider_deletion_status") == "deleted_from_files_api"
            ),
            "complete_provider_erasure_proven": False,
            "provider_deletion_status": flag.get(
                "provider_deletion_status", "not_attempted_manual_review_required"
            ),
        }

    def add_signature_check(self, result: dict) -> dict:
        record = dict(result, at=now())
        # The model cannot self-certify the provenance of its own reference image.
        record["reference_review"] = {
            "decision": "pending",
            "reviewer": None,
            "notes": "Awaiting independent human review of reference provenance and signer attribution.",
        }
        self.data["signature_checks"].append(record)
        if result.get("verdict") in ("inconsistent", "unclear", "unsigned"):
            self.data["flags"].append(
                {
                    "kind": "signature",
                    "document_id": result.get("document_id"),
                    "reason": f"{result.get('verdict')}: {result.get('reason', '')}",
                    "review": "pending",
                    "at": now(),
                }
            )
        self._save(
            "signature_checked",
            "agent",
            {
                "document_id": result.get("document_id"),
                "verdict": result.get("verdict"),
                "reference_document_id": (result.get("reference") or {}).get("document_id"),
                "reference_page": (result.get("reference") or {}).get("page"),
            },
        )
        return record

    def review_signature_reference(
        self,
        reference_document_id: str,
        reference_page: int,
        signer: str,
        decision: str,
        notes: str,
        reviewer: str = "human",
    ) -> dict:
        """Record a human decision on the provenance and signer attribution of a reference page."""
        reference_document_id = str(reference_document_id or "").strip()
        signer_key = " ".join(str(signer or "").split()).casefold()
        reviewer = str(reviewer or "").strip()
        if not reviewer:
            raise CaseError("reviewer name or ID is required")
        if not reference_document_id:
            raise CaseError("reference document ID is required")
        if isinstance(reference_page, bool) or not isinstance(reference_page, int) or reference_page < 1:
            raise CaseError("reference page must be a positive integer")
        if not signer_key:
            raise CaseError("signer name is required")
        if decision not in ("confirmed", "rejected"):
            raise CaseError("decision must be confirmed or rejected")
        if decision == "rejected" and not str(notes or "").strip():
            raise CaseError("rejection requires notes explaining the provenance problem")

        matched = []
        for check in self.data.get("signature_checks", []):
            reference = check.get("reference") or {}
            check_signer = " ".join(str(check.get("signer") or "").split()).casefold()
            if (
                reference.get("document_id") == reference_document_id
                and reference.get("page") == reference_page
                and check_signer == signer_key
            ):
                check["reference_review"] = {
                    "decision": decision,
                    "reviewer": reviewer,
                    "notes": str(notes or "").strip(),
                    "at": now(),
                }
                matched.append(check)

        if not matched:
            raise CaseError(
                "no signature check matches this reference document, page, and signer"
            )

        self._save(
            "signature_reference_reviewed",
            reviewer,
            {
                "reference_document_id": reference_document_id,
                "reference_page": reference_page,
                "signer": str(signer).strip(),
                "decision": decision,
                "reviewer": reviewer,
                "checks_reviewed": len(matched),
            },
        )
        return {
            "reference_document_id": reference_document_id,
            "reference_page": reference_page,
            "signer": str(signer).strip(),
            "decision": decision,
            "reviewer": reviewer,
            "checks_reviewed": len(matched),
        }

    def open_request(
        self,
        item: str,
        need: str,
        rule: str,
        visible_ids: list,
        evidence_so_far: list | None = None,
    ) -> dict:
        entry = self._item(item)
        if not need or not str(need).strip():
            raise CaseError("need must say exactly what evidence is missing")
        request = {
            "id": f"R{len(self.data['requests']) + 1}",
            "item": item,
            "rule": rule,
            "need": str(need),
            "visible_ids": list(visible_ids),
            "evidence_so_far": evidence_so_far or list(self.data["facts"]),
            "status": "open",
            "response": None,
            "at": now(),
        }
        self.data["requests"].append(request)
        entry["request"] = request["id"]
        if entry["status"] == "open":
            entry["status"] = "escalated"
        self._save(
            "request_opened",
            "agent",
            {"request": request["id"], "item": item, "rule": rule},
        )
        return request

    def open_requests(self) -> list:
        return [r for r in self.data["requests"] if r["status"] == "open"]

    def file_memo(self, memo: dict, status: str) -> dict:
        """File the memo. Refused if a finding cites more than MAX_CITATIONS_PER_FINDING facts."""
        for finding in memo.get("findings") or []:
            citations = finding.get("citations") if isinstance(finding, dict) else None
            if (
                isinstance(citations, list)
                and len(citations) > MAX_CITATIONS_PER_FINDING
            ):
                raise CaseError(
                    f"the finding for {finding.get('item')} cites {len(citations)} facts; "
                    f"cite its {MAX_CITATIONS_PER_FINDING} strongest at most"
                )
        record = dict(
            memo,
            status=status,
            filed=now(),
            review=None,
            preparation_review=None,
        )
        self.data["memo"] = record
        self._save("memo_filed", "agent", {"status": status})
        return record

    # ---- people ----
    def answer_request(
        self, request_id: str, response: str, reviewer: str = "human"
    ) -> dict:
        reviewer = str(reviewer or "").strip()
        if not reviewer:
            raise CaseError("reviewer identity is required")
        for request in self.data["requests"]:
            if request["id"] == request_id:
                request["status"] = "answered"
                request["response"] = response
                request["answered"] = now()
                request["answered_by"] = reviewer
                self._save("request_answered", reviewer, {"request": request_id})
                return request
        raise CaseError(f"no request {request_id}")

    def acknowledge_memo_preparation(
        self, notes: str, preparer: str
    ) -> dict:
        """Record the accountable human preparer before a different reviewer approves."""
        memo = self.data.get("memo")
        if not memo:
            raise CaseError("no memo has been filed")
        if memo.get("status") != "awaiting_signoff":
            raise CaseError(
                "only a verified memo awaiting attorney sign-off can be accepted for preparation"
            )
        preparer = str(preparer or "").strip()
        notes = str(notes or "").strip()
        if not preparer:
            raise CaseError("authenticated memo preparer identity is required")
        if not notes:
            raise CaseError(
                "memo preparation acceptance requires notes confirming independent review "
                "of the complete draft and its cited evidence"
            )
        if memo.get("preparation_review") is not None:
            raise CaseError(
                "memo preparation has already been accepted; do not replace its accountable preparer"
            )
        record = {
            "preparer": preparer,
            "notes": notes,
            "at": now(),
        }
        memo["preparation_review"] = record
        self._save(
            "memo_preparation_acknowledged",
            preparer,
            {"memo_filed_at": memo.get("filed"), "notes": notes},
        )
        return {"status": "preparation_accepted", "preparation_review": record}

    def review_memo(
        self, approve: bool, notes: str = "", reviewer: str = "human"
    ) -> dict:
        if type(approve) is not bool:
            raise CaseError("memo review decision must be a boolean")
        memo = self.data.get("memo")
        if not memo:
            raise CaseError("no memo has been filed")
        reviewer = str(reviewer or "").strip()
        if not reviewer:
            raise CaseError("reviewer name or ID is required")

        if approve:
            if memo.get("status") != "awaiting_signoff":
                raise CaseError(
                    "only a verified memo awaiting sign-off may be approved"
                )
            preparation = memo.get("preparation_review")
            if not isinstance(preparation, dict):
                raise CaseError(
                    "memo approval requires a separate preparer acceptance first; "
                    "use ./helper review RUN_ID --accept-preparation --notes \"reviewed draft and evidence\""
                )
            preparer = str(preparation.get("preparer") or "").strip()
            if not preparer:
                raise CaseError("memo preparation record has no accountable principal")
            if preparer == reviewer:
                raise CaseError(
                    "maker-checker violation: the memo preparer cannot approve the same memo"
                )

        active_privilege_flags = [
            flag
            for flag in self.data.get("flags", [])
            if flag.get("kind") == "privileged" and flag.get("review") != "rejected"
        ]
        pending_privilege_flags = [
            flag.get("document_id")
            for flag in active_privilege_flags
            if flag.get("review") == "pending"
        ]
        incomplete_local_purges = [
            flag.get("document_id")
            for flag in active_privilege_flags
            if (flag.get("local_cache_purge") or {}).get("status") != "complete"
        ]
        if approve and pending_privilege_flags:
            raise CaseError(
                "memo cannot be approved while privilege flags remain unreviewed: "
                + ", ".join(sorted(set(pending_privilege_flags)))
                + "; review each flag explicitly with ./helper review RUN_ID "
                "--confirm-privileged DOC_ID or --reject-privileged DOC_ID"
            )
        if approve and incomplete_local_purges:
            raise CaseError(
                "memo cannot be approved because local cache cleanup is incomplete for: "
                + ", ".join(sorted(set(incomplete_local_purges)))
                + "; resolve local file permissions and retry with ./helper review RUN_ID "
                "--retry-privileged-cleanup DOC_ID --reviewer NAME"
            )
        pending_provider_reviews = [
            flag.get("document_id")
            for flag in active_privilege_flags
            if flag.get("provider_retention_review_required")
            and flag.get("provider_retention_review") != "reviewed"
        ]
        pending_provider_deletions = [
            flag.get("document_id")
            for flag in active_privilege_flags
            if flag.get("provider_file_id_recorded")
            and flag.get("provider_deletion_status") != "deleted_from_files_api"
        ]
        if approve and pending_provider_deletions:
            raise CaseError(
                "memo cannot be approved until known Meta Files API uploads are deleted for: "
                + ", ".join(sorted(set(pending_provider_deletions)))
                + "; use ./helper review RUN_ID --delete-provider-file DOC_ID "
                "--reviewer NAME, then complete provider retention review. This only "
                "confirms deletion from the Files API, not complete provider erasure."
            )
        if approve and pending_provider_reviews:
            raise CaseError(
                "memo cannot be approved until provider-side retention is manually reviewed for: "
                + ", ".join(sorted(set(pending_provider_reviews)))
                + "; use ./helper review RUN_ID --review-provider-retention DOC_ID "
                "--reviewer NAME --notes \"retention disposition\". This records a review, "
                "not remote deletion."
            )

        memo["review"] = {
            "decision": "approved" if approve else "rejected",
            "notes": notes,
            "reviewer": reviewer,
            "at": now(),
        }
        memo["status"] = "approved" if approve else "rejected"
        self._save(
            "memo_reviewed",
            reviewer,
            {"decision": memo["status"], "reviewer": reviewer, "notes": notes},
        )
        return memo

    # ---- reads ----
    def summary(self) -> dict:
        return {
            "checklist": {
                k: {
                    "status": v["status"],
                    "facts": len(v["facts"]),
                    "request": v["request"],
                }
                for k, v in self.data["checklist"].items()
            },
            "facts": len(self.data["facts"]),
            "flags": [
                {"kind": f["kind"], "document_id": f["document_id"]}
                for f in self.data["flags"]
            ],
            "open_requests": [r["id"] for r in self.open_requests()],
            "memo": (self.data["memo"] or {}).get("status"),
        }
