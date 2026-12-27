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

## Status interpretation

- `available`: the local source and currently inspectable derived artifacts appear available and the case audit is verified; this is not a provenance or authenticity verification.
- `recorded_purge`: the verified local case audit records one or more completed local cleanup actions in this run. For analysis caches, this indicates a directory-wide purge record, not a document-specific removal count.
- `review_required`: there is a missing or un-attributed artifact, an unavailable source, an incomplete purge, an unresolved provider-retention item, an unverified case audit, or facts that remain unbound/mismatched to the current source version.
- `blocked_by_privilege_review`: a privilege flag remains active. Do not regenerate derivatives or re-analyze the document until the required human review is complete.
- `no_documents`: the selected run has no document IDs to inspect.

Artifact-level `purged_by_recorded_privilege_action` means only that this run's verified audit and case record report a completed cleanup and a positive removal count for that artifact category. Analysis-cache cleanup is reported separately as `global_purge_recorded`: the underlying purge routine clears the shared analysis-cache directory, so its file count must not be read as the count for the selected document. Attribution is limited to this run's recorded privilege flags. A purge recorded in another run may therefore appear as `missing_unattributed` here. Analysis-cache purge counts are explicitly scoped to the shared cache directory and are never claimed as document-specific. If the case audit is not verified, purge metadata is treated as untrusted and is never used to attribute a missing artifact.

## Recovery boundaries

The report never writes files, restores the original source, regenerates page images, recreates transcripts, reads transcript text, scans analysis-cache contents, or contacts a model provider, AWS, S3, or another remote service.

A source hash cannot reconstruct missing file bytes. Restore a missing original only from an authorized records system. PDF page images may be reproducible offline from a retained source when Poppler is installed, but the report does not render them. Recreating transcripts or model-derived analysis requires a separate, authorized external-processing decision; no API call is initiated here.

A `present_unverified` transcript status reports file presence only. It does not validate its JSON structure, source identity, quote content, or transcription accuracy. A verified render-manifest status checks the local manifest and image hashes, not document authenticity or semantic correctness. Provider-side deletion and erasure cannot be proven by this local inventory.

## Cost and network behavior

`evidence-status` is local-only and read-only. It does not require an API key, an AWS account, cloud resources, or paid services. It does not change retention settings or initiate deletion.
