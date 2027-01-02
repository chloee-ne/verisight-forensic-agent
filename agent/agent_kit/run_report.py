"""Unified deterministic RunReport generator (JSON + Markdown).

Produces an audit-grade post-run telemetry report capturing:
  - Actual USD cost breakdown (uncached input, cached prefix input, output, Tavily credits)
  - Token telemetry & Automatic Prefix Caching hit rate
  - Latency percentiles (p50 / p95 / mean)
  - Defense-in-depth telemetry (Second Reader rejections, row-swap blocks, OpenShell blocks,
    privileged documents withheld, Tavily zero-result records)
  - Adversarial audit & 49/100 Integrity Cap summary
  - Canonical SHA-256 integrity digest
"""

from __future__ import annotations

import datetime
import hashlib
import json
import math
from pathlib import Path
from typing import Any

from .adversarial_audit import run_adversarial_audit
from .client import NEBIUS_DEFAULT_MODEL, estimate_nebius_cost_usd

TAVILY_USD_PER_CREDIT = 0.008  # Public PAYG rate ($0.008 / credit)


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    k = (len(ordered) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(ordered[int(k)], 2)
    return round(ordered[f] * (c - k) + ordered[c] * (k - f), 2)


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    entries: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                entries.append(obj)
        except ValueError:
            continue
    return entries


def build_run_report(
    root: Path,
    run_id: str,
    *,
    available_document_ids: list[str] | None = None,
    openshell_policy_blocks: int = 0,
    pricing_override: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Assemble a unified deterministic RunReport dict for one saved investigation run."""
    root = Path(root)
    run_dir = root / "workspace" / "runs" / run_id
    progress_path = run_dir / "progress.json"
    case_path = root / "workspace" / "case_records" / f"{run_id}.json"

    progress = json.loads(progress_path.read_text(encoding="utf-8")) if progress_path.is_file() else {}
    case_data = json.loads(case_path.read_text(encoding="utf-8")) if case_path.is_file() else {}
    ext_logs = _read_jsonl(run_dir / "external_verifications.jsonl")

    turns = progress.get("turns") or []
    total_input = 0
    total_cached = 0
    total_output = 0
    total_reasoning = 0
    total_llm_usd = 0.0
    latencies_ms: list[float] = []
    models_used: set[str] = set()

    default_model = str(progress.get("model") or NEBIUS_DEFAULT_MODEL)
    for turn in turns:
        if not isinstance(turn, dict):
            continue
        m = str(turn.get("model") or default_model)
        models_used.add(m)
        inp = int(turn.get("input_tokens") or 0)
        cached = int(turn.get("cached_input_tokens") or 0)
        out = int(turn.get("output_tokens") or 0)
        reas = int(turn.get("reasoning_tokens") or 0)
        total_input += inp
        total_cached += cached
        total_output += out
        total_reasoning += reas
        total_llm_usd += estimate_nebius_cost_usd(
            m,
            input_tokens=inp,
            output_tokens=out,
            cached_input_tokens=cached,
            pricing_override=pricing_override,
        )
        if turn.get("latency_ms") is not None:
            try:
                latencies_ms.append(float(turn["latency_ms"]))
            except (TypeError, ValueError):
                pass

    tavily_credits = sum(int(e.get("credits_used") or 0) for e in ext_logs)
    tavily_zero_results = sum(
        1 for e in ext_logs if e.get("evidence_status") == "verified_no_public_match"
    )
    tavily_usd = round(tavily_credits * TAVILY_USD_PER_CREDIT, 6)
    total_llm_usd = round(total_llm_usd, 6)
    total_usd = round(total_llm_usd + tavily_usd, 6)

    rejected_facts = case_data.get("rejected_facts") or []
    row_swap_blocks = sum(
        1
        for r in rejected_facts
        if isinstance(r, dict) and "row-swap" in str(r.get("reason", "")).lower()
    )
    second_reader_rejections = sum(
        1
        for r in rejected_facts
        if isinstance(r, dict)
        and any(
            kw in str(r.get("reason", "")).lower()
            for kw in ("independent reading", "second reader", "row-swap")
        )
    )

    audit = run_adversarial_audit(
        case_data,
        available_document_ids=available_document_ids,
        row_swap_blocks=row_swap_blocks,
    )

    cache_hit_rate = round((total_cached / total_input), 4) if total_input > 0 else 0.0
    body = {
        "schema_version": 1,
        "run_id": run_id,
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "status": progress.get("status", "unknown"),
        "turns": len(turns),
        "models_used": sorted(models_used) if models_used else [default_model],
        "tokens": {
            "input_tokens": total_input,
            "uncached_input_tokens": max(0, total_input - total_cached),
            "cached_input_tokens": total_cached,
            "cache_hit_rate": cache_hit_rate,
            "output_tokens": total_output,
            "reasoning_tokens": total_reasoning,
        },
        "cost_usd": {
            "llm_usd": total_llm_usd,
            "tavily_credits": tavily_credits,
            "tavily_estimated_usd": tavily_usd,
            "total_usd": total_usd,
        },
        "latency_ms": {
            "p50": _percentile(latencies_ms, 50),
            "p95": _percentile(latencies_ms, 95),
            "mean": round(sum(latencies_ms) / len(latencies_ms), 2) if latencies_ms else 0.0,
        },
        "defense_telemetry": {
            "facts_recorded": len(case_data.get("facts") or []),
            "facts_rejected_total": len(rejected_facts),
            "second_reader_rejections": second_reader_rejections,
            "row_swap_blocks": row_swap_blocks,
            "openshell_policy_blocks": int(openshell_policy_blocks),
            "privileged_documents_withheld": len(audit["privileged_documents_withheld"]),
            "tavily_calls_executed": len(ext_logs),
            "tavily_zero_result_records": tavily_zero_results,
        },
        "adversarial_audit": audit,
    }
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    body["audit_digest_sha256"] = hashlib.sha256(canonical).hexdigest()
    return body


def render_run_report_markdown(report: dict[str, Any]) -> str:
    """Render a compact Markdown audit summary from a RunReport dict."""
    t = report["tokens"]
    c = report["cost_usd"]
    l = report["latency_ms"]
    d = report["defense_telemetry"]
    a = report["adversarial_audit"]
    lines = [
        f"# VeriSight AI RunReport — `{report['run_id']}`",
        "",
        f"- **Status:** `{report['status']}` | **Turns:** {report['turns']} | **Models:** {', '.join(report['models_used'])}",
        f"- **Integrity Score:** **{a['integrity_score']}/100**"
        + (f" (CAPPED at {a['integrity_cap_limit']}/100 due to unresolved blockers)" if a["integrity_cap_applied"] else ""),
        f"- **Audit Digest (SHA-256):** `{report['audit_digest_sha256']}`",
        "",
        "## Cost & Token Telemetry",
        f"- **Total USD:** `${c['total_usd']:.4f}` (LLM: `${c['llm_usd']:.4f}` + Tavily: `{c['tavily_credits']}` credits / `${c['tavily_estimated_usd']:.4f}`)",
        f"- **Tokens:** {t['input_tokens']:,} input ({t['cached_input_tokens']:,} cached, {t['cache_hit_rate']*100:.1f}% hit rate) | {t['output_tokens']:,} output ({t['reasoning_tokens']:,} reasoning)",
        f"- **Latency:** p50 `{l['p50']} ms` | p95 `{l['p95']} ms` | mean `{l['mean']} ms`",
        "",
        "## Defense-in-Depth Telemetry",
        f"- **Facts Recorded / Rejected:** {d['facts_recorded']} recorded / {d['facts_rejected_total']} rejected",
        f"- **Second Reader Rejections:** {d['second_reader_rejections']} (Row-Swap Blocks: {d['row_swap_blocks']})",
        f"- **OpenShell Policy Blocks:** {d['openshell_policy_blocks']}",
        f"- **Privileged Documents Withheld:** {d['privileged_documents_withheld']}",
        f"- **Tavily Verifications:** {d['tavily_calls_executed']} executed ({d['tavily_zero_result_records']} verified no-match records)",
    ]
    if a["unresolved_blockers"]:
        lines.extend(["", "## Unresolved Blockers"])
        lines.extend(f"- {b}" for b in a["unresolved_blockers"])
    if a["alternative_narratives"]:
        lines.extend(["", "## Adversarial Alternative Narratives"])
        lines.extend(
            f"- **[{n['severity'].upper()}] {n['item_id']}:** {n['challenge']}"
            for n in a["alternative_narratives"]
        )
    return "\n".join(lines) + "\n"


def write_run_report(
    root: Path,
    run_id: str,
    *,
    available_document_ids: list[str] | None = None,
    openshell_policy_blocks: int = 0,
    pricing_override: dict[str, float] | None = None,
) -> tuple[Path, Path, dict[str, Any]]:
    """Build and write run_report.json and run_report.md into the run workspace."""
    report = build_run_report(
        root,
        run_id,
        available_document_ids=available_document_ids,
        openshell_policy_blocks=openshell_policy_blocks,
        pricing_override=pricing_override,
    )
    run_dir = Path(root) / "workspace" / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    json_path = run_dir / "run_report.json"
    md_path = run_dir / "run_report.md"
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    md_path.write_text(render_run_report_markdown(report), encoding="utf-8")
    return json_path, md_path, report
