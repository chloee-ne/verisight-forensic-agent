#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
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


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _pdfinfo_page_total(pdf: Path) -> int | None:
    """Read an authoritative page count from Poppler, when available."""
    pdfinfo = shutil.which("pdfinfo")
    if not pdfinfo:
        return None
    try:
        result = subprocess.run(
            [pdfinfo, str(pdf)],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if result.returncode != 0:
            return None
        for line in result.stdout.splitlines():
            match = re.match(r"^Pages:\s*(\d+)\s*$", line)
            if match:
                total = int(match.group(1))
                return total if total > 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    return None


def _render_manifest_is_current(pdf: Path, pages_dir: Path) -> bool:
    """Verify that a render manifest matches the current PDF and all rendered images."""
    manifest_path = pages_dir / f"{pdf.stem}.render.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if (
            not isinstance(manifest, dict)
            or manifest.get("schema_version") != 1
            or manifest.get("complete") is not True
            or manifest.get("document_id") != pdf.stem
            or manifest.get("document_sha256") != _sha256_file(pdf)
            or not isinstance(manifest.get("pages"), list)
            or manifest.get("page_count") != len(manifest["pages"])
        ):
            return False
        entries = manifest.get("pages")
        if not isinstance(entries, list) or not entries:
            return False
        if [entry.get("page") for entry in entries if isinstance(entry, dict)] != list(
            range(1, len(entries) + 1)
        ):
            return False
        for entry in entries:
            filename = entry.get("filename")
            if filename != f"{pdf.stem}-p{entry['page']}.png":
                return False
            image = pages_dir / filename
            if not image.is_file() or _sha256_file(image) != entry.get("sha256"):
                return False
        return True
    except (OSError, json.JSONDecodeError, TypeError, KeyError):
        return False


def render_missing_pages(inbox: Path) -> None:
    """Create a verified, complete page-image set for PDFs where Poppler is available.

    A successful, contiguous full render is recorded in a manifest bound to the
    PDF SHA-256 and each page-image SHA-256. Existing partial or unverified images
    are never treated as a complete render.
    """
    pdftoppm = shutil.which("pdftoppm")
    if pdftoppm is None:
        logger.warning("pdftoppm is unavailable; PDF image fallback/signature screening may be unavailable")
        return

    pages_dir = inbox / "pages"
    pages_dir.mkdir(exist_ok=True)
    for pdf in sorted(inbox.glob("*.pdf")):
        if _render_manifest_is_current(pdf, pages_dir):
            continue

        expected_count = _pdfinfo_page_total(pdf)
        prefix = pages_dir / f".render-{pdf.stem}"
        for stale in pages_dir.glob(f".render-{pdf.stem}-*.png"):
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
            for stale in pages_dir.glob(f".render-{pdf.stem}-*.png"):
                stale.unlink()
            continue

        generated = {}
        for image in pages_dir.glob(f".render-{pdf.stem}-*.png"):
            match = re.search(r"-(\d+)\.png$", image.name)
            if match:
                generated[int(match.group(1))] = image

        rendered_numbers = sorted(generated)
        if not rendered_numbers or rendered_numbers != list(
            range(1, len(rendered_numbers) + 1)
        ):
            logger.warning(
                "rendered page set for %s is empty or non-contiguous: %s",
                pdf.name,
                rendered_numbers,
            )
            for stale in pages_dir.glob(f".render-{pdf.stem}-*.png"):
                stale.unlink()
            continue
        if expected_count is not None and rendered_numbers != list(
            range(1, expected_count + 1)
        ):
            logger.warning(
                "rendered page set for %s is incomplete: expected 1..%d, got %s",
                pdf.name,
                expected_count,
                rendered_numbers,
            )
            for stale in pages_dir.glob(f".render-{pdf.stem}-*.png"):
                stale.unlink()
            continue

        # Replace the old page set only after the new complete render was validated.
        for old_image in pages_dir.glob(f"{pdf.stem}-p*.png"):
            old_image.unlink()
        entries = []
        for page_number in rendered_numbers:
            destination = pages_dir / f"{pdf.stem}-p{page_number}.png"
            os.replace(generated[page_number], destination)
            entries.append({
                "page": page_number,
                "filename": destination.name,
                "sha256": _sha256_file(destination),
            })

        manifest = {
            "schema_version": 1,
            "complete": True,
            "source": "pdftoppm",
            "document_id": pdf.stem,
            "document_sha256": _sha256_file(pdf),
            "page_count": len(entries),
            "pages": entries,
        }
        manifest_path = pages_dir / f"{pdf.stem}.render.json"
        temporary = manifest_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        os.replace(temporary, manifest_path)
        logger.info("Rendered and verified %d pages for %s", len(entries), pdf.name)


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
