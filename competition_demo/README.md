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

## Limits

No OCR, and no check of meaning, authenticity or legal effect. A real quote from a draft or a
superseded clause is still reported as found.
