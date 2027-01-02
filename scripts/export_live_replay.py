#!/usr/bin/env python3
"""Export a completed Nebius Token Factory live run into docs/live_runs/ for GitHub Pages Verified Replay."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
AGENT_ROOT = REPO_ROOT / "agent"
sys.path.insert(0, str(AGENT_ROOT))


def build_replay_snapshot(
    *,
    run_id: str,
    progress: dict[str, Any],
    case: dict[str, Any],
    damages: dict[str, Any] | None,
    run_report: dict[str, Any],
) -> dict[str, Any]:
    """Build a docs/index.html-compatible top-level snapshot from raw run data."""
    raw_checklist = case.get("checklist") or {}
    checklist_items: list[dict[str, Any]] = []
    if isinstance(raw_checklist, dict):
        for item_id, entry in raw_checklist.items():
            if not isinstance(entry, dict):
                continue
            checklist_items.append(
                {
                    "id": item_id,
                    "question": entry.get("question", ""),
                    "evidence_needed": entry.get("evidence_needed", ""),
                    "needs_signature_check": bool(entry.get("needs_signature_check", False)),
                    "status": entry.get("status", "open"),
                    "fact_ids": list(entry.get("facts") or entry.get("fact_ids") or []),
                    "request": entry.get("request"),
                    "added_after_check": bool(entry.get("added_after_check", False)),
                }
            )
    elif isinstance(raw_checklist, list):
        checklist_items = list(raw_checklist)

    proven = sum(1 for item in checklist_items if item.get("status") == "proven")
    escalated = sum(1 for item in checklist_items if item.get("status") == "escalated")
    open_count = sum(
        1 for item in checklist_items if item.get("status") not in ("proven", "escalated")
    )
    checklist_summary = {
        "proven": proven,
        "escalated": escalated,
        "open": open_count,
        "total": len(checklist_items),
    }

    flags = list(case.get("flags") or [])
    privileged_ids = {
        fl.get("document_id")
        for fl in flags
        if fl.get("kind") == "privileged" and fl.get("review") != "rejected"
    }

    facts = [
        {
            "id": f.get("id", ""),
            "item": f.get("item", ""),
            "document_id": f.get("document_id", ""),
            "page": int(f.get("page") or 1),
            "quote": f.get("quote", ""),
            "claim": f.get("claim", ""),
            "second_reading": f.get("second_reading", ""),
            "at": f.get("at", ""),
        }
        for f in (case.get("facts") or [])
        if f.get("document_id") not in privileged_ids
    ]

    signature_checks = []
    for sc in case.get("signature_checks") or []:
        ref = sc.get("reference") or {}
        ref_review = sc.get("reference_review") or {}
        signature_checks.append(
            {
                "document_id": sc.get("document_id", ""),
                "page": int(sc.get("page") or 1),
                "signer": sc.get("signer", ""),
                "verdict": sc.get("verdict", "unclear"),
                "reference": {
                    "document_id": ref.get("document_id", ""),
                    "page": int(ref.get("page") or 1),
                    "withheld": ref.get("document_id") in privileged_ids,
                },
                "reference_review_decision": ref_review.get("decision", "pending"),
                "reason": sc.get("reason", ""),
                "at": sc.get("at", ""),
            }
        )

    signature_authenticity_warning = [
        item["id"]
        for item in checklist_items
        if item.get("needs_signature_check") or "signature" in item.get("id", "").lower()
    ]

    requests = [
        {
            "id": req.get("id", ""),
            "item": req.get("item", ""),
            "rule": req.get("rule", ""),
            "need": req.get("need", ""),
            "status": req.get("status", "open"),
            "response": req.get("response"),
            "at": req.get("at", ""),
            "answered": req.get("answered"),
        }
        for req in (case.get("requests") or [])
    ]

    # Build documents catalog from read_ids, facts, and signature checks (excluding privileged docs)
    doc_pages: dict[str, set[int]] = {}
    for doc_id in case.get("read_ids") or []:
        if doc_id and doc_id not in privileged_ids:
            doc_pages.setdefault(doc_id, set()).add(1)
    for f in facts:
        if f["document_id"]:
            doc_pages.setdefault(f["document_id"], set()).add(f["page"])
    for sc in signature_checks:
        if sc["document_id"] and sc["document_id"] not in privileged_ids:
            doc_pages.setdefault(sc["document_id"], set()).add(sc["page"])
        ref_id = sc["reference"].get("document_id")
        if ref_id and ref_id not in privileged_ids:
            doc_pages.setdefault(ref_id, set()).add(sc["reference"]["page"])

    documents = [
        {
            "document_id": doc_id,
            "pages": sorted(pages),
            "page_count": max(pages) if pages else 1,
        }
        for doc_id, pages in sorted(doc_pages.items())
    ]

    # Build trace from progress["turns"] if available, else reconstruct from case["audit"]
    trace: list[dict[str, Any]] = []
    messages = progress.get("messages") or []
    for entry in progress.get("turns") or []:
        turn_no = entry.get("turn")
        if turn_no is None:
            continue
        saw = entry.get("saw", 0)
        out = entry.get("output", 0)
        tool_name = "model_step"
        summary = entry.get("status", "running")
        call = next(
            (m for m in messages[saw:out] if m.get("type") == "function_call"),
            None,
        )
        if call is not None:
            tool_name = call.get("name", "tool_call")
            summary = f"{tool_name} executed"
        trace.append(
            {
                "turn": turn_no,
                "tool": tool_name,
                "summary": summary,
                "status": entry.get("status", "running"),
                "input_tokens": entry.get("input_tokens", 0),
                "output_tokens": entry.get("output_tokens", 0),
                "time": entry.get("time", ""),
            }
        )

    if not trace and case.get("audit"):
        for idx, audit_entry in enumerate(case["audit"], start=1):
            action = audit_entry.get("action", "audit_event")
            detail = audit_entry.get("detail") or {}
            detail_preview = ", ".join(f"{k}={v}" for k, v in list(detail.items())[:2])
            trace.append(
                {
                    "turn": idx,
                    "tool": action,
                    "summary": detail_preview or action,
                    "status": progress.get("status", "needs_input")
                    if idx == len(case["audit"])
                    else "running",
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "time": audit_entry.get("at", ""),
                }
            )

    raw_memo = case.get("memo")
    memo = None
    if isinstance(raw_memo, dict):
        memo = {
            "status": raw_memo.get("status", "awaiting_signoff"),
            "filed": raw_memo.get("filed", ""),
            "conclusion": raw_memo.get("conclusion", ""),
            "gaps": raw_memo.get("gaps", ""),
            "findings": list(raw_memo.get("findings") or []),
            "review": raw_memo.get("review") or {"decision": "pending", "notes": ""},
            "checks_count": len(case.get("memo_checks") or []),
            "latest_check": (case.get("memo_checks") or [None])[-1],
        }

    return {
        "run_id": run_id,
        "status": progress.get("status", run_report.get("status", "completed")),
        "turn": progress.get("turn", run_report.get("turns", len(trace))),
        "model": progress.get("model")
        or (run_report.get("models_used") or ["nvidia/Nemotron-3.5-Super-VL"])[0],
        "verification": bool(progress.get("verification", True)),
        "verified_nebius_live_trace": True,
        "started": progress.get("started") or case.get("created", ""),
        "is_active": False,
        "notes": {"mode": "verified_nebius_live_replay"},
        "checklist": checklist_items,
        "checklist_summary": checklist_summary,
        "facts": facts,
        "rejected_facts_count": len(case.get("rejected_facts") or []),
        "privileged_count": len(privileged_ids),
        "flags": flags,
        "signature_checks": signature_checks,
        "signature_authenticity_warning": signature_authenticity_warning,
        "damages": damages,
        "requests": requests,
        "memo": memo,
        "trace": trace,
        "documents": documents,
        "run_report": run_report,
    }


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Usage: python3 scripts/export_live_replay.py <run_id>", file=sys.stderr)
        return 2
    from agent_kit.run_report import write_run_report  # noqa: E402
    from reporting import load_run  # noqa: E402

    run_id = argv[1].strip()
    loaded = load_run(AGENT_ROOT, run_id)
    json_path, md_path, report = write_run_report(AGENT_ROOT, run_id)

    out_dir = REPO_ROOT / "docs" / "live_runs"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{run_id}_run_report.json").write_text(
        json_path.read_text(encoding="utf-8"), encoding="utf-8"
    )
    (out_dir / f"{run_id}_run_report.md").write_text(
        md_path.read_text(encoding="utf-8"), encoding="utf-8"
    )

    replay_payload = build_replay_snapshot(
        run_id=run_id,
        progress=loaded["progress"],
        case=loaded["case"],
        damages=loaded["damages"],
        run_report=report,
    )
    replay_path = out_dir / "latest_replay.json"
    replay_path.write_text(
        json.dumps(replay_payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"Exported Verified Replay trace to {replay_path}")
    print(f"Exported RunReport JSON/MD to {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
