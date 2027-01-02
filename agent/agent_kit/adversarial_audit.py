"""Independent Adversarial 'Alternative Narrative' Audit & Integrity Cap.

Prevents overconfident adverse conclusions by running an independent deterministic
(and optionally model-assisted) audit pass over recorded facts, checklist items,
unread documents, signature flags, and rejected Second-Reader claims.

Integrity Cap Rule:
  Whenever any unresolved contradiction, unverified signature authenticity caution,
  or layout-aware row-swap rejection remains open, the case Integrity Score is hard-capped
  at 49/100 (INTEGRITY_CAP_UNRESOLVED) so an unverified dossier can never appear 'passing'.
"""

from __future__ import annotations

from typing import Any

INTEGRITY_CAP_UNRESOLVED = 49


def run_adversarial_audit(
    case_data: dict[str, Any],
    *,
    available_document_ids: list[str] | None = None,
    row_swap_blocks: int = 0,
) -> dict[str, Any]:
    """Audit a case record for alternative narratives, missing tool coverage, and open risks."""
    checklist = case_data.get("checklist") or {}
    facts = [f for f in (case_data.get("facts") or []) if isinstance(f, dict)]
    rejected = [r for r in (case_data.get("rejected_facts") or []) if isinstance(r, dict)]
    flags = [f for f in (case_data.get("flags") or []) if isinstance(f, dict)]
    read_ids = set(case_data.get("read_ids") or [])

    privileged_ids = {
        str(f.get("document_id"))
        for f in flags
        if f.get("kind") == "privileged" and f.get("review") != "rejected" and f.get("document_id")
    }

    alternative_narratives: list[dict[str, Any]] = []
    coverage_gaps: list[str] = []
    unresolved_blockers: list[str] = []

    # 1. Check unread non-privileged documents (missing tool coverage)
    if available_document_ids:
        unread = sorted(set(available_document_ids) - read_ids - privileged_ids)
        if unread:
            coverage_gaps.append(
                f"{len(unread)} non-privileged document(s) were never read: {', '.join(unread)}"
            )

    # 2. Challenge checklist items that are 'proven' with single-source facts or pending signature checks
    for item_id, entry in sorted(checklist.items()):
        if not isinstance(entry, dict):
            continue
        status = str(entry.get("status", "open"))
        if status == "proven" and entry.get("needs_signature_check") is True:
            msg = f"Checklist item {item_id} marked proven while signature authenticity check is unresolved."
            unresolved_blockers.append(msg)
            alternative_narratives.append({
                "item_id": item_id,
                "challenge": "Disputed or unverified signature could reflect unauthorized execution or altered copy.",
                "severity": "high",
            })
        elif status == "proven" and len(entry.get("facts") or []) == 1:
            alternative_narratives.append({
                "item_id": item_id,
                "challenge": (
                    "Conclusion rests on a single corroborating fact; verify whether a subsequent "
                    "addendum, credit memo, or email modifies this term."
                ),
                "severity": "medium",
            })
        elif status == "escalated":
            unresolved_blockers.append(f"Checklist item {item_id} remains escalated pending human resolution.")

    # 3. Check for unresolved row-swap rejections or unreviewed rejected facts
    if row_swap_blocks > 0:
        unresolved_blockers.append(
            f"{row_swap_blocks} layout-aware row-swap mismatch(es) detected by Second Reader."
        )
    if rejected:
        coverage_gaps.append(
            f"{len(rejected)} candidate fact(s) were rejected by verification gates; confirm replacement citations."
        )

    # 4. Verify zero privileged document leakage into recorded facts
    leaked_facts = [
        f.get("id", "unknown")
        for f in facts
        if f.get("document_id") in privileged_ids
    ]
    if leaked_facts:
        unresolved_blockers.append(
            f"Privileged document referenced in recorded fact(s): {', '.join(map(str, leaked_facts))}"
        )

    # Compute deterministic Integrity Score with hard 49/100 cap
    raw_score = 100
    raw_score -= min(25, len(coverage_gaps) * 8)
    raw_score -= min(30, len(unresolved_blockers) * 15)
    raw_score = max(0, raw_score)

    capped = bool(unresolved_blockers)
    integrity_score = min(raw_score, INTEGRITY_CAP_UNRESOLVED) if capped else raw_score

    return {
        "integrity_score": integrity_score,
        "integrity_cap_applied": capped,
        "integrity_cap_limit": INTEGRITY_CAP_UNRESOLVED,
        "unresolved_blockers": unresolved_blockers,
        "coverage_gaps": coverage_gaps,
        "alternative_narratives": alternative_narratives,
        "privileged_documents_withheld": sorted(privileged_ids),
    }
