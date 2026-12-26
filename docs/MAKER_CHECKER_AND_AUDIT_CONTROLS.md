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

Each journal event includes a monotonically increasing sequence, previous-event hash, actor, action, timestamp, a digest of the event detail and a SHA-256 digest of the case state (excluding the embedded audit array). The journal entry itself is hashed. The case JSON stores the sequence and hash of each corresponding journal event. Opening a case verifies the chain, each case-to-journal reference, and the latest state digest before permitting further work.

The journal is appended and fsynced before the replacement case snapshot is written. A crash or failed snapshot write can therefore leave a detectable journal/snapshot mismatch. The application fails closed rather than silently repairing an inconsistent case. Restore the matching case snapshot and journal from a known-good backup; do not delete or regenerate the journal to make the error disappear.

The application also applies restrictive local file/directory permissions where the operating system permits it. These permissions are defense in depth, not a security boundary against a host administrator.

## 3. Production HMAC configuration

The sample production configuration sets:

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

For automated offline tests, the CI workflow explicitly sets `AUDIT_LOG_HMAC_REQUIRED=off`. The tests still exercise HMAC signing and wrong-key detection. That test-only setting must not be copied into production.

## 4. Verify a case

From the application directory, with the same audit secret available:

```bash
./helper audit-verify RUN_ID
```

A successful result reports the verified event count, current chain head, whether HMAC was used, and the storage mode. A legacy case with no journal is anchored on first open: its current snapshot is linked to a new journal, but the old embedded audit history cannot be retroactively proven authentic. This migration is not evidence that the historical entries were untampered before the journal existed.

If the journal exists but the case snapshot is missing, if the two records disagree, if a journal line has been edited/reordered/truncated, or if HMAC verification fails, the case must not be processed until a controlled recovery is completed.

## 5. Security limits and remaining production work

This implementation is **tamper-evident local storage**, not immutable or WORM storage.

It improves detection of accidental edits and offline tampering when the HMAC key is protected separately from the journal. It does not defeat an attacker who can control both the application host and the HMAC secret, replace both the case and journal before an external copy is made, or compromise the secret manager. A local administrator can also delete files despite restrictive file modes.

Production still requires a separately administered remote append-only/WORM destination, external integrity checkpoints/alerts, key custody and rotation procedures, tested backup/restore, and independent security review. No cloud bucket, WORM retention policy, remote audit collector or KMS signing service is provisioned by this code change.

Required follow-up evidence includes:
- CI results for both mirrored test suites.
- A two-account integration test using the real organizational IdP.
- Tamper tests for case JSON, journal edit, truncation, deletion, reordering, wrong key and missing key.
- A recovery exercise using known-good copies.
- A security review of secret delivery, host permissions, concurrent writers and operational monitoring.
- A deployment design for remote WORM/append-only storage and external hash anchoring.

**Release status:** the local maker-checker and local journal controls are implemented in code, but production remains **NO-GO** until real IdP testing, managed HMAC key custody, remote audit storage, independent security review and the other release gates are complete.
