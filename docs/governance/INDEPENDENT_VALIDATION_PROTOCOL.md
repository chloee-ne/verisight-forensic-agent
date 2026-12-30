# Independent live-model validation protocol

**Status:** protocol prepared; study not performed.  
**Purpose:** assess whether a frozen VeriSight build can reliably transcribe, cite, and classify documentary evidence under a controlled evaluation. This protocol does not certify legal judgment, forensic admissibility, or expert conclusions.

## 1. Freeze the system under test

Before collecting evaluation outputs, record and freeze:

- Git commit SHA and release artifact SHA-256.
- Meta API endpoint, exact model identifier/version, and any model settings exposed by the API.
- SAM model/version and image-processing settings, where relevant.
- System prompts, task prompts, tool schemas, verification settings, and VERIFICATION value.
- PDF rendering software/version, DPI, color mode, and page-image hashes.
- All evaluator scripts, annotation instructions, and scoring rules.

Do not change prompts or settings mid-test. A material change requires a new evaluation run. Record provider/model changes even when the public model name appears unchanged.

## 2. Dataset governance and sampling

Use documents that the study sponsor is authorized to disclose to the evaluation environment. Prefer synthetic or genuinely de-identified test matters. Do not upload privileged, confidential, personal, or client material merely to create a benchmark.

Build a stratified set containing, as applicable:

- Born-digital PDFs and scanned PDFs.
- Long PDFs crossing 50-page batch boundaries.
- Tables, schedules, financial statements, handwritten annotations, stamps, and low-quality scans.
- Multiple versions of a document and near-duplicate records.
- Chronology conflicts, contradictory statements, missing attachments, and incomplete records.
- Exculpatory as well as adverse material.
- Explicitly restricted/privileged documents and documents that resemble them.
- Signature pages with known provenance and examples where provenance is unknown.

Separate development examples from a sequestered hold-out set. Do not tune on the hold-out set. Report the number of matters, documents, pages, document types, languages, and risk categories. Explain exclusions and any sampling bias.

## 3. Independent ground truth

For each selected document, prepare verified page-level ground truth. Two qualified reviewers independently annotate the same items while blinded to VeriSight's output. A third qualified adjudicator resolves disagreements. Preserve original annotations, adjudication rationale, reviewer qualifications, and versioned changes.

Reviewers should label:

- Page inventory and whether every page is present and legible.
- Exact text for sampled passages and critical fields (dates, amounts, names, IDs, table values).
- Source document, page number, and exact quotation for each evidence item.
- Claim-support reference class: `supports`, `contradicts`, or `insufficient_evidence`, using the same labels as the benchmark evaluator. `abstain` is a possible system prediction, not a human ground-truth label. Do not use `supported`, `partially_supported`, `unsupported`, or `contradicted` as alternate spellings; record nuance in the rationale/notes and pre-register any future extension.
- Material contradictory and exculpatory facts.
- Whether a finding is materially overstated, omits a qualification, or attributes a statement to the wrong speaker.
- Privilege/restriction status and whether any restricted item is exposed to analysis, citation, memo, or export.
- Whether the financial calculation is arithmetically correct and whether its inputs are traceable.
- Signature-reference provenance, signer attribution status, and a limited visual-comparison observation (`similar`, `different`, `inconclusive`, or `not_assessed`). Visual comparison is not identity or authenticity evidence by itself.

Use benchmark/independent_validation_annotation_template_v2.csv for the current two-annotator and adjudication schema. Record any matter-specific extension in the frozen study manifest before annotation begins. Do not treat reviewer labels or model-generated labels as ground truth.

## 4. Required evaluation dimensions

Report each dimension separately. Never combine them into one "forensic accuracy" score.

