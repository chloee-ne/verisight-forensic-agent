# Verification rules

## 1. Verify the citation before evaluating the claim

For each citation, confirm:

1. The document exists in the accessible case set.
2. The document is not flagged privileged/restricted for the intended use.
3. The referenced page/section exists.
4. The quotation is present on that page/section and matches the source.
5. The source is the document actually being cited, not a summary or similarly named file.
6. For PDFs, the one-based physical PDF page index maps to the page containing the quotation.
7. The printed page label, if present, is recorded separately from the physical PDF page index.
8. The quotation has been checked against page-aware extraction or the rendered source page. If not, label the citation **page not verified**.
9. The extraction method (native text layer, OCR, rendered page, or human transcription) and relevant limitations are disclosed.

A traceable quotation is necessary but not sufficient. It may still fail to support the finding.

## 2. Test semantic support separately

Ask whether the cited passage supports the exact factual proposition, not just a related topic. Consider:

- Who made the statement and in what capacity?
- Is the statement firsthand, a report of another person's statement, or a conclusion?
- Does it refer to the correct entity, system, contract, period, and version?
- Does the quotation omit qualifications, definitions, or surrounding text?
- Is there contrary evidence or a different definition of the same metric?

Use labels such as `supports`, `contradicts`, `partly_supports`, and `insufficient_evidence` only with a written explanation. Preserve uncertainty and abstain when appropriate.

## 3. Check completeness and status transitions

For every important conclusion:

- Look for counterevidence, exceptions, caveats, missing attachments, and later corrections.
- Distinguish source date, event date, reporting period, sent/received date, and planned date.
- Reconcile changing counts and percentages using consistent scope, definition, denominator, and time window.
- Require underlying execution evidence for claims that a defect was fixed, a test passed, a payment cleared, a notice was received, or a waiver was approved.
- Treat an absent record as `not located in the material reviewed`, not proof that the event never occurred.

## 4. Reconcile quantitative claims

Before calculation, validate units, currency, signs, periods, fee base, and whether amounts are claimed, invoiced, due, paid, or independently substantiated. Recalculate using exact decimal arithmetic where possible. Show the formula and rounding.

A calculation verifies only the arithmetic on supplied inputs. It does not validate the source data, causal link, contractual interpretation, legal cap, or recoverability.

## 5. Interpret benchmark results narrowly

A deterministic citation-traceability benchmark can test whether a citation points to an existing non-privileged document page and whether a normalized quotation appears there. It does not establish semantic support, source authenticity, completeness, OCR accuracy, signature authenticity, or legal/forensic correctness. A test of page labels or extracted text does not establish that every scanned or complex page was read correctly.

A label-agreement benchmark measures agreement with the supplied reference labels. It does not prove those labels are correct, nor that the underlying claim is true. Synthetic examples are software fixtures, not live-model validation.

Never combine these metrics into a single `forensic accuracy` score. Do not claim independent validation unless qualified human adjudicators reviewed a representative, documented test set using a written protocol and the results are reproducible.

## 6. Gate the memo

Before drafting or submitting:

- Every checklist item has a status and a reason.
- Every `proven` item has one or more citations that pass traceability and claim-support review.
- Important counterevidence is addressed.
- Privileged/restricted sources are excluded or handled under explicit reviewer authorization.
- If restricted content may have been processed externally, a provider-retention disposition is separately documented; this is not a claim that provider-side data was deleted.
- Financial values are accurately labelled and calculations are reproducible.
- Signature statements do not overclaim identity or authenticity; any signature-dependent `proven` finding includes a separately documented human confirmation of the reference specimen's provenance and signer attribution.
- Open evidence requests and missing primary records are listed.
- Limitations and human-review requirements are visible.

## 7. Final output integrity gate

Before returning a ledger, checklist, timeline, contradiction register, calculation, or memo, perform this self-check and disclose any item that could not be verified:

1. **Source inventory:** Every cited document ID appears in the actual source inventory. Do not create IDs from filenames or infer missing files.
2. **Page bounds:** Each cited physical PDF page index is a positive one-based integer within the confirmed PDF page count. A printed page label is a separate value and must match what is visible or be marked `not verified`.
3. **Quotation fidelity:** Exact quotations are checked against the cited source. Paraphrases and task descriptions are labelled as such and are never placed inside quotation marks as source text.
4. **Observation provenance:** Every page observation identifies whether it came from native text, local OCR, an agent-inspected rendered image, a user-supplied screenshot, human transcription, or an external tool. Do not claim agent visual inspection when a GUI action merely opened or attempted to open a viewer.
5. **Citation-to-claim mapping:** Every material memo finding points to an evidence-ledger entry; the ledger entry points to the source locator. A traceable quote must also semantically support the proposition.
6. **Status consistency:** Checklist item statuses use only `open`, `proven`, `not_proven`, or `escalated`. The memo repeats the same status for the same item. Source-support labels such as `supports` or `contradicts` are not checklist statuses.
7. **Counterevidence and gaps:** Material contrary evidence, missing attachments, scope limits, and unresolved conflicts are stated. An absent record means `not located in the material reviewed`, not that the event did not occur.
8. **Restricted content:** Privileged/restricted sources are excluded or handled under an explicit qualified-review authorization. Do not reveal or infer withheld content.
9. **Financial arithmetic:** Each input has a source and classification (claimed, invoiced, due, paid, or reconciled); currency and scope match; formulas and rounding are shown. Arithmetic is not a legal or accounting conclusion.
10. **Output completeness:** All requested deliverables are present, or the output clearly says why a deliverable could not be completed. Do not silently omit a failed or unavailable step.

If any check fails, correct the output where the source permits; otherwise mark the issue `not verified`/`page not verified`, explain the limitation, and escalate where necessary. Never manufacture a pass to make the memo look complete.

## 8. Human review gates

Require qualified human review for:

- Privilege, confidentiality, privacy, or disclosure decisions.
- Interpretation of contracts, law, legal exceptions, liability, or damages entitlement.
- Signature, identity, authority, or authenticity determinations. A model's `consistent` visual result is never enough to mark a signature-dependent issue proven. Record the human reference-provenance decision (reviewer, date, source, and basis) in the authorized record or evidence ledger.
- Material contradictions that cannot be resolved from primary evidence.
- Use of confidential data with external providers.
- Final issuance, reliance, filing, or expert use of the memo.

Do not mark a case complete merely because a script exits successfully or an agent produces a polished memo.
