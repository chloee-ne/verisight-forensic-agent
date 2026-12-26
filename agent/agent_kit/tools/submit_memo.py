"""submit_memo: file the case memo.

Verification off: the memo is filed unverified and the run ends (answered).
Verification on: the memo rules (verification/verify_memo.py) run first, then the claims
check (verification/verify_claims.py). A memo that fails is refused with the problems; after
MAX_REFUSALS refused memos the run escalates to a person. A memo that passes both waits
for attorney sign-off (awaiting_signoff).
"""

from __future__ import annotations

import importlib
import re
from typing import TYPE_CHECKING

from .. import settings
from .request_evidence import escalate

if TYPE_CHECKING:
    from . import Context

MAX_REFUSALS = 3


def _escalation_item(checklist: dict, problems: list[str]) -> str | None:
    """Identify one checklist item clearly implicated by all memo errors.

    Escalate only when the complete set of problems identifies exactly one
    checklist item. Never ignore other implicated items or guess from the
    number of items that remain open.
    """
    implicated = set()

    for problem in problems:
        for item in checklist:
            if re.search(
                rf"(?<![A-Za-z0-9_]){re.escape(item)}(?![A-Za-z0-9_])",
                problem,
            ):
                implicated.add(item)

    return next(iter(implicated)) if len(implicated) == 1 else None


ITEM = {
    "type": "string",
    "description": "id of an item in your checklist (set_checklist)",
}
CITATION = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "document_id": {"type": "string"},
        "page": {"type": "integer"},
        "quote": {"type": "string"},
    },
    "required": ["document_id", "page", "quote"],
}
FINDING = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "item": ITEM,
        "status": {"type": "string", "enum": ["proven", "not_proven", "escalated"]},
        "summary": {"type": "string"},
        "signer": {
            "type": "string",
            "description": "Required when this finding's checklist item needs signature screening. Use the exact name attributed to the signature and supplied to check_signatures.",
        },
        "citations": {"type": "array", "items": CITATION, "maxItems": 3},
    },
    "required": ["item", "status", "summary", "citations"],
}

DEFINITION = {
    "type": "function",
    "name": "submit_memo",
    "description": "File the case memo: the answer to the question in 2-3 sentences, one finding per checklist item "
    "in one sentence citing its 1-3 strongest recorded facts, and the remaining gaps as a short list. "
    "For signature-dependent findings, include the attributed signer name using the same name supplied to check_signatures.",
    "parameters": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "conclusion": {"type": "string"},
            "findings": {"type": "array", "items": FINDING},
            "gaps": {"type": "string"},
        },
        "required": ["conclusion", "findings", "gaps"],
    },
}


def run(ctx: Context, args: dict) -> dict:
    if ctx.verification:
        settings.require_external_data_processing_authorized(
            ctx.root, purpose="verification"
        )
    memo = {
        "conclusion": str(args.get("conclusion", "")),
        "findings": args.get("findings") or [],
        "gaps": str(args.get("gaps", "")),
    }
    if not ctx.verification:
        ctx.case.file_memo(memo, "unverified")
        return {"filed": True, "memo": "unverified", "status": "answered"}
    from verification import verify_claims

    verify_memo = importlib.import_module(
        "verification.verify_memo"
    )  # yours, built in Session 2
    check, result = "memo", verify_memo.run_verification(ctx, memo)
    if result.get("passed"):
        ctx.case.record_memo_check("memo", [])
        check, result = "claims", verify_claims.run_verification(ctx, memo)
    problems = (
        []
        if result.get("passed")
        else [str(p) for p in result.get("feedback") or ["refused"]]
    )
    ctx.case.record_memo_check(check, problems, skipped=bool(result.get("skipped")))
    if problems:
        if ctx.case.memo_refusals() >= MAX_REFUSALS:
            checklist = ctx.case.data["checklist"]
            item = _escalation_item(checklist, problems)
            if item is None:
                return {
                    "error": "memo refused; no single checklist item "
                    "could be identified for escalation",
                    "check": check,
                    "problems": problems,
                }
            need = (
                f"The memo was refused {ctx.case.memo_refusals()} times. Last problems: "
                + "; ".join(problems)
            )
            return escalate(ctx, item, need, "memo_refused")
        return {"error": "memo refused", "check": check, "problems": problems}
    ctx.case.file_memo(memo, "awaiting_signoff")
    return {"filed": True, "memo": "awaiting_signoff", "status": "awaiting_signoff"}
