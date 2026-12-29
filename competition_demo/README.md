# VeriSight citation check demo

A model proposes claims with a quote and page number. A deterministic checker confirms whether
the quote occurs on that page. A match does not show that the claim is true.

All sample documents are synthetic.

## Run without an API key

From the repository root:

```bash
python -m pip install "pypdf>=7.4.2,<8"
python -m competition_demo.run_demo --hard
```

This checks hand-written test citations and writes `verisight_demo_report.html`.

## Run with a model (Nebius Token Factory)

Put `NEBIUS_API_KEY` and `NEBIUS_MODEL` in `.env`, then:

```bash
python -m competition_demo.ai_run --hard
```

This sends the text of the synthetic PDF to the model. A rejected citation gets one retry.
The model call has been tested only with stand-in replies so far.

## Warning evaluation (synthetic development set)

The warning rules have a separate 30-case synthetic development set covering draft status,
amendments, exceptions, one-sided/disputed accounts, and negative examples.

Run from the repository root:

```bash
python -m competition_demo.evaluate_warnings
python -m competition_demo.evaluate_warnings --json
python -m unittest tests.test_competition_warning_eval -v
```

The evaluator reports precision, recall, F1, exact-case agreement, per-warning results,
false positives, and missed warnings. The current rules are a deliberately small keyword
baseline, not the final system. The development-set results are not an independent holdout,
not a live model evaluation, and must not be presented as legal or forensic accuracy.
Do not tune and report performance on the same examples as an unbiased test result.

### Frozen challenge set

A separate 24-case synthetic challenge set probes alternate wording, cross-page context,
section scope, disputed sources, and negative examples. Run it separately:

```bash
python -m competition_demo.evaluate_warnings --dataset competition_demo/evaluation/warning_challenge_v1.json
python -m competition_demo.evaluate_warnings --dataset competition_demo/evaluation/warning_challenge_v1.json --json
```

This is a frozen internal challenge set, **not** an independently adjudicated or sequestered
holdout. Its labels are author annotations. Do not tune the warning rules against it and
continue to describe it as a holdout.

### Keyword vs. model-assisted comparison

The comparison runner sends the 24 synthetic challenge cases to the configured Nebius model
one at a time, then scores the keyword baseline and model-assisted warnings on exactly the same
cases. It preserves each raw model reply, full prompt, quote-validated model warnings, and
validation diagnostics in a local JSON report.

Set `NEBIUS_API_KEY` and `NEBIUS_MODEL` in the repository-root `.env` file. Then run:

```bash
python -m competition_demo.compare_warning_models --dataset competition_demo/evaluation/warning_challenge_v1.json --output local_evaluation_results/warning_comparison_2026-12-29.json
python -m unittest tests.test_competition_warning_model_eval -v
```

This makes 24 sequential model API calls and may incur provider charges. The runner refuses
datasets not explicitly marked synthetic. It does not write the API key into the report; the
report does contain prompts and raw model responses. The output directory is git-ignored so
raw responses are not committed accidentally. Use a new output filename for every run and
review the report before sharing it. Parse failures are counted as model abstentions and shown
separately. Model-supplied quotes are retained only when they match extracted text on the
stated page. That check confirms text occurrence only, not semantic support or legal effect.

The model-assisted comparison is an internal prototype experiment, not independent validation,
a live-model quality guarantee, or legal/forensic accuracy. See
[`docs/WARNING_EVALUATION_PROTOCOL.md`](../docs/WARNING_EVALUATION_PROTOCOL.md)
for freeze, reporting, and independent-review requirements.

## Limits

No OCR, and no check of meaning, authenticity or legal effect. A text match proves only that
the quoted string occurs in the extracted text of the cited page. It does not prove that the
claim is supported, that the provision is operative, or that the source is authentic. The
keyword warnings are incomplete and can miss different wording or flag unrelated context;
a person must review the source documents and surrounding clauses.
