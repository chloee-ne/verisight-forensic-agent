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
    if (
        not args.run_id
        or Path(args.run_id).name != args.run_id
        or args.run_id in {".", ".."}
    ):
        parser.error("invalid run ID")

    try:
        # Local-only, non-mutating load: never initialize or contact a remote backend.
        remote_audit_configured = (
            os.environ.get("AUDIT_REMOTE_REQUIRED", "off").strip().lower()
            in {"1", "true", "yes", "on"}
        )
        case = CaseRecord.load_read_only(ROOT, args.run_id)
        result = build_retention_report(
            ROOT,
            case.data,
            args.document,
            audit_integrity=case.audit_integrity,
            audit_hmac_authenticated=case.audit_journal.key is not None,
            remote_audit_configured=remote_audit_configured,
        )
    except (AuditIntegrityError, OSError, ValueError) as error:
        parser.error(f"evidence retention report failed: {error}")

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
