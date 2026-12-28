"""Local-first PDF evidence verification primitives."""

from .core import normalize_text, sha256_file, verify_page_quote
from .pdf import (
    EncryptedPDFError,
    PDFExtractionError,
    SourceChangedError,
    extract_pdf,
)

__all__ = [
    "EncryptedPDFError",
    "PDFExtractionError",
    "SourceChangedError",
    "extract_pdf",
    "normalize_text",
    "sha256_file",
    "verify_page_quote",
]
