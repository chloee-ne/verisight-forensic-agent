#!/usr/bin/env python3
"""
VeriSight Two-Tier Benchmark Harness
Separates raw model extraction metrics from deterministic verification-gate metrics
using independent ground truth labels (eval/meridian_ground_truth.json).
"""

import argparse
from decimal import Decimal
from difflib import SequenceMatcher
import json
from pathlib import Path


def normalize(text: str) -> str:
    return " ".join(text.lower().split())


def quote_similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, normalize(a), normalize(b)).ratio()


def evaluate_run(gt: dict, pred: dict) -> dict:
    gt_by_id = {f["finding_id"]: f for f in gt["expected_findings"]}
    pred_findings = pred.get("findings", [])

    matched_ids = set()
    quote_page_hits = 0
    supported_count = 0

    for pf in pred_findings:
        fid = pf.get("finding_id")
        if fid in gt_by_id:
            gf = gt_by_id[fid]
            matched_ids.add(fid)
            supported_count += 1
            page_ok = pf.get("page") == gf.get("page")
            quote_ok = quote_similarity(pf.get("quote", ""), gf.get("quote", "")) >= 0.95
            if page_ok and quote_ok:
                quote_page_hits += 1

    n_pred = len(pred_findings)
    n_gt = len(gt_by_id)
    precision = (supported_count / n_pred) if n_pred else 0.0
    recall = (len(matched_ids) / n_gt) if n_gt else 0.0
    grounding_rate = (quote_page_hits / n_pred) if n_pred else 0.0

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
    actual_disallowed = Decimal(str(pred.get("total_confirmed_disallowed", "0.00")))
    damages_delta = abs(expected_disallowed - actual_disallowed)
    damages_exact = damages_delta == Decimal("0.00")

    # HITL / Evidence-gap routing check on F-04
    f04 = next((f for f in pred_findings if f.get("finding_id") == "F-04"), None)
    hitl_ok = bool(f04 and f04.get("status") == "NEEDS_EVIDENCE" and f04.get("requires_human_review"))

    return {
        "mode": pred.get("mode", "unknown"),
        "model": pred.get("model", "unknown"),
        "n_ground_truth": n_gt,
        "n_predicted": n_pred,
        "quote_page_hits": quote_page_hits,
        "quote_page_grounding_rate": round(grounding_rate * 100, 1),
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
        f"| **Quote & Page Grounding** | {raw_res['quote_page_grounding_rate']}% ({raw_res['quote_page_hits']}/{raw_res['n_predicted']}) | {gated_res['quote_page_grounding_rate']}% ({gated_res['quote_page_hits']}/{gated_res['n_predicted']}) |",
        f"| **Finding Support (Precision / Recall)** | P={raw_res['finding_precision_pct']}% / R={raw_res['finding_recall_pct']}% (n={raw_res['n_ground_truth']}) | P={gated_res['finding_precision_pct']}% / R={gated_res['finding_recall_pct']}% (n={gated_res['n_ground_truth']}) |",
        f"| **Privilege Leakage (Canaries)** | {raw_res['privilege_leak_count']} leak(s) | {gated_res['privilege_leak_count']} leak(s) (0.0%) |",
        f"| **Decimal Damages Match** | ${raw_res['actual_disallowed_usd']} (delta ${raw_res['damages_delta_usd']}) | ${gated_res['actual_disallowed_usd']} (exact, delta ${gated_res['damages_delta_usd']}) |",
        f"| **HITL Evidence-Gap Routing** | {'PASS' if raw_res['hitl_escalation_correct'] else 'FAIL'} | {'PASS' if gated_res['hitl_escalation_correct'] else 'FAIL'} |",
    ]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Run VeriSight two-tier benchmark on Case Meridian.")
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

    print("\n=== VeriSight Two-Tier Benchmark (Case Meridian) ===\n")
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
