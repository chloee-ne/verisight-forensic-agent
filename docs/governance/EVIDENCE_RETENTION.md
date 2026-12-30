# Evidence retention and recovery status

## Purpose

The `evidence-status` command gives a read-only inventory of evidence files that are currently visible to a VeriSight run and the local retention actions recorded for those documents. It is a status report, not a restore or re-analysis command.

Run it from `agent/`:

```bash
./helper evidence-status RUN_ID
./helper evidence-status RUN_ID --document DOC-REPORT
```

## What it reports

For each document referenced by the selected case record, the command reports:

- Whether one unambiguous, regular source file is present in the local inbox.
- Whether a transcript cache appears to exist for the *current* source-file hash. Transcript contents are not opened or displayed; presence does not mean the transcript is valid or accurate.
- Whether a PDF render manifest and all page images pass the existing local integrity check, appear present but unverified, or are missing.
- The local purge counts and status recorded on the latest applicable privilege flag in this case record. Transcription and rendered-page counts are document-specific; analysis-cache purge counts refer to the shared analysis-cache directory and are not attributed to a single document.
- Whether a provider Files API upload ID is recorded and the deletion / retention-review statuses recorded by a human workflow.
- A source-binding summary for current facts. Legacy facts without a recorded source hash remain unbound.
- Whether any path component under the local workspace is a symbolic link. Unsafe paths are not followed by the inventory.

## Audit assurance and limits

`case_audit_integrity: verified` means the local case snapshot and its local SHA-256 journal chain are internally consistent. It does **not** by itself mean that the journal is HMAC-authenticated or independently immutable.

The report exposes an `audit_verification` object:
- `scope: local_chain_only` means only local files were checked.
- `hmac_authentication_status: verified` means the configured HMAC key was used to verify the journal signatures; `not_configured` means the local chain has no keyed authentication.
- `remote_anchor_status: not_checked` is explicit because this command never contacts S3 or another remote audit backend. When remote audit is configured, `audit_warnings` says that its WORM/Object Lock status remains unknown.

Without HMAC, a party able to rewrite both the local case snapshot and journal could recompute the unkeyed hashes. Even with HMAC, this local report does not independently attest host integrity, key custody, or provider-side deletion. The production-readiness and security/privacy gates remain separate; the local no-cost profile is not approved for restricted case materials.

## Status interpretation

- `available`: the local source and currently inspectable derived artifacts appear available and the case audit is verified; this is not a provenance or authenticity verification.
- `recorded_purge`: the verified local case audit records one or more completed local cleanup actions in this run. For analysis caches, this indicates a directory-wide purge record, not a document-specific removal count.
- `review_required`: there is a missing or un-attributed artifact, an unavailable source, an incomplete purge, an unresolved provider-retention item, an unverified case audit, or facts that remain unbound/mismatched to the current source version.
- `blocked_by_privilege_review`: a privilege flag remains active. Do not regenerate derivatives or re-analyze the document until the required human review is complete.
- `no_documents`: the selected run has no document IDs to inspect.

Artifact-level `purged_by_recorded_privilege_action` means only that this run's verified audit and case record report a completed cleanup and a positive removal count for that artifact category. Analysis-cache cleanup is reported separately as `global_purge_recorded`: the underlying purge routine clears the shared analysis-cache directory, so its file count must not be read as the count for the selected document. Attribution is limited to this run's recorded privilege flags. A purge recorded in another run may therefore appear as `missing_unattributed` here. Analysis-cache purge counts are explicitly scoped to the shared cache directory and are never claimed as document-specific. If the case audit is not verified, purge metadata is treated as untrusted and is never used to attribute a missing artifact.

## Privilege and provider-retention uncertainty

When a privilege flag is active, the report distinguishes a recorded cleanup from an unknown cleanup state. `local_purge.status: not_recorded` means this run's flag has no purge record; it is not proof that cleanup happened or did not happen.

`provider_retention.assessment_scope: selected_run_record_only` means provider metadata is read from the selected run only. `external_processing_may_have_occurred` is `true` or `false` only when that exact flag contains an explicit boolean; otherwise it is `null` (unknown), especially for older flags created before the field existed.

`file_id_recorded: false` means no exact Files API upload ID is recorded on this flag. It does **not** prove that the document was never sent in another run, through a non-file model request, or through another provider route. The human retention review must investigate those possibilities with the responsible records owner/provider.

When rendered pages are `present_unverified` while a privilege flag is active, the report explicitly warns that page assets remain on disk and must not be opened, used, regenerated, or reprocessed until the authorized human review and cleanup workflow is complete. The report does not inspect the shared analysis-cache directory; its contents and document-level presence remain unknown.

## Inventory scope

The command reports document IDs referenced by the selected run's case record (`read_ids`, facts, or privilege flags). It is not a complete inventory of every document in the case source folder or of artifacts stored outside the local workspace.
Symlink checks are a defensive inventory control against paths already linked when checked; they are not a race-free filesystem sandbox against a concurrent process that can modify the workspace.

## Recovery boundaries

The report never writes files, restores the original source, regenerates page images, recreates transcripts, reads transcript text, scans analysis-cache contents, or contacts a model provider, AWS, S3, or another remote service.

A source hash cannot reconstruct missing file bytes. Restore a missing original only from an authorized records system. PDF page images may be reproducible offline from a retained source when Poppler is installed, but the report does not render them. Recreating transcripts or model-derived analysis requires a separate, authorized external-processing decision; no API call is initiated here.

A `present_unverified` transcript status reports file presence only. It does not validate its JSON structure, source identity, quote content, or transcription accuracy. A verified render-manifest status checks the local manifest and image hashes, not document authenticity or semantic correctness. Provider-side deletion and erasure cannot be proven by this local inventory.

## Cost and network behavior

`evidence-status` is local-only and read-only. It does not require an API key, an AWS account, cloud resources, or paid services. It does not change retention settings or initiate deletion.
