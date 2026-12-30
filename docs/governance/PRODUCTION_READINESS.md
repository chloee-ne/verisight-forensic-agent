# VeriSight production readiness and release gates

**Assessment date:** 2026-12-26  
**Decision:** **NO-GO for real client, privileged, personal, or confidential case material.**  
**Current intended use:** synthetic or specifically approved demonstration material only.

This document separates capabilities implemented in the repository from approvals and controls that cannot be established by passing software tests.

## Release gates

| Area | Current implementation | Required evidence before production |
|---|---|---|
| Reviewer identity and authority | The local CLI uses OIDC Authorization Code + PKCE, verifies RS256/ES256 ID tokens, maps signed group claims to roles, records issuer#subject, supports fail-closed configured acr/amr allow-lists, and enforces a local maker-checker rule for memo preparation and approval. It is not a centrally hosted multi-user application and has not been integration-tested against a real IdP. | Configure the real OIDC client and exact assurance values; verify IdP MFA, group claims, role revocation, callback and audit behavior; complete real-IdP two-account tests; implement matter-specific reviewer assignment and organization-specific role-separation policy. |
| Case-level external processing | Ed25519 approval binds the objective, all inbox document hashes, PDF render hashes, provider/model, purposes, approver subject/issuer/role, and expiry. Approval signing now uses the verified OIDC CLI identity. | Configure the real IdP and issuer trust, provision the public key securely, protect the encrypted private key in an organizational vault, and perform end-to-end integration tests before enabling external processing. |
| Meta Files API deletion | A review command can delete a known upload ID and records whether the Files API confirmed deletion. | Test against an approved Meta account; review provider contracts/retention terms and confirm handling of inference requests, logs, backups, and other derivative records with the provider. |
| Independent model validation | Offline fake-model tests and deterministic synthetic benchmarks are present. | Complete the independent, blind, human-adjudicated protocol in INDEPENDENT_VALIDATION_PROTOCOL.md. |
| Security and privacy | Some fail-closed gates and evidence-handling safeguards exist. There is no independent security/privacy sign-off. | Complete SECURITY_PRIVACY_REVIEW.md, remediate findings, and obtain written approval from the responsible organization. |
| Commercial and marketplace release | Agensi Skill source and ZIP builder exist. No repository license has been granted. | Confirm authorship and third-party rights; choose license/distribution terms; test in Agensi; obtain platform approval; approve seller/buyer terms. |
| Long PDFs | Rendered fallback processes complete, verified PDFs in sequential batches of no more than 50 pages per request. | Run real-provider integration tests with approved synthetic PDFs and confirm the target model/API accepts the image payload size and quality. |

## Non-negotiable operating conditions

1. Keep EXTERNAL_DATA_PROCESSING_AUTHORIZED=off unless the responsible organization has documented authority to send the particular documents to the configured provider. Keep CASE_APPROVAL_REQUIRED=on and provision the trusted approval public key through a protected configuration channel. Before every model turn and resume, the local application re-checks all document references retained by the run against active/untrusted privilege flags across workspace case records; a conflict pauses the whole conversation before its saved history can be replayed. Memo submission and direct memo verification also gate their cited sources. This remains a local best-effort filesystem check, not a race-free transaction or cross-workspace/tenant isolation, and it does not classify documents that have never been flagged.
2. Keep REVIEWER_AUTH_REQUIRED=on. The OIDC-verified issuer#subject is the audit identity; the typed --reviewer label is honored only when authentication is explicitly disabled for isolated local development.
3. A successful Meta Files API deletion means only that the identified upload was deleted from that API. It is not proof that inference requests, logs, backups, abuse-monitoring records, or other provider-side material have been erased.
4. A traceable citation is not proof that the cited source semantically supports a claim. Model output is not a legal opinion or forensic conclusion.
5. Never describe the product as certified, independently validated, court-ready, or production-approved until the corresponding evidence exists.

## Current operational commands

Run from the agent directory after flagging a document for privilege review:

    ./helper review RUN_ID --confirm-privileged DOC_ID --notes "..."
    ./helper review RUN_ID --delete-provider-file DOC_ID
    ./helper review RUN_ID --review-provider-retention DOC_ID --notes "Describe remaining provider-retention questions and the scope of review."

Each review command triggers OIDC login and role authorization when REVIEWER_AUTH_REQUIRED=on. The deletion command also requires a valid configured Meta API key and a provider file ID recorded by VeriSight. It is deliberately available only within an active privilege-review workflow. It does not upload the document again. Memo approval remains blocked until the known upload is deleted and a separate retention disposition is recorded.

