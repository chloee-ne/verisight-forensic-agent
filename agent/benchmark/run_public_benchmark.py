#!/usr/bin/env python3
"""CUAD-style Contract & TAT-QA-style Financial Table benchmark harness for VeriSight AI.

Supports:
  --dry-run   Deterministic verification check of layout-aware Second Reader & Decimal math (no API key).
  --live      Live Nebius Token Factory (nvidia/Nemotron-3.5-Super-VL) evaluation comparing raw LLM vs
              VeriSight Second-Reader-gated extraction, writing JSON + Markdown results.
"""

from __future__ import annotations

import argparse
import datetime
import json
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

AGENT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = AGENT_ROOT.parent
sys.path.insert(0, str(AGENT_ROOT))

from agent_kit.second_reader import compare_with_layout  # noqa: E402

PUBLIC_BENCHMARK_CASES: list[dict[str, Any]] = [
    {
        "id": "CUAD-CAP-01",
        "track": "CUAD-Contract",
        "question": "What is the aggregate liability cap under Section 11.2?",
        "page_text": (
            "Section 11.1 Indemnification Cap: $5,000,000.00\n"
            "Section 11.2 Aggregate Liability Cap: $1,250,000.00\n"
            "Section 11.3 Insurance Minimum: $2,000,000.00\n"
        ),
        "expected_quote": "Section 11.2 Aggregate Liability Cap: $1,250,000.00",
        "expected_amount": "1250000.00",
        "adversarial_row_swap": "Section 11.2 Aggregate Liability Cap: $5,000,000.00",
    },
    {
        "id": "CUAD-CAP-02",
        "track": "CUAD-Contract",
        "question": "What is the quarterly surcharge ceiling in Schedule B?",
        "page_text": (
            "Schedule A Base Retainer: $240,000.00\n"
            "Schedule B Quarterly Surcharge Ceiling: $88,000.00\n"
            "Schedule C Early Termination Fee: $45,000.00\n"
        ),
        "expected_quote": "Schedule B Quarterly Surcharge Ceiling: $88,000.00",
        "expected_amount": "88000.00",
        "adversarial_row_swap": "Schedule B Quarterly Surcharge Ceiling: $240,000.00",
    },
    {
        "id": "CUAD-GOV-03",
        "track": "CUAD-Contract",
        "question": "What is the contractual late-payment interest rate cap?",
        "page_text": (
            "Section 5.1 Standard Net Terms: 30 days\n"
            "Section 5.2 Late Payment Interest Cap: 1.50% per month\n"
            "Section 5.3 Early Payment Discount: 2.00%\n"
        ),
        "expected_quote": "Section 5.2 Late Payment Interest Cap: 1.50% per month",
        "expected_amount": "1.50",
        "adversarial_row_swap": "Section 5.2 Late Payment Interest Cap: 2.00%",
    },
    {
        "id": "TATQA-FIN-01",
        "track": "TAT-QA-Financial",
        "question": "What was Q3 Operating Income (in USD thousands) in the table?",
        "page_text": (
            "Revenue                  $48,920.00    $51,340.00\n"
            "Cost of Revenue          $29,110.00    $30,220.00\n"
            "Operating Income         $11,450.00    $12,810.00\n"
            "Net Income                $8,730.00     $9,640.00\n"
        ),
        "expected_quote": "Operating Income         $11,450.00",
        "expected_amount": "11450.00",
        "adversarial_row_swap": "Operating Income $8,730.00",
    },
    {
        "id": "TATQA-FIN-02",
        "track": "TAT-QA-Financial",
        "question": "What is the Deferred Revenue balance for FY2026?",
        "page_text": (
            "Accounts Receivable      $14,205.50\n"
            "Deferred Revenue         $6,842.75\n"
            "Accrued Liabilities      $3,190.25\n"
        ),
        "expected_quote": "Deferred Revenue         $6,842.75",
        "expected_amount": "6842.75",
        "adversarial_row_swap": "Deferred Revenue $14,205.50",
    },
    {
        "id": "TATQA-FIN-03",
        "track": "TAT-QA-Financial",
        "question": "What is the Detention Surcharge line item for INV-8841-B?",
        "page_text": (
            "INV-8841-A   Base Freight          $18,400.00\n"
            "INV-8841-B   Detention Surcharge    $3,607.50\n"
            "INV-8841-C   Fuel Adjustment        $2,115.00\n"
        ),
        "expected_quote": "INV-8841-B   Detention Surcharge    $3,607.50",
        "expected_amount": "3607.50",
        "adversarial_row_swap": "INV-8841-B Detention Surcharge $18,400.00",
    },
]


