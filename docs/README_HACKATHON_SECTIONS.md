# VeriSight Forensic Agent — Hackathon Submission Sections (Drop-In for `README.md`)

> Paste or merge the sections below directly into your root `README.md`. Replace bracketed placeholders (e.g., `[Live Run Date]`, `[Exact Model ID]`) once you execute your live Nebius Token Factory run.

---

## Live Mode vs. Simulated UI Preview

VeriSight separates **interactive UI previews**, **reproducible local replay**, and **live Nebius Token Factory inference** so reviewers can inspect the full forensic workflow immediately without credentials while keeping live model proof verifiable and distinct.

| Mode | Command / Surface | Inference Backend | Intended Use |
| :--- | :--- | :--- | :--- |
| **Simulated UI Preview** | GitHub Pages Demo | Static sample JSON (no live agent execution) | Quick visual walkthrough of the reviewer interface |
| **Local Replay Demo (No API Key)** | `make demo-meridian` | Recorded Case Meridian trace (`--mode replay`) | One-command offline verification of pipeline, `Decimal` math, privilege gate, and report output |
| **Live End-to-End Run** | `MODEL_PROVIDER=nebius make demo-meridian-live` | **Nebius Token Factory (Nemotron Multimodal)** + **Tavily Search/Extract** | Real end-to-end forensic extraction, verification, and trace logging (`artifacts/nebius_live_trace.json`) |

> **UI Preview Disclosure:** Add this banner at the top of the GitHub Pages preview UI:  
> *"Simulated UI Preview (Sample Data) — This static interface replays pre-recorded sample artifacts. For live Nebius Token Factory + Tavily inference, run `MODEL_PROVIDER=nebius make demo-meridian-live` locally or inspect `artifacts/nebius_live_trace.json`."*

## One-Command Case Meridian Demo

Case Meridian is a focused 5-document financial dispute pack (`samples/meridian/`) covering a Master Services Agreement (`meridian_msa.pdf`), two vendor invoices (`inv_1041.pdf`, `inv_1042.pdf`), a privileged legal memo (`counsel_memo_privileged.pdf`), and a scanned subcontractor receipt (`subcontractor_receipt.png`).

### Run Instantly Without API Keys (Replay Mode)

```bash
python3 scripts/demo_meridian.py --mode replay
```

This runs the deterministic verification pipeline on Case Meridian and outputs:
- `artifacts/meridian_report.md` — Page-anchored findings, `Decimal` damages breakdown (`$6,550.00` disallowed, `$1,850.00` held for human review), and HITL approval block.
- `artifacts/meridian_audit_log.json` — Ingestion hashes, privilege-block record (`PRIV-MERIDIAN-9942`), and decision trail.

### Run Live on Nebius Token Factory + Tavily

```bash
export MODEL_PROVIDER=nebius
export NEBIUS_API_KEY="your-nebius-key"
export TAVILY_API_KEY="your-tavily-key"
python3 scripts/demo_meridian.py --mode live
```

## Two-Tier Evaluation Benchmark (Model Accuracy vs. Verification Gate)

VeriSight explicitly separates **raw model extraction quality** from **deterministic verification-gate enforcement**. We do not report single-finding gate checks (`n=1`) as general AI accuracy.

Run the benchmark harness against independent ground truth (`eval/meridian_ground_truth.json`):

```bash
python3 eval/run_benchmark.py \
  --ground-truth eval/meridian_ground_truth.json \
  --raw eval/sample_raw_model_output.json \
  --gated eval/sample_post_gate_output.json
```

| Evaluation Metric | Raw Model Output (Pre-Gate) | Post-Verification Gate (Full Pipeline) | Verification Layer |
| :--- | :--- | :--- | :--- |
| **Quote & Page Grounding** *(exact quote + 1-indexed page)* | `[Run live to populate — sample replay: 50.0% (3/6)]` | `[Run live to populate — sample replay: 100.0% (5/5)]` | Nemotron + Deterministic Page Verifier |
| **Finding Support Precision / Recall** *(labeled ground truth, `n = 5` core findings)* | `[Sample replay: P=66.7%, R=80.0%]` | `[Sample replay: P=100.0%, R=100.0%]` | Ground-Truth Label Matching |
| **Privilege Leakage Rate** *(canary `PRIV-MERIDIAN-9942` + protected terms)* | `[Sample replay: 3 canary leaks]` | `0 / 5 checks (0.0%)` | Deterministic Privilege Gate |
| **Decimal Damages Accuracy** *(exact match to `$0.01`)* | `[Sample replay: $6,450.00 — off by $100.00]` | `$6,550.00` (exact match, `$0.00` delta) | Deterministic `Decimal` Engine |
| **Evidence-Gap / HITL Escalation** *(`subcontractor_receipt.png`)* | `[Sample replay: auto-flagged]` | Correctly routed to `NEEDS_EVIDENCE` (`$1,850.00` hold) | Tavily Check + HITL Gate |

*Note: Replace the `[Sample replay: ...]` cells with output from `eval/run_benchmark.py` using your live `MODEL_PROVIDER=nebius` run artifact and commit the JSON trace under `artifacts/nebius_live_trace.json`.*

## What Was Built for This Hackathon

VeriSight started from an earlier document-review prototype. During this hackathon, we built and validated the following components specifically for verifiable forensic investigation:

- **Nebius Token Factory + Multimodal Nemotron Integration:** Added direct Nebius Token Factory provider routing (`MODEL_PROVIDER=nebius`) with multimodal document/image extraction for scanned receipts (`subcontractor_receipt.png`).
- **Tavily Search & Extract Second-Source Verification:** Integrated external entity/corroboration lookups when internal records lack required supporting documentation (e.g., missing vendor TIN / SOW addendum).
- **Deterministic Privilege Gate & Audit Trail:** Implemented ingestion-time privilege screening (`ATTORNEY-CLIENT PRIVILEGED` detection with cryptographic file hashing and zero-leakage enforcement) plus structured audit logs.
- **Exact `Decimal` Damages Engine & HITL Escalation:** Replaced floating-point LLM arithmetic with deterministic `Decimal` reconciliation against contract caps and duplicate line items, paired with explicit human-in-the-loop approval states.
- **Case Meridian Fixture & Two-Tier Benchmark Harness:** Authored the 5-document Meridian dispute pack, independent ground truth (`eval/meridian_ground_truth.json`), and automated evaluation harness separating model extraction accuracy from gate enforcement.

## Scope & Legal Disclaimer

VeriSight is an **evidentiary document-review and financial reconciliation aid** designed to help analysts locate page-anchored citations, flag potential billing anomalies, and maintain an audit trail for human review. **VeriSight does not provide legal advice, forensic accounting certification, or binding legal conclusions.** All findings, privilege flags, and monetary calculations require independent verification by qualified legal counsel or licensed financial professionals before use in any dispute, arbitration, or litigation.
