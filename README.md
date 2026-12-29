# VeriSight AI

### AI-Assisted Forensic Investigation for Legal and Financial Disputes
**Live UI Demo (Preview Mode):** https://chloee-ne.github.io/verisight-forensic-agent/
*(Interactive interface using illustrative sample data; full forensic agent pipeline is in this repository.)*

VeriSight AI is a multimodal AI investigation agent designed to help legal teams, forensic accountants, and compliance professionals examine complex documentary evidence.

Built with Meta Muse Spark and SAM 3.1 through the Meta Model API, the system analyzes case documents, extracts evidence, records factual findings, identifies evidence gaps, and prepares structured investigation memos.

VeriSight is designed to support human-led investigations, not replace professional judgment.

## The problem

Dispute investigations mean reading many documents and tracing every claim back to a source. An AI summary that guesses, or cites something that is not there, is a liability.

VeriSight is an investigation agent that records findings with document and page references, checks its own draft, and stops to ask a person when evidence is missing.

## How it works

```mermaid
flowchart LR
    A[Case documents] --> B[Plan and checklist]
    B --> C[Analyze documents]
    C --> D[Record facts with page references]
    D --> E{Verification}
    E -->|gaps found| C
    E -->|evidence missing| F[Ask a human]
    E -->|checks pass| G[Memo for human review]
```

The demo case, *Northbridge v. Caldera*, is a fictional dispute over a failed ERP go-live.

## Key Features

- **Multimodal document analysis:** Examine documentary evidence and extract relevant quotations.
- **Evidence-grounded findings:** Record facts with references to supporting documents and pages.
- **Investigation planning:** Create checklists and structured investigation plans.
- **Verification layer:** Apply additional checks to claims, checklists, and investigation memos.
- **Human escalation:** Pause investigations when evidence is missing or human review is required.
- **Signature visual screening:** Compare signature marks across document pages using SAM 3.1 and Muse Spark. Visual consistency does not establish signer identity or signature authenticity.
- **Investigation reporting:** Export a structured HTML forensic report.

## Architecture

The active Python application has one runtime root: `agent/`. Run the agent CLI and
its unit tests from that directory. Root-level files and folders are repository
assets, integration checks, documentation, or compatibility entry points—not a
second copy of the application runtime.

| Component | Responsibility |
|---|---|
| `agent/legal_agent/` | Active agent loop and investigation workflow |
| `agent/agent_kit/` | Active case records, evidence tools, document analysis, and model client |
| `agent/verification/` | Active claim, checklist, memo, and evidence-request verification |
| `agent/scripts/` and `agent/helper` | Active runtime commands, setup, review, and verification utilities |
| `agent/tests/` | Single application unit-test suite and fake model |
| `tests/` | Repository-level integration tests for the Skill package, report wrapper, and static preview |
| `scripts/build_verisight_skill_zip.py` | Repository-level Agensi Skill ZIP builder |
| `benchmark/` | Independent validation templates used by the root-level research documentation |
| `cases/northbridge-v-caldera/` | Single canonical copy of the fictional demonstration case |
| `ground_truth/` | Evaluation reference data kept outside the agent's model-visible case folder |
| `ui/` | Preview interface components |
| `integrations/agensi/` | Separate marketplace-oriented Skill source package |
| `run_forensics_and_export.py` and `export_forensic_dossier.py` | Root-level compatibility wrappers for report export |

The nested `agent/agent/` checkpoint snapshot is retained unchanged as historical
reference material; it is not the active runtime and is not used by the CLI or CI.

## Requirements

- Python 3.11+
- Git
- Bash-compatible terminal (Git Bash on Windows, or Terminal on macOS/Linux)
- Meta Model API key
- Internet connection for model API access

## Setup

### 1. Clone the repository

```bash
git clone https://github.com/chloee-ne/verisight-forensic-agent.git
cd verisight-forensic-agent
```

### 2. Configure the Environment

Navigate to the `agent` directory and create the environment configuration file:

```bash
cd agent
cp .env.example .env
```

Open `.env` and add your Meta Model API key. Verification is enabled by default; external processing of case content is disabled until you explicitly authorize it. Only set the authorization flag after confirming you have authority to send the relevant case materials to the configured model provider:

