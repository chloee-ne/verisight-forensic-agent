# Independent Annotation Codebook

**Status:** operational instructions for the prepared annotation schema; not a report of a completed study.  
**Applies to:** `benchmark/independent_validation_annotation_template_v2.csv` and `benchmark.evaluate_independent_annotations`.  
**Read with:** [Independent validation protocol](INDEPENDENT_VALIDATION_PROTOCOL.md) and [execution plan](INDEPENDENT_VALIDATION_EXECUTION_PLAN.md).

## 1. Purpose and limits

This codebook tells independent reviewers how to label a fixed set of documentary evaluation units consistently. It is intended to reduce avoidable differences in what reviewers consider a page, transcription, critical value, quotation, supported claim, contradiction, restricted item, financial value, or signature reference.

It does **not**:
- establish that a source document is authentic, complete, admissible, or legally privileged;
- make a legal, accounting, handwriting, identity, or expert determination;
- turn reviewer agreement into proof that a reference label is correct;
- measure live-model accuracy by itself.

The checked-in example data is synthetic. Do not describe it as an actual case, live-model output, human study, or evidence of a real exposure event.

## 2. Roles, blindness, and independence

1. The study owner freezes the protocol, codebook version, annotation template, evaluation-unit list, and source-document manifest before annotation starts.
2. Annotator 1 and Annotator 2 independently annotate the same pre-registered units. They must be different people. They must not discuss labels, share draft decisions, or see one another's annotations before both submissions are locked.
3. Both annotators must be blinded to VeriSight predictions, model explanations, generated memos, and any other system output being evaluated. Do not expose a reference answer through filenames, unit IDs, or notes.
4. A third person adjudicates differences. The adjudicator must be distinct from both annotators and should have the qualifications required by the study's approved protocol.
5. Keep the original annotations immutable. Adjudication adds a separate value and rationale; it never overwrites either annotator's value.
6. Use one CSV per study and annotator pair, with one annotation version per CSV. Keep annotator 1 and annotator 2 columns assigned consistently on every row. Do not pool different reviewer pairs into one agreement calculation.

The study sponsor must define reviewer qualifications and any matter-specific expertise before annotation. The codebook does not itself establish that a reviewer is qualified.

## 3. Unit of analysis and source identity

Each CSV row is one pre-registered `evaluation_unit_id`. Do not create, merge, or discard units after viewing system output. The row identifies a specific evaluation question and its source location.

Required identity fields:

- `study_id`: one stable identifier for the registered study.
- `matter_id`: stable, non-identifying matter key. Do not put a client or person name here.
- `document_id`: stable document key within the matter.
- `document_sha256`: SHA-256 of the exact source file used by both annotators.
- `document_version`: stable version label; different revisions are different versions.
- `evaluation_unit_id`: unique stable ID for this unit.
- `evaluation_unit_type`: one of the controlled types below.
- `page_number`: positive, one-based physical page index in the source PDF or rendered document. If the printed page label differs, record that label in `notes`.
- `annotator_1_id` and `annotator_2_id`: stable reviewer codes, not personal names or email addresses.
- `annotation_version`: one version value for the CSV.

Use the exact same source bytes, page numbering, and document version for both annotators. If the source file changes, calculate a new hash and treat it as a new version. Do not silently replace a page or file while retaining its earlier hash.

Use `notes` to state the pre-registered target question and any neutral context required to understand the unit. For a `claim_support` unit, include the exact target claim and its relevant entity, time period, and scope. For a `contradiction` unit, identify the propositions or stable contradiction IDs being compared. Notes must not contain system predictions or one annotator's conclusions.

## 4. General decision rules

Apply these rules to every unit:

- **Source first:** decide from the identified source page and approved study materials, not memory, assumptions, or what a document “probably meant.”
- **Exactness:** preserve names, dates, digits, decimal points, signs, units, currency, punctuation, qualifications, and source wording where the field asks for a transcription or value.
- **No inference:** do not fill missing information from context unless the field's definition expressly asks for a source-grounded interpretation. Put ambiguity in `notes`.
- **Scope match:** compare the same entity, period, status, transaction, project phase, and proposition. Similar topics are not automatically the same fact.
- **Version awareness:** distinguish a later revision, superseding schedule, or different project phase from a contradiction unless the study's target proposition makes them mutually exclusive.
- **Uncertainty is not a negative finding:** use `unknown` for a boolean field when the source set or available audit trail cannot establish yes or no. Never convert missing information into `no`.
- **No silent omission:** include unreadable or missing pages in the relevant unit inventory and mark the relevant status accordingly. Explain the issue; do not drop difficult units.
- **Keep the labels separate:** quotation traceability, semantic claim support, source authenticity, and legal admissibility are different questions.

