"""CLI tests use only synthetic local PDFs."""
from __future__ import annotations

import csv
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from local_verify.cli import main


def _write_text_pdf(path: Path, text: str) -> None:
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    font_ref = writer._add_object(font)
    font_map = DictionaryObject({NameObject("/F1"): font_ref})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): font_map})
    stream = DecodedStreamObject()
    stream.set_data(f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("ascii"))
    page[NameObject("/Contents")] = writer._add_object(stream)
    with path.open("wb") as target:
        writer.write(target)


class LocalVerifyCLITests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)
        self.source = self.root / "cli-sample.pdf"
        _write_text_pdf(self.source, "AUDIT SAMPLE TOTAL 250 DOLLARS")

    def test_inspect_json_writes_source_and_page_provenance(self):
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(["inspect", str(self.source)])
        result = json.loads(output.getvalue())

        self.assertEqual(code, 0)
        self.assertEqual(result["schema_version"], 1)
        self.assertEqual(result["source"]["filename"], self.source.name)
        self.assertEqual(result["source"]["processing_basis"], "hashed_local_snapshot")
        self.assertEqual(result["page_count"], 1)
        self.assertEqual(result["pages"][0]["extraction_status"], "text_extracted")
        self.assertIsNotNone(result["pages"][0]["text_sha256"])

    def test_inspect_csv_contains_page_hash_and_status(self):
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(["inspect", str(self.source), "--format", "csv"])
        rows = list(csv.DictReader(io.StringIO(output.getvalue())))

        self.assertEqual(code, 0)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["schema_version"], "1")
        self.assertEqual(rows[0]["processing_basis"], "hashed_local_snapshot")
        self.assertEqual(rows[0]["page_number"], "1")
        self.assertEqual(rows[0]["extraction_status"], "text_extracted")
        self.assertTrue(rows[0]["source_sha256"])

    def test_verify_json_has_schema_evaluation_and_match_spans(self):
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(
                [
                    "verify",
                    str(self.source),
                    "--page",
                    "1",
                    "--quote",
                    "AUDIT SAMPLE TOTAL 250 DOLLARS",
                ]
            )
        result = json.loads(output.getvalue())

        self.assertEqual(code, 0)
        self.assertEqual(result["schema_version"], 1)
        self.assertEqual(result["verification_basis"], "pdf_snapshot_extracted_text")
        self.assertEqual(result["status"], "exact_match")
        self.assertEqual(result["quote_evaluation"], "performed")
        self.assertEqual(result["match_count"], 1)
        self.assertEqual(result["match_index_space"], "extracted_page_text")
        self.assertEqual(len(result["match_spans"]), 1)
        self.assertEqual(result["source"]["filename"], self.source.name)
        self.assertEqual(result["page_extraction_status"], "text_extracted")

    def test_verify_csv_contains_source_hash_evaluation_and_match_spans(self):
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(
                [
                    "verify",
                    str(self.source),
                    "--page",
                    "1",
                    "--quote",
                    "AUDIT SAMPLE TOTAL 250 DOLLARS",
                    "--format",
                    "csv",
                ]
            )
        rows = list(csv.DictReader(io.StringIO(output.getvalue())))

        self.assertEqual(code, 0)
        self.assertEqual(rows[0]["schema_version"], "1")
        self.assertEqual(rows[0]["verification_basis"], "pdf_snapshot_extracted_text")
        self.assertEqual(rows[0]["quote_status"], "exact_match")
        self.assertEqual(rows[0]["quote_evaluation"], "performed")
        self.assertEqual(json.loads(rows[0]["match_spans_json"]), [{"start": 0, "end": 30}])
        self.assertEqual(rows[0]["match_index_space"], "extracted_page_text")
        self.assertTrue(rows[0]["source_sha256"])

    def test_output_file_is_not_overwritten(self):
        destination = self.root / "existing.json"
        destination.write_text("keep this", encoding="utf-8")
        errors = io.StringIO()
        with redirect_stderr(errors):
            code = main(
                [
                    "inspect",
                    str(self.source),
                    "--output",
                    str(destination),
                ]
            )

        self.assertEqual(code, 2)
        self.assertEqual(destination.read_text(encoding="utf-8"), "keep this")
        self.assertIn("FileExistsError", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
