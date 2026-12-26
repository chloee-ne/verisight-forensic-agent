#!/usr/bin/env python3
"""Verify the case snapshot against its chained audit journal."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent_kit.audit import AuditIntegrityError  # noqa: E402
from agent_kit.case_record import CaseRecord  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_id", help="case run ID to verify")
    args = parser.parse_args()
    case_path = ROOT / "workspace" / "case_records" / f"{args.run_id}.json"
    if not case_path.is_file():
        parser.error(f"no case record for {args.run_id}")
    try:
        case = CaseRecord(ROOT, args.run_id)
        result = case.audit_status()
    except (AuditIntegrityError, OSError, ValueError) as error:
        parser.error(f"audit verification failed: {error}")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