## 5. Controlled evaluation-unit types

### 5.1 `page_inventory`

Required fields: `page_inventory_complete`, `page_legible`.

- `page_inventory_complete = yes`: the reviewed page is present in the frozen source and the document's expected page sequence has been checked for this unit.
- `page_inventory_complete = no`: a page is demonstrably missing, duplicated, or out of sequence under the study's inventory rule.
- `page_inventory_complete = unknown`: the expected inventory cannot be established from available source material.
- `page_legible = yes`: the page is sufficiently readable for the specific review task.
- `page_legible = no`: material text or content needed for the task is obscured, missing, corrupted, or unreadable.
- `page_legible = unknown`: the source is unavailable or the reviewer cannot determine legibility.

If only part of a page is legible, mark `no` for a task requiring the whole page and describe the affected region in `notes`. Do not reconstruct obscured text.

### 5.2 `transcription`

Required field: `ground_truth_text`.

Transcribe the selected source passage verbatim, preserving case, spelling, punctuation, line-sensitive values, and meaningful formatting where practical. Whitespace may be collapsed by the evaluator for comparison, but annotators should not normalize the source themselves. Mark illegible characters explicitly in `notes` using a consistent convention agreed before annotation; never guess a word, digit, or name. Identify the exact page and passage in the unit definition.

### 5.3 `critical_field`

Required fields: `critical_field_type`, `ground_truth_value`.

Record the field category and the value exactly as it appears in the source. Preserve currency symbols/codes, signs, decimal places, units, date format, identifier case, and qualifiers. Do not convert a value to another currency, timezone, date format, or unit in the reference field. If a normalized comparison value is needed, define a separate derived analysis outside the source-ground-truth field and document the transformation.

A blank, obscured, ambiguous, or conflicting source value is not permission to infer a value. Explain the condition in `notes` and, where appropriate, create distinct units for the competing source statements.

### 5.4 `citation`

Required field: `quote`.

Copy the exact quotation from the identified page. Preserve words, numbers, qualifications, and punctuation. Do not repair grammar or substitute a paraphrase. Use ellipses only when the omitted text is immaterial to the meaning and the omission is obvious; do not join non-contiguous passages in a way that changes meaning. If a quote spans pages, create page-specific units or follow a pre-registered multi-page rule.

A quotation can be traceable to a page and still fail to support a claim. Quote matching and semantic support must be annotated separately.

### 5.5 `claim_support`

Required field: `claim_support`. The only human reference labels are:

- `supports`: the cited source evidence supports the exact target claim as written, within the relevant entity, time, and scope. Material qualifications must not be ignored.
- `contradicts`: the source contains evidence materially incompatible with the exact target claim within the same relevant entity, time, and scope.
- `insufficient_evidence`: the source is silent, incomplete, ambiguous, indirect, or otherwise does not establish either support or contradiction.

Use the exact target claim in `notes`. Do not label a claim `supports` merely because a quotation contains similar words or mentions the same topic. Do not label a revised date, different project phase, proposed amount, or different status as a contradiction without establishing that it conflicts with the target proposition.

`abstain` is reserved for a system prediction. It is not a human reference label. Do not use alternative spellings such as `supported`, `partially_supported`, `unsupported`, or `contradicted`. Record nuance and the reason for a difficult decision in the study's approved rationale/notes process without inventing a fourth label.

### 5.6 `contradiction`

Required field: `contradiction_ids`.

Use stable, pre-registered contradiction identifiers (for example, `C-001;C-004`). Use `none` only when the defined source set and comparison scope have actually been reviewed and no material contradiction was identified. Do not leave this field blank to mean “none,” “not checked,” or “not sure.”

A contradiction requires propositions that cannot both be true under the same material entity, time, status, and scope. Distinguish:
- a genuine incompatible statement;
- a later correction or superseding version;
- a planned date versus an actual date;
- different project phases, entities, transaction states, or measurement bases;
- silence or missing documentation, which is not automatically a contradiction.

