# VeriSight security and privacy review worksheet

**Status:** self-assessment and review plan; no independent security or privacy approval has been completed.  
**Scope:** repository application, local case workspace, Meta Model API integration, reports, and the Agensi Skill adaptation.

## 1. Security boundary and intended use

VeriSight is an experimental, human-led evidence-review prototype. Its local review CLI now supports OIDC Authorization Code + PKCE with signed-ID-token validation and role mapping, but it is not a centrally hosted multi-user case-management service and has not been configured against a real organizational IdP in this repository. Do not use real client files, privileged communications, personal data, regulated records, or confidential business information until the responsible organization has approved the complete data path and every applicable control.

## 2. Data flow to map and verify

For each deployment, document the actual flow:

1. Source documents are copied into the local case inbox.
2. PDF pages may be rendered locally; a SHA-256-bound render manifest links page images to the source PDF.
3. For supported Files API processing, the application uploads a source file and stores its provider file ID in a local registry.
4. Text transcription and document analysis requests are sent to the configured Meta Model API when the external-processing gate is explicitly enabled.
5. Extracted text, analysis results, case records, audit entries, rendered page images, and reports may be stored locally.
6. The application may generate an HTML dossier or an Agensi Skill package.

Verify this flow against the exact release and provider terms before every deployment. Different endpoints and service features may have different retention and processing behavior.

## 3. Controls currently present in the codebase

- External case-content processing defaults to disabled (EXTERNAL_DATA_PROCESSING_AUTHORIZED=off).
- Verification defaults to enabled.
- The setup key check checks model availability without uploading case files.
- Evidence content is treated as untrusted input in model instructions; prompt-injection defenses are implemented.
- PDF render manifests bind the source PDF and each page image by SHA-256.
- Page batches enforce contiguous original page numbering and require complete ordered coverage before caching the full transcript.
- Quotes are checked against saved page text before being recorded as verified.
- Financial arithmetic uses decimal arithmetic and source-linked facts.
- Privilege flags withdraw facts and attempt to purge local derived caches while retaining the original source and provider-ID registry for review.
- Known provider Files API upload IDs can be deleted through an explicit privilege-review command; the response must confirm the exact ID.
- Audit entries record deletion attempts/results and distinguish Files API deletion from complete provider erasure.

These controls reduce specific risks. They do not replace an independent penetration test, privacy impact assessment, access-control design, or provider contract review.

## 4. Material known gaps

| Risk | Current limitation | Required remediation |
|---|---|---|
| Reviewer authentication | Local CLI implements OIDC Code + PKCE, validates signed ID tokens, maps configured group claims and records issuer#subject; real IdP integration, MFA, revocation behavior and role configuration remain untested. Typed --reviewer is a development-only escape hatch when REVIEWER_AUTH_REQUIRED=off. | Configure and integration-test the real IdP; enforce MFA and role claims; bind review actions to verified subjects; use a hosted relying party and secure sessions for multi-user web deployment. |
| Separation of duties | The local CLI requires a preparer acknowledgement for a verified memo and rejects approval by the same OIDC issuer#subject. Real-IdP integration and matter-specific reviewer assignment remain untested or unimplemented. | Complete real-IdP two-account tests; define and test matter-specific reviewer assignment and the organization's role-separation policy. |
| Audit tampering | JSON audit history is locally writable | Move to append-only or tamper-evident storage with integrity verification and retention policy |
| Multi-tenant isolation | No production multi-tenant service boundary is established | Threat-model tenant isolation and test cross-case access |
| Provider retention | Files API deletion covers a known uploaded file object only | Obtain written provider answers on prompts, logs, backups, derived data, regions, and retention |
| Intake-time privilege | A privilege issue may only be identified after prior model processing if an operator has enabled external processing | Add case/document-level preflight classification and approval before any external request |
| Secret management | Developer .env configuration is suitable only for local development | Use managed secrets, rotation, least privilege, and secret scanning in deployment |
| Supply chain | Requirements allow a range and no complete release SBOM/provenance is produced | Pin and review dependencies, generate an SBOM, run vulnerability and license scans |
| Malicious documents | Untrusted document content and parsers still have residual attack surface | Fuzz parsers, constrain resources, scan uploads, sandbox renderers, and assess decompression/size attacks |
| Logging/output leakage | Local audit, analysis and reports may contain sensitive excerpts | Define data minimization, access controls, redaction, retention and secure deletion |
| Incident response | No approved incident response playbook is integrated | Define escalation, containment, notification, evidence preservation and recovery |
| Model reliability | Fake-model tests do not establish live model accuracy | Complete the independent validation protocol |

