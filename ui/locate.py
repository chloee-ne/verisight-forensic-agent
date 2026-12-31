"""Find where a quoted line sits on the original page, so a reviewer can see it.

Uses the PDF's own word positions (pdftotext -bbox) and falls back to OCR (tesseract)
for scans. No box is returned unless every figure in the quote is found in the marked
words: a box around a different number would be worse than no box.
"""

from __future__ import annotations

import base64
import csv
import html
import io
import re
import shutil
import subprocess
import tempfile
from difflib import SequenceMatcher
from pathlib import Path

_FIGURE = re.compile(r"\d+(?:[.,:/-]\d+)*")
_PAGE = re.compile(r'<page width="([\d.]+)" height="([\d.]+)">')
_WORD = re.compile(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>')
_MIN_SCORE = 0.85


def _run(argv: list[str]) -> str:
    if shutil.which(argv[0]) is None:
        return ""
    try:
        done = subprocess.run(argv, capture_output=True, timeout=60, check=True)
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.decode("utf-8", errors="replace")


def _pdf_words(source: Path, page: int) -> list:
    """(text, left, top, right, bottom) as fractions of the page."""
    out = _run(["pdftotext", "-enc", "UTF-8", "-f", str(page), "-l", str(page), "-bbox", str(source), "-"])
    size = _PAGE.search(out)
    if not size:
        return []
    w, h = float(size[1]), float(size[2])
    return [
        (html.unescape(t), float(a) / w, float(b) / h, float(c) / w, float(d) / h)
        for a, b, c, d, t in _WORD.findall(out)
    ]


def _ocr_words(image: Path) -> list:
    out = _run(["tesseract", str(image), "stdout", "tsv"])
    rows = list(csv.DictReader(io.StringIO(out), delimiter="\t", quoting=csv.QUOTE_NONE))
    if not rows:
        return []
    w, h = float(rows[0]["width"]), float(rows[0]["height"])  # first row is the page
    words = []
    for r in rows:
        if r["level"] != "5" or not (r.get("text") or "").strip():
            continue
        x, y, bw, bh = (float(r[k]) for k in ("left", "top", "width", "height"))
        words.append((r["text"], x / w, y / h, (x + bw) / w, (y + bh) / h))
    return words


def _key(text: str) -> str:
    return "".join(c for c in text.lower() if c.isalnum())


def _figures(text: str) -> set[str]:
    return {m.replace(",", "") for m in _FIGURE.findall(text)}


def match(quote: str, words: list) -> list:
    """The run of words that best matches the quote, or [] if none is close enough."""
    wanted, size = _key(quote), len(quote.split())
    if len(wanted) < 6:
        return []
    best, best_score = [], _MIN_SCORE
    for length in range(max(1, size - 3), size + 4):
        for start in range(len(words) - length + 1):
            run = words[start : start + length]
            score = SequenceMatcher(None, wanted, _key("".join(w[0] for w in run)), autojunk=False).ratio()
            if score > best_score and _figures(quote) <= _figures(" ".join(w[0] for w in run)):
                best, best_score = run, score
    return best


def line_boxes(run: list) -> list:
    """One box per printed line."""
    boxes: list = []
    for _, x1, y1, x2, y2 in run:
        last = boxes[-1] if boxes else None
        if last and last["y1"] < (y1 + y2) / 2 < last["y2"]:
            last.update(x1=min(last["x1"], x1), y1=min(last["y1"], y1),
                        x2=max(last["x2"], x2), y2=max(last["y2"], y2))
        else:
            boxes.append({"x1": x1, "y1": y1, "x2": x2, "y2": y2})
    return boxes


def locate(source: Path, page: int, quote: str) -> dict:
    """The page as a PNG data URL, the boxes to draw, and which reading found them."""
    with tempfile.TemporaryDirectory() as tmp:
        image = source
        if source.suffix.lower() == ".pdf":
            target = Path(tmp) / "page"
            _run(["pdftoppm", "-f", str(page), "-l", str(page), "-r", "300", "-png",
                  "-singlefile", str(source), str(target)])
            image = target.with_suffix(".png")
            if not image.is_file():
                raise RuntimeError("could not render the page: install Poppler (pdftoppm) and check the page number")
        found, method = [], None
        if source.suffix.lower() == ".pdf":
            found, method = match(quote, _pdf_words(source, page)), "PDF text layer"
        if not found:
            found, method = match(quote, _ocr_words(image)), "OCR of the page image"
        mime = "image/png" if image.suffix.lower() == ".png" else "image/jpeg"
        data = base64.b64encode(image.read_bytes()).decode("ascii")
    return {
        "image": f"data:{mime};base64,{data}",
        "boxes": line_boxes(found),
        "method": method if found else None,
    }
