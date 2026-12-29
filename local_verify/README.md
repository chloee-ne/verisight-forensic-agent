# Local PDF Verification MVP

This module extracts an existing PDF text layer and checks whether a supplied quote
appears on a specified physical page. It is a local utility, separate from the existing
live VeriSight agent.

## Install

From the repository root, install the standalone local PDF verification package and
its declared runtime dependency:

```bash
python -m pip install .
```

This installs only the `local_verify` package and its `pypdf` dependency; it does not
install the live VeriSight agent's dependencies. The installation provides both the
`local-verify` command and the `python -m local_verify` entry point.

For development from a checkout, use editable mode:

```bash
python -m pip install -e .
```

## Inspect a PDF

Print a JSON manifest containing the source SHA-256, byte size, page count, parser
version, per-page extraction status, page-text hashes, warnings, limitations, and
extracted page text:

```bash
python -m local_verify inspect "sample.pdf"
```

Write a CSV export to a new file (existing files are not overwritten):

```bash
python -m local_verify inspect "sample.pdf" --format csv --output "sample-pages.csv"
```

## Verify a quote

Use a physical page number starting at 1:

```bash
python -m local_verify verify "sample.pdf" --page 3 --quote "The exact text to locate"
```

Optionally provide a previously recorded source hash. If the current PDF snapshot differs,
the result is `source_changed` rather than a match:

```bash
python -m local_verify verify "sample.pdf" --page 3 --quote "The exact text to locate" --expected-sha256 YOUR_64_CHARACTER_SHA256
```

## Verify multiple candidate quotes in one snapshot

Use `verify_pdf_quotes()` when multiple candidate quotations refer to the
same PDF. The function extracts the PDF once and evaluates all candidates
against that extraction.

```python
from local_verify import verify_pdf_quotes

result = verify_pdf_quotes(
    path="sample.pdf",
    candidates=[
        {
            "candidate_id": "claim-001",
            "page_number": 1,
            "quote": "The exact text to locate",
        },
        {
            "candidate_id": "claim-002",
            "page_number": 2,
            "quote": "Another proposed quotation",
        },
    ],
)
```

A batch must contain between 1 and 100 candidates. Invalid structures,
duplicate IDs, and invalid expected hashes are rejected before PDF extraction.
A page number outside the PDF page range raises `ValueError`; the function
does not return partial results for that batch.

An optional `expected_sha256` binds the batch to a previously recorded source
hash. If it differs from the current snapshot hash, each candidate returns
`source_changed` and quote evaluation is not performed.

The result contains source metadata and a `results` array. Each result
identifies its `candidate_id`, verification status, page extraction status,
and page-text hash. All candidates are evaluated against the same extracted
snapshot and share the same source SHA-256.

A valid page with a quotation that is not present returns `not_found`.
A page without usable native text returns `page_not_readable` with
`quote_evaluation: not_evaluated`.

This is a Python API. It does not add a batch command to the CLI.

## Python API and verification provenance

For a PDF-linked check, use `verify_pdf_quote()`. It extracts the requested page from
the same hashed local snapshot and evaluates the quote against that extracted text:

```python
from local_verify import verify_pdf_quote

result = verify_pdf_quote(
    path="sample.pdf",
    page_number=3,
    quote="The exact text to locate",
)
```

`verify_supplied_page_text_quote()` is a separate lower-level API for text supplied by
the caller. It checks the current source-file hash against `expected_sha256`, but it
does not extract text from the PDF or prove that the supplied text came from that PDF.
Use it only when that distinction is understood. Its input keyword is
`supplied_page_text`, and its result identifies `verification_basis` as
`caller_supplied_page_text`.

`verify_pdf_quote()` identifies its `verification_basis` as
`pdf_snapshot_extracted_text`. The basis describes where the page text came from;
`quote_evaluation` separately indicates whether comparison was actually performed.

## Result statuses and match locations

- `exact_match`: the quote occurs exactly in the text evaluated.
- `normalized_match`: the quote occurs after Unicode compatibility, quote/dash, case, and whitespace normalization of the text evaluated.
- `not_found`: the quote was evaluated against readable text but was not found.
- `page_not_readable`: no usable text was available, so quote evaluation was not performed.
- `source_changed`: the actual source-file or snapshot hash differs from `expected_sha256`, so quote evaluation was not performed.

Interpret these statuses together with `verification_basis`:
- `pdf_snapshot_extracted_text`: the evaluated text was extracted by pypdf from the hashed PDF snapshot.
- `caller_supplied_page_text`: the evaluated text was passed to the API by the caller. A match applies only to that supplied string and does not establish that the quote occurs in the PDF.

`quote_evaluation` is `performed` or `not_evaluated`. `match_count` is an integer only
when evaluation was performed; it is `null` when evaluation could not be performed.
`match_spans` use zero-based, end-exclusive character offsets. For PDF-based
verification, `match_index_space` is `extracted_page_text` for exact matches and
`normalized_extracted_page_text` after normalization. For caller-supplied text, the
corresponding values are `supplied_page_text` and
`normalized_supplied_page_text`. Normalization can change string length. These are text
offsets, not visual PDF coordinates. Multiple non-overlapping occurrences are reported
individually; they are not silently collapsed.

## Boundaries and limitations

- Uses pypdf to extract the PDF's existing text layer only. There is no OCR.
- Scanned/image-only pages are marked `no_native_text`; this does not mean they are blank.
- Encrypted PDFs are rejected; no password is requested, guessed, or attempted.
- No network requests, telemetry, AI/model calls, or external uploads are performed.
- The source is copied once into a local spooled snapshot; its SHA-256 is computed while copying, and the parser reads that same snapshot rather than reopening the source path.
- Input is limited to 100 MiB and 10,000 pages. These limits do not bound every possible decompression or CPU cost.
- CSV and JSON inspect exports include extracted page text. Treat output files as sensitive
  copies of the source material and store them only in an appropriately protected local
  location.
- SHA-256 identifies the snapshot bytes processed; it does not prove source authenticity
  or chain of custody.
- A text match establishes string occurrence only in the text actually evaluated. With `caller_supplied_page_text`, it does not establish that the text came from or appears in the PDF. With `pdf_snapshot_extracted_text`, it establishes occurrence in pypdf-extracted text from the hashed local snapshot only. Neither result proves semantic support, visual correctness, authenticity, intent, fraud, or a legal fact.
- `verification_basis` identifies the API input path; it is not an independent attestation of the authenticity or provenance of caller-supplied text.
