#!/usr/bin/env python3
"""Compare an Unverified Baseline against VeriSight's Verification & Privilege Gate.

Runs deterministic offline evaluation on the repository's citation traceability,
claim-support, and memo-quality fixtures (or a user-supplied case JSON),
measuring how VeriSight's verification rules block ungrounded quotes,
out-of-range page numbers, uncited findings, and privileged document leaks.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from evaluate import evaluate_case
from evaluate_claim_support import evaluate as evaluate_claim_support
from evaluate_memo_quality import evaluate as evaluate_memo_quality


def apply_verisight_verification_gate(case: dict[str, Any]) -> dict[str, Any]:
    """Simulate VeriSight's verification + privilege gate on candidate findings.

    Rejects any citation that fails page-range, exact normalized quote matching,
    or privilege checks, and blocks any finding left without at least one
    verified non-privileged citation.
    """
    baseline_eval = evaluate_case(case)
    valid_citations_by_finding: dict[str, set[int]] = {}
    for entry in baseline_eval["citations"]:
        if entry["valid"]:
            valid_citations_by_finding.setdefault(entry["finding_id"], set()).add(
                entry["citation_index"]
            )

    admitted_findings: list[dict[str, Any]] = []
    for index, finding in enumerate(case.get("findings", []), start=1):
        finding_id = finding.get("id", f"finding-{index}")
        allowed_indices = valid_citations_by_finding.get(finding_id, set())
        filtered_citations = [
            citation
            for cit_idx, citation in enumerate(finding.get("citations", []), start=1)
            if cit_idx in allowed_indices
        ]
        if filtered_citations:
            admitted_findings.append({**finding, "citations": filtered_citations})

    return {
        "documents": case["documents"],
        "privileged_document_ids": case.get("privileged_document_ids", []),
        "findings": admitted_findings,
    }


def run_comparison(benchmark_dir: Path, case_file: Path | None = None) -> dict[str, Any]:
    t0 = time.perf_counter()
    target_case_path = case_file or (benchmark_dir / "sample_case.json")
    raw_case = json.loads(target_case_path.read_text(encoding="utf-8"))

    baseline_cit = evaluate_case(raw_case)
    gated_case = apply_verisight_verification_gate(raw_case)
    verisight_cit = evaluate_case(gated_case)

    baseline_priv_leaks = sum(
        1 for c in baseline_cit["citations"] if c.get("reason") == "privileged_document"
    )
    verisight_priv_leaks = sum(
        1 for c in verisight_cit["citations"] if c.get("reason") == "privileged_document"
    )

    ungrounded_blocked = (
        baseline_cit["metrics"]["findings_untraceable"]
        - verisight_cit["metrics"]["findings_untraceable"]
    )

    claim_support = evaluate_claim_support(
        json.loads((benchmark_dir / "claim_support_sample.json").read_text(encoding="utf-8"))
    )
    memo_quality = evaluate_memo_quality(
        json.loads((benchmark_dir / "memo_quality_sample.json").read_text(encoding="utf-8"))
    )
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)

    return {
        "scope": "deterministic_offline_fixture_comparison",
        "case_file": str(target_case_path.name),
        "elapsed_ms": elapsed_ms,
        "citation_traceability": {
            "baseline": {
                **baseline_cit["metrics"],
                "privilege_leaks": baseline_priv_leaks,
            },
            "verisight_verified": {
                **verisight_cit["metrics"],
                "privilege_leaks": verisight_priv_leaks,
            },
            "ungrounded_findings_blocked": ungrounded_blocked,
        },
        "claim_support_fixture": claim_support["metrics"],
        "memo_quality_fixture": {
            "conflict_selective_accuracy": memo_quality["conflict_detection"][
                "selective_accuracy_on_answered"
            ],
            "conflict_macro_f1": memo_quality["conflict_detection"][
                "macro_f1_over_observed_classes"
            ],
        },
        "disclaimer": (
            "Measured on deterministic synthetic repository fixtures without live "
            "LLM inference. Pass --case-file with a saved live run export to benchmark "
            "real model outputs."
        ),
    }


def format_markdown(results: dict[str, Any]) -> str:
    b = results["citation_traceability"]["baseline"]
    v = results["citation_traceability"]["verisight_verified"]
    b_prec = f"{b['citation_precision'] * 100:.1f}%" if b["citation_precision"] is not None else "N/A"
    v_prec = f"{v['citation_precision'] * 100:.1f}%" if v["citation_precision"] is not None else "N/A"
    b_tr = f"{b['finding_traceability'] * 100:.1f}%" if b["finding_traceability"] is not None else "N/A"
    v_tr = f"{v['finding_traceability'] * 100:.1f}%" if v["finding_traceability"] is not None else "N/A"

    lines = [
        "| Evaluation Metric | Unverified Baseline | VeriSight (Verification + Privilege Gate) | Impact |",
        "| :--- | :---: | :---: | :--- |",
        f"| Citation Precision | {b_prec} ({b['citations_valid']}/{b['citations_total']}) | **{v_prec}** ({v['citations_valid']}/{v['citations_total']}) | Blocks invalid pages & invented quotes |",
        f"| Finding Traceability | {b_tr} ({b['findings_traceable']}/{b['findings_total']}) | **{v_tr}** ({v['findings_traceable']}/{v['findings_total']}) | {results['citation_traceability']['ungrounded_findings_blocked']} ungrounded findings blocked |",
        f"| Privileged Document Leaks | {b['privilege_leaks']} violation(s) | **{v['privilege_leaks']} violations** | 100% privileged citation suppression |",
        f"| Offline Verification Latency | — | **{results['elapsed_ms']} ms** | Deterministic local audit gate |",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--case-file",
        type=Path,
        default=None,
        help="Optional path to a benchmark case JSON (defaults to sample_case.json).",
    )
    parser.add_argument(
        "--markdown",
        action="store_true",
        help="Print a Markdown comparison table instead of JSON.",
    )
    parser.add_argument(
        "--write-json",
        type=Path,
        default=None,
        help="Optional output path to persist benchmark results JSON.",
    )
    args = parser.parse_args(argv)

    benchmark_dir = Path(__file__).resolve().parent
    results = run_comparison(benchmark_dir, args.case_file)

    if args.write_json is not None:
        args.write_json.write_text(json.dumps(results, indent=2), encoding="utf-8")

    if args.markdown:
        print(format_markdown(results))
    else:
        print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
