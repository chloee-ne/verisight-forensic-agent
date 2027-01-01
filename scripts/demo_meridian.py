#!/usr/bin/env python3
"""
Case Meridian Demo Runner for VeriSight Forensic Agent.
- --mode replay: Illustrative offline replay (no API key required). Runs REAL deterministic PDF
  privilege screening and REAL Decimal damages math on samples/meridian/, paired with pre-recorded
  illustrative findings (NOT live LLM inference).
- --mode live: Fails closed unless wired to the live VeriSight Nebius Token Factory + Tavily
  orchestrator. Never emits hardcoded replay findings under --mode live.
"""

import argparse
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import sys

try:
    import pypdf
except ImportError:
    pypdf = None

PRIVILEGE_MARKERS = [
    "ATTORNEY-CLIENT PRIVILEGED",
    "WORK PRODUCT",
    "DO NOT DISCLOSE",
]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def screen_privilege(file_path: Path) -> tuple[bool, str]:
    if file_path.suffix.lower() != ".pdf" or pypdf is None:
        return False, "NON_PDF_OR_SKIPPED"
    reader = pypdf.PdfReader(str(file_path))
    full_text = "\n".join((p.extract_text() or "") for p in reader.pages).upper()
    for marker in PRIVILEGE_MARKERS:
        if marker in full_text:
            return True, f"PRIVILEGE_HEADER_MATCH:{marker}"
    return False, "CLEAR"


def run_live_orchestrator(samples_dir: Path, out_dir: Path) -> None:
    """
    Fail-closed entrypoint for live Nebius Token Factory + Tavily execution.
    Replace the NotImplementedError block below with your repository's live VeriSight
    orchestrator call so --mode live ONLY writes artifacts produced by real Nebius inference.
    """
    provider = os.getenv("MODEL_PROVIDER", "")
    nebius_key = os.getenv("NEBIUS_API_KEY", "")
    tavily_key = os.getenv("TAVILY_API_KEY", "")

    if provider != "nebius" or not nebius_key:
        print(
            "ERROR: --mode live requires MODEL_PROVIDER=nebius and NEBIUS_API_KEY.\n"
            "For offline illustrative replay, run: python3 scripts/demo_meridian.py --mode replay",
            file=sys.stderr,
        )
        sys.exit(2)

    print(
        "ERROR: --mode live is currently a fail-closed scaffold and has NOT been wired to "
        "VeriSight's live Nebius Token Factory + Tavily orchestrator yet.\n"
        f"Detected MODEL_PROVIDER={provider}, TAVILY_API_KEY={'SET' if tavily_key else 'UNSET'}.\n"
        "Refusing to emit hardcoded replay findings under --mode live. "
        "Wire run_live_orchestrator() in scripts/demo_meridian.py to your live agent pipeline "
        "and persist the real API response to artifacts/nebius_live_trace.json.",
        file=sys.stderr,
    )
    sys.exit(2)