For a document with no recorded Files API ID, the operator must still investigate whether non-file model requests or older uploads may have processed its content. A manual retention note does not prove erasure.

## Long-PDF behavior

- The rendered-page fallback limit is **50 page images per request**, not 50 pages per document.
- PDFs larger than 50 pages bypass the one-shot PDF route and use consecutive page batches (for example, pages 1–50, 51–100, 101–120).
- Original page numbers are retained in the transcription contract. Every batch must return exact ordered page coverage.
- No transcript cache is written until every batch has succeeded and the full document page sequence has been verified.
- A missing, incomplete, tampered, or unverified render manifest causes a fail-closed error. The operator must render the complete source PDF before reprocessing.
- This solves the software's batch-size limitation. It does not guarantee OCR/transcription accuracy or prevent a model from omitting or misreading content.

## Evidence required to change the decision

A release owner should attach: identity-provider configuration and authorization tests; provider deletion test logs and provider-retention answers; independent benchmark report and adjudication records; security/privacy assessment and remediation evidence; signed rights/license decision and Agensi test/approval record; and a release-specific CI/test report.

Until all applicable gates are closed, the correct status remains **prototype / release candidate — not approved for production use with restricted case material**.


## 2026-12-26 technical baseline and remaining gates

The technical baseline on main is commit a6586f79b5c4eb6764d6b97ab1785a83058c0a8d. At the time of this assessment, GitHub Actions reports success for Root tests, Agent tests, both dependency audits, Agensi Skill package validation/build/upload, and Pages build/deployment. The repository has no open pull requests or issues. This proves the tested code and package workflow ran successfully; it does not prove real-IdP integration, external security approval, legal authority, model accuracy or production readiness.

The following newly explicit blockers must be tracked separately:
- **MFA assurance:** the local OIDC code now supports configurable ACR/AMR allow-lists and fails closed if authenticated review is enabled without at least one configured assurance claim. Actual IdP claim values, MFA policy and sign-in-log proof remain unconfigured and untested.
- **Separation of duties:** the local CLI now prevents the same OIDC issuer/subject from acknowledging preparation and approving a verified memo. Real-IdP two-account testing, matter-specific reviewer assignment and organization-specific role-separation policy remain open.
- **Audit integrity:** the case record has a chained local JSONL journal, case-state binding and HMAC; an AWS S3 Object Lock COMPLIANCE sink now writes one encrypted, immutable version per audit event, verifies the complete remote inventory on case open and fails closed on mismatches. CloudFormation and least-privilege IAM templates are included. The AWS bucket/key/role are not provisioned and no live cloud test has run; managed-key custody, separate-account administration, CloudTrail monitoring, recovery exercise and independent review remain open.
- **Case isolation:** a production multi-tenant service boundary has not been established. The current product is a local CLI workflow.
- **Provider and privacy evidence:** legal provider identity, DPA, data regions, subprocessor list, training use, retention and full deletion scope have not been documented for the exact endpoints/account tier.
- **Independent validation:** the benchmark fixtures are synthetic examples and the study has not been run on a blind hold-out set with two independent annotators and an adjudicator.
- **Commercial/IP:** LICENSE_STATUS.md remains All Rights Reserved. Rights-chain review and the Agensi seller authorization have not been signed.

## Execution documents and evidence registers

Use the documents below as the controlled execution package. Do not mark a gate closed based only on a completed checklist; attach the underlying evidence and reviewer sign-off.

