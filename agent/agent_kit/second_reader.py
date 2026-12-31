"""A second, model-independent reading of a page, so the model cannot grade itself.

Quotes are first checked against the model's transcript. This module checks the same
quote against the PDF text layer (pdftotext) and, if needed, OCR (tesseract) on a
300 dpi render of the PDF page (falling back to the cached page image if needed).

Limits: figures are compared as a set for the whole page, so two amounts swapped
between rows are not caught. OCR can misread too.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import document_text

_FIGURE = re.compile(r"\d+(?:[.,:/-]\d+)*")
_OCR_DPI = "300"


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


def _ocr(root: Path, document: dict, document_id: str, page: int) -> str:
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
                    return _run(["tesseract", str(rendered), "stdout"])
    try:
        image = document_text.page_image(root, document_id, page)
    except document_text.DocumentError:
        return ""
    return _run(["tesseract", str(image), "stdout"])


def _figures(text: str) -> set[str]:
    return {m.replace(",", "") for m in _FIGURE.findall(document_text.normalize(text))}


def compare(quote: str, text: str) -> str:
    """confirmed | figures_confirmed | mismatch | unconfirmed | unavailable."""
    if not text.strip():
        return "unavailable"
    if document_text.quote_on_page(quote, text):
        return "confirmed"
    wanted = _figures(quote)
    if not wanted:
        return "unconfirmed"
    return "figures_confirmed" if wanted <= _figures(text) else "mismatch"


def check(root: Path, document: dict, document_id: str, page: int, quote: str) -> str:
    text = _text_layer(root, document, page)
    result = compare(quote, text)
    if result == "confirmed":
        return result
    # Scans, and PDFs that mix typed text with images, also need OCR.
    return compare(quote, text + "\n" + _ocr(root, document, document_id, page))
