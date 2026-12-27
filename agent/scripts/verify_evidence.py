#!/usr/bin/env python3
"""Recheck recorded evidence facts against source files and cached transcripts."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent_kit.audit import AuditIntegrityError  # noqa: E402
from agent_kit.case_record import CaseRecord  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_id", help="case run ID to verify")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="return failure when legacy facts without source-bound provenance are present",
    )
    args = parser.parse_args()
    case_path = ROOT / "workspace" / "case_records" / f"{args.run_id}.json"
    if not case_path.is_file():
        parser.error(f"no case record for {args.run_id}")

    try:
        # This command is intentionally offline. Remote WORM verification is a
        # separate explicit operation: ./helper audit-verify RUN_ID.
        os.environ["AUDIT_REMOTE_REQUIRED"] = "off"
        case = CaseRecord(ROOT, args.run_id)
        result = case.verify_evidence_provenance()
        result["remote_audit_verification"] = "not_performed_by_offline_command"
    except (AuditIntegrityError, OSError, ValueError) as error:
        parser.error(f"evidence provenance verification failed: {error}")

    print(json.dumps(result, indent=2, ensure_ascii=False))
    if result["status"] == "failed":
        return 1
    if args.strict and result["legacy_facts_unbound"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
