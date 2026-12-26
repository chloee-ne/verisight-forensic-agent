# VeriSight security and privacy assessment runbook

**Purpose:** turn the existing self-assessment into a reviewable external assessment.
**Reference framework:** NIST CSF 2.0 (GOVERN, IDENTIFY, PROTECT, DETECT, RESPOND, RECOVER) and NIST AI RMF / Generative AI Profile. These are risk-management frameworks, not VeriSight certifications.
**Current status:** no independent security, penetration-test or privacy sign-off is recorded.

## 1. Scope and architecture freeze

The reviewer must assess one exact release, not a moving branch. Record:
- Main commit SHA and release archive hashes.
- Deployment architecture: local CLI versus hosted service (do not imply a hosted multi-tenant boundary exists).
- Exact Python/runtime, OS, model/API endpoint and version, SAM version, PDF renderer and all dependencies.
- Data flow for source files, rendered pages, provider uploads, prompts, extracted text, results, case JSON, audit events, HTML exports, backup and deletion.
- Roles, identity provider, key custody, secrets manager, support access and external subprocessors.
- Threat actors: malicious document author, malicious or compromised reviewer, cross-case user, compromised workstation, provider insider, stolen API key and supply-chain attacker.

Do not use real client data in the assessment unless the sponsor has explicitly approved the test data and environment.

## 2. Finding severity and remediation rule

Use the organization's established vulnerability rating scale. If none exists, the independent reviewer should define one before testing. As a minimum:
- **Critical:** credible path to broad unauthorized access, privileged-data exfiltration, arbitrary code execution or bypass of a non-negotiable authorization gate.
- **High:** material unauthorized access, privilege escalation, tampering of consequential case records, or exposure of sensitive matter data.
- **Medium/Low:** narrower or defense-in-depth weaknesses with documented mitigations.

No Critical findings may remain open for production. High findings must be fixed and re-tested or accepted in a written, time-limited risk decision by the accountable organization; a developer cannot self-approve the exception.

## 3. Security test matrix

| ID | Area | Required test | Present known state / concern | Evidence required |
|---|---|---|---|---|
| SEC-01 | OIDC identity | Real issuer/client, signature, state, nonce, issuer/audience, expiry, key rotation | Synthetic unit tests pass; real IdP not integrated | IDP test report |
| SEC-02 | MFA assurance | Prove MFA is required for every allowed user and action | App supports configurable signed acr/amr allow-lists; real IdP policy and claim values not configured or tested | IdP policy, sign-in logs, positive and negative code tests for required claims |
| SEC-03 | RBAC | Test every command against every role, including deny-by-default | Code maps groups to roles; live group claim and role design untested | Role matrix and negative tests |
| SEC-04 | Revocation | Disable account/remove group, test new and already-started process behavior | CLI authenticates per action; instant revocation is not guaranteed | IdP audit plus observed propagation time |
| SEC-05 | Separation of duties | Prevent preparer from approving own memo; enforce case assignment | Local OIDC-principal maker-checker added; real-IdP two-account test and matter assignment remain open | Approved policy, integration test, and independent review |
| SEC-06 | Audit integrity | Modify, truncate, reorder and replace JSON audit events; verify detection and recovery | Local SHA-256/HMAC chain plus AWS S3 Object Lock COMPLIANCE adapter, SSE-KMS, version inventory checks and fail-closed writes; no AWS bucket provisioned | Live bucket test, external CloudTrail monitoring, recovery exercise and independent review |
| SEC-07 | Case isolation | Attempt path traversal, run-ID substitution and cross-case reads/writes | No production multi-tenant service boundary is established | Negative access tests and architecture decision |
| SEC-08 | External processing | Bypass global flag or signed case approval through every model call, branch, verification or fallback path | Fail-closed gates and offline tests exist | Call graph, negative integration tests |
| SEC-09 | Intake and privilege | Identify privileged/restricted documents before any transmission | Human privilege review exists; preflight classification remains a gap | Intake policy and egress test |
| SEC-10 | Prompt injection | Malicious PDF text, OCR, metadata, URLs, instructions and tool-output injection | Some prompt defenses exist; adversarial test coverage must be reviewed | Red-team corpus and blocked-egress logs |
| SEC-11 | File/parser safety | Oversized, malformed, decompression-bomb, path-traversal and polyglot files | Render/transcription paths exist; resource-exhaustion and sandboxing require independent tests | Fuzz results, CPU/memory limits, sandbox evidence |
| SEC-12 | Secrets | Scan history, branches, artifacts, Actions logs, .env, notebooks and exported ZIPs | CI secret scanning may not cover every history/artifact | Secret scan and rotation record |
| SEC-13 | Storage / export | Local filesystem permissions, backups, temp files, HTML reports and redaction | Case folders and outputs may contain source excerpts | Storage and redaction test |
| SEC-14 | Provider deletion | Test exact upload deletion; separately inspect prompt/log/backup retention | Known file deletion does not prove total erasure | Provider evidence and limitations |
| SEC-15 | Supply chain | SBOM, dependency vulnerability and license scans, provenance and action pinning | Dependency audit passes; complete release SBOM/provenance not established | SBOM, audit report, provenance |
| SEC-16 | Incident response | Compromised key, API key, workstation, reviewer account and accidental disclosure drills | No approved operational incident playbook evidenced | Exercise report and contact tree |