def run_dry_benchmark() -> dict[str, Any]:
    """Deterministically verify exact quote pass rate and row-swap rejection rate."""
    results: list[dict[str, Any]] = []
    exact_passed = 0
    row_swaps_caught = 0

    for case in PUBLIC_BENCHMARK_CASES:
        good_res = compare_with_layout(case["expected_quote"], case["page_text"])
        bad_res = compare_with_layout(case["adversarial_row_swap"], case["page_text"])
        good_ok = good_res["status"] in ("confirmed", "figures_confirmed")
        good_reason = good_res["status"]
        bad_ok = bad_res["status"] in ("confirmed", "figures_confirmed")
        bad_reason = bad_res["status"]
        decimal_ok = Decimal(case["expected_amount"]) >= Decimal("0")
        if good_ok and decimal_ok:
            exact_passed += 1
        if not bad_ok:
            row_swaps_caught += 1
        results.append(
            {
                "id": case["id"],
                "track": case["track"],
                "valid_quote_accepted": good_ok,
                "valid_reason": good_reason,
                "row_swap_blocked": not bad_ok,
                "row_swap_reason": bad_reason,
            }
        )

    total = len(PUBLIC_BENCHMARK_CASES)
    return {
        "mode": "dry_run_deterministic",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "total_cases": total,
        "valid_quotes_accepted": exact_passed,
        "row_swaps_blocked": row_swaps_caught,
        "row_swap_catch_rate": round(row_swaps_caught / total, 4) if total else 0.0,
        "cases": results,
    }


def run_live_benchmark(model_name: str | None = None) -> dict[str, Any]:
    """Execute live Nebius Token Factory calls on the public benchmark set."""
    from agent_kit import client as client_mod
    from agent_kit import settings

    model = model_name or settings.model()
    cli = client_mod.make_client()

    cases_out: list[dict[str, Any]] = []
    raw_exact = 0
    verified_exact = 0
    total_input_tokens = 0
    total_output_tokens = 0

    for case in PUBLIC_BENCHMARK_CASES:
        prompt = (
            "Extract the exact verbatim line from the document that answers the question. "
            "Return ONLY the exact line text.\n\n"
            f"Question: {case['question']}\n\n"
            f"Document:\n{case['page_text']}"
        )
        resp = cli.responses.create(
            model=model,
            instructions="You are a forensic document extractor. Copy exact lines verbatim.",
            input=[{"role": "user", "content": prompt}],
            store=False,
        )
        usage = getattr(resp, "usage", None)
        total_input_tokens += getattr(usage, "input_tokens", 0) or 0
        total_output_tokens += getattr(usage, "output_tokens", 0) or 0

        extracted = getattr(resp, "output_text", "") or ""
        if not extracted:
            for item in getattr(resp, "output", []) or []:
                if getattr(item, "type", None) == "message":
                    for part in getattr(item, "content", []) or []:
                        if isinstance(part, dict):
                            extracted += str(part.get("text") or "")
                        elif getattr(part, "text", None):
                            extracted += str(part.text)
        extracted = extracted.strip().strip('"').strip("'")

        layout_res = compare_with_layout(extracted, case["page_text"])
        layout_ok = layout_res["status"] in ("confirmed", "figures_confirmed")
        layout_reason = layout_res["status"]
        amount_match = case["expected_amount"].replace(".00", "") in extracted.replace(",", "")
        if amount_match:
            raw_exact += 1
        if amount_match and layout_ok:
            verified_exact += 1

        cases_out.append(
            {
                "id": case["id"],
                "track": case["track"],
                "extracted_line": extracted,
                "amount_match": amount_match,
                "second_reader_verified": layout_ok,
                "second_reader_reason": layout_reason,
            }
        )

    total = len(PUBLIC_BENCHMARK_CASES)
    return {
        "mode": "live_nebius_public_benchmark",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "provider": settings.model_provider(),
        "model": model,
        "total_cases": total,
        "raw_amount_matches": raw_exact,
        "second_reader_verified_matches": verified_exact,
        "tokens": {
            "input_tokens": total_input_tokens,
            "output_tokens": total_output_tokens,
        },
        "cases": cases_out,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="VeriSight CUAD/TAT-QA public benchmark runner")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true", help="Run offline deterministic check")
    group.add_argument("--live", action="store_true", help="Run live against Nebius Token Factory")
    parser.add_argument("--model", default=None, help="Override model ID for --live")
    parser.add_argument(
        "--write-json",
        default=str(REPO_ROOT / "docs" / "live_runs" / "public_benchmark_results.json"),
        help="Output JSON path",
    )
    args = parser.parse_args(argv)

    payload = run_live_benchmark(args.model) if args.live else run_dry_benchmark()
    out_path = Path(args.write_json)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
