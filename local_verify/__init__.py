"""Local-first PDF evidence verification primitives."""

from .core import normalize_text, sha256_file, verify_supplied_page_text_quote
from .pdf import (
    EncryptedPDFError,
    PDFExtractionError,
    PDFResourceLimitError,
    SourceChangedError,
    extract_pdf,
    verify_pdf_quote,
    verify_pdf_quotes,
)

__all__ = [
    "EncryptedPDFError",
    "PDFExtractionError",
    "PDFResourceLimitError",
    "SourceChangedError",
    "extract_pdf",
    "normalize_text",
    "sha256_file",
    "verify_supplied_page_text_quote",
    "verify_pdf_quote",
    "verify_pdf_quotes",
]
