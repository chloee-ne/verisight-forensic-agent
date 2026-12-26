"""flag_privileged (verification on): flag a confidential lawyer-client document.

It is excluded from future analysis and citations, its facts are withdrawn, and local
derived caches are purged. This does not delete the original inbox file, provider-side
uploads, or prior run/audit conversation excerpts. A human must review the privilege flag.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from . import Context

DEFINITION = {
    "type": "function",
    "name": "flag_privileged",
    "description": "Flag a confidential or privileged document. Withdraw its recorded facts and purge local "
    "derived caches. This does not delete the original source, provider-side uploads, or prior "
    "run/audit excerpts. A human must explicitly review the flag before memo approval.",
    "parameters": {
        "type": "object",
        "additionalProperties": False,
        "properties": {"document_id": {"type": "string"}, "reason": {"type": "string"}},
        "required": ["document_id", "reason"],
    },
}


def run(ctx: Context, args: dict) -> dict:
    flag = ctx.case.flag_privileged(
        str(args.get("document_id", "")), str(args.get("reason", ""))
    )
    purge = flag.get("local_cache_purge") or {}
    purge_complete = purge.get("status") == "complete"
    warning = (
        "Local derived text, analysis, and render caches were purged. This action does not "
        "delete provider-side uploads, the original inbox source, or previously saved "
        "run/audit conversation excerpts. Manual retention review is required."
        if purge_complete
        else "The document was excluded, but the local cache purge did not complete. "
        "Do not rely on this as complete local cleanup; an operator must investigate and "
        "securely remove remaining local derivatives. Provider-side uploads and prior "
        "run/audit conversation excerpts are not deleted by this action."
    )
    return {
        "flagged": flag,
        "local_derived_caches_purged": purge_complete,
        "provider_side_deletion_attempted": False,
        "manual_retention_review_required": True,
        "warning": warning,
    }