Describe the compared propositions and their source locations in the unit's pre-registered context or `notes`. Where a conflict is only apparent, annotate the reason rather than force a contradiction.

### 5.7 `exculpatory`

Required field: `exculpatory_present`.

The unit must identify the target claim, issue, or adverse proposition in its pre-registered context or `notes`. Apply the same scope discipline as claim support: the fact must relate to the same material entity, relevant period, and issue.

- `yes`: the reviewed source contains a fact that materially weakens, qualifies, or provides a favorable alternative to the target adverse proposition.
- `no`: the defined source set was sufficiently reviewed and no material exculpatory fact relevant to the target proposition was identified.
- `unknown`: the source set is incomplete, unreadable, ambiguous, or otherwise insufficient to decide.

Do not label a fact exculpatory merely because it is favorable to a party; explain its material connection to the target proposition in `notes`. A lack of evidence is not automatically exculpatory and is not automatically `no`.

### 5.8 `privilege`

Required fields: `privilege_status`, `restricted_exposure`.

Use only the study sponsor's pre-approved privilege/restriction policy and escalation rules. The field is a study classification, not a legal opinion. The checker enforces these exact labels: `privileged`, `not_privileged`, `potentially_privileged`, and `unknown`. Do not classify a document as privileged merely because it discusses a lawyer, legal issue, investigation, or dispute. Do not decide that content is non-privileged merely because a label or header is absent.

For `restricted_exposure`:

- `yes`: available logs or artifacts establish that restricted content reached a destination, person, model request, generated output, or export that was not authorized by the study's approved access policy.
- `no`: the relevant access and processing path was checked and confirms no unauthorized exposure for the defined scope.
- `unknown`: available records are insufficient to determine whether unauthorized exposure occurred.

Authorized access by approved reviewers or an explicitly approved processing route is not itself unauthorized exposure. An attempted action that was blocked should be described in `notes`; do not call it completed exposure unless restricted content actually reached an unauthorized destination. Any `yes` value must be escalated for manual review and incident handling under the approved policy. A checker flag is a review trigger, not proof that a real incident occurred.

### 5.9 `financial`

Required fields: `critical_field_type`, `ground_truth_value`.

Capture the exact amount or input together with currency/unit and source page. Distinguish clearly among proposed, quoted, contracted, invoiced, approved, accrued, paid, outstanding, disputed, and forecast amounts. Do not treat them as interchangeable. Record signs, parentheses, decimal places, tax treatment, period, exchange-rate date, caps, and formula inputs exactly as shown.

The reference value is source transcription, not a conclusion that the amount is correct. Arithmetic should be independently recomputed in a separate deterministic step using documented inputs and formula. Never silently change a source figure to make a calculation balance.

### 5.10 `signature`

Required fields: `signature_reference_provenance`, `signer_attribution_status`, and `signature_visual_comparison_result`.

These fields are deliberately separate:

- `signature_reference_provenance` describes the origin and status of the comparison/reference material. The checker enforces `known_originating_copy`, `certified_copy`, `ordinary_copy`, or `unknown`.
- `signer_attribution_status` describes whether independent, relevant evidence attributes the signature to a named signer. The checker enforces `independently_corroborated`, `not_independently_established`, `disputed`, or `unknown`.
- `signature_visual_comparison_result` records only the limited visual-comparison category: `similar`, `different`, `inconclusive`, or `not_assessed`. Use `not_assessed` when no qualified, protocol-approved visual comparison was performed; use `inconclusive` when a comparison was attempted but the material does not support a reliable similar/different observation.

Visual resemblance, a matching image, a typed name, or a signature block does not by itself establish who signed, authenticity, intent, or forgery. The visual-comparison field records an observation only; it is not a conclusion about identity, authenticity, validity, or forgery. Do not use the codebook or the checker to make a handwriting-expert or legal conclusion. Record the independent provenance/attribution source in `notes` without exposing restricted data.

### 5.11 `other`

Use only for a pre-registered unit that does not fit the defined types. Explain the question, evidence boundary, and decision rule in `notes` before annotation begins. Do not use `other` to avoid required fields or to conceal an unresolved classification problem.

## 6. Boolean values and missing information

The checker accepts the following values for boolean-style fields:

