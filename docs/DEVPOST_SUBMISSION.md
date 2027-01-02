# VeriSight AI — Devpost Submission Pack (Nebius AI Builder Hackathon)

> Ready-to-paste English submission copy for Devpost. Every metric below is verified directly from the repository's live Nebius Token Factory runs (`docs/live_runs/`) and automated test suite.

---

## Project Name
**VeriSight AI**

## Tagline (≤ 120 chars)
Defense-in-depth multimodal forensic agent on Nebius & Nemotron 3.5 with deterministic Second Reader & 49/100 Integrity Cap.

## Built With (Tags)
`nebius-token-factory`, `nvidia-nemotron`, `nvidia-openshell`, `tavily`, `nebius-object-storage`, `python`, `fastapi`, `decimal`, `ocr`, `pytest`

---

## Inspiration
In high-stakes legal e-discovery and commercial billing audits, a standard LLM summary that fabricates a single dollar figure, swaps two rows in a dense invoice table, or cites an attorney-client privileged email is unusable—and often creates serious legal liability. Published benchmarks for open multimodal models show strong document comprehension alongside non-trivial hallucination rates, proving that a vision-language model should **never grade its own homework**. We built **VeriSight AI** to combine multimodal reasoning with model-independent deterministic verification, exact `Decimal` financial modeling, and hard OS-level sandbox boundaries.

## What it does
VeriSight AI investigates multi-document legal and financial disputes (such as `cases/meridian-invoice-audit`, a freight billing dispute involving a Master Freight Services Agreement, competing invoices, a disputed Proof of Delivery signature, and a privileged outside-counsel email):

1. **Hybrid Multimodal Reasoning on Nebius Token Factory:** Routes vision-heavy PDF inspection and signature screening to **`nvidia/Nemotron-3.5-Super-VL`** and fast text/routing steps to **`nvidia/Nemotron-3_5-Lightning`**, with role-based dynamic `enable_thinking` and prefix-cache telemetry.
2. **Layout-Aware Second Reader (Model-Independent):** Every fact the agent attempts to record is independently verified against `pdftotext` and 300-DPI OCR with entity-amount row-proximity checks (`row_swap_mismatch`) to stop column/row swaps.
3. **Exact `Decimal` Damages Engine:** Reconciles billed claims against contractual caps (e.g., `$142,500.00` claimed vs. `$88,000.00` quarterly cap = `$54,500.00` excess + `$3,607.50` duplicate `INV-8841-B`) without floating-point drift.
4. **HITL-Gated Tavily Verification:** Verifies external statutory references (e.g., Delaware prejudgment interest under `6 Del. C. § 2301`) via Tavily Search/Extract with `.gov` domain allowlists, `X-Project-ID`/`X-Session-Id` attribution, and fail-fast quota handling.
5. **Fail-Closed Privilege Gate & 49/100 Adversarial Integrity Cap:** Automatically blocks external processing when privileged documents (`MERIDIAN-0005`) are detected, and runs an independent Adversarial Audit that hard-caps any run with unresolved blockers at **49/100** while sealing a deterministic **SHA-256 Audit Digest** ready for **Nebius Object Storage WORM**.
6. **Zero-Latency Verified Replay UI:** Our public GitHub Pages console (`https://chloee-ne.github.io/verisight-forensic-agent/`) immediately loads the real Nebius Token Factory live trace (`docs/live_runs/latest_replay.json`) so judges can inspect every verified fact, rejected quote, signature check, and RunReport with zero cold start.

## How we built it
- **Inference & Routing (`agent/agent_kit/client.py`):** Direct OpenAI-compatible integration with Nebius Token Factory (`https://api.tokenfactory.nebius.com/v1/`), `GET /v1/models?verbose=true` pricing/catalog discovery, `reasoning_content` separation, `finish_reason == "length"` truncation guard, and distinct HTTP `429` vs. `529` backoff.
- **Independent Verification (`agent/agent_kit/second_reader.py`, `case_record.py`, `adversarial_audit.py`, `run_report.py`):** Layout-aware entity-amount proximity verification, cryptographic SHA-256 document/page hashing, adversarial audit scoring, and deterministic `RunReport` generation.
- **OS-Level Sandbox & Immutable Storage (`openshell/`, `infra/nebius/`):** NVIDIA OpenShell container and explicit `enforce` policy (`openshell/policy.yaml`) restricting egress solely to Nebius Token Factory and Tavily REST APIs, paired with Nebius Object Storage WORM (`COMPLIANCE` / `GOVERNANCE` Object Lock) audit sink.
- **Live Verification & Paired Ablation (`docs/live_runs/`):**
  - Full 30-turn live run (`run-20270102T030820Z-6e41ff`) on `nvidia/Nemotron-3.5-Super-VL`: **$0.2675** total cost (`669,740` input + `56,219` output tokens + `2` Tavily credits), **12 verified facts**, **7 unverified quotes caught & rejected**, `APEX-0003` vs `MERIDIAN-0004` signature flagged `inconsistent`, Integrity Score **capped at 49/100** due to unresolved signature blocker.
  - Paired Live Ablation (`docs/live_runs/meridian_live_ablation.json`) on `cases/meridian-invoice-audit`: with `VERIFICATION=off` (`run-20270102T035234Z-ddfed1`), the model skipped signature checks, missed privileged `MERIDIAN-0005`, and filed an unverified memo; with `VERIFICATION=on` (`run-20270102T035457Z-a42fd8`), VeriSight rejected a weak checklist, ran multimodal signature screening, caught `MERIDIAN-0005` at Turn 25, retracted the tainted fact, and halted fail-closed pending human review.

