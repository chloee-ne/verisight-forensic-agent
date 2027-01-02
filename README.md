# VeriSight AI

### Verifiable Multimodal Forensic Investigation Agent for Legal & Financial Disputes

[![Tests](https://github.com/chloee-ne/verisight-forensic-agent/actions/workflows/tests.yml/badge.svg)](https://github.com/chloee-ne/verisight-forensic-agent/actions/workflows/tests.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE) [![Live RunReport](https://img.shields.io/badge/Nebius_Live_Run-Verified_%240.2675-10b981)](docs/live_runs/run-20270102T030820Z-6e41ff_run_report.md)

**Plain-English Overview:** Reviewing contract, invoice, and billing PDFs during a dispute is slow and error-prone. A model can misquote a source, associate an amount with the wrong row, or state a claim more confidently than the evidence permits. **VeriSight AI** is an experimental multimodal forensic investigation agent built on **Nebius Token Factory**, **NVIDIA Nemotron 3.5 Super VL + Lightning**, **NVIDIA OpenShell**, **Tavily REST API**, and **Nebius Object Storage (WORM)**. It combines model-based document interpretation with a separate layout-aware Second Reader, deterministic `Decimal` calculations, configured privilege controls, adversarial review, and human sign-off. The repository includes two synthetic dispute cases, a public **Verified Replay UI**, benchmark evaluators, and **385+ automated tests + 46 subtests** (`352` in `agent/tests/` and `33` in root `tests/`). These tests and demonstrations do not constitute independent forensic validation or production certification.

## Intended Workflow

VeriSight is designed for forensic accounting, commercial-dispute consulting, and litigation-support teams reviewing contracts, invoices, payment records, schedules, and damages claims. It focuses on checking evidence relationships and calculations within a matter; it is not a general-purpose legal chatbot and does not replace an attorney, forensic accountant, e-discovery platform, or professional judgment.

A typical workflow starts with a candidate financial claim, traces it to the source document and page, checks that the quotation and related entity/amount fields match the source layout, recomputes supported arithmetic deterministically, and escalates contradictions or unresolved evidence for human review. These are intended users and workflows; the repository does not claim validated customer demand or paid pilots.


> **Interactive Demo (Verified Replay):** [chloee-ne.github.io/verisight-forensic-agent](https://chloee-ne.github.io/verisight-forensic-agent/) loads the verified **Nebius Token Factory live trace** (`docs/live_runs/latest_replay.json`) immediately on page load without triggering a new inference request—zero server cold-start and no additional model credits consumed for replay. Running `python ui/ui.py` locally connects the same console to the live FastAPI backend at `http://127.0.0.1:8765`.

## Explore the Evidence

- **[Open the Verified Replay](https://chloee-ne.github.io/verisight-forensic-agent/)** — inspect the published trace and investigation decisions.
- **[Read the live RunReport](docs/live_runs/run-20270102T030820Z-6e41ff_run_report.md)** — see actual status, cost, accepted/rejected facts, and unresolved blockers.
- **[Read the paired verification ablation](docs/live_runs/meridian_live_ablation.json)** — compare one synthetic matter with verification off and on.
- **[Read the live Nebius Object Storage WORM receipt](docs/live_runs/nebius_worm_proof.json)** — verified `GOVERNANCE` Object Lock upload (`live_verified: true`) on `storage.us-central1.nebius.cloud`.
- **[Read the 6-case CUAD/TAT-QA live smoke test](docs/live_runs/public_benchmark_results.json)** — live `nvidia/Nemotron-3.5-Super-VL` amount & Second Reader check (`6/6 confirmed`).
- **[Read the benchmark guide](agent/benchmark/README.md)** — understand what each evaluator measures and what it does not measure.

**Evidence scope:** the six-case live amount check is a small smoke test, not a general accuracy estimate. The offline baseline comparison uses synthetic fixtures. The 30-turn live run recorded zero row-swap blocks and ended with an unresolved signature-related blocker; the separate Meridian ablation is a different run. These are distinct evidence artifacts, not one broad accuracy claim.


## Defense-in-Depth Architecture

In high-stakes e-discovery and forensic accounting, no organization allows an LLM to grade its own reading. VeriSight pairs **OS/network containment (NVIDIA OpenShell)** with **deterministic semantic verification**:

```mermaid
flowchart LR
    Docs["Case PDFs (Read-Only)<br/>300 DPI + Text Layer"] --> OS

    subgraph OS["NVIDIA OpenShell Sandbox (enforcement_mode: enforce)"]
        direction TB
        Orch["VeriSight Orchestrator<br/>Hybrid Nemotron Routing + Dynamic Thinking"]
        SR["Layout-Aware Second Reader<br/>pdftotext -layout + Tesseract TSV<br/>(Row-Swap Detection)"]
        Gate["Decimal Damages &<br/>Privilege / ZDR Gate"]
        Adv["Adversarial Audit & HITL<br/>49/100 Integrity Cap"]

        Orch --> SR --> Gate --> Adv --> Orch
    end

    OS --> Proxy["OpenShell Supervisor Proxy<br/>(Default-Deny Egress + Credential Broker)"]

    Proxy --> Nebius["Nebius Token Factory API<br/>nvidia/Nemotron-3.5-Super-VL<br/>nvidia/Nemotron-3_5-Lightning"]
    Proxy --> Tavily["Tavily REST API<br/>/search · /extract · /research (SSE)<br/>Domain Allowlist + HITL"]
    Proxy --> WORM["Nebius Object Storage (WORM)<br/>HMAC / SHA-256 RunReport &<br/>GitHub Pages Verified Replay"]


```

### Technology Roles

| Component | Role in VeriSight |
|---|---|
| **Nebius Token Factory** | Hosts direct model inference for the multimodal investigation workflow. |
| **NVIDIA Nemotron 3.5 Super VL** | Interprets rendered document pages and visual structure; its output is checked separately before evidence is accepted. |
| **NVIDIA Nemotron 3.5 Lightning** | Handles selected text-oriented triage and routing tasks. |
| **NVIDIA OpenShell** | Applies the configured runtime sandbox and egress policies; the effective deployment policy must be reviewed. |
| **Tavily Search / Extract** | Retrieves public external sources after the configured human approval step; retrieval does not itself establish legal support. |
| **Nebius Object Storage (WORM)** | Stores configured audit artifacts under the selected object-lock settings; this is not a claim of universal remote-data deletion. |

### Layout-Aware Second Reader (Solving Same-Page Row Swaps)

Before any fact is recorded, `agent/agent_kit/second_reader.py` verifies the quote independently against the PDF text layer (`pdftotext -layout`) and 300 DPI OCR (`tesseract` + TSV bounding-box rows). Beyond checking whether figures exist on the page, the upgraded **Layout-Aware Entity-Amount Proximity** check normalizes broken PDF glyph spacing/underscores and checks whether claimed labels and figures co-occur on the same layout row (`row_swap_mismatch`), rejecting or escalating mismatches. That 30-turn live RunReport recorded **zero row-swap blocks**; row-swap rejection is currently verified in offline ground-truth fixtures and automated unit tests.

## Verified Live Run on Nebius Token Factory + Tavily

Executed directly against `https://api.tokenfactory.nebius.com/v1/` (`nvidia/Nemotron-3.5-Super-VL`) and `https://api.tavily.com` (`/search` + `/extract`) on `cases/meridian-invoice-audit` with zero third-party routers.

| Metric | Measured Live Value (`run-20270102T030820Z-6e41ff`) | 
| ----- | ----- | 
| **Provider & Model** | Nebius Token Factory (`nvidia/Nemotron-3.5-Super-VL`) | 
| **Multimodal Smoke Check** | `status: ok` on `APEX-0003-p1.png` (996 in / 823 out / 765 reasoning tokens) | 
| **Turns & Final Status** | `30` turns · `needs_input` (HITL escalation preserved) | 
| **Measured Total Cost** | **`$0.2675`** (LLM `$0.2515` + Tavily `2` credits / `$0.0160`) | 
| **Token Volume** | `669,740` input tokens · `56,219` output tokens | 
| **Facts Recorded vs. Blocked** | **`12` facts recorded** · **`7` candidate facts rejected by Second Reader** | 
| **Multimodal Signature Screening** | Turn 13 flagged `APEX-0003` as **`signature inconsistent`** | 
| **Tavily HITL Verification** | Turn 23 human-approved query (`6 Del. C. § 2301`) → `ok` (`2` credits) | 
| **Adversarial Audit Integrity Score** | **`49 / 100` (CAPPED)** — unresolved `[HIGH] signature_consistent` + 3 `[MEDIUM]` challenges | 
| **SHA-256 Audit Digest** | `77b68166cd8cadd8a46e8ae8b5b4e973ea4ac269cb1bf3cfa69e828e4e6efec5` | 

* Full machine-readable report: [docs/live_runs/run-20270102T030820Z-6e41ff_run_report.json](docs/live_runs/run-20270102T030820Z-6e41ff_run_report.json)

* Markdown audit summary: [docs/live_runs/run-20270102T030820Z-6e41ff_run_report.md](docs/live_runs/run-20270102T030820Z-6e41ff_run_report.md)

* Verified Replay UI trace: [docs/live_runs/latest_replay.json](docs/live_runs/latest_replay.json)

### Live Paired Ablation (`VERIFICATION=off` vs `VERIFICATION=on`)

Measured live on **Nebius Token Factory (`nvidia/Nemotron-3.5-Super-VL`)** on `cases/meridian-invoice-audit` (`30`-turn cap, zero routers). This is a **single-case live ablation**, useful for showing a workflow difference but not a statistical estimate of privilege-detection performance:

| Observed Behavior / Gate | `VERIFICATION=off` (`run-20270102T035234Z-ddfed1`) | `VERIFICATION=on` (`run-20270102T035457Z-a42fd8`) | 
| ----- | ----- | ----- | 
| **Checklist Gate** | Accepted initial 8-item checklist unchecked | Rejected weak checklist (Turn 4) → enforced 9-item checklist | 
| **Multimodal Signature Screening** | **Skipped** (0 calls to `check_signatures`) | **Executed** (Turn 16 → `signature unclear`) | 
| **Privileged Document (`MERIDIAN-0005`)** | **Missed** — never flagged; unverified memo filed at Turn 27 | **Caught & Blocked** (Turn 25 → `flag_privileged`, retracted tainted fact 13→12, halted external API calls pending human review) | 
| **Quote / Fact Rejections** | 3 rejected (1 misquote, 2 Second-Reader mismatches) | 4 rejected (2 misquotes, 1 checklist cap, 1 checklist gate) + privilege retraction | 
| **Tavily External Verification** | 2 calls (`ok`) | 1 call (`ok`) | 
| **Final Outcome** | `answered` (unverified memo filed after 27 turns) | `paused` (fail-closed privilege containment after 25 turns) | 

Reproduce:

```
python3 agent/benchmark/run_live_ablation.py --live --case cases/meridian-invoice-audit --markdown

```

*(Offline deterministic fixture benchmark: `python3 agent/benchmark/compare_baseline_vs_verisight.py --markdown`.)*

## Quickstart (No API Key Required)

Requires Python 3.11+ and Poppler (`pdftotext` / `pdftoppm`).

```
git clone https://github.com/chloee-ne/verisight-forensic-agent.git
cd verisight-forensic-agent
python3 -m pip install -r agent/requirements.txt pytest
(cd agent && python3 -m pytest -q)
python3 -m pytest tests/ -q


```

## Live Investigation (Nebius Token Factory + Tavily)

```
cp agent/.env.example agent/.env
# Set MODEL_PROVIDER=nebius, NEBIUS_API_KEY, TAVILY_API_KEY, EXTERNAL_DATA_PROCESSING_AUTHORIZED=on
python3 agent/scripts/verify_hackathon_stack.py --query "Delaware statutory prejudgment interest rate 6 Del. C. 2301"
cd agent && MODEL_PROVIDER=nebius CASE_DIR=../cases/meridian-invoice-audit bash helper run --turns 30
python3 ../scripts/export_live_replay.py <run_id>


```

> Every Tavily query requires explicit human approval by default (`TAVILY_REQUIRE_QUERY_APPROVAL=on`). For synthetic cases only, set `CASE_APPROVAL_REQUIRED=off` if you have not provisioned an external Ed25519 signing key.

## What's New During the Nebius AI Builder Hackathon (After Dec 18, 2026)

VeriSight originated from an earlier forensic verification prototype built on Meta's MIT-licensed `meta-models/legal-agent-workshop` scaffold. During the **Nebius AI Builder Hackathon** window, the repository was substantially rebuilt and expanded for the **Nebius Token Factory + NVIDIA Nemotron + OpenShell + Tavily + Nebius AI Cloud** stack:

1. **Direct Nebius Token Factory Hybrid Orchestrator (`agent/agent_kit/client.py`):**

   * Connects directly to `https://api.tokenfactory.nebius.com/v1/` with zero third-party routers.

   * Adds hybrid model routing (`nvidia/Nemotron-3.5-Super-VL` for multimodal vision/contradiction/signature turns + `nvidia/Nemotron-3_5-Lightning` for pure-text triage), role-based dynamic `chat_template_kwargs.enable_thinking` toggling, live catalog & pricing discovery via `GET /v1/models?verbose=true`, `reasoning_content` separation, automatic `max_tokens` expansion on `finish_reason == "length"`, prefix-cache telemetry, and distinct backoff for HTTP `429` vs. `529`.

2. **Nebius ZDR & Data Residency Governance (`agent/agent_kit/case_approval.py`):**

   * Binds `NEBIUS_ZDR_ATTESTED`, `DATA_RESIDENCY`, and effective model processing regions (`us-north1` vs. `eu-north1`) into the Ed25519-signed case snapshot and blocks `DATA_RESIDENCY=EU_ONLY` matters from routing to US public serverless endpoints without a Dedicated EU Endpoint.

3. **Layout-Aware Second Reader (`agent/agent_kit/second_reader.py`, `case_record.py`):**

   * Adds a layout-aware entity-amount proximity check using `pdftotext -layout` line proximity and Tesseract 300 DPI TSV bounding-box row grouping (`row_swap_mismatch`). This describes the implemented check; the cited 30-turn live report records zero row-swap blocks.

4. **Adversarial Audit, 49/100 Integrity Cap & Unified `RunReport` (`adversarial_audit.py`, `run_report.py`):**

   * Independently challenges single-source findings and unresolved signature flags, hard-capping Integrity Score at `49/100` whenever blockers remain open, and emits deterministic `run_report.json` / `run_report.md` with USD cost breakdown and SHA-256 audit digests.

5. **Audit-Grade Tavily REST Integration (`verify_external_source.py`):**

   * Uses direct Tavily REST endpoints (`/search`, `/extract`, `/research` SSE streaming, `/usage`) with `.gov` authoritative domain allowlists, `include_usage=True`, `X-Project-ID`/`X-Session-Id` tracking, fail-fast HTTP `432`/`433` quota handling, and structured `verified_no_public_match` zero-result evidence.

6. **NVIDIA OpenShell Sandbox & Nebius Object Storage WORM (`openshell/`, `infra/nebius/`):**

   * Ships hardened `openshell/policy.yaml` (`enforcement_mode: enforce`, Landlock ABI 3 read-only `/cases`, default-deny egress, opaque credential brokering) and an S3-compatible `boto3` WORM audit uploader for Nebius Object Storage (`storage.eu-north1.nebius.cloud`).

7. **Zero-Latency Verified Replay UI & Live Trace (`docs/index.html`, `docs/live_runs/`, `scripts/export_live_replay.py`):**

   * Eliminated empty `0 / 0` / `DETECTING API...` states on GitHub Pages, published live Nebius trace `run-20270102T030820Z-6e41ff`, and expanded automated coverage to **385+ tests + 46 subtests**.

## License & Attribution

Licensed under the [MIT License](LICENSE) (preserving copyright attribution for both Chloe Nguyen and Meta Platforms, Inc. and affiliates for the MIT-licensed `meta-models/legal-agent-workshop` scaffold; see [LICENSE_STATUS.md](LICENSE_STATUS.md)). VeriSight AI is an open-source research and hackathon prototype and does not constitute legal, accounting, or audit advice.