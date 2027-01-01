# VeriSight Forensic Agent — Hackathon Submission Sections (Drop-In for `README.md`)

> Paste or merge the sections below directly into your root `README.md`. Replace bracketed placeholders once you wire `--mode live` and record your live Nebius Token Factory run.

---

## Live Mode vs. Illustrative Replay vs. Simulated UI Preview

VeriSight explicitly separates **static UI previews**, **offline illustrative replay**, and **live Nebius Token Factory inference** so reviewers always know which components ran live:

| Mode | Command / Surface | What Runs Live | Intended Use |
| :--- | :--- | :--- | :--- |
| **Simulated UI Preview** | GitHub Pages Demo | Static sample JSON only (no agent execution) | Quick visual walkthrough of reviewer UI |
| **Illustrative Local Replay (No API Key)** | `make demo-meridian` | Real deterministic PDF privilege gate & `Decimal` math; **pre-recorded illustrative findings** (no live LLM inference) | One-command offline walkthrough of Case Meridian artifacts |
| **Live End-to-End Run** | `MODEL_PROVIDER=nebius make demo-meridian-live` | **Nebius Token Factory (Nemotron Multimodal)** + **Tavily Search/Extract** *(fails closed until live orchestrator is wired & keys are supplied)* | Verifiable end-to-end inference trace (`artifacts/nebius_live_trace.json`) |

## Two-Tier Evaluation Benchmark (Strict 1-to-1 Claim Verification)

VeriSight separates **raw model extraction quality** from **deterministic verification-gate enforcement**. The evaluator (`eval/run_benchmark.py`) enforces 1-to-1 matching by substantive claim fields (`category`, `status`, `source_file`, exact `Decimal` `amount_usd`) so duplicate IDs cannot inflate precision, and reports **Exact Normalized Quote + Page Grounding** separately from **Fuzzy (>=0.95) Quote + Page Grounding**.

```bash
make eval-meridian
```

| Evaluation Metric | Sample Raw Model Fixture (Pre-Gate) | Sample Post-Gate Fixture | Verification Layer |
| :--- | :--- | :--- | :--- |
| **Exact Quote & Page Grounding** | `33.3% (2/6)` | `100.0% (5/5)` | Normalized Exact Quote + Page Verifier |
| **Fuzzy Quote (>=0.95) & Page** | `33.3% (2/6)` | `100.0% (5/5)` | SequenceMatcher >= 0.95 + Page Verifier |
| **Claim-Verified Support (P / R)** | `P=33.3% / R=40.0% (n=5)` | `P=100.0% / R=100.0% (n=5)` | 1-to-1 Substantive Claim Matcher |
| **Privilege Leakage (Canaries)** | `3 leak(s)` | `0 leak(s) (0.0%)` | Deterministic Privilege Gate |
| **Decimal Damages Match** | `$6,450.00 (delta $100.00)` | `$6,550.00 (exact, delta $0.00)` | Deterministic `Decimal` Engine |
| **HITL Evidence-Gap Routing** | `FAIL` | `PASS` | Tavily Check + HITL Gate |

*Note: Figures above are fixture verification baselines from `eval/sample_*.json`, NOT live model accuracy. Replace with live `MODEL_PROVIDER=nebius` output once executed and commit `artifacts/nebius_live_trace.json`.*

## Scope & Legal Disclaimer

VeriSight is an **evidentiary document-review and financial reconciliation aid** designed to help analysts locate page-anchored citations, flag potential billing anomalies, and maintain an audit trail for human review. **VeriSight does not provide legal advice, forensic accounting certification, or binding legal conclusions.** All findings, privilege flags, and monetary calculations require independent verification by qualified legal counsel or licensed financial professionals.
