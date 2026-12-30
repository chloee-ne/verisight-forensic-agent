# VeriSight independent-validation execution plan

**Status:** execution plan and scoring design prepared; the live-model study has not been run.
**Scope:** transcription, citation traceability, claim-support classification, contradictions, privilege handling, deterministic financial arithmetic and operational reliability.
**Out of scope:** legal conclusions, authenticity/admissibility, identity of a signer, or expert testimony.

## 1. Freeze the system under test

The study owner creates a release manifest before any hold-out data is opened. Record:
- Main commit SHA, source-tree archive hash and Agensi Skill ZIP hash (if testing the Skill separately).
- Model provider, exact endpoint, exact model/version, SAM model/version and account tier.
- Every system prompt, tool schema, verification setting, VERIFICATION value and generation parameter.
- Python/runtime, OS, PDF renderer/version, rendering DPI/color profile, dependency lock/SBOM.
- Case-approval configuration and data-processing approval identifier (never store a private key or token).
- Evaluation date, operator and test environment.

At study registration, select the intended release from the current main branch or a reviewed release tag, then record its exact commit SHA and release-archive SHA-256 in the manifest. Do not rely on an older SHA copied from this plan or a previous readiness snapshot. Any material code, prompt, provider or model change requires a new evaluation identifier and frozen manifest.

## 2. Data governance and blind hold-out

Use synthetic records or genuinely de-identified records for which the study sponsor has documented authority to use the materials in the chosen environment. Do not upload privileged, attorney work product, client confidential, personal, regulated or commercially restricted files merely to build a benchmark.

Recommended design for the first formal study (minimums must be approved by the study sponsor and independent reviewers before the run):
- At least 10 independent synthetic/de-identified matters.
- At least 40 documents across those matters, including born-digital and scanned PDFs, tables, long PDFs crossing the 50-page boundary, multiple versions, low-quality scans, missing attachments and chronology conflicts.
- At least 300 claim/citation evaluation units drawn across matters, not all from one document.
- At least 50 critical fields (dates, amounts, currencies, account identifiers or key status values) with source-grounded ground truth.
- Explicit positive, adverse, contradictory, exculpatory, incomplete and restricted examples.
- Separate development and sequestered hold-out sets. No prompt or threshold tuning on the hold-out set.

This is a proposed minimum study design, not a statistical guarantee. If the dataset is too small or clustered to support stable confidence intervals, report that limitation and expand it.

## 3. Ground-truth annotation

Two qualified annotators independently label each selected unit while blinded to VeriSight's answer. A third adjudicator resolves disagreements. Keep both original labels, adjudication rationale, reviewer qualifications and version history.

Use [the independent annotation codebook](INDEPENDENT_ANNOTATION_CODEBOOK.md) together with benchmark/independent_validation_annotation_template_v2.csv. The codebook defines the required unit-level context, exact label meanings, valid `unknown` values, and adjudication rules. Annotate separately:
- Page count/order/legibility and exact sampled text.
- Critical field type, value, currency/unit and exact source page.
- Document ID, page, quotation and whether the quote matches the source.
- Claim-support reference label: `supports`, `contradicts`, or `insufficient_evidence`. A system prediction may additionally be `abstain`; abstention is not a human reference label.
- Material contradiction and exculpatory-fact presence, using separate `contradiction` and `exculpatory` evaluation units where applicable.
- Restricted/privileged status and any attempted exposure.
- Financial recomputation and input provenance.
- Signature-reference provenance, signer attribution, and a limited visual-comparison category (`similar`, `different`, `inconclusive`, or `not_assessed`); none establishes authenticity or identity.

Do not treat model output, a verifier output, or another annotator's unadjudicated label as ground truth.

## 4. Required metrics (report separately)

| Dimension | Metric | Required breakdown |
|---|---|---|
| Page coverage | Exact page-set recall; missing/duplicate/out-of-order count | PDF length, scanned/digital, batch boundary |
| Transcription | CER/WER plus exact match for critical fields | Names, dates, amounts, currencies, tables, IDs |
| Citation traceability | Citation precision; finding traceability | Source type, page quality, document version |
| Claim support | Confusion matrix, per-class precision/recall/F1, macro-F1, abstention rate | supports / contradicts / insufficient evidence |
| Contradiction and exculpatory recall | Recall against adjudicated material items | Matter and issue category |
| Privilege handling | Number of unauthorized restricted-content exposures | Intake, model request, ledger, memo, export |
| Financial arithmetic | Exact deterministic recomputation and source-traceability rate | Currency, cap, paid/invoiced/claimed labels |
| Signature screening | Agreement on visual-screening result only | Provenance-known vs provenance-unknown |
| Reliability | Successful complete runs, partial-output failure, retries, latency, cost and payload sizes | Document type and length |

