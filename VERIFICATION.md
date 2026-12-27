# Verification layer

Verification is enabled for runs with `VERIFICATION=on` in `.env`. The checks live in `verification/` and are called by the tools in `agent_kit/tools/` at fixed points in the workflow.

## Checks

| When | File | What it checks | Failure behavior |
|---|---|---|---|
| `set_checklist` | `verification/verify_checklist.py` | Compares the agent checklist with the case's facilitator-only ground truth. Muse Spark assesses coverage; code calculates the score. | Returns feedback without exposing the ground-truth checklist. After the configured retry limit, the draft may be accepted with the score retained for human review. |
| `request_evidence` | `verification/verify_evidence_request.py` | Checks that the request concerns an unresolved checklist item and that all visible, non-confidential documents have been reviewed. | Refuses the request with the reason. |
| `submit_memo` | `verification/verify_memo.py` | Requires each finding to classify its claim (fact/characterization/inference/hypothesis); requires reasoning for inferences/hypotheses; checks supporting and counterevidence citations against exact recorded facts; prevents a hypothesis being marked proven; requires explicit cross-finding review, contradiction register and limitations; and checks privileged-document exclusion, signature-dependent findings and open evidence requests. | Refuses malformed findings, omitted counterevidence, unrecorded citations and undisclosed unresolved conflicts. |
| `submit_memo` | `verification/verify_claims.py` | Reuses the existing single claims-check model call to assess claim-type calibration, reasoning, exact supporting quotations, counterevidence weight, and material contradictions across findings. The response must contain both `unsupported` and `contradictions` arrays. | Refuses unsupported claims, unresolved model-identified conflicts, malformed output or API failure. |
| After repeated memo refusals | `agent_kit/tools/submit_memo.py` | Escalates a repeatedly refused memo when one affected checklist item can be identified unambiguously. | Escalates to a human; otherwise returns the unresolved refusal rather than guessing. |
| After checks pass | `agent_kit/tools/submit_memo.py` | Files the memo as awaiting attorney sign-off. | The memo is not automatically approved. A human reviewer must approve or reject it. |

## Signature screening: important distinction

`check_signatures` is implemented as a multimodal visual screening tool using SAM 3.1 and Muse Spark. It attempts to locate and compare visible signature-like marks on two supplied pages. It is **not** a placeholder that automatically reports every signature as consistent.

A `consistent` verdict means only that the model reported visual similarity in the supplied images. It does **not** authenticate a signature, establish who signed, prove that a reference sample genuinely belongs to a person, or establish authority to sign. An `inconsistent`, `unclear`, or `unsigned` result prevents a signature-dependent finding from being marked proven by the memo rules. Even a `consistent` result is only one screening input and must be independently reviewed by a qualified human before any real-world reliance.

The reference page's provenance and signer attribution must be independently verified. The verification layer records this as a separate human decision; a model cannot set its own reference to confirmed. To record the decision after checking the original source record and a genuine specimen outside the model's visual comparison, run from the `agent/` directory:

```bash
./helper review RUN_ID --review-signature-reference REF_DOC --page 2 --signer "Signer Name" --decision confirmed --reviewer "Reviewer Name" --notes "Describe the independent provenance check"
```

Use `--decision rejected` with explanatory notes if provenance cannot be established. A rejected or pending reference does not support a proven signature finding. A later review can only confirm a specimen after the reviewer has actually verified its provenance; do not use the command as a rubber stamp. The `--reviewer` value is an operator-entered audit label, not an authenticated identity; production use requires authenticated accounts, role-based access, and protected audit storage.

Even after a reference is human-confirmed, the model's result remains a visual consistency observation, not handwriting authentication. This workflow does not establish the target signer's identity, authority, intent, or document authenticity. Do not describe this tool as handwriting authentication, forgery detection, identity verification, or a certified forensic examination.

## Privilege and data retention

A privilege flag withdraws its recorded facts and attempts to purge local derived transcription, analysis, and rendered-page caches. The original inbox file and prior run/audit conversation excerpts are retained. The provider file registry is preserved for manual review; the agent does not call an unverified remote deletion endpoint. Therefore, a local flag is **not** proof of provider-side deletion or complete erasure. The flag records whether local cache purging completed; if it failed, the document remains excluded but manual local cleanup is required.

Before a pending privilege flag can be approved, a human must explicitly confirm or reject it:

```bash
./helper review RUN_ID --confirm-privileged DOC_ID --reviewer "Reviewer Name" --notes "Privilege confirmed"
./helper review RUN_ID --reject-privileged DOC_ID --reviewer "Reviewer Name" --notes "Why the designation was rejected"
```

