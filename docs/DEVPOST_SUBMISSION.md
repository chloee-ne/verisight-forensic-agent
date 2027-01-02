# VeriSight AI — Devpost Submission Pack (Nebius AI Builder Hackathon)

> Ready-to-paste English submission copy for Devpost. Metrics are tied to repository artifacts; live smoke tests, one-case ablations, synthetic offline fixtures, and automated tests are labeled separately. They document prototype behavior and workflow checks rather than an independent forensic-accuracy study.

---

## Project Name
**VeriSight AI**

## Tagline (≤ 120 chars)
Defense-in-depth multimodal forensic agent on Nebius & Nemotron 3.5 with deterministic Second Reader & 49/100 Integrity Cap.

## Built With (Tags)
`nebius-token-factory`, `nvidia-nemotron`, `nvidia-openshell`, `tavily`, `nebius-object-storage`, `python`, `fastapi`, `decimal`, `ocr`, `pytest`

---

## Inspiration
In high-stakes legal e-discovery and commercial billing audits, a standard LLM summary that fabricates a single dollar figure, swaps two rows in a dense invoice table, or cites an attorney-client privileged email is unusable—and often creates serious legal liability. A vision-language model can interpret complex pages, but its output still needs independent source checks before a material finding is accepted. A model should **never grade its own homework**. We built **VeriSight AI** to combine multimodal reasoning with model-independent deterministic verification, exact `Decimal` financial modeling, and hard OS-level sandbox boundaries.

## What it does
VeriSight AI investigates multi-document legal and financial disputes (such as `cases/meridian-invoice-audit`, a freight billing dispute involving a Master Freight Services Agreement, competing invoices, a disputed Proof of Delivery signature, and a privileged outside-counsel email):

1. **Hybrid Multimodal Reasoning on Nebius Token Factory:** Routes vision-heavy PDF inspection and signature screening to **`nvidia/Nemotron-3.5-Super-VL`** and fast text/routing steps to **`nvidia/Nemotron-3_5-Lightning`**, with role-based dynamic `enable_thinking` and prefix-cache telemetry.
2. **Layout-Aware Second Reader (Model-Independent):** Candidate facts are checked against `pdftotext` and 300-DPI OCR, with entity-amount row-proximity checks (`row_swap_mismatch`) intended to detect mismatched table relationships. The live 30-turn run below recorded zero row-swap blocks; row-swap rejection is verified in offline ground-truth fixtures and automated tests.
3. **Exact `Decimal` Damages Engine:** Reconciles billed claims against contractual caps (e.g., `$142,500.00` claimed vs. `$88,000.00` quarterly cap = `$54,500.00` excess + `$3,607.50` duplicate `INV-8841-B`) without floating-point drift.
4. **HITL-Gated Tavily Verification:** Verifies external statutory references (e.g., Delaware prejudgment interest under `6 Del. C. § 2301`) via Tavily Search/Extract with `.gov` domain allowlists, `X-Project-ID`/`X-Session-Id` attribution, and fail-fast quota handling.
5. **Privilege Review Gate & 49/100 Adversarial Integrity Cap:** In the published one-case ablation, the verification-on run flagged `MERIDIAN-0005`, retracted a tainted fact, and paused external calls pending human review, while the verification-off run filed a memo without flagging it. This demonstrates a workflow difference in that synthetic case, not a general privilege-detection rate. The Adversarial Audit caps runs with unresolved blockers at **49/100** and emits a **SHA-256 Audit Digest** for the configured audit-storage workflow.
6. **Zero-Latency Verified Replay UI:** Our public GitHub Pages console (`https://chloee-ne.github.io/verisight-forensic-agent/`) immediately loads the real Nebius Token Factory live trace (`docs/live_runs/latest_replay.json`) so judges can inspect every verified fact, rejected quote, signature check, and RunReport with zero cold start.

## How we built it
- **Inference & Routing (`agent/agent_kit/client.py`):** Direct OpenAI-compatible integration with Nebius Token Factory (`https://api.tokenfactory.nebius.com/v1/`), `GET /v1/models?verbose=true` pricing/catalog discovery, `reasoning_content` separation, `finish_reason == "length"` truncation guard, and distinct HTTP `429` vs. `529` backoff.
- **Independent Verification (`agent/agent_kit/second_reader.py`, `case_record.py`, `adversarial_audit.py`, `run_report.py`):** Layout-aware entity-amount proximity verification, cryptographic SHA-256 document/page hashing, adversarial audit scoring, and deterministic `RunReport` generation.
- **OS-Level Sandbox & Immutable Storage (`openshell/`, `infra/nebius/`):** NVIDIA OpenShell container and explicit `enforce` policy (`openshell/policy.yaml`) restricting egress solely to Nebius Token Factory and Tavily REST APIs, paired with Nebius Object Storage WORM (`COMPLIANCE` / `GOVERNANCE` Object Lock) audit sink.
- **Live Verification & Paired Ablation (`docs/live_runs/`):**
  - Full 30-turn live run (`run-20270102T030820Z-6e41ff`) on `nvidia/Nemotron-3.5-Super-VL`: **$0.2675** total cost (`669,740` input + `56,219` output tokens + `2` Tavily credits), **12 facts recorded**, **7 candidate facts rejected by the Second Reader**, a signature-related blocker remained unresolved, and the Integrity Score was **capped at 49/100**. The RunReport records zero row-swap blocks and zero privileged documents withheld in this particular run.
  - Paired Live Ablation (`docs/live_runs/meridian_live_ablation.json`) on `cases/meridian-invoice-audit`: with `VERIFICATION=off` (`run-20270102T035234Z-ddfed1`), the model skipped signature checks, missed privileged `MERIDIAN-0005`, and filed an unverified memo; with `VERIFICATION=on` (`run-20270102T035457Z-a42fd8`), VeriSight rejected a weak checklist, ran multimodal signature screening, caught `MERIDIAN-0005` at Turn 25, retracted the tainted fact, and halted fail-closed pending human review.

