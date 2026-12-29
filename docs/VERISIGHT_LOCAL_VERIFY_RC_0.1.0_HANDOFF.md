# VeriSight Local PDF Verification — Internal Release Candidate Handoff

**Package:** `verisight-local-verify`
**Version:** `0.1.0`
**Status:** Internal technical Release Candidate; not approved for public or commercial distribution
**Prepared:** 2026-12-28

## 1. Release artifact

| Field | Recorded value |
|---|---|
| Wheel | `verisight_local_verify-0.1.0-py3-none-any.whl` |
| Repository-relative path | `dist/rc-final/verisight_local_verify-0.1.0-py3-none-any.whl` |
| Size | 15,067 bytes |
| SHA-256 | `af89b5d876270a3927123c502e6af9e2a3b1b09552474452c7a8cc80c6a9453f` |
| Python requirement | `>=3.11` |
| Runtime dependency | `pypdf>=7.4.2,<8` |
| Console entry point | `local-verify = local_verify.cli:main` |
| Module entry point | `python -m local_verify` |

The SHA-256 above is the digest reported for the wheel built into `dist/rc-final/` and then used in the isolated installation/end-to-end smoke test. Recompute it after any rebuild or modification; a rebuilt wheel is a new artifact even if the filename and version are unchanged.

## 2. Package inventory

The verified wheel contained these six package source files:

- `local_verify/README.md`
- `local_verify/__init__.py`
- `local_verify/__main__.py`
- `local_verify/cli.py`
- `local_verify/core.py`
- `local_verify/pdf.py`

It also contained the standard wheel metadata under `verisight_local_verify-0.1.0.dist-info/`, including `METADATA`, `WHEEL`, `entry_points.txt`, `top_level.txt`, and `RECORD`.

`LICENSE_STATUS.md` was included as:

`verisight_local_verify-0.1.0.dist-info/licenses/LICENSE_STATUS.md`

The packaging validation confirmed its content matches the repository source after normalizing line endings. The metadata declares `License-File: LICENSE_STATUS.md`; no `License-Expression` was asserted. The wheel inventory check reported no `agent/` or `legal_agent/` source directories inside the package.

## 3. Technical validation evidence

The following results were reported from the Windows/Git Bash development environment using Python 3.15.2:

| Validation | Recorded result |
|---|---|
| Full unittest suite | `Ran 295 tests`; `OK (skipped=18)` |
| `git diff --check` | Passed; only the Git LF-to-CRLF advisory for `local_verify/README.md` was reported |
| Focused local PDF hardening tests | Passed as part of the full suite |
| Wheel build | Passed |
| Install wheel into isolated virtual environment | Passed |
| `local-verify --help` | Passed |
| `python -m local_verify --help` | Passed |
| Missing-PDF CLI error | Exit code 2; no traceback |
| Invalid page-number CLI error | Exit code 2; no traceback |
| Isolated end-to-end PDF inspection | Passed on a synthetic PDF |
| Isolated end-to-end quote verification | `exact_match`; evaluation performed |
| Provenance assertion | `pdf_snapshot_extracted_text` |
| Snapshot SHA-256 binding assertion | Passed against the synthetic PDF's independently calculated digest |
| Wheel legal-notice validation | Passed; no license grant was invented |
| Fresh isolated Agent dependency/import smoke test | Passed in a temporary virtual environment; imports of `openai`, `httpx`, `cryptography`, `boto3`, and `legal_agent` succeeded |

The unittest result means 295 tests were discovered/run by the test runner, of which 18 were skipped and the remaining tests passed. Skip reasons observed in the test output included cases covered by the verification-on test path and symbolic-link tests unavailable in the Windows environment. This is not evidence that all skipped cases were exercised on Windows.

## 4. Implemented technical scope

### PDF snapshot and extraction

- The source is copied into a local spooled snapshot.
- SHA-256 is calculated over the bytes copied into that snapshot.
- The parser reads that same snapshot rather than reopening the mutable source path.
- Source metadata is compared before and after copying to detect ordinary concurrent modification.
- The implementation enforces a 100 MiB input limit and a 10,000-page limit.
- The spool keeps smaller inputs in memory and can roll larger inputs to a temporary file.
- Snapshot closure is covered for ordinary completion, exceptions, and interruption during snapshot creation.
- `MemoryError` during page extraction aborts the extraction rather than being reported as an ordinary per-page extraction error. Snapshot-creation `MemoryError` handling was also included in the hardening patch.

### Verification provenance

Two different input paths are named explicitly:

- `verify_pdf_quote()` uses text extracted by pypdf from the hashed PDF snapshot and reports `verification_basis: pdf_snapshot_extracted_text`.
- `verify_supplied_page_text_quote()` compares caller-supplied text and reports `verification_basis: caller_supplied_page_text`. It does not prove that the supplied text came from or appears in the PDF.

Match offsets distinguish extracted text from caller-supplied text. `quote_evaluation` differentiates a completed comparison from a comparison that was not performed.

### CLI and exports

