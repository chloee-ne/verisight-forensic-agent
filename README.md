# VeriSight AI

### Verifiable Multimodal Forensic Investigation Agent for Legal & Financial Disputes

[![Tests](https://github.com/chloee-ne/verisight-forensic-agent/actions/workflows/tests.yml/badge.svg)](https://github.com/chloee-ne/verisight-forensic-agent/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![UI Preview](https://img.shields.io/badge/Demo-UI%20Preview-0ea5e9)](https://chloee-ne.github.io/verisight-forensic-agent/)
[![Sample Dossier](https://img.shields.io/badge/Report-Two--Stage%20HITL%20Dossier-22c55e)](docs/VeriSight_Forensic_Report.html)

**Plain-English Overview:** Reviewing hundreds of contract and billing PDFs during a dispute is slow, expensive, and risky if an AI invents a single quote. **VeriSight AI** is an investigation assistant that checks every recorded quote against the page it cites, models contractual damages in exact `Decimal` arithmetic, and pauses for human review whenever evidence is missing or confidential. The repository includes two synthetic dispute cases, a static UI preview, and **365+ automated tests** (`335+` in `agent/tests/` and `30` in root `tests/`).

> **UI Preview:** [chloee-ne.github.io/verisight-forensic-agent](https://chloee-ne.github.io/verisight-forensic-agent/) shows the console layout with **embedded placeholder data**. It is not a saved run and does not contain the Northbridge documents. Its controls (including `◀ Prev Step` / `▶ Next Step` / `↻ Auto-Replay`) are simulations. Running `python ui/ui.py` serves the same page at `http://127.0.0.1:8765/preview`.

## What's New During the Nebius AI Builder Hackathon

VeriSight started as a pre-existing forensic verification prototype built around Meta's Responses/Files APIs. During the **Nebius AI Builder Hackathon** submission window, we substantially extended the system for the **Nebius Token Factory + NVIDIA Nemotron 3.5 Super VL + Tavily** stack:

- **Direct Nebius Token Factory Adapter (`agent/agent_kit/client.py`):** Added `MODEL_PROVIDER=nebius` pointing directly to `https://api.tokenfactory.nebius.com/v1/` (no third-party routers) with a full `ChatCompletionsClient` adapter translating tool calling, JSON-mode verification, and multimodal `input_image` payloads.
- **NVIDIA Nemotron 3.5 Super VL Multimodal Pipeline (`document_text.py`, `check_signatures.py`):** Routed PDF page transcription directly through rendered page images for `nvidia/Nemotron-3.5-Super-VL` and added direct Vision-Language signature screening (`screening_mode="vlm_direct"`).
- **Tavily Live External Verification (`verify_external_source.py`):** Built a new forensic tool calling `POST https://api.tavily.com/search` and `POST https://api.tavily.com/extract` with **human-in-the-loop query/URL approval by default** (`TAVILY_REQUIRE_QUERY_APPROVAL=on`), basic local sanity checks on queries and URLs, and an auditable `external_verifications.jsonl` log.
- **Provider-Aware Cryptographic Case Approval (`case_approval.py`):** Fixed `current_case_snapshot()` so signed matter approvals bind to the active provider endpoint (e.g., `https://api.tokenfactory.nebius.com/v1`) instead of hardcoding `api.meta.ai`.
- **Smoke-Test Script & Regression Tests (`verify_hackathon_stack.py`, `test_nebius_tavily.py`):** Added a smoke-test script for Tavily and Nebius, offline regression tests, and a sanitized live Tavily Search/Extract output (`docs/tavily_live_smoke_test.json`). A live Nebius Nemotron 3.5 Super VL run is pending.

## Why VeriSight Exists

In high-stakes e-discovery and forensic accounting, a standard LLM summary that guesses a clause, misquotes a page, or leaks a privileged email is a serious liability. VeriSight replaces blind summarization with an **auditable investigation loop**:

```mermaid
flowchart LR
    A[Case Documents<br/>PDF / Scans] --> B[Plan & Checklist]
    B --> C[Multimodal Analysis<br/>Nebius Nemotron 3.5 Super VL / Meta]
    C --> D[Quote-Linked Facts<br/>SHA-256 + Page Ref]
    C -.-> T[Tavily External Verification<br/>Search + Extract]
    D --> E{Verification &<br/>Privilege Gate}
    E -->|Invalid quote / gap| C
    E -->|Missing evidence| F[HITL Escalation Pause]
    F -->|Reviewer input| C
    E -->|All checks pass| G[Damages Sensitivity +<br/>HTML Dossier & CSV]
```

## Deterministic Verification Gate Illustration (Synthetic Fixture — No LLM Calls)

> **Transparency note:** The table below illustrates VeriSight's rule-based verification and privilege gate on a small synthetic fixture (`agent/benchmark/sample_case.json`, 5 findings / 4 citations, **no live LLM inference**). Because the gate deterministically filters out invalid pages, invented quotes, and privileged documents before admission, 100% precision on the 1 remaining valid finding (`1/1`) demonstrates **gate enforcement**, not live LLM accuracy. Use `run_live_ablation.py --live` below to measure live model performance.

| Evaluation Metric | Unverified Baseline | VeriSight (Verification + Privilege Gate) | Impact |
| :--- | :---: | :---: | :--- |
| Citation Precision | 25.0% (1/4) | **100.0%** (1/1) | Blocks out-of-range pages & invented quotes |
| Finding Traceability | 20.0% (1/5) | **100.0%** (1/1) | 4 ungrounded findings blocked before memo |
| Privileged Document Leaks | 1 violation | **0 violations** | 100% privileged citation suppression |
| Offline Verification Latency | — | **0.59 ms** | Deterministic local audit gate |

**Run a live paired ablation (`VERIFICATION=off` vs `VERIFICATION=on`).** It needs a configured model provider (see the provider note below), Poppler, `EXTERNAL_DATA_PROCESSING_AUTHORIZED=on`, and either a signed case approval or, for these synthetic cases only, `CASE_APPROVAL_REQUIRED=off` in `agent/.env`. No live results are published here yet.

```bash
# Offline check of the gate on the synthetic fixture (no API key, no case documents):
python3 agent/benchmark/run_live_ablation.py --dry-run --markdown

# Live paired ablation on the 21-document Northbridge v. Caldera case:
python3 agent/benchmark/run_live_ablation.py --live --case cases/northbridge-v-caldera --markdown
```

## Two Multi-Domain Case Studies (Generalization Proof)

VeriSight ships with **two distinct synthetic forensic cases**, each paired with held-out `ground_truth/` outside the model-visible folder:

| Case Study | Domain | Corpus | Financial Exposure Modeled | Key Forensic Stress Tests |
| :--- | :--- | :---: | :--- | :--- |
| **1. *Northbridge v. Caldera*** (`cases/northbridge-v-caldera/`) | ERP Go-Live Failure & Fraud Dispute | 21 PDFs/JPGs | **\$4,187,500** MSA Cap vs. **\$9,127,500** Claim (**+\$4,940,000 / 2.18x**) | Status report shows 21 open Sev-1 defects; a week later the UAT exit certification (follow-up evidence) claims all criteria met while listing 9 open (required: 0). Two-checkpoint sample dossier, signature screening |
| **2. *Meridian Logistics v. Apex Freight*** (`cases/meridian-invoice-audit/`) | Commercial Overbilling & Duplicate Invoice Audit | 5 PDFs + Scans | **\$88,000** Quarterly Cap vs. **\$142,500** Billed (**+\$54,500 / 1.62x**) | Duplicate detention invoice (`INV-8841-B`), privileged outside-counsel email suppression (`MERIDIAN-0005`), signature specimen pair for screening |

View the full two-stage HTML report: **[Two-Stage HITL Forensic Dossier](docs/VeriSight_Forensic_Report.html)**

## Signature Screening

`check_signatures.py` compares a signature with a reference specimen that the agent picks and returns a screening verdict for human review. It never authenticates identity.

- **Known miss (Northbridge):** the sample dossier's run compared `CALDERA-00000419` with `NBI-00000204`, a status report with no signature, and returned `UNCLEAR`. A specimen under the same signer's name is on `NBI-00000151` p. 1; that run did not use it.
- **Meridian:** `APEX-0003` and `MERIDIAN-0004` are a specimen pair for trying screening with `enhance_scan=true` and `region_hint="signature_block"`. No saved run result is included.

## 3-Command Quickstart (No API Key Required)

Verify the full test suite (**365+ offline tests**: `30` root tests + `335+` `agent/` tests using `fake_model.py`) and run the quantitative benchmark locally in under 10 seconds:

```bash
git clone https://github.com/chloee-ne/verisight-forensic-agent.git
cd verisight-forensic-agent
python3 -m pip install -r agent/requirements.txt
VERIFICATION=on AUDIT_LOG_HMAC_REQUIRED=off AUDIT_REMOTE_REQUIRED=off python3 -m unittest discover -s tests
(cd agent && VERIFICATION=on AUDIT_LOG_HMAC_REQUIRED=off AUDIT_REMOTE_REQUIRED=off python3 -m unittest discover -s tests)
python3 agent/benchmark/compare_baseline_vs_verisight.py --markdown
```

## Model Provider Settings

VeriSight uses an OpenAI-compatible adapter (`agent/agent_kit/client.py`) so the endpoint and model can be changed without code changes. Set `MODEL_PROVIDER` in `agent/.env`:

| `MODEL_PROVIDER` | Default Model | Default Endpoint | API Mode | Key Env Var |
| :--- | :--- | :--- | :--- | :--- |
| `meta` *(default)* | `muse-spark-1.3` (+ `sam-3.1`) | `https://api.meta.ai/v1` | Responses + Files | `MODEL_API_KEY` |
| `nebius` | `nvidia/Nemotron-3.5-Super-VL` | `https://api.tokenfactory.nebius.com/v1/` | Chat Completions (multimodal VLM) | `NEBIUS_API_KEY` or `MODEL_API_KEY` |
| `gemini` | `gemini-2.5-flash` | `https://generativelanguage.googleapis.com/v1beta/openai/` | Responses | `MODEL_API_KEY` or `GEMINI_API_KEY` |
| `openai` | `gpt-4.1` | `https://api.openai.com/v1` | Responses | `MODEL_API_KEY` or `OPENAI_API_KEY` |
| `ollama` | `llama3.2-vision` | `http://127.0.0.1:11434/v1` | Responses | None required (local) |
| `custom` | `MODEL_API_MODEL` | `MODEL_API_BASE_URL` | `MODEL_API_MODE` | `MODEL_API_KEY` |

### Nebius Token Factory, NVIDIA Nemotron 3.5 Super VL & Tavily Integration

VeriSight includes first-class support for the **Nebius Token Factory + NVIDIA + Tavily** stack:

- **Direct Nebius Token Factory Inference (`MODEL_PROVIDER=nebius`):** Calls `https://api.tokenfactory.nebius.com/v1/chat/completions` directly (no third-party routers) via `ChatCompletionsClient` in `agent/agent_kit/client.py`, translating VeriSight's tool-calling loop, JSON-mode verification, and base64 page images seamlessly to OpenAI Chat Completions.
- **NVIDIA Nemotron 3.5 Super VL (`nvidia/Nemotron-3.5-Super-VL`, hosted on Nebius Token Factory):** Powers multimodal PDF page transcription (`agent/agent_kit/document_text.py` routes directly to rendered page images rather than Meta's Files API), ReAct investigation tool calling, independent claim verification, and direct Vision-Language signature screening (`screening_mode="vlm_direct"` in `check_signatures.py`).
- **Tavily Live External Verification (`verify_external_source.py`):** Automatically enabled when `TAVILY_API_KEY` is set. Calls **Tavily Search** (`POST https://api.tavily.com/search`) and **Tavily Extract** (`POST https://api.tavily.com/extract`) to cross-check public statutory pre-judgment interest rates, GAAP/ASC standards, and public corporate/regulatory filings, with **human approval required for every query and URL by default** (`TAVILY_REQUIRE_QUERY_APPROVAL=on`), basic local sanity checks, and an auditable `external_verifications.jsonl` log.

```bash
# Quick live check of Tavily Search/Extract and Nebius Token Factory (NVIDIA Nemotron 3.5 Super VL):
export TAVILY_API_KEY="tvly-..."
export MODEL_PROVIDER="nebius"
export NEBIUS_API_KEY="v1...."
python3 agent/scripts/verify_hackathon_stack.py
```

> **Verification scope:** The `nebius` Chat Completions adapter, multimodal `input_image` → `image_url` conversion, direct VLM signature screening, and Tavily `/search` + `/extract` integration are covered by automated unit tests (`agent/tests/test_nebius_tavily.py`). Live API runs require your own `NEBIUS_API_KEY` and `TAVILY_API_KEY`; the `gemini` preset remains unverified against Google's OpenAI-compatibility endpoint.

## Repository Architecture

The active Python application lives under a single runtime root: `agent/`.

| Path | Responsibility |
| :--- | :--- |
| `agent/legal_agent/` | ReAct investigation loop and system instructions |
| `agent/agent_kit/` | Case records, multi-provider client, SHA-256 audit chain, and 11 forensic tools (including optional Tavily external verification) |
| `agent/verification/` | Independent claim, checklist, memo, and evidence-request verification layer |
| `agent/benchmark/` | Offline citation/claim/memo evaluators, Baseline vs. VeriSight comparison, and `run_live_ablation.py` |
| `agent/tests/` | Unit test suite (`fake_model.py`, security controls, damages modeling, multi-provider & Case #2 tests) |
| `cases/` | Two synthetic demonstration cases (`northbridge-v-caldera/` & `meridian-invoice-audit/`) |
| `ground_truth/` | Held-out evaluation references (isolated from model-visible case folders) |
| `docs/` | Interactive GitHub Pages preview (`index.html`), two-stage sample dossier, visual assets, and `governance/` security runbooks |
| `benchmark/` & `world/` | Independent validation annotation templates and Case #1 follow-up evidence generation utilities |
| `ui/` | Local Agent Console (`ui.py`, serves live console at `/` and Interactive Workspace at `/preview`) |
| `integrations/agensi/` | Separate Agensi Skill marketplace bundle |
| `scripts/` | Repo build utilities (`build_verisight_skill_zip.py`) |

## Running a Live Investigation

From `agent/`:

```bash
cp .env.example .env          # Configure MODEL_PROVIDER and API key
./helper setup                # Initialize venv, workspace, and provider connectivity check
./helper run --turns 30       # Start an investigation
./helper review RUN_ID --approve
./helper verify RUN_ID --memo
```

For full security, signed matter approval, OIDC reviewer setup, privilege cleanup, and production-readiness checklists, see [VERIFICATION.md](VERIFICATION.md), [ESCALATION_RULES.md](ESCALATION_RULES.md), [CASE_APPROVAL.md](docs/governance/CASE_APPROVAL.md), [REVIEWER_AUTH.md](docs/governance/REVIEWER_AUTH.md), and [PRODUCTION_READINESS.md](docs/governance/PRODUCTION_READINESS.md).

## Key Engineering Contributions & Acknowledgments

Built as an independent portfolio and hackathon project starting from a Meta Global AI Developer Hackathon workshop scaffold, with the following original architecture and extensions:
- **Multi-Provider & Nebius/Tavily Stack:** direct Nebius Token Factory Chat Completions adapter (`nvidia/Nemotron-3.5-Super-VL`), provider-aware signed case approval (`case_approval.py`), presets for Meta, Gemini, OpenAI, Ollama, and custom endpoints (`agent/agent_kit/client.py`), plus live Tavily Search & Extract verification (`agent/agent_kit/tools/verify_external_source.py`).
- **Forensic Accounting & Sensitivity Engine:** Exact `Decimal` liability-cap modeling, 3-scenario sensitivity matrix, direct vs. consequential decomposition, simple pre-judgment interest, and audit-ready CSV reconciliation (`agent/agent_kit/tools/quantify_damages.py`).
- **Quantitative Verification & Ablation Suite:** Deterministic Baseline vs. VeriSight comparison (`compare_baseline_vs_verisight.py`) and paired live ablation runner (`run_live_ablation.py`).
- **Multi-Domain Generalization & Visual Screening:** Second complete synthetic dispute (*Meridian Logistics v. Apex Freight*) with held-out ground truth, plus optional scan autocontrast & `signature_block` cropping (`check_signatures.py`).
- **UI Preview & Two-Stage HITL Dossier:** step-by-step trace replay on placeholder data, sample HTML/CSV exports on GitHub Pages, local `/preview` sync, and 365+ automated unit/integration tests.

## License & Prototype Notice

Licensed under the **[MIT License](LICENSE)** (see [LICENSE_STATUS.md](LICENSE_STATUS.md)). VeriSight AI is an open-source research, hackathon, and portfolio prototype; it is **not** production-approved for confidential/restricted legal matters and does not constitute legal or accounting advice.
