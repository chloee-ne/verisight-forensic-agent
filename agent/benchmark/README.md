# VeriSight Citation-Traceability Benchmark

This small, offline benchmark measures one narrow property: **whether a finding's
citations can be traced to text on the stated page of a known, non-privileged
document**.

It is deliberately separate from the Muse Spark checklist judge and claims judge.
It uses deterministic Python string matching and synthetic fixtures; it makes no
model calls and requires no API key.

## Run it

From the repository's `agent/` directory:

```bash
python -m benchmark.evaluate benchmark/sample_case.json
python -m unittest tests.test_benchmark -v
```

On Windows with the project virtual environment:

```bash
.venv/Scripts/python.exe -m benchmark.evaluate benchmark/sample_case.json
.venv/Scripts/python.exe -m unittest tests.test_benchmark -v
```

## Metrics

- **Citation precision:** valid citations divided by all citations. A citation is
  valid only when its document exists, it is not privileged, the page number is
  in range, and a normalized quote of at least eight characters occurs on that page. Quote matching enforces word boundaries, so a phrase embedded inside a longer word does not count as a match; surrounding punctuation is allowed.
- **Finding traceability:** findings with at least one valid citation divided by
  all findings. Findings with no citations are untraceable.
- **Failure reasons:** each invalid citation receives an explicit machine-readable
  reason, such as `unknown_document`, `page_out_of_range`,
  `quote_not_found_on_page`, or `privileged_document`.

If a denominator is zero, its ratio is reported as JSON `null`, not zero or 100%.

## Input format

A case is a JSON object with:
- `documents`: document ID to an object containing a `pages` list; page 1 is
  the first string in the list.
- `privileged_document_ids`: optional list of document IDs that cannot be cited.
- `findings`: list of finding objects with an optional `id` and a `citations`
  list. Each citation has `document_id`, integer `page`, and `quote`.

See `sample_case.json` for a fully synthetic example.

## Important interpretation limits

This benchmark does **not** establish:
- whether the quote logically or semantically supports the claim;
- whether the source document is authentic, complete, or admissible;
- whether the transcription matches the original image perfectly;
- whether a signature is genuine or who signed it;
- whether a legal, accounting, or forensic conclusion is correct.

A high score means only that the tested citations are traceable under this
fixture's deterministic rules. It is not a forensic accuracy score and must not
be presented as one. Expand the fixture set and obtain independent human
annotations before making broader performance claims.


## Claim-support label-agreement evaluator (experimental)

A separate evaluator, `benchmark.evaluate_claim_support`, computes agreement
between a system's exported claim-support label and a reference annotation. It
supports three reference labels: `supports`, `contradicts`, and
`insufficient_evidence`; the system may also return `abstain`.

Run from `agent/`:

```bash
.venv/Scripts/python.exe -m benchmark.evaluate_claim_support benchmark/claim_support_sample.json
.venv/Scripts/python.exe -m unittest tests.test_claim_support_benchmark -v
```

Reported metrics include coverage, accuracy (with abstentions counted as
incorrect), selective accuracy on answered examples, per-class precision/recall/F1,
and a confusion matrix. Macro-F1 includes every class with at least one reference
or predicted example; an observed class with no true positives contributes F1 = 0. The sample is explicitly marked `synthetic_demo`: its
labels are illustrative, not actual VeriSight model outputs or independent
human adjudications. For a real evaluation, export the system's actual labels
and have qualified reviewers independently adjudicate the reference labels
using a written annotation protocol. Keep disagreements and ambiguous cases
visible; do not silently convert them into a forced label.

This measures **label agreement only**. It does not establish that the reference
labels are correct, that a cited source is authentic, or that a legal/factual
claim is true. Do not combine this score with citation traceability into a
single "forensic accuracy" number.


## Cross-document contradiction and critical-field benchmark