Rejecting the designation does not restore withdrawn facts. The document must be re-analyzed and new facts recorded. The `--reviewer` value is an operator-entered label, not authenticated identity; production deployments need authenticated reviewer identities and access controls.

Before approving a memo, also record a separate provider-retention disposition when a privilege flag exists. This is an operator's review of what may have been sent and the applicable retention/deletion process; it does not delete data or prove erasure:
```bash
./helper review RUN_ID --review-provider-retention DOC_ID --reviewer "Reviewer Name" --notes "Describe the provider retention/disposition reviewed; do not claim deletion unless independently verified."
```
Memo approval remains blocked until this review is recorded. The recorded status is `reviewed`, not `deleted`; VeriSight does not call a provider deletion API.

## Other controls

- `flag_privileged` marks confidential or privileged documents; flagged documents cannot be cited, their previously recorded facts are withdrawn, and local derived text/analysis/render caches are purged.
- **A local privilege flag is not remote deletion.** The original inbox source, earlier run/audit conversation excerpts, and provider-side uploads may remain. The provider file registry is retained for an operator's retention review; the agent does not attempt provider-side deletion. Human review is mandatory before memo approval:
  ```bash
  ./helper review RUN_ID --confirm-privileged DOC_ID --reviewer "Reviewer Name" --notes "Privilege confirmed"
  ./helper review RUN_ID --reject-privileged DOC_ID --reviewer "Reviewer Name" --notes "Why the designation was rejected"
  ./helper review RUN_ID --retry-privileged-cleanup DOC_ID --reviewer "Reviewer Name"
  ./helper review RUN_ID --review-provider-retention DOC_ID --reviewer "Reviewer Name" --notes "Describe retention disposition reviewed; do not claim deletion without verification"
  ```
  Rejection removes the active privilege block but does not restore withdrawn facts; the document must be analyzed again and new facts recorded. Memo approval is also blocked until local cleanup succeeds and provider-side retention has a human-recorded disposition. The provider-retention command records that review only; it does not delete remote data or prove erasure.
- At most three facts are recorded per checklist item and at most three citations are accepted per memo finding.
- The ground truth is stored outside the agent's working case folder. The agent should not be given direct access to facilitator-only reference data.

## Running tests

From the repository root:

```bash
VERIFICATION=on python -m unittest discover -s tests -v
```

From the `agent/` directory:

```bash
VERIFICATION=on python -m unittest discover -s tests -v
```

These are offline automated tests using the repository's fake model. They do not validate live model accuracy, legal conclusions, signature authenticity, or suitability for professional forensic use.

## Reviewing completed work

`./helper verify RUN_ID --memo` and `./helper verify RUN_ID --checklist` run checks on a completed run without changing that run. `./helper branch RUN_ID` starts a new run from the prior checklist with verification enabled.


## Structural verification guarantees

The memo rules are deterministic for source linkage and required memo structure. The model-based claims check is supplemental: it receives the finding summary and each citation's document ID, page number and exact quotation. It does not replace source extraction, exact quote matching, privileged-document screening, human review or independent validation. A missing citation is never treated as a successful claims check.


## Structural verification guarantees

The memo rules are deterministic for source linkage and required memo structure. The model-based claims check is supplemental: it receives the finding summary and each citation's document ID, page number and exact quotation. It does not replace source extraction, exact quote matching, privileged-document screening, human review or independent validation. A missing citation is never treated as a successful claims check.

## Forensic memo quality review

Each finding distinguishes a direct **fact**, a source **characterization**, a reasoned **inference**, or an unproven **hypothesis**. Inferences must state their logical bridge. A hypothesis cannot be marked proven.

Each finding has separate supporting citations and counterevidence citations. Counterevidence records an exact source passage, whether it undermines, qualifies or is not material to the finding, and why. The dedicated `counterevidence` checklist inventory must be represented in the memo; it cannot disappear during drafting.

The top-level `quality_review` contains a substantive cross-finding review, a non-empty limitations list and a contradiction register. A registered conflict cites at least two distinct source passages and states whether it is resolved or unresolved. Unresolved conflicts and `not_proven`/`escalated` items must be explicitly named in the limitations.

The deterministic verifier enforces schema, locators, exact recorded-fact linkage, privileged source exclusions and counterevidence inventory coverage. The existing model claims check is expanded to review the entire memo in its one existing model call; it must return both `unsupported` and `contradictions` arrays. This does not create a second API call, but it does include the new memo fields in the same authorized verification request. Offline tests use a fake response and do not test live model accuracy. Human review remains necessary.
