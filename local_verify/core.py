"""Deterministic primitives for local PDF evidence verification."""
from __future__ import annotations

import hashlib
import re
import unicodedata
from pathlib import Path
from typing import Literal

VerificationStatus = Literal[
    "exact_match",
    "normalized_match",
    "not_found",
    "page_not_readable",
    "source_changed",
]

_SPACE = re.compile(r"\s+")
_TRANSLATION = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2013": "-",
        "\u2014": "-",
        "\u00a0": " ",
    }
)


def sha256_file(path: str | Path) -> str:
    """Return the SHA-256 digest of a file, reading it in bounded chunks."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def normalize_text(value: str) -> str:
    """Normalize Unicode compatibility, quotes/dashes, case, and whitespace."""
    if not isinstance(value, str):
        raise TypeError("text must be a string")
    value = unicodedata.normalize("NFKC", value).translate(_TRANSLATION)
    return _SPACE.sub(" ", value).strip().casefold()


def _find_spans(text: str, needle: str) -> list[dict[str, int]]:
    """Return non-overlapping [start, end) spans in the supplied text."""
    spans: list[dict[str, int]] = []
    start = 0
    while True:
        found = text.find(needle, start)
        if found < 0:
            return spans
        end = found + len(needle)
        spans.append({"start": found, "end": end})
        start = end


def _verify_page_quote_with_digest(
    *,
    actual_sha256: str,
    expected_sha256: str,
    page_number: int,
    page_text: str | None,
    page_text_origin: str,
    quote: str,
) -> dict:
    """Evaluate a quote and label offsets by the origin of the supplied page text."""
    if not re.fullmatch(r"[0-9a-f]{64}", actual_sha256):
        raise ValueError("actual_sha256 must be a lowercase SHA-256 hex digest")
    if not isinstance(expected_sha256, str) or not re.fullmatch(
        r"[0-9a-f]{64}", expected_sha256
    ):
        raise ValueError("expected_sha256 must be a lowercase SHA-256 hex digest")
    if isinstance(page_number, bool) or not isinstance(page_number, int) or page_number < 1:
        raise ValueError("page_number must be a positive integer")
    if not isinstance(quote, str) or not quote.strip():
        raise ValueError("quote must be a non-empty string")

    exact_match_index_space = {
        "caller_supplied_page_text": "supplied_page_text",
        "pdf_snapshot_extracted_text": "extracted_page_text",
    }.get(page_text_origin)
    if exact_match_index_space is None:
        raise ValueError("unsupported page_text_origin")
    normalized_match_index_space = f"normalized_{exact_match_index_space}"

    base = {
        "page": page_number,
        "source_sha256": actual_sha256,
        "expected_source_sha256": expected_sha256,
    }
    if actual_sha256 != expected_sha256:
        return {
            **base,
            "status": "source_changed",
            "quote_evaluation": "not_evaluated",
            "match_count": None,
            "match_spans": None,
            "match_index_space": None,
        }
    if page_text is None or not isinstance(page_text, str) or not page_text.strip():
        return {
            **base,
            "status": "page_not_readable",
            "quote_evaluation": "not_evaluated",
            "match_count": None,
            "match_spans": None,
            "match_index_space": None,
        }

    exact_spans = _find_spans(page_text, quote)
    if exact_spans:
        return {
            **base,
            "status": "exact_match",
            "quote_evaluation": "performed",
            "match_count": len(exact_spans),
            "match_spans": exact_spans,
            "match_index_space": exact_match_index_space,
        }

    normalized_page = normalize_text(page_text)
    normalized_quote = normalize_text(quote)
    if not normalized_quote:
        raise ValueError("quote must contain non-whitespace text")
    normalized_spans = _find_spans(normalized_page, normalized_quote)
    if normalized_spans:
        return {
            **base,
            "status": "normalized_match",
            "quote_evaluation": "performed",
            "match_count": len(normalized_spans),
            "match_spans": normalized_spans,
            "match_index_space": normalized_match_index_space,
        }
    return {
        **base,
        "status": "not_found",
        "quote_evaluation": "performed",
        "match_count": 0,
        "match_spans": [],
        "match_index_space": normalized_match_index_space,
    }


def verify_supplied_page_text_quote(
    *,
    source_path: str | Path,
    expected_sha256: str,
    page_number: int,
    supplied_page_text: str | None,
    quote: str,
) -> dict:
    """Evaluate a quote in caller-supplied text while checking the source-file hash.

    This function does not extract text from the PDF or prove that the supplied text
    came from that PDF. Use verify_pdf_quote() for PDF-snapshot extraction and
    verification in one operation.
    """
    if isinstance(page_number, bool) or not isinstance(page_number, int) or page_number < 1:
        raise ValueError("page_number must be a positive integer")
    actual_sha256 = sha256_file(source_path)
    result = _verify_page_quote_with_digest(
        actual_sha256=actual_sha256,
        expected_sha256=expected_sha256,
        page_number=page_number,
        page_text=supplied_page_text,
        page_text_origin="caller_supplied_page_text",
        quote=quote,
    )
    return {**result, "verification_basis": "caller_supplied_page_text"}
