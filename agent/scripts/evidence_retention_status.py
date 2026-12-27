#!/usr/bin/env python3
"""Report local evidence artifact availability and recorded retention actions."""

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
from agent_kit.evidence_retention import build_retention_report  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_id", help="case run ID to inspect")
    parser.add_argument("--document", help="inspect one document ID only")
    args = parser.parse_args()
    case_path = ROOT / "workspace" / "case_records" / f"{args.run_id}.json"
    if not case_path.is_file():
        parser.error(f"no case record for {args.run_id}")

    try:
        # Local-only, non-mutating load: no legacy migration or audit lock-file creation.
        os.environ["AUDIT_REMOTE_REQUIRED"] = "off"
        case = CaseRecord.load_read_only(ROOT, args.run_id)
        result = build_retention_report(
            ROOT, case.data, args.document, audit_integrity=case.audit_integrity
        )
    except (AuditIntegrityError, OSError, ValueError) as error:
        parser.error(f"evidence retention report failed: {error}")

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
