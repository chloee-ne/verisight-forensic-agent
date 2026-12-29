"""Command-line interface for the local PDF verification MVP."""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from pathlib import Path
from typing import Sequence

from .pdf import PDFExtractionError, extract_pdf, verify_pdf_quote


def _json_text(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def _inspect_csv(value: dict) -> str:
    columns = [
        "schema_version",
        "source_filename",
        "source_size_bytes",
        "source_sha256",
        "processing_basis",
        "page_count",
        "parser_name",
        "parser_version",
        "page_number",
        "extraction_status",
        "character_count",
        "page_text_sha256",
        "warnings_json",
        "limitations_json",
        "page_text",
    ]
    warning_map: dict[int, list[dict]] = {}
    for warning in value["warnings"]:
        page = warning.get("page")
        if isinstance(page, int):
            warning_map.setdefault(page, []).append(warning)

    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=columns)
    writer.writeheader()
    for page in value["pages"]:
        writer.writerow(
            {
                "schema_version": value["schema_version"],
                "source_filename": value["source"]["filename"],
                "source_size_bytes": value["source"]["size_bytes"],
                "source_sha256": value["source"]["sha256"],
                "processing_basis": value["source"]["processing_basis"],
                "page_count": value["page_count"],
                "parser_name": value["parser"]["name"],
                "parser_version": value["parser"]["version"],
                "page_number": page["page_number"],
                "extraction_status": page["extraction_status"],
                "character_count": page["character_count"],
                "page_text_sha256": page["text_sha256"] or "",
                "warnings_json": json.dumps(
                    warning_map.get(page["page_number"], []),
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
                "limitations_json": json.dumps(
                    value["limitations"],
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
                "page_text": page["text"],
            }
        )
    return buffer.getvalue()


def _verify_csv(value: dict) -> str:
    columns = [
        "schema_version",
        "verification_basis",
        "source_filename",
        "source_size_bytes",
        "source_sha256",
        "page_number",
        "quote_status",
        "quote_evaluation",
        "match_count",
        "match_spans_json",
        "match_index_space",
        "page_extraction_status",
        "page_text_sha256",
        "expected_source_sha256",
        "parser_name",
        "parser_version",
    ]
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=columns)
    writer.writeheader()
    writer.writerow(
        {
            "schema_version": value["schema_version"],
            "verification_basis": value["verification_basis"],
            "source_filename": value["source"]["filename"],
            "source_size_bytes": value["source"]["size_bytes"],
            "source_sha256": value["source_sha256"],
            "page_number": value["page"],
            "quote_status": value["status"],
            "quote_evaluation": value["quote_evaluation"],
            "match_count": "" if value["match_count"] is None else value["match_count"],
            "match_spans_json": json.dumps(
                value["match_spans"], ensure_ascii=False, separators=(",", ":")
            ),
            "match_index_space": value["match_index_space"] or "",
            "page_extraction_status": value["page_extraction_status"],
            "page_text_sha256": value["page_text_sha256"] or "",
            "expected_source_sha256": value["expected_source_sha256"],
            "parser_name": value["parser"]["name"],
            "parser_version": value["parser"]["version"],
        }
    )
    return buffer.getvalue()


def _emit(payload: str, output_path: str | None) -> None:
    if output_path is None:
        sys.stdout.write(payload)
        return
    destination = Path(output_path)
    # Exclusive creation prevents an export from silently overwriting another file.
    with destination.open("x", encoding="utf-8", newline="") as stream:
        stream.write(payload)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="local-verify",
        description="Verify quoted text against a local PDF's extracted page text.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    inspect = commands.add_parser(
        "inspect",
        help="extract native page text and export its provenance manifest",
    )
    inspect.add_argument("pdf", help="path to a local PDF file")
    inspect.add_argument("--format", choices=("json", "csv"), default="json")
    inspect.add_argument("--output", help="write to a new file; existing files are not overwritten")

    verify = commands.add_parser(
        "verify",
        help="verify a quote on one physical PDF page",
    )
    verify.add_argument("pdf", help="path to a local PDF file")
    verify.add_argument("--page", type=int, required=True, help="physical page number, starting at 1")
    verify.add_argument("--quote", required=True, help="exact quote to locate on that page")
    verify.add_argument(
        "--expected-sha256",
        help="optional previously recorded source SHA-256; mismatch returns source_changed",
    )
    verify.add_argument("--format", choices=("json", "csv"), default="json")
    verify.add_argument("--output", help="write to a new file; existing files are not overwritten")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "inspect":
            result = extract_pdf(args.pdf)
            payload = _json_text(result) if args.format == "json" else _inspect_csv(result)
        else:
            result = verify_pdf_quote(
                path=args.pdf,
                page_number=args.page,
                quote=args.quote,
                expected_sha256=args.expected_sha256,
            )
            payload = _json_text(result) if args.format == "json" else _verify_csv(result)
        _emit(payload, args.output)
        return 0
    except (PDFExtractionError, OSError, ValueError, TypeError) as error:
        print(f"local-verify: {type(error).__name__}: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