## 5. Required independent review

A qualified security reviewer should inspect authentication/authorization, tenant isolation, prompt-injection paths, tool invocation, file upload/download/delete, path traversal, parser/render resource exhaustion, report generation, dependency chain, secrets, logs, and audit tampering. Include negative tests and realistic abuse cases.

A qualified privacy/legal reviewer should map data categories, processing purposes, lawful authority/consent, provider/subprocessor terms, international transfers, data location, retention, deletion, client notice, privilege/work-product handling, data-subject rights, breach notification, and contractual restrictions. Document the conclusions and conditions in writing.

## 6. Minimum pre-production checklist

- [ ] Written client/organization authorization for every data category and provider path.
- [ ] Provider terms, subprocessors, location, retention, training/use, and deletion scope reviewed.
- [ ] Pre-upload privilege and confidentiality screening implemented and tested.
- [ ] Real OIDC issuer/client configured and integration-tested, including configured acr/amr allow-lists, MFA policy/sign-in logs, group/role claims, disabled-user behavior, callback state/nonce, token expiry, and audit subject.
- [ ] REVIEWER_AUTH_REQUIRED=on in all production environments; development-only escape hatch disabled.
- [ ] Real-IdP tests confirm case-level RBAC, maker-checker behavior, matter-specific reviewer assignment, role revocation, and the organization's separation-of-duties policy.
- [ ] Tamper-evident audit controls and retention policy approved.
- [ ] Managed secret storage and rotation implemented.
- [ ] Threat model and independent penetration test completed.
- [ ] Dependency vulnerability, license, and SBOM scans reviewed.
- [ ] Logging/report redaction and secure retention/deletion tested.
- [ ] Incident response and recovery drills completed.
- [ ] Independent model validation completed and accepted.
- [ ] Go/no-go signed by product owner, security, privacy/legal, and operational owner.

## 7. Decision

Until the checklist is completed and evidence is retained, classify the project as **not approved for production use with restricted data**. A successful CI run is software quality evidence only; it is not a security or privacy certification.


## 8. Newly explicit findings from the 2026-12-26 implementation review

The following are not hypothetical checklist items; they are known limitations of the current design and must remain visible in release decisions:

1. **MFA assurance is configurable but not configured against a real IdP.** OIDC authentication can require exact signed acr and/or amr allow-list values and fails closed when authenticated review has no assurance configuration. The organization must supply the exact values, enforce MFA at the IdP and provide policy and sign-in-log evidence.
2. **Separation of duties is partially implemented locally.** A preparer must acknowledge a verified memo and a different OIDC issuer/subject must approve it. Real-IdP two-account tests and matter-specific reviewer assignment are still open.
3. **Remote WORM integration is implemented but not provisioned.** The application has a per-case local SHA-256/HMAC chain and an AWS S3 Object Lock COMPLIANCE sink that writes individual event objects, applies SSE-KMS and verifies the remote object-version inventory on case open. The CloudFormation bucket/KMS template and least-privilege writer policy are committed. No real bucket, KMS key or IAM role has been deployed or tested. A compromised AWS administration plane or key custodian remains a risk; use a separate security-controlled account, CloudTrail monitoring, recovery tests and independent review.
4. **There is no proven multi-tenant isolation boundary.** Do not deploy the local CLI as though it were a centrally hosted multi-customer case-management service.
5. **Preflight privilege screening is incomplete.** The local application checks workspace case records for active/untrusted privilege flags before external document processing and before accepting a new fact. It also re-collects document references from a run's read history, facts (including withdrawn facts), flags, signature checks, evidence requests, memo citations, and audit details before every model turn and on resume. If any referenced document has an active privilege flag in any run, the current run pauses before replaying its prior conversation; memo submission and direct memo verification perform their own checks. This deliberately pauses the whole conversation rather than trying to redact model reasoning that may contain privileged material. Source and cache operations also reject detected symlink paths, use atomic cache writes, verify the source hash immediately before a Files API upload, and re-check cached quotations against the current transcript before reuse. These are local code-level safeguards, not a race-free filesystem sandbox. They do not classify documents that have never been flagged, cover records outside the current workspace, or establish a hosted/multi-tenant boundary. A concurrent workspace change between the local scan and remote request is still a residual race. Do not rely on post-processing flags as the sole control; classify and approve documents before any remote request.
6. **A successful Files API deletion is narrow.** It only confirms the identified file object was deleted from that API. It does not prove that prompts, outputs, logs, safety records, backups or other provider-side derivatives were deleted.