```env
MODEL_API_KEY=your_meta_model_api_key_here
EXTERNAL_DATA_PROCESSING_AUTHORIZED=off
CASE_ID=replace-with-a-stable-matter-id
CASE_APPROVAL_REQUIRED=on
CASE_APPROVAL_PUBLIC_KEY_FILE=/secure/config/verisight-approver-public.pem
CASE_APPROVAL_ISSUER=https://your-organization-identity-provider.example
```

### 3. Install Dependencies

Run the following command from the `agent/` directory:

```bash
./helper setup
```

This command creates the Python virtual environment, installs the required dependencies, initializes the case workspace, and checks API connectivity.

**Data boundary:** verification defaults to on; both global external-processing authorization and a signed case-specific approval are required before case content is sent. Keep `EXTERNAL_DATA_PROCESSING_AUTHORIZED=off` until the organization approves the provider, terms, data location, retention, and disclosure basis, then create and obtain a trusted signature for the matter approval described in [CASE_APPROVAL.md](docs/CASE_APPROVAL.md). Only then may the global switch be set to `on`. The `./helper setup` key check only checks model availability.

## Evidence retention status

The local-only `evidence-status` command inventories source availability, transcript/render artifact presence, and recorded privilege/provider-retention actions for a case run. It does not restore or recreate evidence and performs no API or cloud calls. See [Evidence retention and recovery status](docs/EVIDENCE_RETENTION.md).

## Case-level external processing approval

The global EXTERNAL_DATA_PROCESSING_AUTHORIZED switch is not sufficient on its own. CASE_APPROVAL_REQUIRED defaults to on, and a signed approval must match the current CASE_ID, objective hash, every inbox document hash, configured provider/model, and the processing purpose.

Configure CASE_ID, CASE_APPROVAL_PUBLIC_KEY_FILE, CASE_APPROVAL_ISSUER, CASE_APPROVAL_ALLOWED_ROLES, and CASE_APPROVAL_MAX_DAYS in agent/.env. See [the signed case approval guide](docs/CASE_APPROVAL.md).

From agent/:

    ./helper approval-request
    ./helper approval-sign --private-key /secure/vault/private.pem --valid-days 7
    ./helper approval-verify

The key-generation and signing commands use an encrypted Ed25519 private key. Keep that private key outside the repository and within an organization-controlled vault. With REVIEWER_AUTH_REQUIRED=on, signing and every review action perform OIDC Authorization Code + PKCE login, verify the ID-token signature/issuer/audience/nonce/expiry, and map signed identity-provider groups to VeriSight roles. Configure the IdP as described in [REVIEWER_AUTH.md](docs/REVIEWER_AUTH.md).
 
## Running an Investigation

Run all commands below from the `agent/` directory.

### Start an Investigation

```bash
./helper run --turns 30
```

### Resume an Investigation

```bash
./helper run --resume RUN_ID --turns 15
```

Replace `RUN_ID` with the actual ID of the investigation run you want to resume.

### Review an Investigation

The review CLI authenticates each human action through OIDC Authorization Code + PKCE by default, validates the ID token, maps signed identity-provider groups to VeriSight roles, and records the verified issuer#subject in the audit log. Configure the IdP as described in [REVIEWER_AUTH.md](docs/REVIEWER_AUTH.md). The --reviewer text option is ignored when REVIEWER_AUTH_REQUIRED=on; it is allowed only in local development when explicitly disabled.

```bash
./helper review RUN_ID --approve
```

Other review options include:

```bash
./helper review RUN_ID --reject --notes "Reason for rejection"
./helper review RUN_ID --answer R1 --notes "Human review response"
./helper review RUN_ID --confirm-privileged DOC_ID --notes "Privilege confirmed"
./helper review RUN_ID --reject-privileged DOC_ID --notes "Why the designation was rejected"
./helper review RUN_ID --retry-privileged-cleanup DOC_ID
./helper review RUN_ID --review-provider-retention DOC_ID --notes "Retention disposition reviewed"
```

