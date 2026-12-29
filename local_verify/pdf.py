"""Local PDF text extraction from a hashed, stable local snapshot using pypdf."""
from __future__ import annotations

import hashlib
import os
import stat
import tempfile
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import BinaryIO

from pypdf import PdfReader

from .core import _verify_page_quote_with_digest

# Hard limits protect the CLI from unbounded input size and pathological page counts.
# The spool keeps small snapshots in memory and rolls larger ones to a local temp file.
MAX_PDF_BYTES = 100 * 1024 * 1024
MAX_PDF_PAGES = 10_000
SNAPSHOT_MEMORY_BYTES = 8 * 1024 * 1024
READ_CHUNK_BYTES = 1024 * 1024


class PDFExtractionError(RuntimeError):
    """The PDF could not be safely inventoried or read."""


class EncryptedPDFError(PDFExtractionError):
    """The PDF is encrypted; password handling is deliberately out of scope."""


class SourceChangedError(PDFExtractionError):
    """The opened source file changed while its immutable snapshot was made."""


class PDFResourceLimitError(PDFExtractionError):
    """The PDF exceeds a configured local processing limit."""


def _pypdf_version() -> str:
    try:
        return version("pypdf")
    except PackageNotFoundError:
        return "unknown"


def _file_signature(metadata: os.stat_result) -> tuple[int, int, int, int, int]:
    """Metadata used to detect ordinary mutation while copying an opened file."""
    return (
        metadata.st_dev,
        metadata.st_ino,
        metadata.st_size,
        metadata.st_mtime_ns,
        metadata.st_ctime_ns,
    )