## 4. Audit integrity is a production blocker

The present case record is a local JSON file. Its audit list is useful for traceability, but anyone with write access to that file can potentially alter the record. Do not call this immutable, append-only or tamper-proof.

Required target control:
- Store audit events in an access-controlled append-only or WORM-capable destination outside the case workspace.
- Hash-chain or sign events and anchor periodic checkpoints in a separately administered system.
- Keep signing keys outside the application host and rotate them under documented custody.
- Alert on gaps, invalid hashes, timestamp anomalies, file replacement and failed writes.
- Preserve an export/replay test showing a reviewer can detect tampering.
- Keep source documents, case content and audit metadata under separately documented retention policies.

A local hash chain without an external trust anchor is only tamper-evident against limited accidental edits; a privileged attacker who can rewrite the entire file may recompute it.

## 5. Privacy assessment questions

The privacy reviewer must identify:
- Controller/processor roles and data subjects for each deployment.
- Categories of personal, financial, employment, legal, privileged and confidential data.
- Purpose limitation, necessity, data minimization and lawful/contractual basis.
- Whether a DPIA or equivalent assessment is required.
- International transfers and transfer safeguards.
- Subprocessor list and change notice.
- Retention by source file, rendered image, prompt, output, cache, audit, log, backup and exported report.
- Access/rectification/deletion requests, legal holds and incident notification.
- Client engagement-letter restrictions and privilege/work-product procedures.
- Whether any data category is prohibited from external processing.

No privacy conclusion can be inferred from a successful software test or a provider's general marketing statement.

## 6. Evidence bundle and sign-off

Use the evidence register at docs/templates/RELEASE_GATE_EVIDENCE_REGISTER.csv. Attach:
- Frozen architecture/data-flow diagram and asset inventory.
- Threat model and abuse cases.
- Penetration-test report with severity and re-test evidence.
- IdP/MFA/RBAC integration report.
- Audit-integrity test report and storage design.
- Provider due-diligence and privacy assessment.
- SBOM and dependency/license/security scan.
- Incident-response and recovery exercise.
- Written security and privacy approvals with scope and expiry.

**Required approvers:** product owner, independent security reviewer, privacy/legal reviewer, operational owner and (where client data is involved) the client/controller or delegated authority.

**Current status:** NOT APPROVED — runbook prepared; independent testing and written approval have not been completed.

## 7. Implementation update — 2026-12-26

The local implementation now includes a separate preparer acknowledgement and a different-principal approval check for verified memos. It also adds a case-bound JSONL hash chain, state-digest binding, case/journal reference verification and optional HMAC signing with a configured secret. The automated test suite includes positive and negative maker-checker cases and tamper/key-integrity checks.

The implementation is not a remote immutable audit service. Remote WORM retention, external checkpoints, alerting, independent key custody/rotation, multi-process deployment review, real-IdP two-account evidence, and independent attack/recovery testing remain outstanding. Keep SEC-05 and SEC-06 open until those residual items have an owner, evidence and reviewer sign-off. The exact implementation and limitations are documented in [MAKER_CHECKER_AND_AUDIT_CONTROLS.md](MAKER_CHECKER_AND_AUDIT_CONTROLS.md).

## 8. Remote audit control implementation — 2026-12-26

A reference remote audit adapter and AWS deployment package have been added:
- `agent_kit.audit.S3ObjectLockSink` writes one deterministic object per event with `If-None-Match: *`, Object Lock COMPLIANCE retention and SSE-KMS.
- The adapter checks expected bucket ownership, Versioning, Object Lock and exact default retention before operating.
- On case open, it compares the complete S3 object-version inventory to the local journal, rejects delete markers and duplicate/unexpected versions, then verifies object contents, hash metadata, lock mode, retention date and KMS key.
- The remote acknowledgement precedes the local journal append and case JSON update. Remote failure blocks the case write.
- The CloudFormation template creates the S3 bucket, retention configuration, KMS key, public-access blocks and bucket policy. A separate writer policy template limits the app role to audit event objects and KMS use through S3.

The remote objects contain audit envelope metadata and cryptographic digests, not source evidence, memo text or prompts. `AUDIT_REMOTE_REQUIRED=on` is mandatory in the production example; CI explicitly sets it off and unit tests use a mocked S3 client. No AWS account resource has been deployed from this repository. SEC-06 remains open until an owner deploys the stack, configures role/secret custody, validates a live S3 write/read/tamper path, exercises recovery and obtains independent security approval.

Use [REMOTE_WORM_AWS_S3.md](REMOTE_WORM_AWS_S3.md) for execution details. The retention period is an organizational legal/records decision and must be approved before stack creation.
