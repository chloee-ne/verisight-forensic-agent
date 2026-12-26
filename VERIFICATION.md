# Verification layer

The verification layer is enabled for runs started with `VERIFICATION=on` in `.env`. Verification tools are called at fixed points in the agent workflow; the model cannot skip them by simply omitting a check.

## Checks in the current codebase

| When | File | What it checks | Result on failure |
|---|---|---|---|
| `set_checklist` | `verification/verify_checklist.py` | Checks whether the proposed checklist covers the case's ground-truth issues. Muse Spark evaluates coverage; code records a score and safe feedback without exposing the ground truth. | Checklist is refused with feedback. After three attempts it is accepted and the score/feedback remain available for human review. |
| `request_evidence` | `verification/verify_evidence_request.py` | The requested item exists on the checklist, is not already proven, and every visible non-confidential document has been read. | Request is refused with the reason. |
| `submit_memo` | `verification/verify_memo.py` | Every checklist item has a finding and is proven or escalated; proven findings have recorded facts; citations point to recorded facts; restricted documents are not cited; signature-dependent findings have a relevant consistency check; no evidence request remains open. | Memo is refused with the specific problems. |
| `submit_memo` | `verification/verify_claims.py` | After memo-structure checks pass, checks whether each finding is supported by the quotations attached to it. | Memo is refused with unsupported findings. |
| After three refused memos | `agent_kit/tools/submit_memo.py` | Escalates a repeatedly refused memo to a person only when the complete set of validation problems identifies exactly one checklist item. | Escalates the identified item; otherwise returns an error rather than guessing which item is responsible. |
| After both memo checks pass | `agent_kit/tools/submit_memo.py` | Files the draft and waits for attorney/reviewer sign-off. | Run enters `awaiting_signoff`; it is not complete until a person approves it. |

The checklist and memo verification modules are implemented in this repository. The ground truth remains outside the model-facing instructions; `load_reference(root)` in `verify_checklist.py` loads it for the checker. Feedback must not quote, paraphrase, or reveal the ground-truth items.

## Evidence requests and the `needs_input` state

An allowed `request_evidence` call creates a request in the case record and stops the run with status `needs_input`. This is an intentional human-in-the-loop pause, not a test failure or API error.

A person can answer a request with:

```bash
./helper review RUN_ID --answer R1 --notes "The original certificate is not available in the current production."
```

If new documents are available, first release them into the case inbox using the authorized case-release process. Then answer the request and resume the same run:

```bash
./helper review RUN_ID --answer R1 --notes "Released the requested signed certificate and supporting test export."
./helper run --resume RUN_ID --turns 20
```

The review command records the human response; it does not itself create or release a new document. When the reply says that evidence does not exist, the agent should leave the issue unresolved and state that limitation rather than invent a substitute.

## Confidential and restricted documents

With verification enabled, `flag_privileged` marks a document as restricted in the case record. The tool withdraws previously recorded facts from that document and prevents the document from being cited or read again in that run. Treat the flag as a conservative handling control, not a legal determination that privilege applies. A qualified reviewer must resolve the document's status and authorize any permitted use.

Do not assume every item marked confidential is privileged, or that an unmarked item is safe to disclose. Follow the user's authorization, applicable confidentiality obligations, and counsel's instructions.

## Signature screening

`agent_kit/tools/check_signatures.py` is implemented. It uses SAM 3.1 to identify candidate ink regions and Muse Spark to compare visible marks on a target page and a supplied reference page.

This is **visual consistency screening only**. It does not establish signer identity, authorship, authority, intent, authenticity, execution, or reference provenance. Use it only when:

1. the actual document page containing the questioned signature is available;
2. the reference is a different page and is independently established by a human to contain a genuine signature from the same person;
3. the reference's document type, signer attribution, and provenance are understood; and
4. the human reviewer understands image-quality and comparison limitations.

Do not use a typed name, initials, an unrelated photograph, an illegible approval block, or a page with uncertain signer attribution as a reference. If no reliable specimen exists, do not run the comparison; leave the signature issue unresolved and request the original signed document and a genuine specimen. A result of `consistent` means apparent visual similarity only. A result of `inconsistent`, `unclear`, or `unsigned` is a review flag, not proof of forgery or invalidity.

## Limits and operating rules

- At most three facts can be recorded per checklist item.
- A memo finding can cite at most three recorded facts.
- A verified quotation establishes that the source contains the words; it does not prove the underlying assertion is true.
- Verification checks traceability and internal consistency. It does not independently validate document authenticity, semantic truth, legal conclusions, or forensic accuracy.
- Ground-truth checklist scores are evaluation aids, not case merits or accuracy scores.
- Prompt-injection protections are defense in depth, not a guarantee against malicious evidence content.

## Useful commands

Run from the `agent/` directory:

```bash
./helper test --verification
./helper verify RUN_ID --checklist
./helper verify RUN_ID --memo
./helper branch RUN_ID
```

The `verify` commands rerun checks without changing the saved run. `branch` creates a new run from the prior run's checklist with verification enabled; use it when you intentionally want a separate investigation attempt rather than altering the existing run.
