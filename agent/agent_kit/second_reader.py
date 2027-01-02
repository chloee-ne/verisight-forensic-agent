"""A second, model-independent reading of a page, so the model cannot grade itself.

Quotes are first checked against the model's transcript. This module checks the same
quote against the PDF text layer (pdftotext -layout) and, if needed, OCR (tesseract)
on a 300 dpi render of the PDF page (falling back to the cached page image if needed).

Layout-Aware Entity-Amount Proximity Verification:
  In addition to whole-page figure checks, this reader normalizes broken PDF glyph
  underscores/spacing and verifies that claimed label/entity tokens and numeric
  figures co-occur on the same layout line (or ±1 adjacent line / TSV bounding-box
  row). If a model swaps two amounts between rows on the same invoice or table page,
  the check returns 'row_swap_mismatch' so the caller rejects the fact and triggers
  a cropped-region re-read.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from . import document_text

_FIGURE = re.compile(r"\d+(?:[.,:/-]\d+)*")
_LABEL_TOKEN = re.compile(r"[a-z]{3,}")
_OCR_DPI = "300"

_STOPWORDS = frozenset({
    "the", "and", "for", "was", "were", "are", "with", "from", "that", "this",
    "have", "has", "had", "not", "but", "per", "usd", "total", "amount", "date",
    "page", "line", "item", "inv", "invoice", "fee", "fees", "due", "paid",
})


def _run(argv: list[str]) -> str:
    if shutil.which(argv[0]) is None:
        return ""
    try:
        done = subprocess.run(argv, capture_output=True, timeout=60, check=True)
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.decode("utf-8", errors="replace")


def _text_layer(root: Path, document: dict, page: int) -> str:
    if document["modality"] != "pdf":
        return ""
    source = root / "workspace/inbox" / document["file"]
    return _run(["pdftotext", "-enc", "UTF-8", "-f", str(page), "-l", str(page), "-layout", str(source), "-"])


def _ocr(root: Path, document: dict, document_id: str, page: int, *, tsv: bool = False) -> str:
    extra = ["tsv"] if tsv else []
    if document["modality"] == "pdf":
        source = root / "workspace/inbox" / document["file"]
        if source.is_file() and shutil.which("pdftoppm") is not None:
            with tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / "page"
                _run([
                    "pdftoppm",
                    "-f", str(page),
                    "-l", str(page),
                    "-r", _OCR_DPI,
                    "-png",
                    "-singlefile",
                    str(source),
                    str(target),
                ])
                rendered = target.with_suffix(".png")
                if rendered.is_file():
                    return _run(["tesseract", str(rendered), "stdout", *extra])
    try:
        image = document_text.page_image(root, document_id, page)
    except document_text.DocumentError:
        return ""
    return _run(["tesseract", str(image), "stdout", *extra])


def normalize_field_text(text: str) -> str:
    """Normalize broken PDF glyph underscores, hyphens, and stray spacing."""
    cleaned = document_text.normalize(text).lower()
    cleaned = re.sub(r"[_\u2010-\u2015]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def _label_tokens(text: str) -> set[str]:
    norm = normalize_field_text(text)
    return {tok for tok in _LABEL_TOKEN.findall(norm) if tok not in _STOPWORDS}


def _figures(text: str) -> set[str]:
    return {m.replace(",", "") for m in _FIGURE.findall(document_text.normalize(text))}


def parse_tsv_rows(tsv_text: str, *, y_tolerance_px: int = 18) -> list[str]:
    """Group Tesseract TSV words into visual layout rows by bounding-box vertical proximity."""
    words: list[tuple[int, int, str]] = []
    for line in tsv_text.splitlines()[1:]:
        cols = line.split("\t")
        if len(cols) < 12:
            continue
        word = cols[11].strip()
        if not word:
            continue
        try:
            left = int(cols[6])
            top = int(cols[7])
        except ValueError:
            continue
        words.append((top, left, word))
    if not words:
        return []
    words.sort(key=lambda item: (item[0], item[1]))
    rows: list[list[tuple[int, int, str]]] = []
    for top, left, word in words:
        if rows and abs(top - rows[-1][0][0]) <= y_tolerance_px:
            rows[-1].append((top, left, word))
        else:
            rows.append([(top, left, word)])
    return [
        " ".join(w for _, _, w in sorted(row, key=lambda item: item[1]))
        for row in rows
    ]


def _has_row_swap(quote: str, text: str, *, line_window: int = 0) -> bool:
    """Detect when a quote pairs a label from one layout row with a figure from another row."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if len(lines) < 2:
        return False
    labels = _label_tokens(quote)
    wanted_figs = _figures(quote)
    if not labels or not wanted_figs:
        return False

    overlaps: list[tuple[int, int]] = []
    figure_lines: list[int] = []
    for idx, line in enumerate(lines):
        line_tokens = _label_tokens(line)
        line_figs = _figures(line)
        overlap = len(labels & line_tokens)
        if overlap:
            overlaps.append((idx, overlap))
        if wanted_figs <= line_figs or (wanted_figs & line_figs):
            figure_lines.append(idx)

    max_overlap = max((ov for _, ov in overlaps), default=0)
    label_lines = [idx for idx, ov in overlaps if ov == max_overlap]

    if not label_lines or not figure_lines:
        return False

    # Check if any label line has all wanted figures within ±line_window
    for li in label_lines:
        window_text = "\n".join(
            lines[max(0, li - line_window) : min(len(lines), li + line_window + 1)]
        )
        if wanted_figs <= _figures(window_text):
            return False

    # Label exists on line(s) that already carry a DIFFERENT figure -> swapped-row hallucination
    for li in label_lines:
        other_figs = _figures(lines[li])
        if other_figs and not (wanted_figs <= other_figs):
            return True
    return False


def compare_with_layout(quote: str, text: str) -> dict[str, Any]:
    """Return structured layout-aware verification verdict and diagnostic details."""
    status = compare(quote, text)
    return {
        "status": status,
        "quote_figures": sorted(_figures(quote)),
        "quote_labels": sorted(_label_tokens(quote)),
        "row_swap_detected": status == "row_swap_mismatch",
    }


def compare(quote: str, text: str) -> str:
    """confirmed | figures_confirmed | row_swap_mismatch | mismatch | unconfirmed | unavailable."""
    if not text.strip():
        return "unavailable"
    if document_text.quote_on_page(quote, text):
        return "confirmed"
    wanted = _figures(quote)
    if not wanted:
        return "unconfirmed"
    if not (wanted <= _figures(text)):
        return "mismatch"
    if _has_row_swap(quote, text, line_window=0):
        return "row_swap_mismatch"
    return "figures_confirmed"


def check(root: Path, document: dict, document_id: str, page: int, quote: str) -> str:
    text = _text_layer(root, document, page)
    result = compare(quote, text)
    if result in ("confirmed", "row_swap_mismatch"):
        return result
    # Scans, and PDFs that mix typed text with images, also need OCR.
    ocr_text = _ocr(root, document, document_id, page)
    combined = (text + "\n" + ocr_text).strip()
    result = compare(quote, combined)
    if result == "figures_confirmed" and not text.strip():
        tsv_text = _ocr(root, document, document_id, page, tsv=True)
        tsv_rows = parse_tsv_rows(tsv_text)
        if tsv_rows and _has_row_swap(quote, "\n".join(tsv_rows), line_window=0):
            return "row_swap_mismatch"
    return result