## What's New During the Hackathon (After Dec 18, 2026)
Built on top of the MIT-licensed `meta-models/legal-agent-workshop` scaffold (attributed in `LICENSE` and `LICENSE_STATUS.md`), all Nebius Token Factory integration, hybrid Nemotron 3.5 Super VL + Lightning routing, layout-aware Second Reader row-swap detection, Tavily `.gov` allowlist & `/research` SSE support, Adversarial Audit with 49/100 Integrity Cap, `RunReport` SHA-256 telemetry, NVIDIA OpenShell `enforce` sandbox configs, Nebius Object Storage WORM sink, live Nebius runs & paired ablation, and the Verified Replay UI were designed, implemented, and tested specifically for this hackathon.

## Challenges we ran into
- **Multimodal quote drift & table row swaps:** Even strong vision-language models occasionally paraphrase scanned PDF headers or associate an adjacent line item's dollar amount with the wrong invoice ID. Building layout-aware TSV row-proximity verification in `second_reader.py` caught 7 unverified quotes in our live Meridian run.
- **Fail-closed safety vs. benchmark harnesses:** During our live paired ablation, `VERIFICATION=on` legitimately halted the run fail-closed when `MERIDIAN-0005` was flagged privileged—which initially triggered our ablation script's error guard until we updated `run_live_ablation.py` to recognize safety-gate halts as verified protective outcomes.

## Accomplishments that we're proud of
- **Real live evidence, zero fabricated numbers:** Every metric in our README, RunReport, and Verified Replay UI comes from real Nebius Token Factory and Tavily API executions.
- **385+ automated tests + 46 subtests** (`pytest`) covering verification gates, Decimal arithmetic, hybrid Nebius routing, ZDR/EU residency enforcement, OpenShell/WORM configs, and Replay export schema.
- **Demonstrated safety delta in a live paired ablation:** Proved on the exact same `Nemotron-3.5-Super-VL` model that deterministic verification catches privileged document leaks and forces multimodal signature checks that an unverified loop skips.

## What we learned
Deterministic code gates and multimodal models are strongest as a pair: Nemotron 3.5 Super VL excels at reading messy scanned PDFs and spotting visual signature discrepancies, while Python-level Second Reader checks, `Decimal` math, and fail-closed privilege halts guarantee that model mistakes cannot silently enter a legal dossier.

## What's next for VeriSight AI
- Expand public benchmark suites across CUAD and TAT-QA subsets using `agent/benchmark/run_live_ablation.py`.
- Add native EU Dedicated Endpoint deployment presets for Nebius AI Cloud enterprise compliance.
- Support multi-case batch triage with automated Nebius WORM archival pipelines.

---

## Partner Prize Eligibility & Feedback

### Eligible Tracks
- [x] **Overall Grand Prize** (Nebius Token Factory + Nebius Object Storage WORM)
- [x] **Best Use of NVIDIA** (`nvidia/Nemotron-3.5-Super-VL`, `nvidia/Nemotron-3_5-Lightning`, NVIDIA OpenShell `enforce` sandbox)
- [x] **Best Use of Tavily** (HITL-gated Search, Extract, `.gov` allowlist, `/research` SSE streaming, usage telemetry)

### Constructive Partner Feedback
- **Nebius Token Factory:** The OpenAI-compatible API and `nvidia/Nemotron-3.5-Super-VL` multimodal support made porting our forensic loop seamless, and `$0.2675` for a 30-turn multimodal audit is remarkably cost-efficient. Exposing `prompt_tokens_details.cached_tokens` consistently across all Nemotron vision endpoints would make prefix-cache cost telemetry even easier to monitor in production.
- **NVIDIA (Nemotron 3.5 & OpenShell):** Nemotron 3.5 Super VL's visual reasoning caught subtle stroke differences on the scanned `R. Alvarez` signature (`APEX-0003` vs `MERIDIAN-0004`), and pairing it with OpenShell's declarative `enforce` egress policy gives legal/compliance teams an auditable OS boundary. Providing an official lightweight Windows/WSL2 quickstart image for OpenShell would accelerate local developer onboarding.
- **Tavily:** `include_usage=True`, clean `.gov` domain filtering, and structured Search/Extract made grounding Delaware statutory interest (`6 Del. C. § 2301`) straightforward and auditable. Adding an optional signed response timestamp header would further simplify legal chain-of-custody logging.
