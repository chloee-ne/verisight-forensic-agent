# Maker-checker and tamper-evident audit controls

**Implementation branch:** `security/maker-checker-tamper-evident-audit`  
**Purpose:** enforce two-person memo sign-off and make unauthorized edits to the local case snapshot or audit journal detectable.

## 1. Maker-checker workflow

The AI agent still drafts the memo. A human attorney or case administrator must explicitly accept responsibility for reviewing the complete draft and its cited evidence. A second, separately authenticated OIDC principal must then approve it.

For a verified memo awaiting sign-off:

1. Sign in as the accountable preparer and acknowledge the draft:

   ```bash
   ./helper review RUN_ID --accept-preparation \
     --notes "I reviewed the complete memo and its cited evidence."
   ```

2. Sign in with a different OIDC account and approve:

   ```bash
   ./helper review RUN_ID --approve \
     --notes "I independently reviewed the memo and approve it."
   ```

The application compares the stable OIDC audit identity (`issuer#subject`), not a display name or email address. The preparer cannot approve the same memo. A newly filed/re-filed memo clears the prior preparation acknowledgement and must go through the two-person workflow again. An unverified memo cannot be accepted for preparation or approved.

The preparation acknowledgement is an accountability checkpoint; it does not assert that the human wrote the AI-generated text. The person accepting preparation is responsible for independently checking the full memo and cited source evidence.

The CLI requires `case-admin` or `attorney` for the preparation acknowledgement. The final approval continues to require one of `case-admin`, `legal-counsel`, or `attorney`. The software enforces different principals, but does not yet implement matter-level reviewer assignment, conflict-of-interest policy, or an organization-specific role-separation matrix. Those remain governance and integration-test requirements.

In local development only, when `REVIEWER_AUTH_REQUIRED=off`, labels must be supplied using `--reviewer`; local labels are not production identity proof.

## 2. Local audit journal

Each case now has two linked records:

- Case snapshot: `workspace/case_records/RUN_ID.json`
- Journal: `workspace/audit/RUN_ID.jsonl`

Each journal event includes a monotonically increasing integer sequence (booleans are rejected), previous-event hash, actor, action, timestamp, a canonical lowercase SHA-256 digest of the event detail and an optional canonical lowercase SHA-256 digest of the case state (excluding the embedded audit array). The verifier checks hexadecimal digest shape before comparing hashes and HMAC values. The journal entry itself is hashed. The case JSON stores the sequence and hash of each corresponding journal event. Opening a case verifies the chain, each case-to-journal reference, and the latest state digest before permitting further work.

The journal is appended and fsynced before the replacement case snapshot is written. A crash or failed snapshot write can therefore leave a detectable journal/snapshot mismatch. The application fails closed rather than silently repairing an inconsistent case. Restore the matching case snapshot and journal from a known-good backup; do not delete or regenerate the journal to make the error disappear.

The application also applies restrictive local file/directory permissions where the operating system permits it. These permissions are defense in depth, not a security boundary against a host administrator.

## 3. Production HMAC configuration

The zero-cost local-first `.env.example` intentionally sets HMAC as optional and remote audit off. A separate production deployment profile must explicitly set:

```dotenv
AUDIT_LOG_HMAC_REQUIRED=on
VERISIGHT_AUDIT_HMAC_KEY=
```

Before opening or migrating a production case:

- Generate a cryptographically random secret of at least 32 UTF-8 bytes.
- Inject it as `VERISIGHT_AUDIT_HMAC_KEY` through an external secret manager or protected runtime secret facility.
- Do not commit the secret, place it in the case directory, or include it in backups/log exports.
- Keep the same authorized key available to verify the case journal. A missing or incorrect key causes verification to fail closed.
- The current implementation does not provide transparent key rotation or multi-key verification. Do not rotate the secret on an active case without a documented migration/re-anchoring procedure and retained old-key custody.

