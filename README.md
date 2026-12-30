# VeriSight AI

### Verifiable Multimodal Forensic Investigation Agent for Legal & Financial Disputes

[![Tests](https://github.com/chloee-ne/verisight-forensic-agent/actions/workflows/tests.yml/badge.svg)](https://github.com/chloee-ne/verisight-forensic-agent/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Live Interactive Preview](https://img.shields.io/badge/Demo-Interactive%20Preview-0ea5e9)](https://chloee-ne.github.io/verisight-forensic-agent/)
[![Sample Dossier](https://img.shields.io/badge/Report-Two--Stage%20HITL%20Dossier-22c55e)](docs/VeriSight_Forensic_Report.html)

**VeriSight AI** is a multimodal forensic investigation agent that inspects complex legal and financial dispute files, binds every factual claim to an exact document page and SHA-256 hash, models contractual liability exposure with exact `Decimal` sensitivity scenarios, and **stops for human counsel review (HITL)** whenever evidence is missing or privileged.

> **Interactive Preview:** [chloee-ne.github.io/verisight-forensic-agent](https://chloee-ne.github.io/verisight-forensic-agent/) — Step through the ReAct trace turn-by-turn (`Prev Step` / `Next Step` / `Auto-Replay`), inspect the document viewer with visual contrast filters, open the two-stage HITL dossier, and download the sample damages sensitivity CSV.

## Why VeriSight Exists

In high-stakes e-discovery and forensic accounting, a standard LLM summary that guesses a clause, misquotes a page, or leaks a privileged email is a serious liability. VeriSight replaces blind summarization with an **auditable investigation loop**:

```mermaid
flowchart LR
    A[Case Documents<br/>PDF / Scans] --> B[Plan & Checklist]
    B --> C[Multimodal Analysis<br/>Meta / Gemini / OpenAI / Ollama]
    C --> D[Quote-Linked Facts<br/>SHA-256 + Page Ref]
    D --> E{Verification &<br/>Privilege Gate}
    E -->|Invalid quote / gap| C
    E -->|Missing evidence| F[HITL Escalation Pause]
    F -->|Reviewer input| C
    E -->|All checks pass| G[Damages Sensitivity +<br/>HTML Dossier & CSV]
```

## Quantitative Evaluation (Offline Verification Benchmark)

VeriSight includes an offline evaluation suite (`agent/benchmark/`) with held-out `ground_truth/` kept outside the model-visible case folder. Running `python3 agent/benchmark/compare_baseline_vs_verisight.py --markdown` on the repository's citation-traceability fixture compares an unverified LLM baseline against VeriSight's verification & privilege gate:

| Evaluation Metric | Unverified Baseline | VeriSight (Verification + Privilege Gate) | Impact |
| :--- | :---: | :---: | :--- |
| Citation Precision | 25.0% (1/4) | **100.0%** (1/1) | Blocks out-of-range pages & invented quotes |
| Finding Traceability | 20.0% (1/5) | **100.0%** (1/1) | 4 ungrounded findings blocked before memo |
| Privileged Document Leaks | 1 violation | **0 violations** | 100% privileged citation suppression |
| Offline Verification Latency | — | **0.61 ms** | Deterministic local audit gate |

*Scope note: Measured on deterministic synthetic fixtures (`agent/benchmark/sample_case.json`). Pass `--case-file <exported_run.json>` to benchmark live runs from Meta, Gemini, OpenAI, or Ollama.*

## Two-Stage HITL Case Study (*Northbridge v. Caldera*)

On the fictional 21-document ERP dispute (*Northbridge Industries v. Caldera Consulting Group*), VeriSight demonstrates why **honest abstention** matters:

- **Stage 1 — Safe HITL Escalation Pause (`run-20261106T204343Z-c71164`):** Halts at **67% checklist coverage**, blocks premature memo submission, raises **2 structured evidence requests**, and honestly returns `UNCLEAR` on SAM 3.1 signature screening when the reference page lacks a comparable specimen.
- **Stage 2 — Post-HITL Resolved Dossier (`run-20261104T022414Z-2323dc`):** Reaches **83% ground-truth coverage**, **7/7 checklist items settled**, **14 quote-verified facts**, and recorded attorney sign-off.
- **Financial Exposure & Sensitivity (`quantify_damages.py`):** Exact `Decimal` modeling separating the **\$4,187,500** MSA fees-paid cap from the **\$9,127,500** uncapped claim (**+\$4,940,000 / 2.18x** delta), generating Downside / Base Midpoint (**\$6,657,500**) / Upside scenarios, optional simple pre-judgment interest, and an audit-ready `damages_reconciliation.csv`.

View the full side-by-side HTML report: **[Two-Stage HITL Forensic Dossier](docs/VeriSight_Forensic_Report.html)**

## 3-Command Quickstart (No API Key Required)

Verify the full test suite (340+ offline tests using `fake_model.py`) and run the quantitative benchmark locally in under 10 seconds:

```bash
git clone https://github.com/chloee-ne/verisight-forensic-agent.git
cd verisight-forensic-agent
python3 -m pip install -r agent/requirements.txt
(cd agent && VERIFICATION=on AUDIT_LOG_HMAC_REQUIRED=off AUDIT_REMOTE_REQUIRED=off python3 -m unittest discover -s tests)
python3 agent/benchmark/compare_baseline_vs_verisight.py --markdown
```

## Multi-Provider Support (Meta, Gemini, OpenAI, Ollama)

VeriSight uses an OpenAI-compatible adapter (`agent/agent_kit/client.py`) so evaluators and practitioners are not locked into a single model provider. Set `MODEL_PROVIDER` in `agent/.env`:

| `MODEL_PROVIDER` | Default Model | Default Endpoint | Key Env Var |
| :--- | :--- | :--- | :--- |
| `meta` *(default)* | `muse-spark-1.3` (+ `sam-3.1`) | `https://api.meta.ai/v1` | `MODEL_API_KEY` |
| `gemini` | `gemini-2.5-flash` | `https://generativelanguage.googleapis.com/v1beta/openai/` | `MODEL_API_KEY` or `GEMINI_API_KEY` |
| `openai` | `gpt-4.1` | `https://api.openai.com/v1` | `MODEL_API_KEY` or `OPENAI_API_KEY` |
| `ollama` | `llama3.2-vision` | `http://127.0.0.1:11434/v1` | None required (local) |
| `custom` | `MODEL_API_MODEL` | `MODEL_API_BASE_URL` | `MODEL_API_KEY` |

## Key Capabilities

- **Multimodal Document & Signature Screening:** Large PDFs (>50 pages) route through verified sequential page batches; `check_signatures.py` combines SAM 3.1 ink segmentation with optional autocontrast and `signature_block` cropping (`enhance_scan=true`) for faint scans.
- **Forensic Accounting & Sensitivity Engine:** `quantify_damages.py` enforces quote-level currency linkage, rejects privileged sources, decomposes direct vs. consequential claims, models simple pre-judgment interest, and exports `damages_reconciliation.csv`.
- **Enterprise-Grade Security & Local-First Default (\$0 Cloud Cost):** Runs locally with a SHA-256 hash-chained audit log by default; optionally supports Ed25519 signed matter approvals (`CASE_APPROVAL_REQUIRED=on`), OIDC + PKCE reviewer authentication (`REVIEWER_AUTH_REQUIRED=on`), and AWS S3 Object Lock WORM templates (`infra/aws/`).

## Repository Architecture

The active Python application lives under a single runtime root: `agent/`.

| Path | Responsibility |
| :--- | :--- |
| `agent/legal_agent/` | ReAct investigation loop and system instructions |
| `agent/agent_kit/` | Case records, multi-provider client, SHA-256 audit chain, and 10 forensic tools |
| `agent/verification/` | Independent claim, checklist, memo, and evidence-request verification layer |
| `agent/benchmark/` | Offline citation-traceability, claim-support, memo-quality, and Baseline vs. VeriSight scripts |
| `agent/tests/` | Unit test suite (`fake_model.py`, security controls, damages modeling, multi-provider tests) |
| `cases/northbridge-v-caldera/` | Canonical 21-document synthetic demonstration case |
| `ground_truth/` | Held-out evaluation reference (isolated from model-visible case folder) |
| `docs/` | Interactive GitHub Pages preview (`index.html`), two-stage sample dossier, and security/ops runbooks |
| `integrations/agensi/` | Separate Agensi Skill marketplace bundle |
| `scripts/` | Repo utilities (`build_verisight_skill_zip.py`, `cleanup_remote_branches.sh`) |

## Running a Live Investigation

From `agent/`:

```bash
cp .env.example .env          # Configure MODEL_PROVIDER and API key
./helper setup                # Initialize venv, workspace, and provider connectivity check
./helper run --turns 30       # Start an investigation
./helper review RUN_ID --approve
./helper verify RUN_ID --memo
```

To export an HTML dossier from a saved run (no model calls):

```bash
python3 run_forensics_and_export.py RUN_ID
```

For full security, signed matter approval, OIDC reviewer setup, privilege cleanup, and production-readiness checklists, see:
- [VERIFICATION.md](VERIFICATION.md) & [ESCALATION_RULES.md](ESCALATION_RULES.md)
- [Signed Case Approval Guide](docs/CASE_APPROVAL.md) & [OIDC Reviewer Auth](docs/REVIEWER_AUTH.md)
- [Production Readiness Gates](docs/PRODUCTION_READINESS.md) & [Local-First Zero-Cost Guide](docs/LOCAL_FIRST_ZERO_COST.md)

## License & Prototype Notice

Licensed under the **[MIT License](LICENSE)** (see [LICENSE_STATUS.md](LICENSE_STATUS.md)). VeriSight AI is an open-source research, hackathon, and portfolio prototype; it is **not** production-approved for confidential/restricted legal matters and does not constitute legal or accounting advice.
