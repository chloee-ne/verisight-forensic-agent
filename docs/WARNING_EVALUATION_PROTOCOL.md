# VeriSight warning evaluation protocol

**Current phase:** synthetic challenge-set evaluation  
**Status:** prepared; no independent human adjudication has been completed  
**System baseline:** `15c418a8d5196d37bec1c223d829dadc43f9bd0b`

## Purpose

The existing 30-case development set, `competition_demo/evaluation/warning_cases_v1.json`, was used while implementing and adjusting the warning rules. A perfect score on that set is a regression/smoke result only. It is not evidence of generalization.

The separate 24-case `warning_challenge_v1.json` is intended to probe alternative wording, cross-page context, section scope, party attribution, withdrawn proposals, and unrelated negative examples. It is frozen for the next baseline measurement. It is **not** an independently adjudicated or sequestered holdout: its labels and rationales were authored for this prototype and are visible in the repository. Do not describe its score as independent validation or forensic accuracy.

## Run the two sets separately

From the repository root:

```bash
# Development regression set
python -m competition_demo.evaluate_warnings

# Frozen challenge set (do not tune rules against this result)
python -m competition_demo.evaluate_warnings --dataset competition_demo/evaluation/warning_challenge_v1.json

# Full machine-readable case-level results
python -m competition_demo.evaluate_warnings --dataset competition_demo/evaluation/warning_challenge_v1.json --json
```

The evaluator reports exact-case agreement, micro and per-kind precision/recall/F1, false-positive case IDs, and missed-warning case IDs. It measures the deterministic keyword baseline only. It makes no model calls.

## Freeze and change control

1. Record the exact Git commit, Python version, dataset file SHA-256, and command used for every result.
2. Run the challenge set once against the frozen baseline before making further changes to `warn.py`.
3. Save the complete JSON output as a versioned result artifact. Do not overwrite an earlier result.
4. Inspect every false positive and false negative. Record the cause and whether it is a rule defect, ambiguous label, or limitation of extracted text.
5. If a rule is changed after inspecting this challenge set, it becomes development data for that next iteration. Create a new challenge set before claiming a new holdout result.
6. Never remove difficult examples simply to improve the reported score. Amend a label only when a written rationale shows the original annotation was wrong; preserve the old version and explain the correction.

## What this does and does not establish

A warning is a request for review, not a finding that a clause is invalid, a party is dishonest, or a legal position is correct. A quote match establishes text occurrence only in the extracted page text. It does not establish semantic support, document authenticity, execution, admissibility, or legal effect.

The keyword baseline is expected to miss synonyms, complex drafting structures, layout-dependent relationships, implicit qualifications, and context spread across documents. It can also flag unrelated material when extracted text is poorly segmented. Report the individual warning classes and error cases; do not collapse them into a single "forensic accuracy" claim.

## Keyword vs. model-assisted comparison

Use `competition_demo.compare_warning_models` to compare the deterministic keyword baseline
with the configured Nebius model on the same 24 synthetic challenge cases:

```bash
python -m competition_demo.compare_warning_models --dataset competition_demo/evaluation/warning_challenge_v1.json --output local_evaluation_results/warning_comparison_YYYY-MM-DD.json
```

The runner makes one sequential API call per case. It records the exact prompt, raw model
response, checked model warnings, quote-validation diagnostics, dataset SHA-256, Git commit,
Python version, model identifier, and warning system rules. It does not store the API key.
The local output directory is git-ignored because raw responses should be reviewed before
they are shared or committed. Use a new output filename for each run; do not overwrite
previous results.

Only explicitly synthetic datasets are accepted by the runner. A model warning is counted
only when its evidence quote appears in the exact page it identifies. Parse failures are
scored as abstentions and separately counted. Compare per-kind precision/recall/F1 and inspect
each false positive, missed warning, parse failure, and rejected quote. The model and keyword
scores are comparable only on this same set; neither score is an independent estimate of
real-world performance.

This comparison makes external requests to the configured model provider and may incur
charges. Do not send confidential, privileged, personal, or client documents through this
runner. It is designed for the bundled synthetic fixture only. The saved model responses are
untrusted output and must be reviewed; never treat a high score as a legal or forensic
validation result.

## Next step: independent annotation

A genuinely independent holdout requires a separate evaluator or qualified reviewers who did not write the detection rules. They should receive a written codebook, independently label each case without seeing VeriSight predictions, and resolve disagreements through documented adjudication. Keep the holdout labels outside the development workflow until the system and prompts are frozen. Prefer synthetic or properly de-identified documents with documented rights to use them.

Before that study, compare keyword-only and model-assisted predictions on the same frozen cases, preserve raw model outputs, and separately validate every model-supplied evidence quote against the page it identifies. The quote check verifies textual occurrence only; human reviewers still decide whether the evidence supports the warning.

## Outside cases v1 (`outside_cases_v1.json`)

- 10 synthetic cases contributed by a person who did not write the code, with their permission.
- The contributor used AI assistance, so these are not independently human-authored.
- Expected labels came with the cases and have not been independently adjudicated.
- Keyword baseline at commit f5f9b63: 3/10 exact; 1 of 11 warnings caught, 2 false alarms.
- No rule or label was changed in response to these results. No live model has been run.