- Real IdP, MFA, role and revocation test plan: [IDP_INTEGRATION_TEST_PLAN.md](IDP_INTEGRATION_TEST_PLAN.md); record results in [IDP_TEST_RESULTS.csv](templates/IDP_TEST_RESULTS.csv).
- Provider/endpoint due diligence: [PROVIDER_DUE_DILIGENCE.md](PROVIDER_DUE_DILIGENCE.md).
- Security and privacy testing scope: [SECURITY_PRIVACY_ASSESSMENT_RUNBOOK.md](SECURITY_PRIVACY_ASSESSMENT_RUNBOOK.md); use [SECURITY_PRIVACY_REVIEW.md](SECURITY_PRIVACY_REVIEW.md) for the review worksheet.
- AWS remote WORM implementation and deployment: [REMOTE_WORM_AWS_S3.md](REMOTE_WORM_AWS_S3.md), [CloudFormation bucket/KMS template](../infra/aws/audit-bucket.yaml), and [writer IAM policy template](../infra/aws/audit-writer-policy.template.json).
- Independent validation execution: [INDEPENDENT_VALIDATION_EXECUTION_PLAN.md](INDEPENDENT_VALIDATION_EXECUTION_PLAN.md), [annotation template v2](../benchmark/independent_validation_annotation_template_v2.csv), and [study manifest template](../benchmark/independent_validation_manifest_template.json).
- Rights-chain and marketplace decision: [COMMERCIAL_IP_AND_AGENSI_LAUNCH_DECISION.md](COMMERCIAL_IP_AND_AGENSI_LAUNCH_DECISION.md) and [AGENSI_SKILL_RELEASE_CHECKLIST.md](AGENSI_SKILL_RELEASE_CHECKLIST.md).
- Master evidence register: [RELEASE_GATE_EVIDENCE_REGISTER.csv](templates/RELEASE_GATE_EVIDENCE_REGISTER.csv).
- Final approval record: [RELEASE_DECISION_RECORD_TEMPLATE.md](templates/RELEASE_DECISION_RECORD_TEMPLATE.md).

**Release decision remains NO-GO** for real client, privileged, personal, regulated or commercially confidential data, and for a paid Agensi listing, until the applicable gates are supported by evidence and approved by the responsible people.

## 2026-12-26 follow-up: maker-checker and audit implementation

The implementation branch adds:
- A preparer acknowledgement for verified memos, restricted to an authenticated `case-admin` or `attorney`.
- A hard check that the final approver's stable OIDC issuer/subject differs from the acknowledged preparer.
- Invalidation of the preparation acknowledgement whenever a memo is re-filed.
- A per-case JSONL SHA-256 audit chain bound to the current case-state digest, with optional HMAC authentication and fail-closed verification.
- A local `audit-verify` command and offline tests covering maker self-approval, case/journal tampering, legacy anchoring and wrong/missing HMAC keys.

The local maker-checker and hash-chain controls are implemented. An AWS S3 Object Lock COMPLIANCE sink, one-object-per-event conditional writes, SSE-KMS encryption, remote-version verification, CloudFormation and writer-policy templates are also implemented. These controls do **not** establish matter-level reviewer assignment, real-IdP/MFA integration, a deployed AWS account configuration, separately administered CloudTrail monitoring, independent recovery testing or independent security validation. Production must set `AUDIT_REMOTE_REQUIRED=on`, `AUDIT_LOG_HMAC_REQUIRED=on`, and inject the HMAC secret through an external secret manager. The application role has no delete or bucket-administration permission; remote deployment and live verification remain outstanding.

Use [MAKER_CHECKER_AND_AUDIT_CONTROLS.md](MAKER_CHECKER_AND_AUDIT_CONTROLS.md) and [REMOTE_WORM_AWS_S3.md](REMOTE_WORM_AWS_S3.md) for operator procedures, AWS deployment, key custody, legacy migration, verification and residual risks. The release decision remains **NO-GO** for restricted production data until the AWS resources are provisioned, live write/read/tamper and recovery tests pass, and the remaining identity, security, provider, privacy, validation and legal gates have evidence and sign-off.


## No-cost local-first operating profile (2026-12-26)

The repository's example configuration is intentionally local-first:

- `AUDIT_REMOTE_REQUIRED=off` prevents initialization of the AWS S3 sink. Do not deploy the CloudFormation stack or create KMS keys/buckets for this profile.
- `AUDIT_LOG_HMAC_REQUIRED=off` permits local development without provisioning a secret-management service. The SHA-256 event chain and case-state binding remain active.
- `EXTERNAL_DATA_PROCESSING_AUTHORIZED=off` remains mandatory unless a specific, documented approval authorizes a remote model workflow.

This profile avoids AWS infrastructure charges, but it does **not** guarantee that all product usage is free: live model/API calls and external identity or hosting services may be billable. For a strict zero-spend workflow, run offline tests and synthetic benchmarks only, and do not invoke remote model/API workflows.

The local journal is tamper-evident, not WORM/immutable. A host administrator who can modify the application and its local records may be able to defeat local-only controls. This profile is not production-approved for real client, privileged, personal, regulated or confidential case material. The AWS implementation remains available as an optional future deployment and must stay disabled until budget, retention, account ownership and security approvals are explicit.