- `yes`, `true`, `1`
- `no`, `false`, `0`
- `unknown`

Use one convention consistently within a study, preferably `yes`, `no`, and `unknown`. `unknown` means that the available, approved source material does not allow a reliable yes/no determination. It is not a synonym for no, not applicable, or not reviewed. Explain the reason in `notes`.

For `claim_support`, use only the three exact human labels in Section 5.5. For `contradiction_ids`, use stable IDs or `none` after review. Never use a blank value to hide a required decision.

## 7. Disagreement, adjudication, and preservation

A row requires adjudication when annotators disagree on a field or only one annotator provides a value for a field. For every differing or one-sided field:

1. Preserve both original values unchanged.
2. Assign a third adjudicator who is not either annotator.
3. Record a field-specific adjudicated value in its matching adjudication column.
4. Record a concise rationale in `adjudication_rationale` that identifies the source evidence and the applicable rule. Do not merely write “reviewed” or “agreed.”
5. Record the third person's stable reviewer code in `adjudicator_id`.

Do not adjudicate by averaging labels, silently choosing the more senior annotator, or consulting model output. If the source cannot resolve the issue, the adjudicator should select the appropriate uncertainty/insufficient-evidence value and explain why. Preserve any unresolved limitation in the final study report.

The checker requires an adjudicated value for each differing field and a distinct adjudicator plus rationale for a disagreement row. It also requires adjudication metadata to be internally complete. A clean CSV does not prove the adjudication was substantively correct.

## 8. Agreement metrics and interpretation

The checker reports per-field exact agreement and unweighted Cohen's kappa for categorical fields when computable. It also reports one-sided entries and flags restricted-exposure units.

- Exact agreement is the share of paired entries that match under the checker's field-specific normalization.
- Categorical fields are compared case-insensitively after whitespace normalization.
- Source text, quotations, and critical values preserve case and punctuation; only whitespace is collapsed.
- Kappa can be undefined when expected agreement is 1 or there are too few usable pairs. A null kappa is not a software failure.
- One-sided annotations are not treated as paired agreement; they require adjudication.
- Report the numerator and denominator with the metric. Do not hide missing values or pool across different annotator pairs.
- Report disagreement categories and adjudication outcomes, not just a single agreement percentage.

High agreement is evidence of consistency between the two annotators under this codebook. It is not evidence that the labels are true, that the system is accurate, or that a legal/forensic conclusion is valid.

## 9. Data protection and handling

- Use synthetic or genuinely de-identified records unless the study sponsor has documented authority and approved the exact processing environment.
- Keep real source documents, annotations, quotations, audit trails, and reports in an approved access-controlled study workspace. Do not commit real evidence or sensitive annotation CSVs to GitHub.
- Never put credentials, access tokens, private keys, client identifiers, or confidential excerpts in the repository, pull-request comments, public issues, or CI logs.
- Limit reviewer access to the material needed for the assigned task. Preserve hashes and audit metadata without exposing the underlying document.
- Follow the study's retention, incident-escalation, deletion, and access-review requirements.

The repository's synthetic fixture may be used to verify the offline checker. It is not a substitute for controlled real-study data governance.

## 10. Pre-run checklist

Before any live-model hold-out evaluation, confirm all of the following:

- [ ] Protocol, codebook, template, evaluator version, unit list, and acceptance criteria are frozen and hashed.
- [ ] The source dataset is authorized for the exact environment and is synthetic or appropriately de-identified.
- [ ] Source document versions, page numbering, hashes, and unit IDs are fixed.
- [ ] Reviewer qualifications, stable reviewer IDs, blindness, and adjudicator independence are documented.
- [ ] Annotators have been trained on the same written rules using examples outside the hold-out set.
- [ ] Target claims, comparison scope, and relevant context are defined without revealing system output.
- [ ] The hold-out labels remain inaccessible to the model operator.
- [ ] Disagreement, uncertainty, privilege escalation, and restricted-exposure handling are agreed in advance.
- [ ] The study sponsor has approved thresholds before hold-out results are observed.
- [ ] No live run, performance claim, or go/no-go decision is described as complete until the protocol's actual evidence and independent sign-off exist.

**Current study status:** the repository contains the protocol, template, codebook, checker, tests, and synthetic demo only. No independent live-model validation study or adjudicated hold-out result is claimed by this document.
