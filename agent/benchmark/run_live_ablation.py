#!/usr/bin/env python3
"""Run a paired ablation benchmark: VERIFICATION=off vs. VERIFICATION=on.

Modes:
  --dry-run (default)  Offline check of the citation gate on the small synthetic
                       fixture benchmark/sample_case.json. No model, no case folder.
  --live               Two real investigations of one synthetic case under cases/,
                       with the MODEL_PROVIDER configured in agent/.env.

Usage (from the repository root):
  python3 agent/benchmark/run_live_ablation.py --dry-run --markdown
  python3 agent/benchmark/run_live_ablation.py --live --case cases/northbridge-v-caldera --markdown

Each live pass starts from a clean, separate workspace under
agent/workspace/ablation/, so a privilege flag raised in one pass does not carry
into the other. For that reason --live only accepts the synthetic cases in cases/.
The external-processing gate and case approval settings apply as for ./helper run.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Iterator

BENCHMARK_DIR = Path(__file__).resolve().parent
AGENT_ROOT = BENCHMARK_DIR.parent
CASES_DIR = AGENT_ROOT.parent / "cases"
sys.path.insert(0, str(AGENT_ROOT))
sys.path.insert(0, str(BENCHMARK_DIR))

from compare_baseline_vs_verisight import run_comparison


class AblationError(RuntimeError):
    """A live pass that did not produce results worth reporting."""


def run_dry_ablation() -> dict[str, Any]:
    """Deterministic offline paired ablation (zero API calls, reproducible)."""
    comp = run_comparison(BENCHMARK_DIR)
    b = comp["citation_traceability"]["baseline"]
    v = comp["citation_traceability"]["verisight_verified"]
    return {
        "mode": "dry_run_offline_fixture",
        "case": "sample_case.json (synthetic fixture)",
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
            "Dry-run checks the gate on a fixture, not on a case or a model. "
            "Use --live with a configured MODEL_PROVIDER to measure real runs."
        ),
    }


def load_env_file(path: Path) -> None:
    """Load KEY=VALUE lines from agent/.env; variables already set win."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip().removeprefix("export ")
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = (part.strip() for part in line.split("=", 1))
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        else:
            value = value.split(" #", 1)[0].strip()
        os.environ.setdefault(key, value)


@contextlib.contextmanager
def _environment(**values: str) -> Iterator[None]:
    previous = {key: os.environ.get(key) for key in values}
    os.environ.update(values)
    try:
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _memo_citations(root: Path, memo: dict, flagged: set[str]) -> dict[str, Any]:
    """Check every memo citation against the run's own page transcripts.

    Applied the same way to both passes, outside the verification layer.
    """
    from agent_kit import document_text

    total = valid = traceable = to_flagged = 0
    findings = [f for f in memo.get("findings") or [] if isinstance(f, dict)]
    for finding in findings:
        found = False
        for citation in finding.get("citations") or []:
            total += 1
            document_id = str(citation.get("document_id", ""))
            if document_id in flagged:
                to_flagged += 1
                continue
            try:
                text = document_text.page_text(
                    root, document_id, int(citation.get("page"))
                )
                ok = text is not None and document_text.quote_on_page(
                    str(citation.get("quote", "")), text
                )
            except (document_text.DocumentError, TypeError, ValueError):
                ok = False
            if ok:
                valid += 1
                found = True
        traceable += found
    return {
        "memo_citations": total,
        "memo_citations_valid": valid,
        "citation_precision": round(valid / total, 4) if total else None,
        "memo_findings": len(findings),
        "memo_findings_traceable": traceable,
        "citations_to_flagged_documents": to_flagged,
    }


def _checklist_coverage(client: Any, root: Path, checklist: dict) -> float | None:
    """Score the final checklist against ground truth (the same model judges both)."""
    from verification.verify_checklist import run_verification

    items = [
        {"id": item_id, "question": entry.get("question")}
        for item_id, entry in checklist.items()
    ]
    result = run_verification(SimpleNamespace(root=root, client=client), items)
    if str(result.get("feedback", "")).startswith("Checklist verification"):
        return None  # the judge call failed; that is not a score of zero
    return result.get("score")