For no-cost local development, keep `AUDIT_REMOTE_REQUIRED=off`; HMAC can remain off unless a separately controlled key is available. For a production deployment, require HMAC and use the protected secret-delivery procedure above. For automated offline tests, the CI workflow explicitly sets `AUDIT_LOG_HMAC_REQUIRED=off`. The tests still exercise HMAC signing and wrong-key detection. That test-only setting must not be copied into production.

## 4. Verify a case

From the application directory, with the same audit secret available:

```bash
./helper audit-verify RUN_ID
```

A successful result reports the verified event count, current chain head, whether HMAC was used, and the storage mode. A legacy case with no journal is anchored on first open: its current snapshot is linked to a new journal, but the old embedded audit history cannot be retroactively proven authentic. This migration is not evidence that the historical entries were untampered before the journal existed.

If the journal exists but the case snapshot is missing, if the two records disagree, if a journal line has been edited/reordered/truncated, or if HMAC verification fails, the case must not be processed until a controlled recovery is completed.

## 5. AWS S3 Object Lock remote journal

The application now supports a remote sink using a versioned S3 general-purpose bucket with Object Lock `COMPLIANCE`, default retention, per-object retention, SSE-KMS and conditional `If-None-Match: *` writes. Each audit event is a separate object with a deterministic sequence key under a SHA-256 digest of the run ID. The object contains audit metadata and hashes only; source documents, evidence quotes, prompts and memo bodies are not uploaded.

When `AUDIT_REMOTE_REQUIRED=on`, case opening checks:
- Expected AWS bucket owner and actual bucket region match the configured region/KMS key ARN.
- Bucket Versioning enabled and Object Lock enabled.
- Bucket default COMPLIANCE retention exactly matches `AUDIT_S3_RETENTION_DAYS`.
- The remote object-version inventory matches the complete local chain with no extra versions or delete markers.
- Each object body and event-hash metadata matches the local event.
- Each object version has COMPLIANCE retention and uses the configured SSE-KMS key.

Every event is written to S3 before the local JSONL journal and case snapshot advance. An AWS write error fails closed. If S3 accepted an event but local persistence then fails, the next case open detects the remote/local mismatch and stops for controlled recovery rather than silently forking the chain.

Remote mode requires `AUDIT_LOG_HMAC_REQUIRED=on` and a valid externally supplied HMAC key; the application refuses remote WORM mode if HMAC is disabled or the key is missing. Deploy the bucket and KMS key with [infra/aws/audit-bucket.yaml](../../infra/aws/audit-bucket.yaml), then attach [infra/aws/audit-writer-policy.template.json](../../infra/aws/audit-writer-policy.template.json) to the application IAM role. Follow [REMOTE_WORM_AWS_S3.md](REMOTE_WORM_AWS_S3.md) to configure `AUDIT_S3_BUCKET`, `AUDIT_S3_REGION`, `AUDIT_S3_EXPECTED_BUCKET_OWNER`, `AUDIT_S3_KMS_KEY_ARN`, `AUDIT_S3_RETENTION_DAYS` and `AUDIT_REMOTE_REQUIRED=on`.

**No AWS infrastructure has been provisioned by this code change.** The adapter and templates exist, but the organization still needs to create the stack in its own account, assign runtime credentials, execute a live write/read/tamper test, monitor CloudTrail in an independent destination and conduct recovery testing.

The retention value must be selected and approved by the organization's legal, privacy and records-management owners. COMPLIANCE retention is consequential and is not a normal cleanup setting; S3 will not allow a protected object version to be deleted or shortened before its retain-until date.

Required follow-up evidence includes:
- CI results for both mirrored test suites.
- A two-account integration test using the real organizational IdP.
- Tamper tests for case JSON, journal edit, truncation, deletion, reordering, wrong key and missing key.
- A recovery exercise using known-good copies.
- A security review of secret delivery, host permissions, concurrent writers and operational monitoring.
- A deployment design for remote WORM/append-only storage and external hash anchoring.

**Release status:** local maker-checker and the remote S3 Object Lock integration are implemented in code. Production remains **NO-GO** until AWS resources are deployed, IAM/KMS controls are reviewed, live remote tests and recovery are evidenced, real IdP testing is completed, and independent security/privacy approval and the other release gates are closed.
