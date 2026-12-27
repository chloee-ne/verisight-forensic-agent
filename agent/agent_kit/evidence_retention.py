"""Read-only inventory of local evidence artifacts and recorded retention actions.

This module never restores files, reads transcript contents, contacts a model provider,
or contacts a remote audit backend. It reports what is locally visible and what the
existing case record says about intentional privilege cleanup.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from . import document_text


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


def _safe_document_id(value: Any) -> bool:
    return (
        isinstance(value, str)
        and bool(value)
        and Path(value).name == value
        and value not in {".", ".."}
    )


def _case_document_ids(case_data: dict) -> list[str]:
    found: set[str] = set()
    for collection_name in ("facts", "flags"):
        collection = case_data.get(collection_name, [])
        if not isinstance(collection, list):
            continue
        for row in collection:
            if isinstance(row, dict):
                document_id = row.get("document_id")
                if _safe_document_id(document_id):
                    found.add(document_id)
    read_ids = case_data.get("read_ids", [])
    if isinstance(read_ids, list):
        found.update(value for value in read_ids if _safe_document_id(value))
    return sorted(found)


def _source_for(root: Path, document_id: str) -> tuple[Path | None, str, str | None]:
    inbox = root / "workspace" / "inbox"
    if _path_has_symlink_component(root, inbox):
        return None, "unsafe_inbox_directory", None
    if not inbox.is_dir():
        return None, "missing", None
    matches = [
        inbox / f"{document_id}{suffix}"
        for suffix in document_text.DOCUMENT_TYPES
        if (inbox / f"{document_id}{suffix}").exists()
        or (inbox / f"{document_id}{suffix}").is_symlink()
    ]
    if not matches:
        return None, "missing", None
    if len(matches) != 1:
        return None, "ambiguous_multiple_source_files", None
    path = matches[0]
    if path.is_symlink():
        return None, "unsafe_symlink", None
    if not path.is_file():
        return None, "not_a_regular_file", None
    try:
        return path, "present", document_text._sha256_file(path)
    except OSError:
        return None, "unreadable", None


def _purge_count(purge: dict, field: str) -> int:
    value = purge.get(field, 0)
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0


def build_retention_report(
    root: Path,
    case_data: dict,
    document_id: str | None = None,
    audit_integrity: str = "not_checked",
    audit_hmac_authenticated: bool = False,
    remote_audit_configured: bool = False,
) -> dict[str, Any]:
    """Inventory artifacts without mutating data or attempting any recovery."""
    if not isinstance(case_data, dict):
        raise ValueError("case record must be an object")
    if document_id is not None and not _safe_document_id(document_id):
        raise ValueError("document ID is invalid")

    document_ids = _case_document_ids(case_data)
    if document_id is not None:
        document_ids = [document_id]

    facts = case_data.get("facts", [])
    flags = case_data.get("flags", [])
    if not isinstance(facts, list):
        facts = []
    if not isinstance(flags, list):
        flags = []

    documents: list[dict[str, Any]] = []
    any_blocked = False
    any_review_required = False
    any_recorded_purge = False

    for current_id in document_ids:
        document_facts = [
            fact for fact in facts
            if isinstance(fact, dict) and fact.get("document_id") == current_id
        ]
        document_flags = [
            flag for flag in flags
            if isinstance(flag, dict)
            and flag.get("kind") == "privileged"
            and flag.get("document_id") == current_id
        ]
        active_flags = [flag for flag in document_flags if flag.get("review") != "rejected"]
        active_flag = active_flags[-1] if active_flags else None
        latest_flag = document_flags[-1] if document_flags else None
        flagged = active_flag is not None
        any_blocked = any_blocked or flagged

        retention_flag = active_flag or latest_flag
        purge = retention_flag.get("local_cache_purge", {}) if retention_flag else {}
        if not isinstance(purge, dict):
            purge = {}
        purge_status = purge.get("status", "not_recorded")
        purge_attributable = audit_integrity == "verified"
        transcript_removed = _purge_count(purge, "transcription_cache_files_removed")
        analysis_removed = _purge_count(purge, "analysis_cache_files_removed")
        rendered_removed = _purge_count(purge, "rendered_page_files_removed")
        analysis_purge_verified = bool(
            analysis_removed > 0
            and purge_status == "complete"
            and purge_attributable
        )
        if analysis_purge_verified:
            any_recorded_purge = True

        source_path, source_status, current_sha = _source_for(root, current_id)
        modality = (
            document_text.DOCUMENT_TYPES.get(source_path.suffix.lower())
            if source_path is not None else None
        )

        if source_path is None:
            transcript_status = "source_unavailable"
            rendered_status = "source_unavailable"
        else:
            text_dir = root / "workspace" / "cache" / "text"
            unsafe_text_dir = _path_has_symlink_component(root, text_dir)
            transcript_files = (
                list(text_dir.glob(f"v*-{current_sha}.json"))
                if not unsafe_text_dir else []
            )
            if unsafe_text_dir or any(path.is_symlink() for path in transcript_files):
                transcript_status = "unsafe_symlink"
            elif any(path.is_file() for path in transcript_files):
                transcript_status = "present_unverified"
            elif transcript_removed > 0 and purge_status == "complete" and purge_attributable:
                transcript_status = "purged_by_recorded_privilege_action"
                any_recorded_purge = True
            else:
                transcript_status = "missing_unattributed"

            if modality != "pdf":
                rendered_status = "not_applicable"
            else:
                pages_dir = root / "workspace" / "inbox" / "pages"
                manifest_path = pages_dir / f"{current_id}.render.json"
                unsafe_pages_dir = _path_has_symlink_component(root, pages_dir)
                page_images = (
                    list(pages_dir.glob(f"{current_id}-p*.png"))
                    if not unsafe_pages_dir else []
                )
                if (
                    unsafe_pages_dir
                    or manifest_path.is_symlink()
                    or any(path.is_symlink() for path in page_images)
                ):
                    rendered_status = "present_unverified"
                elif document_text._verified_render_manifest(source_path) is not None:
                    rendered_status = "verified_manifest_and_pages"
                elif (
                    manifest_path.exists() or manifest_path.is_symlink() or page_images
                ):
                    rendered_status = "present_unverified"
                elif rendered_removed > 0 and purge_status == "complete" and purge_attributable:
                    rendered_status = "purged_by_recorded_privilege_action"
                    any_recorded_purge = True
                else:
                    rendered_status = "missing_unattributed"

        bound_hashes = [
            fact.get("source_document_sha256")
            for fact in document_facts
            if isinstance(fact.get("source_document_sha256"), str)
        ]
        if not document_facts:
            fact_binding = "no_current_facts"
        elif not bound_hashes:
            fact_binding = "legacy_unbound"
        elif source_path is None:
            fact_binding = "current_source_unavailable"
        elif len(bound_hashes) != len(document_facts):
            fact_binding = "mixed_bound_and_unbound"
        elif all(value == current_sha for value in bound_hashes):
            fact_binding = "current_source_matches_recorded_fact_hashes"
        else:
            fact_binding = "current_source_differs_from_recorded_fact_hashes"

        provider_file_recorded = bool(
            retention_flag and retention_flag.get("provider_file_id_recorded")
        )
        provider_deletion_status = (
            retention_flag.get("provider_deletion_status", "not_recorded")
            if retention_flag else "not_recorded"
        )
        provider_retention_review = (
            retention_flag.get("provider_retention_review", "not_recorded")
            if retention_flag else "not_recorded"
        )
        external_processing_may_have_occurred = (
            retention_flag.get("external_processing_may_have_occurred")
            if retention_flag
            and isinstance(retention_flag.get("external_processing_may_have_occurred"), bool)
            else None
        )

        guidance: list[str] = []
        if audit_integrity != "verified":
            guidance.append(
                "The case audit is not verified. Purge and retention metadata are treated as "
                "untrusted, and missing artifacts are not attributed to a recorded cleanup."
            )
        if fact_binding == "legacy_unbound":
            guidance.append(
                "Current facts do not bind to a source-file version. Do not assume the "
                "current inbox file is the exact historical version used for those facts."
            )
        elif fact_binding == "current_source_differs_from_recorded_fact_hashes":
            guidance.append(
                "The current inbox source differs from one or more recorded fact source hashes; "
                "reconcile the version mismatch before relying on those facts."
            )
        if flagged:
            guidance.append(
                "Recovery and re-analysis are blocked while a privilege flag remains active; "
                "complete the required human review first."
            )
            if purge_status == "not_recorded":
                guidance.append(
                    "No local cache purge is recorded for this privilege flag. Do not assume "
                    "that transcript, analysis, or rendered-page derivatives were removed."
                )
            if rendered_status == "present_unverified":
                guidance.append(
                    "Rendered page assets remain present but are unverified. Do not open, use, "
                    "regenerate, or reprocess them while the privilege flag is active; resolve "
                    "the privilege and cleanup review through the authorized human workflow."
                )
            if not provider_file_recorded:
                guidance.append(
                    "No exact provider Files API upload ID is recorded for this run's flag. "
                    "This does not establish that the document was never processed in an older "
                    "run or through a non-file model request; a human provider-retention review "
                    "must investigate those possibilities."
                )
            if external_processing_may_have_occurred is None:
                guidance.append(
                    "Whether external processing occurred is unknown from this flag's record. "
                    "Absence of a recorded file ID or read marker is not proof that no disclosure occurred."
                )
            if analysis_removed == 0:
                guidance.append(
                    "The shared analysis-cache directory was not inspected by this report; "
                    "its current contents and document-level presence are unknown."
                )
        if source_status != "present":
            guidance.append(
                "The original source is not safely available in the inbox. Restore it only "
                "from an authorized records system; a hash cannot reconstruct file bytes."
            )
        if transcript_status in {
            "missing_unattributed", "purged_by_recorded_privilege_action", "unsafe_symlink"
        }:
            guidance.append(
                "A transcript is not safely available for the current source version. "
                "Re-analysis requires separate external-processing authorization; this "
                "report does not call an API or recreate a transcript."
            )
        if rendered_status in {
            "missing_unattributed", "purged_by_recorded_privilege_action", "present_unverified"
        } and modality == "pdf":
            if flagged:
                guidance.append("Do not regenerate page images while the privilege flag is active.")
            elif source_path is not None and shutil.which("pdftoppm"):
                guidance.append(
                    "A reviewer may choose an offline re-render with Poppler; no page images "
                    "were generated by this report."
                )
            elif source_path is not None:
                guidance.append(
                    "Offline re-render may be possible after installing Poppler; no installation "
                    "or rendering was attempted."
                )
        if analysis_removed:
            verification_label = (
                "verified local audit" if purge_attributable
                else "unverified case record"
            )
            guidance.append(
                f"The {verification_label} records that {analysis_removed} file(s) were removed "
                "from the shared analysis-cache directory during this privilege cleanup. "
                "This count is not attributable to this document alone. Analysis is not "
                "reconstructed by this report; any re-analysis needs separate authorization."
            )
        if provider_file_recorded and provider_deletion_status != "deleted_from_files_api":
            guidance.append(
                "A provider Files API upload is recorded but its deletion is not confirmed; "
                "complete the separate human/provider retention workflow."
            )
        if provider_retention_review == "pending":
            guidance.append("Provider-side retention review remains pending.")
        if not guidance:
            guidance.append("No recovery action is currently indicated by this local inventory.")

        provider_review_required = bool(
            retention_flag and retention_flag.get("provider_retention_review_required")
        )
        provider_pending = (
            provider_file_recorded and provider_deletion_status != "deleted_from_files_api"
        ) or (
            provider_review_required and provider_retention_review != "reviewed"
        ) or provider_retention_review == "pending"
        unexplained_local_gap = (
            source_status != "present"
            or transcript_status in {"missing_unattributed", "unsafe_symlink"}
            or rendered_status in {"missing_unattributed", "present_unverified"}
            or fact_binding in {
                "legacy_unbound",
                "mixed_bound_and_unbound",
                "current_source_differs_from_recorded_fact_hashes",
            }
            or purge_status == "failed"
        )
        any_review_required = (
            any_review_required
            or unexplained_local_gap
            or provider_pending
            or audit_integrity != "verified"
        )

        documents.append({
            "document_id": current_id,
            "source": {"status": source_status, "modality": modality},
            "facts": {
                "count": len(document_facts),
                "source_binding": fact_binding,
            },
            "transcript_cache": {"status": transcript_status},
            "rendered_pages": {"status": rendered_status},
            "analysis_cache": {
                "status": (
                    "global_purge_recorded"
                    if analysis_purge_verified
                    else (
                        "global_purge_reported_unverified"
                        if analysis_removed > 0 and purge_status == "complete"
                        else "not_individually_inspected"
                    )
                ),
                "scope": "shared_analysis_cache_directory",
                "purge_trigger_document_id": (
                    current_id if analysis_purge_verified else None
                ),
                "attributed_to_this_document": False,
                "removed_files_recorded": analysis_removed,
            },
            "privilege": {
                "status": "active" if flagged else (
                    "rejected" if latest_flag else "not_flagged"
                ),
                "review": (
                    retention_flag.get("review", "not_recorded")
                    if retention_flag else "not_recorded"
                ),
            },
            "local_purge": {
                "status": purge_status,
                "transcription_cache_files_removed": transcript_removed,
                "analysis_cache_files_removed": analysis_removed,
                "rendered_page_files_removed": rendered_removed,
            },
            "provider_retention": {
                "assessment_scope": "selected_run_record_only",
                "external_processing_may_have_occurred": external_processing_may_have_occurred,
                "file_id_recorded": provider_file_recorded,
                "deletion_status": provider_deletion_status,
                "retention_review": provider_retention_review,
            },
            "recovery_guidance": guidance,
        })

    if not documents:
        overall = "no_documents"
    elif any_blocked:
        overall = "blocked_by_privilege_review"
    elif any_review_required:
        overall = "review_required"
    elif any_recorded_purge:
        overall = "recorded_purge"
    else:
        overall = "available"

    audit_warnings: list[str] = []
    if audit_integrity == "verified" and not audit_hmac_authenticated:
        audit_warnings.append(
            "The local SHA-256 audit chain and case snapshot are consistent, but HMAC "
            "authentication is not configured. A party able to rewrite both local files "
            "could recompute the chain; this is not independent tamper authentication."
        )
    if audit_integrity != "verified":
        audit_warnings.append(
            "The local audit chain is not verified; recorded purge and retention actions "
            "must not be treated as authenticated."
        )
    if remote_audit_configured:
        audit_warnings.append(
            "Remote audit is configured but was not contacted by this read-only report; "
            "remote WORM/Object Lock status is unknown."
        )
    return {
        "run_id": case_data.get("run_id"),
        "case_audit_integrity": audit_integrity,
        "audit_verification": {
            "scope": "local_chain_only",
            "local_chain_status": audit_integrity,
            "hmac_authentication_status": (
                "verified"
                if audit_integrity == "verified" and audit_hmac_authenticated
                else "not_configured" if audit_integrity == "verified"
                else "not_verified"
            ),
            "remote_anchor_status": "not_checked",
            "remote_audit_configured": bool(remote_audit_configured),
        },
        "audit_warnings": audit_warnings,
        "status": overall,
        "document_count": len(documents),
        "documents": documents,
        "read_only": True,
        "remote_checks_performed": False,
        "recovery_performed": False,
        "scope": (
            "Local artifact inventory and recorded retention metadata only. Audit verification "
            "covers the local hash chain and case snapshot; HMAC assurance is reported separately. "
            "Remote audit backends are not contacted. Transcript contents and analysis-cache "
            "contents are not read. Purge attribution is limited to this run's local audit. "
            "Transcript lookup is limited to the current source hash. This report does not restore "
            "files, render pages, call a model provider, contact a remote audit service, or prove "
            "provider-side erasure."
        ),
    }