def _make_source_snapshot(source: Path) -> tuple[BinaryIO, str, int]:
    """Copy one opened regular file into an immutable parser snapshot and hash it.

    The parser consumes the spool, never the mutable source path. File metadata is
    checked before and after copying to reject ordinary concurrent modifications.
    """
    snapshot = tempfile.SpooledTemporaryFile(
        max_size=SNAPSHOT_MEMORY_BYTES, mode="w+b"
    )
    try:
        with source.open("rb") as source_stream:
            before = os.fstat(source_stream.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise PDFExtractionError("source PDF is not a regular file")
            if before.st_size > MAX_PDF_BYTES:
                raise PDFResourceLimitError(
                    f"source PDF exceeds the {MAX_PDF_BYTES}-byte processing limit"
                )

            digest = hashlib.sha256()
            total_bytes = 0
            while True:
                chunk = source_stream.read(READ_CHUNK_BYTES)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > MAX_PDF_BYTES:
                    raise PDFResourceLimitError(
                        f"source PDF exceeds the {MAX_PDF_BYTES}-byte processing limit"
                    )
                digest.update(chunk)
                snapshot.write(chunk)

            after = os.fstat(source_stream.fileno())
            if (
                _file_signature(before) != _file_signature(after)
                or total_bytes != before.st_size
            ):
                raise SourceChangedError(
                    "source PDF changed while its local snapshot was being created"
                )

        snapshot.seek(0)
        return snapshot, digest.hexdigest(), total_bytes
    except MemoryError as error:
        snapshot.close()
        raise PDFExtractionError(
            f"source PDF snapshot failed ({type(error).__name__})"
        ) from error
    except OSError as error:
        snapshot.close()
        raise PDFExtractionError(
            f"source PDF cannot be snapshotted ({type(error).__name__})"
        ) from error
    except BaseException:
        snapshot.close()
        raise


def extract_pdf(path: str | Path) -> dict:
    """Extract native text from one immutable local snapshot, page by page.

    A page without extractable text is marked no_native_text. This does not prove
    the page is blank: it may contain scanned images or unsupported encodings.
    """
    source = Path(path)
    if source.suffix.lower() != ".pdf":
        raise PDFExtractionError("source file must have a .pdf extension")
    if not source.is_file():
        raise PDFExtractionError("source PDF is not a regular readable file")

    snapshot, source_sha256, source_size_bytes = _make_source_snapshot(source)
    pages: list[dict] = []
    warnings: list[dict] = []
    try:
        with snapshot:
            try:
                reader = PdfReader(snapshot, strict=False)
                if reader.is_encrypted:
                    raise EncryptedPDFError(
                        "encrypted PDF is not supported; no password was requested or attempted"
                    )

                page_count = len(reader.pages)
                if page_count > MAX_PDF_PAGES:
                    raise PDFResourceLimitError(
                        f"PDF has {page_count} pages; limit is {MAX_PDF_PAGES}"
                    )

                for page_number, page in enumerate(reader.pages, start=1):
                    try:
                        extracted = page.extract_text()
                        text = extracted if isinstance(extracted, str) else ""
                        if text.strip():
                            page_status = "text_extracted"
                            text_sha256 = hashlib.sha256(text.encode("utf-8")).hexdigest()
                        else:
                            page_status = "no_native_text"
                            text = ""
                            text_sha256 = None
                            warnings.append(
                                {"code": "no_native_text_layer", "page": page_number}
                            )
                        pages.append(
                            {
                                "page_number": page_number,
                                "extraction_status": page_status,
                                "text": text,
                                "character_count": len(text),
                                "text_sha256": text_sha256,
                            }
                        )
                    except MemoryError:
                        raise
                    except Exception as error:
                        pages.append(
                            {
                                "page_number": page_number,
                                "extraction_status": "extraction_error",
                                "text": "",
                                "character_count": 0,
                                "text_sha256": None,
                                "error_type": type(error).__name__,
                            }
                        )
                        warnings.append(
                            {
                                "code": "page_extraction_error",
                                "page": page_number,
                                "error_type": type(error).__name__,
                            }
                        )
            except EncryptedPDFError:
                raise
            except PDFResourceLimitError:
                raise
            except Exception as error:
                raise PDFExtractionError(
                    f"PDF parsing failed ({type(error).__name__})"
                ) from error
    except Exception:
        # The snapshot context manager has already closed the parser's input.
        raise

    if page_count == 0:
        warnings.append({"code": "pdf_has_no_pages"})

    return {
        "schema_version": 1,
        "source": {
            "filename": source.name,
            "size_bytes": source_size_bytes,
            "sha256": source_sha256,
            "processing_basis": "hashed_local_snapshot",
        },
        "parser": {
            "name": "pypdf",
            "version": _pypdf_version(),
            "strict_mode": False,
            "extraction_mode": "plain",
        },
        "page_count": page_count,
        "pages": pages,
        "warnings": warnings,
        "limitations": [
            "Only the PDF's existing text layer is extracted; OCR is not performed.",
            "A page with no extracted text may be scanned, image-only, blank, or unsupported.",
            "Text extraction does not validate visual appearance, semantic support, authenticity, or truth.",
            "PDF page text order and layout may differ from the rendered page.",
            f"Input is limited to {MAX_PDF_BYTES} bytes and {MAX_PDF_PAGES} pages; these limits do not bound every decompression or CPU cost.",
            "The parser reads a local snapshot whose SHA-256 is recorded; this does not prove source authenticity or chain of custody.",
        ],
    }


def verify_pdf_quote(
    *,
    path: str | Path,
    page_number: int,
    quote: str,
    expected_sha256: str | None = None,
) -> dict:
    """Verify a quote against a page extracted from the same hashed snapshot."""
    if isinstance(page_number, bool) or not isinstance(page_number, int) or page_number < 1:
        raise ValueError("page_number must be a positive integer")

    if expected_sha256 is not None and (
        not isinstance(expected_sha256, str)
        or len(expected_sha256) != 64
        or any(character not in "0123456789abcdef" for character in expected_sha256)
    ):
        raise ValueError("expected_sha256 must be a lowercase SHA-256 hex digest")

    extraction = extract_pdf(path)
    if page_number > extraction["page_count"]:
        raise ValueError(
            f"page_number {page_number} is outside the PDF page range "
            f"1..{extraction['page_count']}"
        )

    page = extraction["pages"][page_number - 1]
    page_text = (
        page["text"] if page["extraction_status"] == "text_extracted" else None
    )
    source_sha256 = extraction["source"]["sha256"]
    expected = source_sha256 if expected_sha256 is None else expected_sha256
    result = _verify_page_quote_with_digest(
        actual_sha256=source_sha256,
        expected_sha256=expected,
        page_number=page_number,
        page_text=page_text,
        page_text_origin="pdf_snapshot_extracted_text",
        quote=quote,
    )
    return {
        "schema_version": 1,
        **result,
        "verification_basis": "pdf_snapshot_extracted_text",
        "page_extraction_status": page["extraction_status"],
        "page_text_sha256": page["text_sha256"],
        "parser": extraction["parser"],
        "source": extraction["source"],
    }


def verify_pdf_quotes(
    *,
    path: str | Path,
    candidates: list[dict],
    expected_sha256: str | None = None,
) -> dict:
    """Verify multiple candidate quotes against one hashed PDF snapshot.

    Each candidate must contain exactly:
      - candidate_id: unique non-empty string, at most 128 characters
      - page_number: positive physical page number
      - quote: non-empty string, at most 10,000 characters

    The PDF is extracted once. Every result is evaluated against that same
    extraction and carries the same source SHA-256.
    """
    max_candidates = 100
    max_quote_chars = 10_000
    required_keys = {"candidate_id", "page_number", "quote"}

    # Validate the batch before reading the PDF.
    if not isinstance(candidates, list):
        raise ValueError("candidates must be a list")
    if not candidates:
        raise ValueError("candidates must contain at least one candidate")
    if len(candidates) > max_candidates:
        raise ValueError(
            f"candidate count exceeds the limit of {max_candidates}"
        )

    if expected_sha256 is not None and (
        not isinstance(expected_sha256, str)
        or len(expected_sha256) != 64
        or any(
            character not in "0123456789abcdef"
            for character in expected_sha256
        )
    ):
        raise ValueError("expected_sha256 must be a lowercase SHA-256 hex digest")

    validated: list[dict] = []
    seen_ids: set[str] = set()

    for index, candidate in enumerate(candidates, start=1):
        if not isinstance(candidate, dict):
            raise ValueError(f"candidate {index} must be a dictionary")

        if set(candidate) != required_keys:
            raise ValueError(
                f"candidate {index} must contain exactly "
                "candidate_id, page_number, and quote"
            )

        candidate_id = candidate["candidate_id"]
        page_number = candidate["page_number"]
        quote = candidate["quote"]

        if (
            not isinstance(candidate_id, str)
            or not candidate_id.strip()
            or len(candidate_id) > 128
        ):
            raise ValueError(
                f"candidate {index} candidate_id must be a non-empty "
                "string of at most 128 characters"
            )

        if candidate_id in seen_ids:
            raise ValueError(f"duplicate candidate_id: {candidate_id}")
        seen_ids.add(candidate_id)

        if (
            isinstance(page_number, bool)
            or not isinstance(page_number, int)
            or page_number < 1
        ):
            raise ValueError(
                f"candidate {candidate_id} page_number must be a positive integer"
            )

        if (
            not isinstance(quote, str)
            or not quote.strip()
            or len(quote) > max_quote_chars
        ):
            raise ValueError(
                f"candidate {candidate_id} quote must be non-empty "
                f"and at most {max_quote_chars:,} characters"
            )

        validated.append(
            {
                "candidate_id": candidate_id,
                "page_number": page_number,
                "quote": quote,
            }
        )

    # Critical property: exactly one extraction for the entire batch.
    extraction = extract_pdf(path)
    page_count = extraction["page_count"]

    # Reject out-of-range page references before producing partial results.
    for candidate in validated:
        if candidate["page_number"] > page_count:
            raise ValueError(
                f"candidate {candidate['candidate_id']} page_number "
                f"{candidate['page_number']} is outside the PDF page range "
                f"1..{page_count}"
            )

    source_sha256 = extraction["source"]["sha256"]
    expected = (
        source_sha256 if expected_sha256 is None else expected_sha256
    )

    results: list[dict] = []

    for candidate in validated:
        page_number = candidate["page_number"]
        page = extraction["pages"][page_number - 1]

        page_text = (
            page["text"]
            if page["extraction_status"] == "text_extracted"
            else None
        )

        verification = _verify_page_quote_with_digest(
            actual_sha256=source_sha256,
            expected_sha256=expected,
            page_number=page_number,
            page_text=page_text,
            page_text_origin="pdf_snapshot_extracted_text",
            quote=candidate["quote"],
        )

        results.append(
            {
                "candidate_id": candidate["candidate_id"],
                **verification,
                "page_extraction_status": page["extraction_status"],
                "page_text_sha256": page["text_sha256"],
            }
        )

    return {
        "schema_version": 1,
        "verification_basis": "pdf_snapshot_extracted_text",
        "candidate_count": len(results),
        "page_count": page_count,
        "parser": extraction["parser"],
        "source": extraction["source"],
        "results": results,
    }