## 9. Execution runbook and evidence

Use [SECURITY_PRIVACY_ASSESSMENT_RUNBOOK.md](SECURITY_PRIVACY_ASSESSMENT_RUNBOOK.md) for the test matrix, severity rules and sign-off bundle. Use [IDP_INTEGRATION_TEST_PLAN.md](IDP_INTEGRATION_TEST_PLAN.md) for real MFA/RBAC/revocation testing, and [PROVIDER_DUE_DILIGENCE.md](PROVIDER_DUE_DILIGENCE.md) for endpoint-specific retention, region, subprocessor and deletion questions. Track evidence in [RELEASE_GATE_EVIDENCE_REGISTER.csv](templates/RELEASE_GATE_EVIDENCE_REGISTER.csv).

**Status remains self-assessment only.** No independent security reviewer or privacy/legal reviewer has signed this document. Do not represent it as a penetration test, DPIA, certification or security approval.

## 10. Follow-up implementation update — 2026-12-26

The local CLI now has a maker-checker control: a verified memo requires a human preparer acknowledgement and a separate reviewer identity for approval. The two identities are compared using the OIDC issuer/subject audit identifier. Re-filing a memo invalidates the earlier preparer acknowledgement. A local `REVIEWER_AUTH_REQUIRED=off` label remains development-only and is not authentication evidence.

The local case audit now has a per-case JSONL SHA-256 chain bound to the latest case-state digest, case-to-journal references, best-effort restrictive file permissions, and optional HMAC authentication. Production configuration must require HMAC and inject the key from external secret management. Legacy files are anchored on first migration; their pre-migration history is not retroactively authenticated. The `audit-verify` command verifies the current case and journal.

These changes address the **local code-level** maker-checker and tamper-detection gaps only. They do not provide matter-level reviewer assignment, a hosted authorization boundary, remote append-only/WORM storage, external hash anchoring or immunity to a privileged host attacker. A host administrator who can access both the application and key custody can defeat local controls. The security worksheet remains **OPEN / self-assessment only** until real-IdP two-account tests, managed-key evidence, independent tamper/recovery testing, remote audit architecture, independent penetration testing and signed security/privacy approval are completed.

See [MAKER_CHECKER_AND_AUDIT_CONTROLS.md](MAKER_CHECKER_AND_AUDIT_CONTROLS.md) for exact setup and operating steps.

## 11. AWS remote WORM implementation update

The application now supports a required remote audit backend using Amazon S3 Object Lock COMPLIANCE. Production configuration fails closed unless the bucket name, region, expected owner account, full KMS key ARN and records-approved retention days are set. Bucket Versioning, Object Lock and default retention are checked on case open. The writer role can create/read event objects and use the KMS key through S3, but it is not granted delete, retention-bypass or bucket-administration permissions.

See [REMOTE_WORM_AWS_S3.md](REMOTE_WORM_AWS_S3.md) for deployment, IAM/KMS and operational controls. The code is tested with a mocked S3 client; no live AWS resource or cloud integration test has been completed. Keep SEC-06 **OPEN** until the AWS stack is provisioned, live write/read/tamper/recovery tests pass and an independent reviewer accepts the storage and key-custody design.
