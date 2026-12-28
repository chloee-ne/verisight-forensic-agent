"""Dependency-free primitives for local PDF evidence verification.

This module deliberately does not parse PDFs. A parser adapter will be selected
and implemented separately after a dependency/security/maintenance review.
"""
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
    "ambiguous",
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
    """Normalize only Unicode compatibility, quote/dash variants, case and whitespace."""
    if not isinstance(value, str):
        raise TypeError("text must be a string")
    value = unicodedata.normalize("NFKC", value).translate(_TRANSLATION)
    return _SPACE.sub(" ", value).strip().casefold()


def verify_page_quote(
    *,
    source_path: str | Path,
    expected_sha256: str,
    page_number: int,
    page_text: str | None,
    quote: str,
) -> dict:
    """Verify a claimed quote against text extracted from one identified source page.

    A match proves only string occurrence in the supplied page text. It does not
    establish PDF authenticity, extraction accuracy, semantic support, or truth.
    """
    if isinstance(page_number, bool) or not isinstance(page_number, int) or page_number < 1:
        raise ValueError("page_number must be a positive integer")
    if not isinstance(expected_sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise ValueError("expected_sha256 must be a lowercase SHA-256 hex digest")
    if not isinstance(quote, str) or not quote.strip():
        raise ValueError("quote must be a non-empty string")

    actual_sha256 = sha256_file(source_path)
    base = {
        "page": page_number,
        "source_sha256": actual_sha256,
        "expected_source_sha256": expected_sha256,
        "match_count": 0,
    }
    if actual_sha256 != expected_sha256:
        return {**base, "status": "source_changed"}
    if page_text is None or not isinstance(page_text, str) or not page_text.strip():
        return {**base, "status": "page_not_readable"}

    exact_count = page_text.count(quote)
    if exact_count:
        return {**base, "status": "exact_match", "match_count": exact_count}

    normalized_page = normalize_text(page_text)
    normalized_quote = normalize_text(quote)
    if not normalized_quote:
        raise ValueError("quote must contain non-whitespace text")
    normalized_count = normalized_page.count(normalized_quote)
    if normalized_count:
        return {
            **base,
            "status": "normalized_match",
            "match_count": normalized_count,
        }
    return {**base, "status": "not_found"}
