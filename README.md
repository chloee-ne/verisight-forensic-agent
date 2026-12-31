# VeriSight AI

### Verifiable Multimodal Forensic Investigation Agent for Legal & Financial Disputes

[![Tests](https://github.com/chloee-ne/verisight-forensic-agent/actions/workflows/tests.yml/badge.svg)](https://github.com/chloee-ne/verisight-forensic-agent/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![UI Preview](https://img.shields.io/badge/Demo-UI%20Preview-0ea5e9)](https://chloee-ne.github.io/verisight-forensic-agent/)
[![Sample Dossier](https://img.shields.io/badge/Report-Two--Stage%20HITL%20Dossier-22c55e)](docs/VeriSight_Forensic_Report.html)

**Plain-English Overview:** Reviewing hundreds of contract and billing PDFs during a dispute is slow, expensive, and risky if an AI invents a single quote. **VeriSight AI** is an investigation assistant that checks every recorded quote against the page it cites, models contractual damages in exact `Decimal` arithmetic, and pauses for human review whenever evidence is missing or confidential. The repository includes two synthetic dispute cases, a static UI preview, and **365+ automated tests** (`335+` in `agent/tests/` and `30` in root `tests/`).

> **UI Preview:** [chloee-ne.github.io/verisight-forensic-agent](https://chloee-ne.github.io/verisight-forensic-agent/) shows the console layout with **embedded placeholder data**. It is not a saved run and does not contain the Northbridge documents. Its controls (including `◀ Prev Step` / `▶ Next Step` / `↻ Auto-Replay`) are simulations. Running `python ui/ui.py` serves the same page at `http://127.0.0.1:8765/preview`.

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

## Second reader

The model transcribes pages, so checking a quote against that transcript alone would let it grade its own reading. Before a fact is recorded, VeriSight also compares the figures in the quote with the PDF text layer (`pdftotext`) and, for scans, OCR (`tesseract`, optional). A missing figure refuses the fact. If neither reader is available, the fact is marked `unavailable`. It does not catch two amounts swapped within one page.

## Quickstart (no API key)

Needs Python 3 and Poppler.

```bash
git clone https://github.com/chloee-ne/verisight-forensic-agent.git
cd verisight-forensic-agent
python3 -m pip install -r agent/requirements.txt
(cd agent && VERIFICATION=on AUDIT_LOG_HMAC_REQUIRED=off AUDIT_REMOTE_REQUIRED=off python3 -m unittest discover -s tests)
python3 agent/benchmark/compare_baseline_vs_verisight.py --markdown
```

## Live investigation

From `agent/`:

```bash
cp .env.example .env    # set MODEL_PROVIDER=nebius, NEBIUS_API_KEY, TAVILY_API_KEY
./helper setup
./helper run --turns 30
```

Tavily requests need your approval. For the synthetic cases only, set `REVIEWER_AUTH_REQUIRED=off` to get the terminal prompt. A live run also needs `EXTERNAL_DATA_PROCESSING_AUTHORIZED=on` and a signed case approval (or `CASE_APPROVAL_REQUIRED=off` for synthetic cases).

A live Nemotron run has not been completed yet, and no live model results are published.

## Nebius, Nemotron and Tavily

- **Nebius Token Factory:** called directly at `https://api.tokenfactory.nebius.com/v1/`.
- **NVIDIA Nemotron 3.5 Super VL** (`nvidia/Nemotron-3.5-Super-VL`): page reading, tool calling, claim checks and signature screening.
- **Tavily Search and Extract:** public legal and regulatory lookups, approved by a person and logged. See the [sanitized live output](docs/tavily_live_smoke_test.json).

More: [benchmark, case studies, providers and architecture](docs/DETAILS.md).

## What's New During the Nebius AI Builder Hackathon

VeriSight started as a pre-existing forensic verification prototype built around Meta's Responses/Files APIs. During the **Nebius AI Builder Hackathon** submission window, I substantially extended the system for the **Nebius Token Factory + NVIDIA Nemotron 3.5 Super VL + Tavily** stack:

- **Direct Nebius Token Factory Adapter (`agent/agent_kit/client.py`):** Added `MODEL_PROVIDER=nebius` pointing directly to `https://api.tokenfactory.nebius.com/v1/` (no third-party routers) with a full `ChatCompletionsClient` adapter translating tool calling, JSON-mode verification, and multimodal `input_image` payloads.
- **NVIDIA Nemotron 3.5 Super VL Multimodal Pipeline (`document_text.py`, `check_signatures.py`):** Routed PDF page transcription directly through rendered page images for `nvidia/Nemotron-3.5-Super-VL` and added direct Vision-Language signature screening (`screening_mode="vlm_direct"`).
- **Tavily Live External Verification (`verify_external_source.py`):** Built a new forensic tool calling `POST https://api.tavily.com/search` and `POST https://api.tavily.com/extract` with **human-in-the-loop query/URL approval by default** (`TAVILY_REQUIRE_QUERY_APPROVAL=on`), basic local sanity checks on queries and URLs, and an auditable `external_verifications.jsonl` log.
- **Provider-Aware Cryptographic Case Approval (`case_approval.py`):** Fixed `current_case_snapshot()` so signed matter approvals bind to the active provider endpoint (e.g., `https://api.tokenfactory.nebius.com/v1`) instead of hardcoding `api.meta.ai`.
- **Smoke-Test Script & Regression Tests (`verify_hackathon_stack.py`, `test_nebius_tavily.py`):** Added a smoke-test script for Tavily and Nebius, offline regression tests, and a sanitized live Tavily Search/Extract output (`docs/tavily_live_smoke_test.json`). A live Nebius Nemotron 3.5 Super VL run is pending.
- **Approval prompt & rate sourcing:** Each Tavily request can be approved at the terminal, and an interest rate source URL is accepted only if this run retrieved it.

## License & Prototype Notice

Licensed under the **[MIT License](LICENSE)** (see [LICENSE_STATUS.md](LICENSE_STATUS.md)). VeriSight AI is an open-source research, hackathon, and portfolio prototype; it is **not** production-approved for confidential/restricted legal matters and does not constitute legal or accounting advice.
