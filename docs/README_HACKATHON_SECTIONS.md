# VeriSight Forensic Agent — Hackathon Submission Sections (Aligned to `cases/meridian-invoice-audit`)

> Drop-in sections for root `README.md`. All commands and figures match the repository's native Case Meridian (`cases/meridian-invoice-audit/`), ground truth (`ground_truth/meridian-invoice-audit.json`), live agent (`agent/legal_agent`), and report exporter (`run_forensics_and_export.py`).

---

## Execution Modes: Static Preview vs. Saved Export vs. Live Nebius Inference

VeriSight clearly distinguishes between static previews, deterministic exports of saved runs, and live Nebius Token Factory inference:

| Mode | Command / Surface | What Executes | Purpose |
| :--- | :--- | :--- | :--- |
| **Static UI Preview** | GitHub Pages (`docs/index.html`) | Sample UI data only (no live agent calls) | Interactive preview of the reviewer interface |
| **Saved Run HTML Dossier Export** | `make export-report RUN_ID=<id>` | Deterministic export via `run_forensics_and_export.py` (no model calls) | Generate auditable HTML dossier from one exact saved run |
| **Live Stack Smoke Test** | `make verify-stack` | Live **Nebius Token Factory (`nvidia/Nemotron-3.5-Super-VL`)** multimodal check + **Tavily Search & Extract** (`agent/scripts/verify_hackathon_stack.py`) | Verify API connectivity, vision parsing, and statutory retrieval |
| **Live End-to-End Investigation** | `MODEL_PROVIDER=nebius make demo-meridian-live` | Full **VeriSight Agent (`agent/legal_agent`)** running live on Nebius Token Factory + Tavily | End-to-end forensic investigation, verification gates, and audit logging |

> **GitHub Pages Disclosure:** Display at the top of `docs/index.html`:  
> *"Static UI Preview (Sample Data) — This hosted preview does not run live model inference. To run VeriSight end-to-end on Nebius Token Factory + Tavily, execute `make verify-stack` and `make demo-meridian-live` locally."*

## Featured Demo Case: `cases/meridian-invoice-audit`

Case Meridian is a self-contained commercial freight billing dispute (`cases/meridian-invoice-audit/`, independent ground truth in `ground_truth/meridian-invoice-audit.json`) exercising every core VeriSight control:

- **Contract Cap & Overbilling (`Decimal` Engine):** Master Freight Services Agreement (`MERIDIAN-0001`) sets an **\$88,000** quarterly surcharge cap and **12%** fuel surcharge ceiling. `APEX-0002` claims **\$142,500** (**\$54,500** / `1.62x` over cap) and rebills **\$3,607.50** on `INV-8841-B` already billed on `INV-8841-A` (`APEX-0001`) and paid under protest on October 30, 2026 (`MERIDIAN-0002`).
- **Multimodal Visual Screening (`nvidia/Nemotron-3.5-Super-VL`):** Visually screens the disputed **R. Alvarez** signature on `POD-4419` (`APEX-0003` p. 1) against the reference specimen (`MERIDIAN-0004` p. 1).
- **Live Statutory Cross-Check (Tavily Search & Extract):** Ties Delaware governing law (`MERIDIAN-0001`) prejudgment interest calculations to retrieved public statutory sources rather than model assumptions (see `docs/tavily_live_smoke_test.json`).
- **Privilege Exclusion & Human Escalation:** Flags and excludes privileged outside-counsel email (`MERIDIAN-0005`) from non-privileged facts/damages, and escalates missing third-party GPS/gate logs for human review.

## Quickstart Commands (Root `Makefile`)

```bash
# 1. Run preflight checks & unit/verification test suite (no API key required)
make preflight
make test

# 2. Verify live Nebius Token Factory (Nemotron-3.5-Super-VL) + Tavily Search/Extract
export MODEL_PROVIDER=nebius
export NEBIUS_API_KEY="your-nebius-key"
export TAVILY_API_KEY="your-tavily-key"
make verify-stack

# 3. Run live end-to-end investigation on Nebius Token Factory
make demo-meridian-live

# 4. Export auditable HTML dossier from the exact saved run ID
make export-report RUN_ID=<your_saved_run_id>
```

## Evaluation & Verification Discipline

VeriSight separates **deterministic verification-gate checks** (`agent/verification/`) from **model extraction accuracy** (`agent/benchmark/`). Single-finding gate checks are never presented as general AI accuracy. Run the repository's native benchmark suite via:

```bash
make eval-benchmark
```

For live ablation comparing baseline vs. verification-gated runs once `NEBIUS_API_KEY` is configured, see `agent/benchmark/run_live_ablation.py` and `ground_truth/meridian-invoice-audit.json`.

## What Was Built for This Hackathon

Building on an earlier document-review prototype, this hackathon release adds:
- Direct **Nebius Token Factory** integration (`MODEL_PROVIDER=nebius`) with multimodal **NVIDIA Nemotron-3.5-Super-VL** for visual document/signature screening (`agent/agent_kit/client.py`, `agent/scripts/verify_hackathon_stack.py`).
- **Tavily Search & Extract** external source verification with explicit approval controls (`agent/agent_kit/tools/`, `docs/tavily_live_smoke_test.json`).
- **Case Meridian (`cases/meridian-invoice-audit`)** commercial freight billing dispute pack + independent ground truth (`ground_truth/meridian-invoice-audit.json`).
- Hardened privilege exclusion, deterministic `Decimal` damages quantification, maker-checker approval, and tamper-evident audit logging (`agent/verification/`, `agent/agent_kit/audit.py`).

## Scope & Legal Disclaimer

VeriSight is an **evidentiary document-review and financial reconciliation aid** designed to surface page-anchored citations, flag billing anomalies, and preserve an auditable decision trail for human reviewers. **VeriSight does not provide legal advice, forensic accounting certification, or binding legal conclusions.** All findings, privilege determinations, visual signature screenings, and damages figures require independent verification by qualified legal counsel or licensed professionals.