A local privilege flag withdraws facts and purges local derived caches but does not delete the original source or earlier audit/conversation excerpts. For a known Meta Files API upload, an operator can request deletion of the exact recorded file ID with the privilege-review command shown below. Memo approval remains blocked until the Files API confirms deletion and a separate provider-retention disposition is recorded. This covers the uploaded file object only; it does not prove deletion of inference requests, logs, backups, or other provider-side records.

Run from the agent directory:

    ./helper review RUN_ID --delete-provider-file DOC_ID
    ./helper review RUN_ID --review-provider-retention DOC_ID --notes "Describe remaining provider-retention questions."

The 50-page visual fallback limit is per request, not per PDF. PDFs above 50 pages are now routed through sequential rendered-page batches, with original page numbers retained and the entire sequence verified before a transcript cache is written. Full rendering and a valid source-bound page manifest are required.

See [the production-readiness gates](docs/PRODUCTION_READINESS.md), [the security/privacy review worksheet](docs/SECURITY_PRIVACY_REVIEW.md), and [the independent validation protocol](docs/INDEPENDENT_VALIDATION_PROTOCOL.md) before using restricted case materials.

### Verify an Investigation

```bash
./helper verify RUN_ID --memo
./helper verify RUN_ID --checklist
```

### Branch an Investigation

```bash
./helper branch RUN_ID
```

### Reset the Workspace

```bash
./helper reset
```

Use this command carefully and ensure that case evidence and records are preserved.

## Verification and External Data Processing

Verification defaults to on. It can be disabled only for controlled testing through `.env`:

```env
VERIFICATION=off
```

External processing of case contents defaults to disabled. The operator must explicitly enable it only after confirming the authority, client instructions, confidentiality/privilege status, provider terms, region, retention and disclosure basis for the specific matter:

```env
EXTERNAL_DATA_PROCESSING_AUTHORIZED=on
```

The API key availability check in `./helper setup` does not upload case documents. Starting/resuming/branching an investigation or running remote verification sends case content to the configured provider and therefore requires both the global switch and an unexpired signed approval that matches the current matter/document hashes. Restart the process after changing configuration. See [VERIFICATION.md](VERIFICATION.md) for the implemented checks and the limits of signature screening.

## Generate the Forensic Report

After creating an investigation run, return to the repository root and execute the command for your operating system.

**Windows (Git Bash):**

```bash
./agent/.venv/Scripts/python.exe run_forensics_and_export.py
```

**macOS / Linux:**

```bash
./agent/.venv/bin/python run_forensics_and_export.py
```

The script generates an HTML report:

`VeriSight_Forensic_Report.html`

Open the generated file in a web browser to view the report.

## Sample Forensic Report

A sample HTML dossier from a saved investigation run is available here:

**[View the VeriSight AI Forensic Report](docs/VeriSight_Forensic_Report.html)**

The report documents one Project Keystone demonstration run
(`run-20261106T204343Z-c71164`) and includes checklist coverage, signature
screening results, the signature review log, financial exposure calculations,
and evidence-request / memo status.

**Interpretation notes:**
- The reported 67% checklist coverage is specific to this saved run, not a guaranteed system-wide performance metric.
- The $9,127,500 figure is claimed exposure and is explicitly **not verified**; the report distinguishes it from the $4,187,500 contractual cap.
- The SAM-assisted signature result is **UNCLEAR** because usable signature regions were not returned. Visual screening does not establish identity or signature authenticity.
- The memo was not submitted, and two evidence requests are recorded.

This is an illustrative prototype output, not a certified forensic opinion or a legal conclusion. Findings require independent human review.

## Citation-Traceability Benchmark

An offline deterministic citation benchmark lives in `agent/benchmark/`. It checks whether a citation points to an existing, non-privileged document page and whether the quoted text appears on that page. It measures traceability only; it does not establish semantic support, authenticity, OCR correctness, or legal/forensic accuracy.

Run from the `agent/` directory:

```bash
.venv/Scripts/python.exe -m benchmark.evaluate benchmark/sample_case.json
.venv/Scripts/python.exe -m benchmark.evaluate_claim_support benchmark/claim_support_sample.json
.venv/Scripts/python.exe -m unittest tests.test_benchmark tests.test_claim_support_benchmark -v
```

