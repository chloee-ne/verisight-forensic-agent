#!/usr/bin/env python3
from __future__ import annotations

import argparse
import logging
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT: Path = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agent_kit.settings import case_dir  # noqa: E402

logger: logging.Logger = logging.getLogger(__name__)


_PDF_PAGE = re.compile(rb"/Type\s*/Page(?![a-zA-Z])")


def _pdf_page_total(pdf: Path) -> int | None:
    """Read the PDF page tree with Poppler when available, then use a byte-level fallback."""
    pdfinfo = shutil.which("pdfinfo")
    if pdfinfo:
        try:
            result = subprocess.run(
                [pdfinfo, str(pdf)],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            if result.returncode == 0:
                for line in result.stdout.splitlines():
                    match = re.match(r"^Pages:\s*(\d+)\s*$", line)
                    if match:
                        total = int(match.group(1))
                        if total > 0:
                            return total
        except (OSError, subprocess.TimeoutExpired, ValueError):
            pass

    try:
        total = len(_PDF_PAGE.findall(pdf.read_bytes()))
    except OSError:
        return None
    return total if total > 0 else None


def render_missing_pages(inbox: Path) -> None:
    """Ensure complete page renders for PDF signature checks and provider fallback.

    Existing render files are reused only when their page numbers exactly cover the
    PDF's known page count. Partial or uncertain render sets are replaced by a full
    render. Needs pdftoppm (Poppler); if it is unavailable, the caller must fail closed
    when a requested page image is missing.
    """
    pdftoppm = shutil.which("pdftoppm")
    if pdftoppm is None:
        return

    pages = inbox / "pages"
    pages.mkdir(exist_ok=True)
    for pdf in sorted(inbox.glob("*.pdf")):
        existing = {
            int(match.group(1))
            for image in pages.glob(f"{pdf.stem}-p*.png")
            if (match := re.search(r"-p(\d+)\.png$", image.name))
        }
        expected_count = _pdf_page_total(pdf)
        if (
            expected_count is not None
            and existing == set(range(1, expected_count + 1))
        ):
            continue

        prefix = pages / f".render-{pdf.stem}"
        for stale in pages.glob(f".render-{pdf.stem}-*.png"):
            stale.unlink()

        try:
            result = subprocess.run(
                [pdftoppm, "-r", "100", "-gray", "-png", str(pdf), str(prefix)],
                capture_output=True,
                timeout=120,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            logger.warning("could not render pages for %s: %s", pdf.name, error)
            continue

        if result.returncode:
            logger.warning("could not render pages for %s", pdf.name)
            continue

        rendered = sorted(pages.glob(f".render-{pdf.stem}-*.png"))
        rendered_numbers = set()
        for image in rendered:
            match = re.search(r"-(\d+)\.png$", image.name)
            if not match:
                continue
            page_number = int(match.group(1))
            destination = pages / f"{pdf.stem}-p{page_number}.png"
            os.replace(image, destination)
            rendered_numbers.add(page_number)

        if expected_count is not None and rendered_numbers != set(
            range(1, expected_count + 1)
        ):
            logger.warning(
                "rendered page set for %s is incomplete: expected 1..%d, got %s",
                pdf.name,
                expected_count,
                sorted(rendered_numbers),
            )


def reset(*, root: Path = ROOT, clear_runs: bool) -> int:
    initial = case_dir(root) / "documents"
    if not initial.is_dir():
        raise RuntimeError(f"no documents/ folder in the case: {initial.parent}")
    workspace = root / "workspace"
    inbox = workspace / "inbox"
    runs = workspace / "runs"

    if inbox.exists():
        shutil.rmtree(inbox)
    shutil.copytree(initial, inbox)
    render_missing_pages(inbox)
    if clear_runs:
        for directory in (runs, workspace / "case_records"):
            if directory.exists():
                shutil.rmtree(directory)
    runs.mkdir(parents=True, exist_ok=True)
    count = sum(1 for path in inbox.iterdir() if path.is_file())
    logger.info("Seeded %d initial documents", count)
    return count


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--clear-runs",
        action="store_true",
        help="also remove prior append-only run directories",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    reset(clear_runs=args.clear_runs)


if __name__ == "__main__":
    main()