- CLI commands: `inspect` and `verify`.
- Output formats: JSON and CSV.
- Export-to-file uses exclusive creation and does not silently overwrite an existing destination.
- Expected input/PDF errors are emitted as concise CLI errors with exit code 2 rather than Python tracebacks in the tested cases.

### Dependency separation

- `pypdf` is declared as a runtime dependency of the standalone package in `pyproject.toml`.
- `pypdf` was removed from `agent/requirements.txt` as part of this separation.
- The root `requirements.txt` was deliberately preserved for the repository development/test environment.
- The package metadata declares setuptools as its build backend and exposes both supported CLI entry points.

## 5. Known limitations and non-claims

- Only the PDF's existing text layer is extracted; OCR is not performed.
- A page with no extracted native text may be scanned, image-only, blank, or unsupported. The status does not prove the page is blank.
- Encrypted PDFs are rejected; password guessing/decryption is not attempted.
- The configured byte/page limits do not bound every possible decompression or CPU cost.
- PDF text order and layout can differ from the rendered page; match offsets are text offsets, not visual coordinates.
- A SHA-256 digest identifies the bytes processed. It does not establish source authenticity or chain of custody.
- A string match does not establish semantic support, visual correctness, authenticity, intent, fraud, or a legal fact.
- A caller-supplied text match proves occurrence only in that supplied string, not in the PDF.
- Temporary-file cleanup is not a guarantee of secure physical erasure or unrecoverability of storage blocks.
- The recorded platform validation is Windows/Git Bash with Python 3.15.2. A complete compatibility matrix across all Python versions allowed by `requires-python >=3.11` and across operating systems has not been demonstrated here.

## 6. Rights and distribution status

The repository's `LICENSE_STATUS.md` states that no open-source license is currently granted and that the project is to be treated as **All Rights Reserved** unless and until the rights holders choose and add a license.

The wheel includes this notice and intentionally does not assert an SPDX license expression. Including the notice in the wheel communicates the recorded status; it does not grant recipients rights to copy, modify, redistribute, sublicense, or use the package commercially.

**Distribution gate:** do not publish to PyPI, a marketplace, or distribute to customers/third parties until the rights holder has documented authority to distribute the relevant code and assets, contributor permissions, third-party rights, and the intended license/distribution decision.

This is a technical handoff record, not legal advice or a license grant.

## 7. Working-tree scope recorded during the audit

The following paths were reported as modified or newly added for this work:

- `.gitignore`
- `agent/requirements.txt`
- `local_verify/README.md`
- `local_verify/__init__.py`
- `local_verify/cli.py`
- `local_verify/core.py`
- `local_verify/pdf.py`
- `tests/test_local_verify_cli.py`
- `tests/test_local_verify_core.py`
- `tests/test_local_verify_pdf.py`
- `pyproject.toml` (new)
- `docs/VERISIGHT_LOCAL_VERIFY_RC_0.1.0_HANDOFF.md` (new)

The following untracked file was explicitly kept outside this Local PDF Verification RC scope:

- `verisight_pr42_preview_integrity.py`

Build artifacts `build/` and `verisight_local_verify.egg-info/` were removed. The RC wheel is stored under `dist/rc-final/`; confirm the repository ignore rules and current `git status` before staging anything.

No staging, commit, push, merge, tag, or public release was reported as performed during this work.

## 8. Remaining gates before source commit or external distribution

1. Review the complete final diff, including all tests and `pyproject.toml`, against the intended scope.
2. Confirm `git status --short` and ensure no unrelated file is staged or accidentally included.
3. A fresh temporary virtual environment was created, `agent/requirements.txt` was installed, and imports of `openai`, `httpx`, `cryptography`, `boto3`, and `legal_agent` succeeded. The full `./helper setup` and preflight path was not run in that temporary environment; retain that as a separate operational check when validating the live-agent setup path.
4. Decide whether the RC wheel should be retained as an internal artifact outside Git or committed to a designated release-artifact store. Do not silently add build output to source control.
5. Obtain the rights holder's documented distribution decision before any external publication or commercial use.

## 9. Reproduction commands

From the repository root:

```bash
python -m unittest discover -s tests -v
python -m pip wheel . --no-deps --wheel-dir dist/rc-final
sha256sum dist/rc-final/*.whl
```

For an isolated install and CLI check on Windows Git Bash:

```bash
tmp_dir="$(mktemp -d)"
trap 'rm -rf "$tmp_dir"' EXIT
python -m venv "$tmp_dir/venv"
"$tmp_dir/venv/Scripts/python.exe" -m pip install --disable-pip-version-check dist/rc-final/*.whl
"$tmp_dir/venv/Scripts/local-verify.exe" --help
"$tmp_dir/venv/Scripts/python.exe" -m local_verify --help
```

---

**Handoff conclusion:** The `0.1.0` wheel passed the reported internal technical build, inventory, isolated installation, CLI smoke, and synthetic PDF end-to-end checks. Treat it as an internal technical Release Candidate only. It is not a publicly licensed or externally distributable release.