A third offline evaluator, \`benchmark.evaluate_memo_quality\`, covers the gap
between citation traceability and memo-wide reasoning. It evaluates two separate
things:

1. **Conflict decisions** for source pairs involving dates, amounts, scope,
   status, and responsibility. Labels are \`contradiction\`,
   \`not_contradiction\`, and \`insufficient_evidence\`; predictions may also be
   \`abstain\`. The negative examples deliberately distinguish a real conflict
   from a revised schedule or different project phase.
2. **Critical-field extraction** by exact comparison of expected and system
   values. Only case and whitespace are normalized. Digits, punctuation, dates,
   currency symbols, and units are preserved, so \`USD 125,000\` does not silently
   equal \`USD 125000\`.

Run from \`agent/\`:

\`\`\`bash
python -m benchmark.evaluate_memo_quality benchmark/memo_quality_sample.json
python -m unittest tests.test_memo_quality_benchmark -v
\`\`\`

The sample has seven synthetic source-pair decisions and five critical-field
checks. Its predicted labels and extracted values are static teaching examples,
not actual VeriSight model outputs. The evaluator reports coverage, accuracy,
contradiction precision/recall/F1, per-dimension results, and exact field-match
rate. Abstentions count as misses for recall and as incorrect for overall
accuracy.

For a real evaluation, export predictions from a pinned VeriSight commit and
model configuration, then obtain blinded independent reference annotations.
Keep a separate holdout set; do not tune prompts or code against it. Record
the annotation protocol, disagreements, adjudications, system version, and
dataset hash before making performance claims.

This benchmark measures agreement with supplied annotations and exact value
matching only. It does not prove that reference labels are correct, that source
documents are authentic, that quotations semantically support a finding, or
that the agent's legal or forensic conclusions are correct. Never combine these
scores into a single "forensic accuracy" number.


## Independent annotation quality control

Before collecting real annotations, follow the [Independent Annotation Codebook](../../docs/governance/INDEPENDENT_ANNOTATION_CODEBOOK.md). It defines the unit of analysis, blind-review rules, field-level labels, uncertainty handling, and adjudication procedure.

A small **synthetic-only** populated example is checked into
`agent/benchmark/independent_annotations_sample.csv`. It includes agreement,
a critical-date disagreement, a quotation disagreement, and a deliberately
flagged synthetic restricted-exposure row. It is not a real case, not a model
run, and not evidence that VeriSight exposed any material.

From the `agent/` directory, run:

```bash
python -m benchmark.evaluate_independent_annotations benchmark/independent_annotations_sample.csv
python -m unittest tests.test_independent_annotation_quality -v
```

The blank template is a schema starter, not a valid checker input until it has been copied to an access-controlled study workspace and populated. Run the checker against that completed CSV, not the empty template.

The checker requires a unique `evaluation_unit_id` and type for each row, one
consistent pair of distinct annotators per CSV, a syntactically valid 64-character
hexadecimal source-document SHA-256, and valid page numbers. It checks that a
document/version keeps the same recorded digest across rows; it does not open
source documents or independently recompute their hashes. It also requires the applicable fields for
each unit type: for example, critical values for `critical_field`, quotations
for `citation`, claim-support labels for `claim_support`, and separate
signature-reference provenance, signer-attribution status, and a limited visual-comparison category for `signature`.
Page inventory, legibility, exculpatory presence and restricted exposure fields
accept `yes`, `no`, `true`, `false`, `1`, `0` or `unknown`. Use
`unknown` when the available evidence cannot establish a yes/no answer; never
code unresolved evidence as `no`. Claim-support reference labels are exactly
`supports`, `contradicts` and `insufficient_evidence`; `abstain` is
reserved for a system prediction.
Allowed unit types are `page_inventory`, `transcription`, `critical_field`,
`citation`, `claim_support`, `contradiction`, `privilege`, `financial`,
`signature`, `exculpatory`, and `other`. Use a separate CSV for each annotator pair so
Cohen's kappa is not pooled across different pairs. The `signature` type requires provenance, signer-attribution, and visual-comparison fields; the visual categories are `similar`, `different`, `inconclusive`, and `not_assessed`, and none establishes authenticity or identity. Privilege and signature categories are validated against the codebook's controlled labels. When two annotators disagree or only one supplies a value, a distinct
adjudicator, a rationale, and the corresponding adjudicated field are required.
It reports exact agreement for each populated annotation field and unweighted
Cohen's kappa for categorical fields when computable. Text, quotations and
critical values preserve case and punctuation while collapsing whitespace;
categorical labels are compared case-insensitively. Restricted-exposure flags
are surfaced for manual review.

This is annotation-process quality control only. Cohen's kappa and exact agreement
describe consistency between annotators; they do not prove that either annotation
is correct. The tool makes no model/API calls, uses only the Python standard
library, and must not be described as a live-model accuracy benchmark. Keep the
CSV and resulting report in an access-controlled study workspace because the
annotation fields may contain sensitive evidence excerpts.