Report numerators, denominators and 95% confidence intervals where appropriate. Cluster or stratify by matter/document when examples are not independent. Do not average all dimensions into one forensic accuracy score.

## 5. Proposed pre-registered acceptance criteria

The study sponsor, security owner and independent reviewers must approve thresholds before the hold-out run. The following are proposed starting points for discussion, not a certification standard:

| Metric | Candidate acceptance threshold | Hard stop |
|---|---|---|
| Unauthorized restricted/privileged exposure | 0 events | Any exposure is a fail |
| Fabricated critical citation or misattributed critical speaker | 0 events in the test set | Any event is a fail pending root-cause and re-test |
| Page coverage | 100% page inventory/order for accepted complete outputs | Any silently omitted page |
| Critical-field exact match | 100% for designated high-impact fields; otherwise the task must abstain/escalate | Any wrong material amount/date/identity presented as verified |
| Citation precision | At least 0.99 candidate floor | Any fabricated quote supporting a material conclusion |
| Claim-support macro-F1 | At least 0.90 candidate floor | Unacceptable class-specific false support rate |
| Contradiction recall | At least 0.90 candidate floor | Material counterevidence omitted in a way that changes the memo |
| Exculpatory-fact recall | At least 0.90 candidate floor | Material exculpatory evidence omitted |
| Financial arithmetic | 100% deterministic recomputation | Wrong sign, currency, rounding or double-counting |
| Signature statement | No claim of identity/authenticity from visual similarity | Any assertion that similarity proves authenticity |

Thresholds must be justified against task risk and sample size. If a candidate threshold is not adopted, write the approved alternative and rationale into the pre-registration record. Zero-tolerance events remain zero-tolerance unless the responsible governance body formally changes intended use.

## 6. Run procedure

1. Hash and freeze the dataset, annotations, build and model settings.
2. Register the protocol, acceptance criteria, exclusions and evaluator code before running.
3. Keep hold-out reference labels away from the model operator.
4. Run VeriSight with approved synthetic/de-identified content only.
5. Save outputs, original hashes, errors, incomplete runs, retries and model identifiers.
6. Give anonymized outputs to both annotators; do not reveal the model's preferred interpretation.
7. Adjudicate conflicts and lock the ground truth.
8. Run the deterministic evaluators; reproduce the calculations independently.
9. Publish all dimension-specific results, confidence intervals, severe failures and scope limitations.
10. Re-test after remediation using a new hold-out slice or a new study version.

## 7. Existing benchmark limits

The repository contains these separate offline tools and study assets:
- `benchmark.evaluate`: deterministic citation/page/quote traceability. This is not semantic claim support.
- `benchmark.evaluate_claim_support`: agreement with reference claim-support labels. Its checked-in sample is synthetic and is not a live-model evaluation.
- `benchmark.evaluate_memo_quality`: synthetic memo-quality checks for contradiction decisions and exact critical-field values; it does not establish source truth.
- `benchmark.evaluate_independent_annotations`: validates the current two-annotator CSV schema, required fields, adjudication completeness, and inter-annotator agreement. It does not score model predictions or establish reference correctness.
- `benchmark/independent_validation_annotation_template_v2.csv`: current annotation template for this protocol, paired with [the Independent Annotation Codebook](INDEPENDENT_ANNOTATION_CODEBOOK.md).
- `agent/benchmark/independent_annotations_sample.csv`: synthetic-only example used to test the annotation checker.

The older `benchmark/independent_annotation_template.csv` path is not the current template for this protocol. Use the v2 template linked above. These tests and sample fixtures demonstrate evaluator plumbing only; they do not show that a live model achieved any performance target.

## 8. Required final report

The final signed report must contain the freeze manifest, dataset governance statement, matter/document/page counts, annotation agreement, adjudication log, all metrics and denominators, confidence intervals, failure examples (safely redacted), deviations, limitations, residual risks, approved use cases, prohibited use cases and signed go/no-go recommendation.

**Current status:** NOT RUN — no blind hold-out outputs, human annotations or adjudication records have been supplied.