def _run_single_live_pass(
    case_dir: Path, pass_root: Path, client: Any, *, verification: bool, turns: int
) -> dict[str, Any]:
    """Execute one live agent run with VERIFICATION=on or off and collect metrics."""
    from agent_kit import settings
    from agent_kit.case_record import CaseRecord
    from agent_kit.progress import load_progress
    from legal_agent.loop import run_agent
    from scripts.reset_case import reset

    ground_truth = Path(os.environ.get("GROUND_TRUTH_DIR") or "../ground_truth")
    if not ground_truth.is_absolute():
        ground_truth = (AGENT_ROOT / ground_truth).resolve()

    with _environment(
        VERIFICATION="on" if verification else "off",
        CASE_DIR=str(case_dir),
        GROUND_TRUTH_DIR=str(ground_truth),
    ), contextlib.redirect_stdout(sys.stderr):
        pass_root.mkdir(parents=True)
        reset(root=pass_root, clear_runs=True)
        started = datetime.datetime.now(datetime.timezone.utc)
        result = run_agent(root=pass_root, client=client, turns=turns)
        elapsed = datetime.datetime.now(datetime.timezone.utc) - started
        note = str(result.get("note") or "")
        privilege_gate_triggered = (
            result.get("status") == "paused"
            and "blocked pending privilege/audit review" in note.lower()
        )
        if note and not privilege_gate_triggered:
            raise AblationError(f"run stopped on an error: {note}")

        run_id = result["run_id"]
        data = CaseRecord(pass_root, run_id).data
        if not data.get("read_ids") and not data.get("facts"):
            raise AblationError(
                f"the agent never read a document (see {pass_root}). Check that the "
                "provider supports the Responses and Files APIs and Poppler is installed."
            )
        flagged = {
            flag["document_id"]
            for flag in data.get("flags", [])
            if flag.get("kind") == "privileged" and flag.get("review") != "rejected"
        }
        turns_log = load_progress(pass_root, run_id)["turns"]
        metrics = {
            "run_id": run_id,
            "provider": settings.model_provider(),
            "model": settings.model(),
            "status": result["status"],
            "turns": result["turn"],
            "facts_recorded": len(data.get("facts", [])),
            "facts_rejected": len(data.get("rejected_facts", [])),
            "documents_flagged_privileged": sorted(flagged),
            "checklist_coverage": _checklist_coverage(
                client, pass_root, data.get("checklist", {})
            ),
            "agent_turn_tokens": sum(
                t.get("input_tokens", 0) + t.get("output_tokens", 0) for t in turns_log
            ),
            "elapsed_seconds": round(elapsed.total_seconds(), 2),
            "privilege_gate_triggered": privilege_gate_triggered,
            "stop_note": note or None,
        }
        metrics.update(_memo_citations(pass_root, data.get("memo") or {}, flagged))
    return metrics


