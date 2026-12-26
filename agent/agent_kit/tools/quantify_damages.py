"""Evidence-linked damages arithmetic; this tool does not determine legal liability."""

from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from . import Context

# Require an explicit USD marker. A bare number could be a date, count, or ID.
MONEY_PATTERN = re.compile(
    r"(?i)(?:\bUSD\s*|\bUS\$\s*|\$\s*)"
    r"((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?)(?![\d,]|\.\d)"
)
CENT = Decimal("0.01")
MAX_USD = Decimal("999999999999999999.99")


DEFINITION = {
    "type": "function",
    "name": "quantify_damages",
    "description": (
        "Perform arithmetic only when both monetary inputs are traceable to recorded, "
        "non-privileged evidence facts whose exact quotes explicitly contain the matching "
        "USD amounts. Provide the fact IDs for the cap and claimed amount. This tool does "
        "not verify that invoices were paid, that losses were incurred or caused by the "
        "counterparty, that a contractual exception applies, or that a cap is legally "
        "inapplicable. If evidence references are missing or do not contain the amounts, "
        "it returns calculable=false and does not write a calculation file."
    ),
    "parameters": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "contract_cap_usd": {
                "type": "number",
                "description": (
                    "The USD cap amount stated by the cited non-privileged source facts. "
                    "Do not substitute SOW fees payable for fees actually paid."
                ),
            },
            "uncapped_claim_usd": {
                "type": "number",
                "description": (
                    "The USD amount asserted by the cited non-privileged damages source. "
                    "This is a claimed amount, not automatically proven loss."
                ),
            },
            "cap_fact_ids": {
                "type": "array",
                "items": {"type": "string"},
                "minItems": 1,
                "maxItems": 10,
                "description": (
                    "Recorded fact IDs whose exact, non-privileged quotes explicitly "
                    "contain the contract cap amount."
                ),
            },
            "claim_fact_ids": {
                "type": "array",
                "items": {"type": "string"},
                "minItems": 1,
                "maxItems": 20,
                "description": (
                    "Recorded fact IDs whose exact, non-privileged quotes explicitly "
                    "contain the claimed amount."
                ),
            },
        },
        "required": [
            "contract_cap_usd",
            "uncapped_claim_usd",
            "cap_fact_ids",
            "claim_fact_ids",
        ],
    },
}


def _parse_usd_amount(value: Any, label: str) -> Decimal:
    """Parse a non-negative USD amount without binary floating-point arithmetic."""
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{label} must be an explicit non-negative USD number")
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError(f"{label} is not a valid USD number") from None

    if not amount.is_finite():
        raise ValueError(f"{label} must be finite")
    if amount < 0:
        raise ValueError(f"{label} cannot be negative")
    if amount > MAX_USD:
        raise ValueError(f"{label} exceeds the supported USD range")
    try:
        if amount != amount.quantize(CENT):
            raise ValueError(f"{label} cannot have more than two decimal places")
    except InvalidOperation:
        raise ValueError(f"{label} is outside the supported USD precision") from None
    return amount


def _quote_contains_amount(quote: str, amount: Decimal) -> bool:
    """Require the exact amount in a currency-marked token in the recorded quote."""
    for match in MONEY_PATTERN.finditer(quote):
        token = match.group(1).replace(",", "")
        try:
            if Decimal(token) == amount:
                return True
        except InvalidOperation:
            continue
    return False


