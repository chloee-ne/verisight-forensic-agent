# Verified Nebius Live Run Traces (`docs/live_runs/`)

This folder stores verified live execution traces from **Nebius Token Factory** (`nvidia/Nemotron-3.5-Super-VL` + `nvidia/Nemotron-3_5-Lightning`) and **Tavily REST API** (`/search`, `/extract`, `/research`).

When `latest_replay.json` is present in this directory, the public GitHub Pages workspace (`docs/index.html`) automatically loads it as **REPLAY MODE — VERIFIED NEBIUS LIVE TRACE** with zero API latency and zero risk of exhausting credits during the 29-day judging window.

## How to Populate After a Live Run
```bash
python3 scripts/export_live_replay.py <run_id>
```
This exports `docs/live_runs/latest_replay.json`, `docs/live_runs/<run_id>_run_report.json`, and `docs/live_runs/<run_id>_run_report.md`.
