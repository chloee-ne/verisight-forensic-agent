# Legal case-investigation agent

An agent that investigates a legal case from its documents — PDFs, scans, and photos — using the Meta Model API. It drafts a checklist of what must be proven, plans, records what it can prove in a case-management system, escalates to a person when it cannot prove something, and files a memo for attorney sign-off.

The case is a folder outside this directory, named by `CASE_DIR` in `.env`: an `objective.md` and a `documents/` folder of PDFs and images, nothing else (default: `../cases/northbridge-v-caldera`, a fictional dispute over a failed ERP go-live, 21 documents).

## Quick start

```bash
cp .env.example .env      # add MODEL_API_KEY; CASE_DIR names the case
./helper setup            # creates .venv (OpenAI Python SDK), copies the case's documents into the inbox, checks the key
```

**Important data boundary:** the API key check during `./helper setup` only checks model availability; it does not transmit the case files. Running, resuming, branching, document analysis, signature screening, memo verification, or remote verification requires both `EXTERNAL_DATA_PROCESSING_AUTHORIZED=on` and an unexpired signed approval bound to the exact case objective, inbox document hashes, provider/model, and processing purpose. Keep the global switch off until the responsible organization has approved the provider, terms, region, retention, and disclosure basis. See ../docs/CASE_APPROVAL.md.

The agent talks to the Meta Model API with the official OpenAI Python SDK (`base_url=https://api.meta.ai/v1`). `./helper` selects `.venv/Scripts/python.exe` on Windows or `.venv/bin/python` on macOS/Linux.

Documents are read through the Files API, up to 4 at a time in parallel. The rendered-page fallback supports up to 50 page images per request. PDFs above 50 pages bypass the one-shot PDF route and are transcribed in sequential batches while retaining original page numbers; every batch and the complete page sequence must validate before a transcript is cached. The `--reviewer` values recorded by the CLI are operator-entered audit labels, not authenticated identities; production requires login, role-based access, and protected audit storage.

The fallback requires a complete SHA-256-bound render manifest under `workspace/inbox/pages/`. `./helper setup` creates it only after a successful, contiguous full render with Poppler's `pdftoppm`; incomplete or unverified page sets are rejected. A verified `pdfinfo` page count also allows the normal Files API path when local rendering is unavailable.

## Commands

```bash
./helper setup                         # reset the inbox to the case's documents
CASE_DIR=../cases/other ./helper setup # work on a different case
./helper test [--no-verification]      # offline tests; verification is on by default; never call the live API
./helper run --turns 30                # run the agent
./helper run --resume RUN_ID --turns 15
./helper review RUN_ID --approve --reviewer "Name" | --reject --reviewer "Name" --notes "..." | --answer R1 --notes "..."
./helper review RUN_ID --confirm-privileged DOC_ID --reviewer "Name" --notes "..."
./helper review RUN_ID --reject-privileged DOC_ID --reviewer "Name" --notes "..."
./helper review RUN_ID --retry-privileged-cleanup DOC_ID --reviewer "Name"
./helper review RUN_ID --delete-provider-file DOC_ID --reviewer "Name"
./helper review RUN_ID --review-provider-retention DOC_ID --reviewer "Name" --notes "Retention disposition reviewed"
./helper verify RUN_ID --memo | --checklist   # run the verification checks on a finished run
./helper branch RUN_ID                 # continue a run from its checklist with verification on
./helper reset [--clear-runs]
```


## Privilege and provider retention workflow

A local privilege flag withdraws facts and purges local derived caches but does not delete the original source or earlier audit/conversation excerpts. Where VeriSight has a recorded Meta Files API upload ID, use the following command to delete that exact upload:

    ./helper review RUN_ID --delete-provider-file DOC_ID --reviewer "Reviewer label"

Memo approval remains blocked until the API confirms deletion and a separate provider-retention disposition is recorded:

    ./helper review RUN_ID --review-provider-retention DOC_ID --reviewer "Reviewer label" --notes "Describe remaining provider-retention questions."

This confirms deletion from the Files API only, not erasure of inference requests, logs, backups, or other provider-side records. If no Files API ID is recorded, an operator must still investigate whether non-file requests or older uploads may have processed the document. Reviewer labels are not authenticated identities. See ../docs/PRODUCTION_READINESS.md, ../docs/SECURITY_PRIVACY_REVIEW.md, and ../docs/INDEPENDENT_VALIDATION_PROTOCOL.md before production use.


## Signed case-level external processing approval

EXTERNAL_DATA_PROCESSING_AUTHORIZED=on is only the global operator switch. CASE_APPROVAL_REQUIRED defaults to on and additionally requires a signed approval bound to CASE_ID, the case objective hash, every current inbox document hash, the configured provider/model, and the requested processing purpose. A changed or newly released document invalidates the prior approval.

Configure CASE_ID, CASE_APPROVAL_PUBLIC_KEY_FILE, CASE_APPROVAL_ISSUER, CASE_APPROVAL_ALLOWED_ROLES, and CASE_APPROVAL_MAX_DAYS in .env. Then run:

    ./helper approval-request
    ./helper approval-sign --private-key /secure/vault/private.pem --approver-sub "subject" --approver-name "Name" --approver-role case-admin --approver-issuer "https://your-idp.example" --valid-days 7
    ./helper approval-verify

The signing private key is encrypted and must remain outside the repository in an organization-controlled vault. See ../docs/CASE_APPROVAL.md. The approver subject/name/role are signed assertions for now; they are not yet authenticated through OIDC. This control is not an SSO or RBAC implementation.

## Repository map

- `legal_agent/` — the agent loop (`loop.py`) and `system_instructions.md`, sent as its system prompt every turn.
- `verification/` — the verification layer (`VERIFICATION=on`), with checklist, memo, claim, and evidence-request checks. See [`VERIFICATION.md`](VERIFICATION.md), especially the limitations of multimodal signature screening.
- `agent_kit/` — case records, evidence tools, document analysis, model client, and settings.
- `tests/` — offline tests and the fake Model API used by them.
- `workspace/inbox/` — documents visible to the agent. `workspace/runs/` — saved progress. `workspace/case_records/` — case records. `workspace/cache/` — extracted text.

When the agent escalates for missing evidence, the run stops; once new documents are released into the inbox, resume the same run.

## Agensi Skill adaptation

The separate marketplace-oriented adaptation is in [`../integrations/agensi/`](../integrations/agensi/). It is experimental and is not feature-equivalent to this Python application. It must be tested in each target agent environment before publication.