On macOS/Linux, replace `.venv/Scripts/python.exe` with `.venv/bin/python`. The bundled examples are synthetic. The claim-support evaluator measures agreement with supplied reference labels only; it is not an evaluation of live-model performance. Never combine benchmark outputs into a single forensic-accuracy score.

See [the benchmark guide](agent/benchmark/README.md) for the existing synthetic input schema and metrics, [the independent validation protocol](docs/INDEPENDENT_VALIDATION_PROTOCOL.md) for human-adjudicated live evaluation, and the starter annotation template at [independent_annotation_template.csv](agent/benchmark/independent_annotation_template.csv).

## Testing & Validation

The active application unit tests live in `agent/tests/`. The repository-root
`tests/` directory contains only integration checks for the Agensi package
builder, the legacy-compatible report-export wrapper, and static preview
accessibility. It is not a second copy of the application test suite.

Install the application dependencies from the repository root before running
the repository-level integration tests:

```bash
python -m pip install -r agent/requirements.txt
python -m unittest discover -s tests -v
```

Run the application unit suite from the `agent/` directory:

```bash
VERIFICATION=on python -m unittest discover -s tests -v
```

GitHub Actions runs the repository integration tests, the active agent unit
suite, and the AWS infrastructure-template checks. The Python tests use the
offline fake model; they do not measure live-model accuracy, establish legal
conclusions, authenticate signatures, or certify production suitability.

## Agensi Skill Integration

The canonical marketplace-oriented Skill source is maintained under
[`integrations/agensi/`](integrations/agensi/). It is intentionally separate
from the full VeriSight Python application. Its distributable package contains
a root-level `SKILL.md`, three evidence/investigation references, three
Markdown templates, and a standalone Python-standard-library exposure
calculator.

The Skill guides an authorized AI agent through document inventory, issue
checklists, evidence ledgers, chronology and contradiction analysis, missing
evidence requests, financial arithmetic, and draft memo preparation. It does
not include the full agent loop, persistent case-management system, document
transcription pipeline, Meta API client, or application verification engine.
The buyer's agent must have authorized document-reading and MCP/tool access.

Build and test it from the repository root:

```bash
python scripts/build_verisight_skill_zip.py
python -m unittest tests.test_agensi_skill -v
```

The default ZIP is `dist/verisight-skill.zip`. The builder includes only the
eight package files and places `SKILL.md` at the archive root. See the
[release-readiness checklist](docs/AGENSI_SKILL_RELEASE_CHECKLIST.md) before
marketplace submission or any use with client material. The Skill is not legal
advice or a certified forensic product; qualified human review is required.

## Important Limitations

- VeriSight is a hackathon prototype, not a certified forensic system.
- AI-generated findings may be incomplete or inaccurate and require human review.
- A document citation does not independently establish the truth of a claim.
- Missing evidence does not, by itself, establish misconduct or fraud.
- Visual signature comparison assesses visual consistency only. It does not prove signer identity, authenticity, or forgery.
- The provenance and reliability of reference documents must be independently verified.
- VeriSight does not replace qualified legal, accounting, or forensic professionals.
- Do not upload confidential, privileged, or personally identifiable information without appropriate authorization and safeguards.

## Project Status

VeriSight AI was developed as a prototype for the Meta Global AI Developer Hackathon.

The project demonstrates an AI-assisted investigation workflow covering evidence analysis, verification, human escalation, and structured forensic reporting.

## License

No open-source license is currently granted. See [LICENSE_STATUS.md](LICENSE_STATUS.md) before copying, modifying, redistributing, or using this project commercially.

---

**VeriSight AI — Evidence first. Conclusions with accountability.**


## Production validation and commercial release gates

The current main branch is a technical release candidate, not production-approved for restricted case data. The required execution materials are:

