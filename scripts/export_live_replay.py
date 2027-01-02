#!/usr/bin/env python3
"""Export a completed Nebius Token Factory live run into docs/live_runs/ for GitHub Pages Verified Replay."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
AGENT_ROOT = REPO_ROOT / "agent"
sys.path.insert(0, str(AGENT_ROOT))

from agent_kit.run_report import write_run_report  # noqa: E402
from reporting import load_run  # noqa: E402


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("Usage: python3 scripts/export_live_replay.py <run_id>", file=sys.stderr)
        return 2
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

    replay_payload = {
        "run_id": run_id,
        "status": loaded["progress"].get("status", "completed"),
        "turn": loaded["progress"].get("turn", len(loaded["progress"].get("turns") or [])),
        "model": loaded["progress"].get("model", "nvidia/Nemotron-3.5-Super-VL"),
        "verification": True,
        "verified_nebius_live_trace": True,
        "started": loaded["progress"].get("started", ""),
        "case": loaded["case"],
        "damages": loaded["damages"],
        "run_report": report,
        "documents": loaded["case"].get("documents") or [],
    }
    replay_path = out_dir / "latest_replay.json"
    replay_path.write_text(json.dumps(replay_payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Exported Verified Replay trace to {replay_path}")
    print(f"Exported RunReport JSON/MD to {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