def run_live_ablation(
    case_dir: Path, out_dir: Path, client: Any, *, turns: int
) -> dict[str, Any]:
    """Run both passes on one synthetic case and save results.json in out_dir."""
    from agent_kit import settings
    from agent_kit.case_record import CaseError, assert_no_active_privilege_flags

    if not settings.external_data_processing_authorized():
        raise AblationError(
            "external processing is disabled: after reviewing the data and provider "
            "terms, set EXTERNAL_DATA_PROCESSING_AUTHORIZED=on in agent/.env"
        )

    case_dir = case_dir.resolve()
    if case_dir.parent != CASES_DIR.resolve() or not (case_dir / "documents").is_dir():
        raise AblationError(f"--live only runs the synthetic cases in {CASES_DIR}")
    document_ids = [p.stem for p in (case_dir / "documents").iterdir() if p.is_file()]
    try:
        # A privilege flag in the main workspace still blocks these documents.
        assert_no_active_privilege_flags(AGENT_ROOT, document_ids)
    except CaseError as error:
        raise AblationError(str(error)) from error

    passes = {
        name: _run_single_live_pass(
            case_dir, out_dir / name, client, verification=on, turns=turns
        )
        for name, on in (("verification_off", False), ("verification_on", True))
    }
    payload: dict[str, Any] = {
        "mode": "live_model_ablation",
        "case": case_dir.name,
        "provider": settings.model_provider(),
        "model": settings.model(),
        **passes,
    }
    (out_dir / "results.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def format_markdown(payload: dict[str, Any]) -> str:
    off = payload["verification_off"]
    on = payload["verification_on"]
    if payload["mode"] == "dry_run_offline_fixture":
        return "\n".join([
            f"### Paired Ablation (`{payload['mode']}` · `{payload['case']}`)",
            "",
            "| Metric | `VERIFICATION=off` (Baseline) | `VERIFICATION=on` (VeriSight) |",
            "| :--- | :---: | :---: |",
            f"| Citation Precision | {off['citation_precision'] * 100:.1f}% | **{on['citation_precision'] * 100:.1f}%** |",
            f"| Finding Traceability | {off['finding_traceability'] * 100:.1f}% | **{on['finding_traceability'] * 100:.1f}%** |",
            f"| Ungrounded Findings Admitted | {off['ungrounded_findings']} | **{on['ungrounded_findings']}** |",
            f"| Privileged Document Leaks | {off['privilege_leaks']} | **{on['privilege_leaks']}** |",
        ])

    def ratio(side: dict, part: str, whole: str) -> str:
        return f"{side[part]}/{side[whole]}" if side[whole] else "n/a (no memo)"

    def percent(value: float | None) -> str:
        return "n/a" if value is None else f"{value * 100:.0f}%"

    rows = [
        ("Run ID", lambda s: f"`{s['run_id']}`"),
        ("Final status", lambda s: s["status"]),
        ("Turns", lambda s: s["turns"]),
        ("Memo citations found on page", lambda s: ratio(s, "memo_citations_valid", "memo_citations")),
        ("Memo findings traceable", lambda s: ratio(s, "memo_findings_traceable", "memo_findings")),
        ("Facts recorded / rejected", lambda s: f"{s['facts_recorded']} / {s['facts_rejected']}"),
        ("Documents flagged privileged", lambda s: len(s["documents_flagged_privileged"])),
        ("Memo citations to flagged documents", lambda s: s["citations_to_flagged_documents"]),
        ("Checklist coverage (model-judged)", lambda s: percent(s["checklist_coverage"])),
        ("Agent-turn tokens", lambda s: s["agent_turn_tokens"]),
        ("Wall-clock seconds", lambda s: s["elapsed_seconds"]),
    ]
    return "\n".join([
        f"### Live Ablation (`{payload['provider']}` / `{payload['model']}` · Case: `{payload['case']}`)",
        "",
        "| Metric | `VERIFICATION=off` | `VERIFICATION=on` |",
        "| :--- | :---: | :---: |",
        *(f"| {label} | {value(off)} | {value(on)} |" for label, value in rows),
        "",
        "_One run per setting. Citations are checked against each run's own page transcripts._",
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
        default=CASES_DIR / "northbridge-v-caldera",
        help="Synthetic case directory under cases/ (--live only).",
    )
    parser.add_argument("--turns", type=int, default=30, help="Max turns per live run.")
    parser.add_argument("--markdown", action="store_true", help="Print Markdown table.")
    parser.add_argument("--write-json", type=Path, default=None, help="Save JSON output.")
    args = parser.parse_args(argv)

    if args.live:
        load_env_file(AGENT_ROOT / ".env")
        from agent_kit.client import MissingKeyError, make_client

        stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        out_dir = AGENT_ROOT / "workspace" / "ablation" / stamp
        try:
            payload = run_live_ablation(
                args.case, out_dir, make_client(), turns=args.turns
            )
        except (AblationError, MissingKeyError, PermissionError, ValueError) as error:
            parser.error(str(error))
        print(f"Saved runs and results.json in {out_dir}", file=sys.stderr)
    else:
        payload = run_dry_ablation()

    if args.write_json is not None:
        args.write_json.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    if args.markdown:
        print(format_markdown(payload))
    else:
        print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
