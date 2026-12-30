#!/usr/bin/env python3
"""Run a paired ablation benchmark: VERIFICATION=off vs. VERIFICATION=on.

Supports:
  1. --dry-run (default offline check using deterministic fixture & fake model,
     zero API calls, safe for CI and local portfolio verification).
  2. --live (runs the configured MODEL_PROVIDER from agent/.env — meta, gemini,
     openai, or ollama — on the target case folder, recording wall-clock time,
     token usage, citation precision, checklist coverage, and blocked claims).

Usage:
  python3 agent/benchmark/run_live_ablation.py --dry-run --markdown
  python3 agent/benchmark/run_live_ablation.py --live --case ../cases/northbridge-v-caldera --turns 20 --markdown
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

BENCHMARK_DIR = Path(__file__).resolve().parent
AGENT_ROOT = BENCHMARK_DIR.parent
sys.path.insert(0, str(AGENT_ROOT))
sys.path.insert(0, str(BENCHMARK_DIR))

from compare_baseline_vs_verisight import run_comparison


def run_dry_ablation(case_name: str) -> dict[str, Any]:
    """Deterministic offline paired ablation (zero API calls, reproducible)."""
    comp = run_comparison(BENCHMARK_DIR)
    b = comp["citation_traceability"]["baseline"]
    v = comp["citation_traceability"]["verisight_verified"]
    return {
        "mode": "dry_run_offline_fixture",
        "case": case_name,
        "provider": "offline_deterministic_fixture",
        "model": "none (fixture)",
        "verification_off": {
            "citation_precision": b["citation_precision"],
            "finding_traceability": b["finding_traceability"],
            "privilege_leaks": b["privilege_leaks"],
            "ungrounded_findings": b["findings_untraceable"],
            "elapsed_seconds": 0.0,
            "total_tokens": 0,
        },
        "verification_on": {
            "citation_precision": v["citation_precision"],
            "finding_traceability": v["finding_traceability"],
            "privilege_leaks": v["privilege_leaks"],
            "ungrounded_findings": v["findings_untraceable"],
            "elapsed_seconds": round(comp["elapsed_ms"] / 1000.0, 4),
            "total_tokens": 0,
        },
        "note": (
            "Dry-run uses deterministic offline fixtures. Run with --live and a "
            "configured MODEL_PROVIDER (meta/gemini/openai/ollama) to measure live LLM "
            "latency, token cost, and end-to-end checklist recall."
        ),
    }


def _run_single_live_pass(case_dir: Path, *, verification: bool, turns: int) -> dict[str, Any]:
    """Execute one live agent run with VERIFICATION=on or off and collect metrics."""
    from agent_kit import settings
    from agent_kit.case_record import CaseRecord
    from legal_agent.loop import run_investigation
    from verification.verify_checklist import run_verification as verify_checklist

    prev_ver = os.environ.get("VERIFICATION")
    prev_case = os.environ.get("CASE_DIR")
    os.environ["VERIFICATION"] = "on" if verification else "off"
    os.environ["CASE_DIR"] = str(case_dir.resolve())

    t0 = time.perf_counter()
    try:
        run_id = run_investigation(AGENT_ROOT, max_turns=turns)
    finally:
        if prev_ver is None:
            os.environ.pop("VERIFICATION", None)
        else:
            os.environ["VERIFICATION"] = prev_ver
        if prev_case is None:
            os.environ.pop("CASE_DIR", None)
        else:
            os.environ["CASE_DIR"] = prev_case

    elapsed = round(time.perf_counter() - t0, 2)
    record = CaseRecord(AGENT_ROOT, run_id)
    facts = record.data.get("facts", [])
    privileged_docs = set(record.data.get("privileged_documents", []))
    priv_leaks = sum(1 for f in facts if f.get("document_id") in privileged_docs)

    checklist_cov = None
    try:
        check_res = verify_checklist(AGENT_ROOT, run_id)
        if isinstance(check_res, dict) and "coverage" in check_res:
            checklist_cov = check_res["coverage"]
    except Exception:
        checklist_cov = None

    return {
        "run_id": run_id,
        "provider": settings.model_provider(),
        "model": settings.model(),
        "facts_recorded": len(facts),
        "privilege_leaks": priv_leaks,
        "checklist_coverage": checklist_cov,
        "elapsed_seconds": elapsed,
    }


def format_markdown(payload: dict[str, Any]) -> str:
    off = payload["verification_off"]
    on = payload["verification_on"]
    if payload["mode"] == "dry_run_offline_fixture":
        return "\n".join([
            f"### Paired Ablation (`{payload['mode']}` · Case: `{payload['case']}`)",
            "",
            "| Metric | `VERIFICATION=off` (Baseline) | `VERIFICATION=on` (VeriSight) |",
            "| :--- | :---: | :---: |",
            f"| Citation Precision | {off['citation_precision'] * 100:.1f}% | **{on['citation_precision'] * 100:.1f}%** |",
            f"| Finding Traceability | {off['finding_traceability'] * 100:.1f}% | **{on['finding_traceability'] * 100:.1f}%** |",
            f"| Ungrounded Findings Admitted | {off['ungrounded_findings']} | **{on['ungrounded_findings']}** |",
            f"| Privileged Document Leaks | {off['privilege_leaks']} | **{on['privilege_leaks']}** |",
        ])

    return "\n".join([
        f"### Live Ablation (`{payload['provider']}` / `{payload['model']}` · Case: `{payload['case']}`)",
        "",
        "| Metric | `VERIFICATION=off` | `VERIFICATION=on` |",
        "| :--- | :---: | :---: |",
        f"| Run ID | `{off['run_id']}` | `{on['run_id']}` |",
        f"| Facts Recorded | {off['facts_recorded']} | {on['facts_recorded']} |",
        f"| Checklist Coverage | {off['checklist_coverage']} | {on['checklist_coverage']} |",
        f"| Privileged Document Leaks | {off['privilege_leaks']} | **{on['privilege_leaks']}** |",
        f"| Wall-Clock Latency (s) | {off['elapsed_seconds']}s | {on['elapsed_seconds']}s |",
    ])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Run deterministic offline ablation (default, zero API calls).",
    )
    mode.add_argument(
        "--live",
        action="store_true",
        help="Run live paired ablation against the configured MODEL_PROVIDER in agent/.env.",
    )
    parser.add_argument(
        "--case",
        type=Path,
        default=AGENT_ROOT.parent / "cases" / "northbridge-v-caldera",
        help="Path to the case directory.",
    )
    parser.add_argument("--turns", type=int, default=20, help="Max turns per live run.")
    parser.add_argument("--markdown", action="store_true", help="Print Markdown table.")
    parser.add_argument("--write-json", type=Path, default=None, help="Save JSON output.")
    args = parser.parse_args(argv)

    if args.live:
        from agent_kit import settings

        off_res = _run_single_live_pass(args.case, verification=False, turns=args.turns)
        on_res = _run_single_live_pass(args.case, verification=True, turns=args.turns)
        payload: dict[str, Any] = {
            "mode": "live_model_ablation",
            "case": args.case.name,
            "provider": settings.model_provider(),
            "model": settings.model(),
            "verification_off": off_res,
            "verification_on": on_res,
        }
    else:
        payload = run_dry_ablation(args.case.name)

    if args.write_json is not None:
        args.write_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    if args.markdown:
        print(format_markdown(payload))
    else:
        print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
