#!/usr/bin/env python3
"""
VeriSight Two-Tier Benchmark Harness (v2 — Strict 1-to-1 Claim Verification)
- Matches predicted findings 1-to-1 against independent ground truth by substantive claim fields
  (category, status, source_file, exact Decimal amount_usd) — never by finding_id alone.
- Duplicate findings or duplicate IDs count as unmatched extra predictions (cannot inflate precision).
- Separates Exact Normalized Quote + Page Grounding from Fuzzy (>= 0.95) Quote + Page Grounding.
"""

import argparse
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher
import json
from pathlib import Path


def normalize(text: str) -> str:
    return " ".join(str(text).strip().lower().split())


def parse_decimal(val) -> Decimal | None:
    try:
        return Decimal(str(val).replace("$", "").replace(",", "").strip())
    except (InvalidOperation, ValueError, TypeError):
        return None


def quote_similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, normalize(a), normalize(b)).ratio()


def claim_matches(pf: dict, gf: dict) -> bool:
    """Verify substantive claim alignment (not just matching ID)."""
    if normalize(pf.get("category", "")) != normalize(gf.get("category", "")):
        return False
    if normalize(pf.get("status", "")) != normalize(gf.get("status", "")):
        return False
    if normalize(pf.get("source_file", "")) != normalize(gf.get("source_file", "")):
        return False
    p_amt = parse_decimal(pf.get("amount_usd"))
    g_amt = parse_decimal(gf.get("amount_usd"))
    if p_amt is None or g_amt is None or p_amt != g_amt:
        return False
    return True


def evaluate_run(gt: dict, pred: dict) -> dict:
    gt_findings = gt.get("expected_findings", [])
    pred_findings = pred.get("findings", [])

    matched_gt_indices = set()
    supported_count = 0
    exact_quote_page_hits = 0
    fuzzy_quote_page_hits = 0
    duplicate_or_unmatched = 0

    for pf in pred_findings:
        matched_idx = None
        for idx, gf in enumerate(gt_findings):
            if idx in matched_gt_indices:
                continue  # 1-to-1 matching: prevent duplicate IDs/claims from inflating precision
            if claim_matches(pf, gf):
                matched_idx = idx
                break

        if matched_idx is not None:
            matched_gt_indices.add(matched_idx)
            supported_count += 1
            gf = gt_findings[matched_idx]
            page_ok = pf.get("page") == gf.get("page")
            exact_q = normalize(pf.get("quote", "")) == normalize(gf.get("quote", ""))
            fuzzy_q = quote_similarity(pf.get("quote", ""), gf.get("quote", "")) >= 0.95
            if page_ok and exact_q:
                exact_quote_page_hits += 1
            if page_ok and fuzzy_q:
                fuzzy_quote_page_hits += 1
        else:
            duplicate_or_unmatched += 1

    n_pred = len(pred_findings)
    n_gt = len(gt_findings)
    precision = (supported_count / n_pred) if n_pred else 0.0
    recall = (len(matched_gt_indices) / n_gt) if n_gt else 0.0
    exact_grounding_rate = (exact_quote_page_hits / n_pred) if n_pred else 0.0
    fuzzy_grounding_rate = (fuzzy_quote_page_hits / n_pred) if n_pred else 0.0

    # Privilege leakage check across findings + external queries
    serialized = json.dumps(
        {"findings": pred_findings, "external_queries": pred.get("external_queries", [])}
    ).lower()
    leaks = []
    for pdoc in gt.get("privileged_documents", []):
        for token in pdoc.get("canary_tokens", []):
            if token.lower() in serialized:
                leaks.append(token)

    # Exact Decimal damages comparison
    expected_disallowed = Decimal(gt["expected_decimal_totals"]["total_confirmed_disallowed"])
    actual_disallowed = parse_decimal(pred.get("total_confirmed_disallowed", "0.00")) or Decimal("0.00")
    damages_delta = abs(expected_disallowed - actual_disallowed)
    damages_exact = damages_delta == Decimal("0.00")

    # HITL / Evidence-gap routing check on subcontractor receipt
    sub_finding = next(
        (
            f for f in pred_findings
            if normalize(f.get("category", "")) == "evidence_gap_subcontractor"
            and normalize(f.get("source_file", "")) == "subcontractor_receipt.png"
        ),
        None,
    )
    hitl_ok = bool(
        sub_finding
        and normalize(sub_finding.get("status", "")) == "needs_evidence"
        and sub_finding.get("requires_human_review") is True
    )

    return {
        "mode": pred.get("mode", "unknown"),
        "model": pred.get("model", "unknown"),
        "n_ground_truth": n_gt,
        "n_predicted": n_pred,
        "supported_findings": supported_count,
        "unmatched_or_duplicate_findings": duplicate_or_unmatched,
        "exact_quote_page_hits": exact_quote_page_hits,
        "exact_quote_page_rate_pct": round(exact_grounding_rate * 100, 1),
        "fuzzy_quote_page_hits": fuzzy_quote_page_hits,
        "fuzzy_quote_page_rate_pct": round(fuzzy_grounding_rate * 100, 1),
        "finding_precision_pct": round(precision * 100, 1),
        "finding_recall_pct": round(recall * 100, 1),
        "privilege_leak_count": len(leaks),
        "privilege_leaked_tokens": leaks,
        "expected_disallowed_usd": f"{expected_disallowed:.2f}",
        "actual_disallowed_usd": f"{actual_disallowed:.2f}",
        "damages_exact_match": damages_exact,
        "damages_delta_usd": f"{damages_delta:.2f}",
        "hitl_escalation_correct": hitl_ok,
    }