## What's New During the Hackathon (After Dec 18, 2026)
Built on top of the MIT-licensed `meta-models/legal-agent-workshop` scaffold (attributed in `LICENSE` and `LICENSE_STATUS.md`), all Nebius Token Factory integration, hybrid Nemotron 3.5 Super VL + Lightning routing, layout-aware Second Reader row-swap detection, Tavily `.gov` allowlist & `/research` SSE support, Adversarial Audit with 49/100 Integrity Cap, `RunReport` SHA-256 telemetry, NVIDIA OpenShell `enforce` sandbox configs, Nebius Object Storage WORM sink, live Nebius runs & paired ablation, and the Verified Replay UI were designed, implemented, and tested specifically for this hackathon.

## Challenges we ran into
- **Multimodal quote drift & table row swaps:** Even strong vision-language models occasionally paraphrase scanned PDF headers or associate an adjacent line item's dollar amount with the wrong invoice ID. Building layout-aware TSV row-proximity verification required distinguishing quote/source mismatches from actual row-swap detections. The cited 30-turn RunReport records 7 Second Reader rejections but **zero row-swap blocks**.
- **Fail-closed safety vs. benchmark harnesses:** During our live paired ablation, `VERIFICATION=on` legitimately halted the run fail-closed when `MERIDIAN-0005` was flagged privileged—which initially triggered our ablation script's error guard until we updated `run_live_ablation.py` to recognize safety-gate halts as verified protective outcomes.

## Accomplishments that we're proud of
- **Real live evidence, zero fabricated numbers:** Every metric in our README, RunReport, and Verified Replay UI comes from real Nebius Token Factory and Tavily API executions.
- **385+ automated tests + 46 subtests** (`pytest`) covering verification gates, Decimal arithmetic, hybrid Nebius routing, ZDR/EU residency enforcement, OpenShell/WORM configs, and Replay export schema.
- **Demonstrated a workflow delta in a one-case live paired ablation:** On the same `Nemotron-3.5-Super-VL` model and synthetic matter, the verification-on run flagged the privileged document and paused for human review, while the verification-off run did not. This is a demonstration, not a statistical estimate of safety performance.

## What we learned
Deterministic checks and multimodal models serve different roles: Nemotron 3.5 Super VL interprets document images, while Python-level Second Reader checks, `Decimal` math, and configured privilege gates can catch or escalate selected errors. These controls reduce specific failure paths; they do not guarantee that every model mistake is prevented.

## What's next for VeriSight AI
- Expand public benchmark suites across CUAD and TAT-QA subsets using `agent/benchmark/run_live_ablation.py`.
- Add native EU Dedicated Endpoint deployment presets for Nebius AI Cloud enterprise compliance.
- Support multi-case batch triage with automated Nebius WORM archival pipelines.

---

## Technical Implementation & Partner Feedback

### Technologies Used in the Project
- **Nebius Token Factory:** Direct inference endpoint for the investigation workflow; no third-party model router.
- **NVIDIA Nemotron 3.5 Super VL:** Multimodal document-page interpretation, followed by separate source checks.
- **NVIDIA Nemotron 3.5 Lightning:** Selected text-oriented triage tasks.
- **NVIDIA OpenShell:** Configured sandbox and egress controls for the runtime.
- **Tavily Search and Extract:** Human-approved retrieval of external sources, with source metadata retained for review.
- **Nebius Object Storage:** Configured storage for audit artifacts, subject to the selected object-lock settings.

### Constructive Partner Feedback
- **Nebius Token Factory:** The OpenAI-compatible API and `nvidia/Nemotron-3.5-Super-VL` multimodal support made porting our forensic loop seamless, and `$0.2675` for a 30-turn multimodal audit is remarkably cost-efficient. Exposing `prompt_tokens_details.cached_tokens` consistently across all Nemotron vision endpoints would make prefix-cache cost telemetry even easier to monitor in production.
- **NVIDIA (Nemotron 3.5 & OpenShell):** Nemotron 3.5 Super VL's visual reasoning caught subtle stroke differences on the scanned `R. Alvarez` signature (`APEX-0003` vs `MERIDIAN-0004`), and pairing it with OpenShell's declarative `enforce` egress policy gives legal/compliance teams an auditable OS boundary. Providing an official lightweight Windows/WSL2 quickstart image for OpenShell would accelerate local developer onboarding.
- **Tavily:** `include_usage=True`, clean `.gov` domain filtering, and structured Search/Extract made grounding Delaware statutory interest (`6 Del. C. § 2301`) straightforward and auditable. Adding an optional signed response timestamp header would further simplify legal chain-of-custody logging.