def _validate_source_facts(
    ctx: Context, fact_ids: Any, amount: Decimal, label: str, *, maximum: int
) -> tuple[list[str], list[dict[str, str]]]:
    if not isinstance(fact_ids, list) or not fact_ids:
        raise ValueError(f"{label}: at least one supporting fact ID is required")
    if len(fact_ids) > maximum:
        raise ValueError(f"{label}: no more than {maximum} source fact IDs are allowed")
    if any(not isinstance(fact_id, str) or not fact_id.strip() for fact_id in fact_ids):
        raise ValueError(f"{label}: source fact IDs must be non-empty strings")
    if len(set(fact_ids)) != len(fact_ids):
        raise ValueError(f"{label}: duplicate source fact IDs are not allowed")

    facts_by_id = {
        fact.get("id"): fact
        for fact in ctx.case.data.get("facts", [])
        if isinstance(fact, dict) and isinstance(fact.get("id"), str)
    }

    matched_ids: list[str] = []
    sources: list[dict[str, str]] = []
    for fact_id in fact_ids:
        fact = facts_by_id.get(fact_id)
        if fact is None:
            raise ValueError(f"{label}: {fact_id} is not a recorded evidence fact")

        document_id = fact.get("document_id")
        if not isinstance(document_id, str) or not document_id:
            raise ValueError(f"{label}: {fact_id} has no valid source document ID")
        if ctx.case.flagged(document_id):
            raise ValueError(f"{label}: {fact_id} cites a confidential/privileged document")

        quote = fact.get("quote")
        if not isinstance(quote, str) or not _quote_contains_amount(quote, amount):
            continue

        page = fact.get("page")
        sources.append({
            "fact_id": fact_id,
            "document_id": document_id,
            "page": str(page),
        })
        matched_ids.append(fact_id)

    if not matched_ids:
        raise ValueError(
            f"{label}: none of the cited non-privileged fact quotes explicitly "
            f"contains USD {amount:,.2f}; no calculation was produced"
        )
    return matched_ids, sources


def _money(amount: Decimal) -> str:
    sign = "-" if amount < 0 else ""
    return sign + "$" + format(abs(amount), ",.2f")


def run(ctx: Context, args: dict) -> dict:
    """Calculate a difference only when both inputs have traceable quote-level sources."""
    try:
        cap = _parse_usd_amount(args.get("contract_cap_usd"), "contract_cap_usd")
        claimed = _parse_usd_amount(args.get("uncapped_claim_usd"), "uncapped_claim_usd")
        cap_ids, cap_sources = _validate_source_facts(
            ctx, args.get("cap_fact_ids"), cap, "cap_fact_ids", maximum=10
        )
        claim_ids, claim_sources = _validate_source_facts(
            ctx, args.get("claim_fact_ids"), claimed, "claim_fact_ids", maximum=20
        )
    except ValueError as error:
        return {
            "calculable": False,
            "reason": str(error),
            "missing_or_invalid_evidence": True,
        }

    difference = claimed - cap
    above_cap = max(difference, Decimal("0"))
    if cap > 0:
        with localcontext() as context:
            context.prec = 40
            ratio = f"{(claimed / cap).quantize(CENT)}x"
    else:
        ratio = None

    # Keep the saved shape aligned with reporting.py's schema-versioned reader.
    # The displayed values are labelled as arithmetic, never as recoverable damages
    # or a legal determination of liability.
    summary = {
        "schema_version": 3,
        "run_id": ctx.run_id,
        "calculation_type": "arithmetic_only",
        "currency": "USD",
        "display": {
            "contract_cap": _money(cap),
            "stated_claim": _money(claimed),
            "difference_vs_cap": _money(difference),
            "amount_above_cap_arithmetic": _money(above_cap),
            "claim_to_cap_multiplier": ratio if ratio is not None else "N/A (zero cap)",
        },
        "sources": {
            "contract_cap": cap_sources,
            "uncapped_claim": claim_sources,
        },
        "contract_cap_amount_usd": _money(cap),
        "claimed_amount_usd": _money(claimed),
        "claimed_minus_cap_usd": _money(difference),
        "amount_above_cap_arithmetic_usd": _money(above_cap),
        "claimed_to_cap_ratio": ratio,
        "cap_fact_ids": cap_ids,
        "claim_fact_ids": claim_ids,
        "limitations": [
            "Quote-level source linkage is not independent verification of payment.",
            "The calculation does not verify loss, accounting treatment, or causation.",
            "The calculation does not interpret the contract, determine whether an exception to a liability cap applies, or establish legal entitlement.",
            "The output is arithmetic only and must not be described as actual legal exposure or recoverable damages.",
        ],
    }

    out_file = (
        Path(ctx.root)
        / "workspace"
        / "runs"
        / ctx.run_id
        / "damages_quantification.json"
    )
    out_file.parent.mkdir(parents=True, exist_ok=True)
    temporary = out_file.with_suffix(".tmp")
    temporary.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    temporary.replace(out_file)
    return {"calculable": True, **summary}
