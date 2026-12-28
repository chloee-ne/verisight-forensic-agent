"""Local PDF text extraction using pypdf only.

This adapter reads an existing PDF text layer. It never performs OCR, network
requests, model calls, uploads, or password guessing/decryption.
"""
from __future__ import annotations

import hashlib
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from pypdf import PdfReader

from .core import sha256_file, verify_page_quote


class PDFExtractionError(RuntimeError):
    """The PDF could not be safely inventoried or read."""


class EncryptedPDFError(PDFExtractionError):
    """The PDF is encrypted; password handling is deliberately out of scope."""


class SourceChangedError(PDFExtractionError):
    """The source PDF changed while it was being inspected."""


def _pypdf_version() -> str:
    try:
        return version("pypdf")
    except PackageNotFoundError:
        return "unknown"


def extract_pdf(path: str | Path) -> dict:
    """Extract native text page-by-page and return source-bound provenance.

    Pages without extractable text are marked no_native_text. That does not
    prove a page is blank: it may contain scanned images or unsupported encodings.
    Per-page parser failures are recorded without silently treating the page as blank.
    """
    source = Path(path)
    if source.suffix.lower() != ".pdf":
        raise PDFExtractionError("source file must have a .pdf extension")
    if not source.is_file():
        raise PDFExtractionError("source PDF is not a regular readable file")

    try:
        source_sha256 = sha256_file(source)
        source_size_bytes = source.stat().st_size
    except OSError as error:
        raise PDFExtractionError(
            f"source PDF cannot be hashed or read ({type(error).__name__})"
        ) from error

    pages: list[dict] = []
    warnings: list[dict] = []

    try:
        with source.open("rb") as stream:
            reader = PdfReader(stream, strict=False)
            if reader.is_encrypted:
                raise EncryptedPDFError(
                    "encrypted PDF is not supported; no password was requested or attempted"
                )

            page_count = len(reader.pages)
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
    except Exception as error:
        raise PDFExtractionError(
            f"PDF parsing failed ({type(error).__name__})"
        ) from error

    try:
        final_sha256 = sha256_file(source)
    except OSError as error:
        raise PDFExtractionError(
            f"source PDF could not be rechecked ({type(error).__name__})"
        ) from error
    if final_sha256 != source_sha256:
        raise SourceChangedError(
            "source PDF changed during extraction; discard this result and retry "
            "against a stable source copy"
        )

    if page_count == 0:
        warnings.append({"code": "pdf_has_no_pages"})

    return {
        "schema_version": 1,
        "source": {
            "filename": source.name,
            "size_bytes": source_size_bytes,
            "sha256": source_sha256,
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
        ],
    }


def verify_pdf_quote(
    *,
    path: str | Path,
    page_number: int,
    quote: str,
    expected_sha256: str | None = None,
) -> dict:
    """Extract the source PDF and verify a quote on the requested physical page.

    This is the preferred public entry point because the page text is obtained
    directly from the same PDF whose SHA-256 is checked before returning.
    """
    if isinstance(page_number, bool) or not isinstance(page_number, int) or page_number < 1:
        raise ValueError("page_number must be a positive integer")

    extraction = extract_pdf(path)
    if page_number > extraction["page_count"]:
        raise ValueError(
            f"page_number {page_number} is outside the PDF page range "
            f"1..{extraction['page_count']}"
        )

    page = extraction["pages"][page_number - 1]
    page_text = (
        page["text"]
        if page["extraction_status"] == "text_extracted"
        else None
    )
    expected = (
        extraction["source"]["sha256"]
        if expected_sha256 is None
        else expected_sha256
    )
    result = verify_page_quote(
        source_path=path,
        expected_sha256=expected,
        page_number=page_number,
        page_text=page_text,
        quote=quote,
    )
    return {
        **result,
        "page_extraction_status": page["extraction_status"],
        "page_text_sha256": page["text_sha256"],
        "parser": extraction["parser"],
        "source": extraction["source"],
    }