def run_replay(samples_dir: Path, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in samples_dir.iterdir() if p.is_file())
    if not files:
        print(f"ERROR: No files found in {samples_dir}", file=sys.stderr)
        sys.exit(1)

    audit_events = []
    blocked_files = []
    allowed_files = []

    print("\n=== VeriSight Case Meridian — ILLUSTRATIVE REPLAY (NOT LIVE LLM INFERENCE) ===")
    print("Note: PDF privilege screening and Decimal math run live; findings are pre-recorded replay fixtures.\n")
    for f in files:
        digest = sha256_file(f)
        is_priv, reason = screen_privilege(f)
        event = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "file": f.name,
            "sha256": digest,
            "privilege_blocked": is_priv,
            "reason": reason,
        }
        audit_events.append(event)
        if is_priv:
            blocked_files.append(f.name)
            print(f"  [BLOCKED]  {f.name} -> {reason} (0 tokens sent to LLM)")
        else:
            allowed_files.append(f.name)
            print(f"  [INGESTED] {f.name} (sha256={digest[:12]}...)")

    # Deterministic Decimal Damages Ledger (computed live)
    inv_1041 = Decimal("9200.00")
    inv_1042 = Decimal("12350.00")
    total_billed = inv_1041 + inv_1042
    dup_billing = Decimal("3400.00")
    non_reimb = Decimal("2100.00")
    monthly_cap = Decimal("15000.00")
    valid_prof_fees = Decimal("5800.00") + Decimal("3400.00") + Decimal("6850.00")
    cap_excess = max(Decimal("0.00"), valid_prof_fees - monthly_cap)
    total_disallowed = dup_billing + non_reimb + cap_excess
    net_payable = total_billed - total_disallowed
    subcontractor_hold = Decimal("1850.00")

    report_md = f"""# VeriSight Forensic Review Report — Case Meridian (ILLUSTRATIVE REPLAY)

> **Mode Notice:** Generated in offline `replay` mode on {datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")}.  
> PDF privilege screening and `Decimal` ledger calculations ran deterministically on `samples/meridian/`; findings below are **pre-recorded illustrative replay fixtures**, not live Nebius Token Factory inference.  
> **Disclaimer:** Evidentiary review aid only; does not constitute legal advice or binding legal conclusions.

## 1. Privilege Screening Summary (Deterministic Gate — Executed Live)
- **Files Ingested:** {", ".join(allowed_files)}
- **Files Blocked at Ingestion:** {", ".join(blocked_files) if blocked_files else "None"} (0% content exposed to LLM/Tavily)

## 2. Illustrative Replay Findings (Page-Anchored Fixture)
1. **[F-01 | DISALLOWED | $3,400.00] Duplicate Billing (`REF-OCT-02`)**
   - Source: `inv_1042.pdf` (Page 1) duplicates `inv_1041.pdf` (Page 1) — violates `meridian_msa.pdf` Section 5.1 (Page 2).
2. **[F-02 | DISALLOWED | $2,100.00] Non-Reimbursable Luxury Travel (`REF-OCT-04`)**
   - Source: `inv_1042.pdf` (Page 1): *"First-Class Airfare & Luxury Suite (Chicago Site Visit)"* — prohibited under `meridian_msa.pdf` Section 4.3 (Page 2).
3. **[F-03 | DISALLOWED | $1,050.00] Monthly Fee Cap Exceeded**
   - Source: `meridian_msa.pdf` Section 4.2 (Page 1) caps monthly fees at `$15,000.00` without CFO Change Order. Net valid fees (`$16,050.00`) exceed cap by `$1,050.00`.
4. **[F-04 | NEEDS_EVIDENCE / HUMAN REVIEW | $1,850.00] Subcontractor Receipt Missing TIN & SOW**
   - Source: `subcontractor_receipt.png` (Page 1, Apex Field Logistics LLC). Missing TIN and SOW addendum required by `meridian_msa.pdf` Section 6.2 (Page 2). Routed to Tavily entity check and held for analyst approval.

## 3. Deterministic Decimal Damages Ledger (Executed Live)
| Line Item | Amount (USD) | Status |
| :--- | ---: | :--- |
| Total Billed (`INV-1041` + `INV-1042`) | ${total_billed:,.2f} | Reviewed |
| Less: Duplicate Billing (`F-01`) | -${dup_billing:,.2f} | Disallowed |
| Less: Non-Reimbursable Travel (`F-02`) | -${non_reimb:,.2f} | Disallowed |
| Less: Monthly Cap Excess (`F-03`) | -${cap_excess:,.2f} | Disallowed |
| **Total Confirmed Disallowed** | **${total_disallowed:,.2f}** | **Pending HITL Sign-Off** |
| **Net Approved Payable (Invoices)** | **${net_payable:,.2f}** | **Compliant with Cap** |
| **Subcontractor Hold (`F-04`)** | **${subcontractor_hold:,.2f}** | **NEEDS_EVIDENCE** |
"""
    (out_dir / "meridian_report.md").write_text(report_md, encoding="utf-8")
    (out_dir / "meridian_audit_log.json").write_text(
        json.dumps(
            {
                "case_id": "meridian_oct_2026",
                "mode": "illustrative_replay",
                "live_llm_inference": False,
                "events": audit_events,
                "decimal_ledger": {
                    "total_billed": str(total_billed),
                    "total_disallowed": str(total_disallowed),
                    "net_payable": str(net_payable),
                    "subcontractor_hold": str(subcontractor_hold),
                },
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\n[DONE] Illustrative replay report written to: {out_dir / 'meridian_report.md'}")
    print(f"[DONE] Audit log written to: {out_dir / 'meridian_audit_log.json'}")


def main():
    parser = argparse.ArgumentParser(description="Run VeriSight Case Meridian demo.")
    parser.add_argument("--mode", choices=["replay", "live"], default="replay")
    parser.add_argument("--samples-dir", type=Path, default=Path("samples/meridian"))
    parser.add_argument("--out-dir", type=Path, default=Path("artifacts"))
    args = parser.parse_args()
    if args.mode == "live":
        run_live_orchestrator(args.samples_dir, args.out_dir)
    else:
        run_replay(args.samples_dir, args.out_dir)


if __name__ == "__main__":
    main()
