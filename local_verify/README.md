# Local PDF Verification MVP

This module extracts an existing PDF text layer and checks whether a supplied quote
appears on a specified physical page. It is a local utility, separate from the existing
live VeriSight agent.

## Install

From the repository root:

```bash
python -m pip install -r requirements.txt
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

Optionally provide a previously recorded source hash. If the current PDF differs, the
result is `source_changed` rather than a match:

```bash
python -m local_verify verify "sample.pdf" --page 3 --quote "The exact text to locate" --expected-sha256 YOUR_64_CHARACTER_SHA256
```

For a CSV result:

```bash
python -m local_verify verify "sample.pdf" --page 3 --quote "The exact text to locate" --format csv --output "quote-check.csv"
```

## Result statuses

- `exact_match`: the supplied quote occurs exactly in the extracted page text.
- `normalized_match`: it occurs after Unicode compatibility, quote/dash, case, and whitespace normalization.
- `not_found`: neither exact nor normalized text was found on that page.
- `page_not_readable`: the page yielded no usable native text or extraction failed.
- `source_changed`: the current source hash does not match the expected hash.

Multiple occurrences are exposed through `match_count`; repeated copies of the same quote
on one page are not silently collapsed. A document-wide ambiguity status is not part of
this page-scoped MVP yet.

## Boundaries and limitations

- Uses pypdf to extract the PDF's existing text layer only. There is no OCR.
- Scanned/image-only pages are marked `no_native_text`; this does not mean they are blank.
- Encrypted PDFs are rejected; no password is requested, guessed, or attempted.
- No network requests, telemetry, AI/model calls, or external uploads are performed.
- CSV and JSON inspect exports include extracted page text. Treat output files as sensitive
  copies of the source material and store them only in an appropriately protected local
  location.
- SHA-256 identifies the bytes processed; it does not prove source authenticity or
  chain of custody.
- A text match proves string occurrence in extracted text only. It does not prove
  semantic support, visual correctness, authenticity, intent, fraud, or a legal fact.