- [Production readiness gates](docs/PRODUCTION_READINESS.md)
- [Real OIDC / MFA / RBAC integration test plan](docs/IDP_INTEGRATION_TEST_PLAN.md)
- [Provider due diligence and data-processing review](docs/PROVIDER_DUE_DILIGENCE.md)
- [Security and privacy assessment runbook](docs/SECURITY_PRIVACY_ASSESSMENT_RUNBOOK.md)
- [Maker-checker and tamper-evident audit controls](docs/MAKER_CHECKER_AND_AUDIT_CONTROLS.md)
- [AWS S3 Object Lock remote audit deployment](docs/REMOTE_WORM_AWS_S3.md)
- [Independent validation execution plan](docs/INDEPENDENT_VALIDATION_EXECUTION_PLAN.md)
- [IP and Agensi launch decision](docs/COMMERCIAL_IP_AND_AGENSI_LAUNCH_DECISION.md)
- [Release gate evidence register](docs/templates/RELEASE_GATE_EVIDENCE_REGISTER.csv)
- [Release decision record template](docs/templates/RELEASE_DECISION_RECORD_TEMPLATE.md)

Keep EXTERNAL_DATA_PROCESSING_AUTHORIZED=off and CASE_APPROVAL_REQUIRED=on until the provider, client/controller, privilege and security approvals for the exact data path and matter are documented. Production requires REVIEWER_AUTH_REQUIRED=on, a managed audit HMAC key, and a provisioned AWS S3 Object Lock bucket configured with the deployment guide. The remote S3 sink and CloudFormation/IAM templates are implemented, but no AWS bucket or live cloud write test has been provisioned from this repository. A green CI run is not an independent security, privacy or model-validation result.


## No-cost local-first mode

VeriSight can be developed and its offline controls tested without creating an AWS account or provisioning cloud resources. The example configuration in `agent/.env.example` therefore defaults to:

- `AUDIT_REMOTE_REQUIRED=off`: no S3 client is initialized and no AWS resources are contacted.
- `AUDIT_LOG_HMAC_REQUIRED=off`: the local SHA-256 hash chain remains enabled; HMAC can be enabled separately when a secret is provisioned securely.
- `EXTERNAL_DATA_PROCESSING_AUTHORIZED=off`: case content is not authorized for transmission to a remote model.

**Cost boundary:** local audit storage, local unit tests and synthetic benchmarks do not incur AWS charges. This does not make every possible VeriSight workflow free: live model/API calls, hosted identity providers, or other external services may have separate pricing. If the requirement is strictly $0, do not configure a paid model API key or invoke live model/API workflows; use the offline test suites and synthetic examples only.

From the repository root, offline tests can be run without AWS credentials or model API access:

```bash
python -m unittest discover -s tests -v
cd agent
AUDIT_REMOTE_REQUIRED=off AUDIT_LOG_HMAC_REQUIRED=off VERIFICATION=on python -m unittest discover -s tests -v
```

On Windows PowerShell, set the environment variables with `$env:NAME="value"` before running the second command. The helper's `./helper test` command also explicitly disables remote audit for its offline test run.

The local audit journal is **tamper-evident, not immutable**. A person with sufficient access to the same computer may alter both the journal and local files; HMAC improves detection only when its key is kept separately from that computer or account. Local-first mode is for development and synthetic-data evaluation, not a substitute for independently administered WORM storage or production approval. See [the zero-cost local-first guide](docs/LOCAL_FIRST_ZERO_COST.md) and [production readiness gates](docs/PRODUCTION_READINESS.md).

## Evidence traceability and integrity

New facts recorded by this version are bound to the exact source-document SHA-256 and the SHA-256 of the cached transcription artifact used for quote matching. When a valid source-bound PDF render manifest exists, the fact also records the rendered page-image SHA-256. The case audit event records these provenance hashes, while the case-state hash binds the complete fact, including its quotation and claim. Historical fact records are not retroactively backfilled.

A quote match is checked against the saved transcription, which may be model-generated. It is not by itself an independent verification against the original PDF/image bytes, semantic support for the claim, source authenticity, or legal admissibility. Hashes identify the artifacts but this change does not create a separate immutable archive. Reviewers must retain the original source and relevant transcription artifacts in an approved controlled location and consider OCR/transcription limitations. See [Evidence Traceability and Integrity](docs/EVIDENCE_TRACEABILITY.md) for the precise guarantees and limits.
