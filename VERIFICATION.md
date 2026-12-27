# Verification layer

Verification is enabled for runs with `VERIFICATION=on` in `.env`. The checks live in `verification/` and are called by the tools in `agent_kit/tools/` at fixed points in the workflow.

## Checks

| When | File | What it checks | Failure behavior |
|---|---|---|---|
| `set_checklist` | `verification/verify_checklist.py` | Compares the agent checklist with the case's facilitator-only ground truth. Muse Spark assesses coverage; code calculates the score. | Returns feedback without exposing the ground-truth checklist. After the configured retry limit, the draft may be accepted with the score retained for human review. |
| `request_evidence` | `verification/verify_evidence_request.py` | Checks that the request concerns an unresolved checklist item and that all visible, non-confidential documents have been reviewed. | Refuses the request with the reason. |
| `submit_memo` | `verification/verify_memo.py` | Requires a non-empty conclusion and summary for every finding; requires positive integer citation pages; checks every citation against a non-confidential recorded fact for the same checklist item, document, page, and quote; requires a non-empty gaps explanation for `not_proven` or `escalated` findings; and checks signature-dependent findings and open evidence requests. | Refuses the memo with the identified problems. |
| `submit_memo` | `verification/verify_claims.py` | Before using the model, requires every `proven` finding to have a non-empty summary and 1–3 fully located citations (`document_id`, positive integer `page`, non-empty `quote`). The model then assesses whether each claim is supported by those exact source citations. | Refuses malformed or unsupported claims; malformed model output and API failure fail closed. |
| After repeated memo refusals | `agent_kit/tools/submit_memo.py` | Escalates a repeatedly refused memo when one affected checklist item can be identified unambiguously. | Escalates to a human; otherwise returns the unresolved refusal rather than guessing. |
| After checks pass | `agent_kit/tools/submit_memo.py` | Files the memo as awaiting attorney sign-off. | The memo is not automatically approved. A human reviewer must approve or reject it. |

## Signature screening: important distinction

`check_signatures` is implemented as a multimodal visual screening tool using SAM 3.1 and Muse Spark. It attempts to locate and compare visible signature-like marks on two supplied pages. It is **not** a placeholder that automatically reports every signature as consistent.

A `consistent` verdict means only that the model reported visual similarity in the supplied images. It does **not** authenticate a signature, establish who signed, prove that a reference sample genuinely belongs to a person, or establish authority to sign. An `inconsistent`, `unclear`, or `unsigned` result prevents a signature-dependent finding from being marked proven by the memo rules. Even a `consistent` result is only one screening input and must be independently reviewed by a qualified human before any real-world reliance.

The reference page's provenance and signer attribution must be independently verified. Do not describe this tool as handwriting authentication, forgery detection, identity verification, or a certified forensic examination.

## Other controls

- `flag_privileged` marks confidential or privileged documents; flagged documents cannot be cited and their previously recorded facts are withdrawn.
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