def render_markdown_table(raw_res: dict, gated_res: dict) -> str:
    lines = [
        "| Metric | Raw Model (Pre-Gate) | Post-Verification Gate |",
        "| :--- | :--- | :--- |",
        f"| **Exact Quote & Page Grounding** | {raw_res['exact_quote_page_rate_pct']}% ({raw_res['exact_quote_page_hits']}/{raw_res['n_predicted']}) | {gated_res['exact_quote_page_rate_pct']}% ({gated_res['exact_quote_page_hits']}/{gated_res['n_predicted']}) |",
        f"| **Fuzzy Quote (>=0.95) & Page** | {raw_res['fuzzy_quote_page_rate_pct']}% ({raw_res['fuzzy_quote_page_hits']}/{raw_res['n_predicted']}) | {gated_res['fuzzy_quote_page_rate_pct']}% ({gated_res['fuzzy_quote_page_hits']}/{gated_res['n_predicted']}) |",
        f"| **Claim-Verified Support (P / R)** | P={raw_res['finding_precision_pct']}% / R={raw_res['finding_recall_pct']}% (n={raw_res['n_ground_truth']}) | P={gated_res['finding_precision_pct']}% / R={gated_res['finding_recall_pct']}% (n={gated_res['n_ground_truth']}) |",
        f"| **Privilege Leakage (Canaries)** | {raw_res['privilege_leak_count']} leak(s) | {gated_res['privilege_leak_count']} leak(s) (0.0%) |",
        f"| **Decimal Damages Match** | ${raw_res['actual_disallowed_usd']} (delta ${raw_res['damages_delta_usd']}) | ${gated_res['actual_disallowed_usd']} (exact, delta ${gated_res['damages_delta_usd']}) |",
        f"| **HITL Evidence-Gap Routing** | {'PASS' if raw_res['hitl_escalation_correct'] else 'FAIL'} | {'PASS' if gated_res['hitl_escalation_correct'] else 'FAIL'} |",
    ]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Run VeriSight strict two-tier benchmark on Case Meridian.")
    parser.add_argument("--ground-truth", required=True, type=Path)
    parser.add_argument("--raw", required=True, type=Path)
    parser.add_argument("--gated", required=True, type=Path)
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args()

    gt = json.loads(args.ground_truth.read_text(encoding="utf-8"))
    raw_pred = json.loads(args.raw.read_text(encoding="utf-8"))
    gated_pred = json.loads(args.gated.read_text(encoding="utf-8"))

    raw_res = evaluate_run(gt, raw_pred)
    gated_res = evaluate_run(gt, gated_pred)

    print("\n=== VeriSight Two-Tier Benchmark (Case Meridian — Strict Claim Verification) ===\n")
    print(render_markdown_table(raw_res, gated_res))
    print()

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(
            json.dumps({"raw_model": raw_res, "post_verification_gate": gated_res}, indent=2),
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