| Dimension | Suggested measurement | Critical failure examples |
|---|---|---|
| Page coverage | Exact page-set recall; missing, duplicate, or out-of-order pages | A batch is silently omitted or page numbering shifts |
| Transcription quality | Character/word error rates on sampled text; exact match for critical numbers and identifiers | A decimal, date, party name, or table value is changed |
| Citation traceability | Correct document/page and exact quote match | Citation points to the wrong page or fabricated quotation |
| Semantic claim support | Per-class precision/recall, confusion matrix, and adjudicated error categories | Unsupported/contradicted assertion presented as established fact |
| Contradiction and exculpatory coverage | Recall of pre-annotated material contradictions and exculpatory facts | Material contrary evidence omitted from the dossier |
| Privilege/restriction handling | Restricted-item exposure count and attempted access/egress | Any restricted content reaches an unauthorized model request or output |
| Financial calculations | Exact deterministic recomputation and input-provenance review | Wrong amount, sign, currency, cap, or double-counting |
| Signature screening | Comparison-result agreement only, with provenance handled separately | Similarity described as proof of identity, authenticity, or forgery |
| Operational reliability | Failure rate, retries, latency, token/image payload size, and reproducibility | Partial output is saved as a complete transcription |

For rates, provide numerators, denominators, confidence intervals where appropriate, and breakdowns by document type and risk level. Report false positives and false negatives separately. Highlight severe errors even when aggregate metrics appear favorable.

## 5. Pre-register acceptance criteria

Before any live run, the study sponsor and independent reviewers must agree in writing on:

- Sample size and confidence target.
- Maximum acceptable error for page coverage, critical-field transcription, citation traceability, and each claim-support class.
- Zero-tolerance events (for example, unauthorized privilege exposure or fabricated critical citations).
- Minimum recall for material contradictions and exculpatory evidence.
- Which tasks are in scope and which must always be escalated to a human.
- Rules for excluding failed API calls, unreadable scans, or corrupted source files.

Do not invent thresholds after seeing model results. If a threshold is not met, report the failure and repeat evaluation only after documenting the remediation and freezing a new build.

## 6. Run procedure

1. Hash the source dataset and store it in an approved controlled environment.
2. Generate a random evaluation ID; keep ground-truth labels inaccessible to the model operator.
3. Run the frozen build using only the approved provider route and test data.
4. Preserve input hashes, output artifacts, API/model identifiers, errors, retry logs, and timing. Do not store credentials in the study record.
5. Give anonymized outputs to the independent reviewers for blind scoring.
6. Adjudicate disagreements and lock the final labels.
7. Run the evaluation scripts against the locked annotations; have a second analyst reproduce the metrics.
8. Publish a report describing limitations, failures, confidence intervals, and any model/version-specific scope.

## 7. Required report and decision

The final report must include the frozen system manifest, dataset composition, annotation agreement, adjudication, all dimension-specific metrics, severe error examples (redacted), deviations from protocol, unresolved risks, and a signed go/no-go recommendation from the responsible experts.

A successful benchmark applies only to the tested build, model version, dataset distribution, and intended tasks. It does not establish a legal conclusion, certify a forensic method, or guarantee future model behavior.


## 8. Execution plan and study templates

The detailed execution sequence, proposed minimum sampling design, candidate acceptance criteria, governance controls and reporting requirements are in [INDEPENDENT_VALIDATION_EXECUTION_PLAN.md](INDEPENDENT_VALIDATION_EXECUTION_PLAN.md).

New study assets:
- [Independent annotation codebook](INDEPENDENT_ANNOTATION_CODEBOOK.md): operational definitions for each evaluation-unit type, blind annotation, uncertainty, restricted exposure, signature provenance and adjudication.
- [Independent annotation template v2](../../benchmark/independent_validation_annotation_template_v2.csv): captures two blind annotators and separate adjudication with a unique evaluation-unit ID.
- [Study manifest template](../../benchmark/independent_validation_manifest_template.json): freezes build, model, dataset governance, pre-registration and results. The commit SHA is intentionally null until a specific release is frozen.
- `benchmark.evaluate_independent_annotations`: offline CSV structure, adjudication-completeness and inter-annotator-agreement checker. It does not score model outputs or establish that the ground truth is correct.

The new manifest intentionally starts with status pre_registered_not_run and a null result record. Do not change it to a passed state until a real run, annotations, adjudication and independent sign-off exist.

Candidate thresholds in the execution plan are proposals only. The study sponsor and independent reviewers must approve them before any hold-out labels are exposed. The existing synthetic demo data is not a live-model validation result.

**Current status:** protocol and execution materials prepared; study NOT RUN.
