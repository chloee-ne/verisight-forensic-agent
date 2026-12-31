"""Evidence-linked damages arithmetic, sensitivity modeling, and CSV reconciliation.

This tool performs deterministic Decimal arithmetic and scenario sensitivity
modeling strictly from quote-verified non-privileged evidence facts. It does
not determine legal liability, causation, or recoverability.
"""

from __future__ import annotations

import csv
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
MAX_RATE_PCT = Decimal("100.00")
MAX_YEARS = Decimal("100.00")


DEFINITION = {
    "type": "function",
    "name": "quantify_damages",
    "description": (
        "Perform evidence-linked damages arithmetic, sensitivity scenario modeling "
        "(Contractual Cap / Partial Uplift / Uncapped Claim), optional direct vs. "
        "consequential breakdown, optional simple pre-judgment interest calculation, "
        "and CSV reconciliation export. Both core monetary inputs must be traceable to "
        "recorded, non-privileged evidence facts whose exact quotes explicitly contain "
        "the matching USD amounts. This tool does not verify that invoices were paid, "
        "that losses were incurred or caused by the counterparty, that a contractual "
        "exception applies, or that a cap is legally inapplicable."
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
            "direct_damages_usd": {
                "type": "number",
                "description": (
                    "Optional direct damages component (USD, <= uncapped_claim_usd) "
                    "for forensic accounting decomposition."
                ),
            },
            "consequential_damages_usd": {
                "type": "number",
                "description": (
                    "Optional consequential/indirect damages component (USD). If omitted "
                    "when direct_damages_usd is provided, computed as uncapped_claim - direct."
                ),
            },
            "annual_interest_rate_pct": {
                "type": "number",
                "description": (
                    "Optional simple statutory pre-judgment interest rate in percent "
                    "(e.g., 6.0 for 6% per annum; default 0)."
                ),
            },
            "elapsed_years": {
                "type": "number",
                "description": (
                    "Optional elapsed time in years for illustrative simple interest "
                    "modeling (e.g., 1.5; default 0)."
                ),
            },
            "interest_rate_source_url": {
                "type": "string",
                "description": (
                    "Optional public URL supporting the interest rate. It must have been "
                    "retrieved by verify_external_source in this run."
                ),
            },
            "export_csv": {
                "type": "boolean",
                "description": (
                    "Whether to also write a companion damages_reconciliation.csv table "
                    "in the run workspace (default true)."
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


def _parse_optional_nonneg_decimal(
    value: Any, label: str, *, maximum: Decimal
) -> Decimal:
    if value is None:
        return Decimal("0")
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a non-negative number")
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError(f"{label} is not a valid number") from None
    if not parsed.is_finite() or parsed < 0 or parsed > maximum:
        raise ValueError(f"{label} must be between 0 and {maximum}")
    return parsed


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


def _build_sensitivity_scenarios(
    cap: Decimal,
    claimed: Decimal,
    above_cap: Decimal,
    rate_pct: Decimal,
    elapsed_years: Decimal,
) -> list[dict[str, str]]:
    """Construct illustrative financial exposure scenarios using Decimal arithmetic."""
    partial_principal = (cap + (above_cap * Decimal("0.5"))).quantize(CENT)
    scenarios_raw = [
        (
            "downside_cap_enforced",
            "Contractual Cap Enforced (0% uplift above cap)",
            min(cap, claimed),
        ),
        (
            "base_partial_uplift",
            "Partial Cap Exception / Settlement Midpoint (50% of above-cap delta)",
            partial_principal if claimed > cap else claimed,
        ),
        (
            "upside_uncapped_claim",
            "Full Uncapped Claim (100% of stated claim arithmetic)",
            claimed,
        ),
    ]

    rate_factor = (rate_pct / Decimal("100")) * elapsed_years
    rows: list[dict[str, str]] = []
    for key, label, principal in scenarios_raw:
        interest = (principal * rate_factor).quantize(CENT)
        total = (principal + interest).quantize(CENT)
        delta_vs_cap = (principal - cap).quantize(CENT)
        rows.append(
            {
                "scenario_id": key,
                "label": label,
                "principal_usd": _money(principal),
                "delta_vs_cap_usd": _money(delta_vs_cap),
                "simple_interest_usd": _money(interest),
                "total_with_interest_usd": _money(total),
            }
        )
    return rows


def _write_reconciliation_csv(
    csv_path: Path,
    summary: dict[str, Any],
) -> None:
    """Write an audit-ready CSV reconciliation schedule alongside JSON output."""
    tmp_path = csv_path.with_suffix(".csv.tmp")
    with tmp_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Section", "Metric / Scenario", "Amount (USD)", "Notes / Sources"])
        writer.writerow([
            "Core Arithmetic",
            "Contractual Liability Cap",
            summary["contract_cap_amount_usd"],
            "Fact IDs: " + ", ".join(summary["cap_fact_ids"]),
        ])
        writer.writerow([
            "Core Arithmetic",
            "Stated Uncapped Claim",
            summary["claimed_amount_usd"],
            "Fact IDs: " + ", ".join(summary["claim_fact_ids"]),
        ])
        writer.writerow([
            "Core Arithmetic",
            "Difference vs. Cap (Claim - Cap)",
            summary["claimed_minus_cap_usd"],
            f"Multiplier: {summary['display']['claim_to_cap_multiplier']}",
        ])
        writer.writerow([
            "Core Arithmetic",
            "Amount Above Cap (Arithmetic)",
            summary["amount_above_cap_arithmetic_usd"],
            "Arithmetic only; not a legal determination of liability",
        ])

        breakdown = summary.get("damages_breakdown")
        if isinstance(breakdown, dict):
            writer.writerow([
                "Decomposition",
                "Direct Damages Component",
                breakdown["direct_damages_usd"],
                "User/analyst-supplied decomposition",
            ])
            writer.writerow([
                "Decomposition",
                "Consequential / Indirect Damages Component",
                breakdown["consequential_damages_usd"],
                "User/analyst-supplied or residual decomposition",
            ])

        for scenario in summary.get("sensitivity_scenarios", []):
            writer.writerow([
                "Sensitivity Scenario",
                scenario["label"],
                scenario["total_with_interest_usd"],
                (
                    f"Principal: {scenario['principal_usd']} | "
                    f"Delta vs Cap: {scenario['delta_vs_cap_usd']} | "
                    f"Simple Interest: {scenario['simple_interest_usd']}"
                ),
            ])
    tmp_path.replace(csv_path)


def _checked_rate_source(root, run_id: str, url: object) -> str:
    """Accept a rate source URL only if this run's external-search log contains it.

    This proves the URL was retrieved, not that the page states the rate.
    """
    url = str(url or "").strip()
    if not url:
        return ""
    log = Path(root) / "workspace" / "runs" / run_id / "external_verifications.jsonl"
    if log.is_file():
        for line in log.read_text(encoding="utf-8").splitlines():
            if url in (json.loads(line).get("cited_urls") or []):
                return url
    raise ValueError(
        "interest_rate_source_url was not retrieved by verify_external_source in this run"
    )


def run(ctx: Context, args: dict) -> dict:
    """Calculate a difference and sensitivity schedule from quote-linked sources."""
    try:
        cap = _parse_usd_amount(args.get("contract_cap_usd"), "contract_cap_usd")
        claimed = _parse_usd_amount(args.get("uncapped_claim_usd"), "uncapped_claim_usd")
        cap_ids, cap_sources = _validate_source_facts(
            ctx, args.get("cap_fact_ids"), cap, "cap_fact_ids", maximum=10
        )
        claim_ids, claim_sources = _validate_source_facts(
            ctx, args.get("claim_fact_ids"), claimed, "claim_fact_ids", maximum=20
        )

        rate_pct = _parse_optional_nonneg_decimal(
            args.get("annual_interest_rate_pct"),
            "annual_interest_rate_pct",
            maximum=MAX_RATE_PCT,
        )
        elapsed_years = _parse_optional_nonneg_decimal(
            args.get("elapsed_years"),
            "elapsed_years",
            maximum=MAX_YEARS,
        )

        rate_source_url = _checked_rate_source(
            ctx.root, ctx.run_id, args.get("interest_rate_source_url")
        )

        damages_breakdown: dict[str, str] | None = None
        raw_direct = args.get("direct_damages_usd")
        raw_conseq = args.get("consequential_damages_usd")
        if raw_direct is not None or raw_conseq is not None:
            direct = (
                _parse_usd_amount(raw_direct, "direct_damages_usd")
                if raw_direct is not None
                else None
            )
            conseq = (
                _parse_usd_amount(raw_conseq, "consequential_damages_usd")
                if raw_conseq is not None
                else None
            )
            if direct is not None and conseq is None:
                if direct > claimed:
                    raise ValueError(
                        "direct_damages_usd cannot exceed uncapped_claim_usd"
                    )
                conseq = (claimed - direct).quantize(CENT)
            elif conseq is not None and direct is None:
                if conseq > claimed:
                    raise ValueError(
                        "consequential_damages_usd cannot exceed uncapped_claim_usd"
                    )
                direct = (claimed - conseq).quantize(CENT)
            else:
                assert direct is not None and conseq is not None
                if (direct + conseq).quantize(CENT) != claimed:
                    raise ValueError(
                        "direct_damages_usd + consequential_damages_usd must equal uncapped_claim_usd"
                    )
            damages_breakdown = {
                "direct_damages_usd": _money(direct),
                "consequential_damages_usd": _money(conseq),
            }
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

    sensitivity_scenarios = _build_sensitivity_scenarios(
        cap, claimed, above_cap, rate_pct, elapsed_years
    )

    # Keep the saved shape aligned with reporting.py's schema-versioned reader.
    # The displayed values are labelled as arithmetic, never as recoverable damages
    # or a legal determination of liability.
    summary: dict[str, Any] = {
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
        "interest_assumptions": {
            "annual_interest_rate_pct": str(rate_pct),
            "elapsed_years": str(elapsed_years),
            "basis": "simple_interest_illustrative_only",
            "rate_source_url": rate_source_url,
        },
        "sensitivity_scenarios": sensitivity_scenarios,
        "limitations": [
            "Quote-level source linkage is not independent verification of payment.",
            "The calculation does not verify loss, accounting treatment, or causation.",
            "The calculation does not interpret the contract, determine whether an exception to a liability cap applies, or establish legal entitlement.",
            "The output is arithmetic only and must not be described as actual legal exposure or recoverable damages.",
            "Sensitivity scenarios and simple pre-judgment interest figures are illustrative modeling aids only.",
        ],
    }
    if damages_breakdown is not None:
        summary["damages_breakdown"] = damages_breakdown

    run_dir = Path(ctx.root) / "workspace" / "runs" / ctx.run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    export_csv = args.get("export_csv", True)
    if export_csv:
        csv_file = run_dir / "damages_reconciliation.csv"
        _write_reconciliation_csv(csv_file, summary)
        summary["reconciliation_csv"] = str(csv_file.name)

    out_file = run_dir / "damages_quantification.json"
    temporary = out_file.with_suffix(".tmp")
    temporary.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    temporary.replace(out_file)
    return {"calculable": True, **summary}
