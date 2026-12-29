"""Synthetic tests for batch PDF quote verification."""
from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pypdf import PdfWriter
from pypdf.generic import (
    DecodedStreamObject,
    DictionaryObject,
    NameObject,
)

from local_verify.pdf import (
    PDFExtractionError,
    extract_pdf,
    verify_pdf_quotes,
)


def _add_text_page(writer: PdfWriter, text: str | None) -> None:
    page = writer.add_blank_page(width=612, height=792)
    if text is None:
        return

    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    font_ref = writer._add_object(font)
    resources = DictionaryObject(
        {
            NameObject("/Font"): DictionaryObject(
                {NameObject("/F1"): font_ref}
            )
        }
    )
    page[NameObject("/Resources")] = resources

    content = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("ascii")
    stream = DecodedStreamObject()
    stream.set_data(content)
    page[NameObject("/Contents")] = writer._add_object(stream)


def _write_pdf(path: Path, page_texts: list[str | None]) -> None:
    writer = PdfWriter()
    for text in page_texts:
        _add_text_page(writer, text)

    with path.open("wb") as stream:
        writer.write(stream)


class LocalPDFBatchVerificationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)
        self.source = self.root / "batch-test.pdf"

    def test_batch_extracts_once_and_uses_one_source_hash(self):
        _write_pdf(
            self.source,
            ["Invoice total 125", "Payment received 125"],
        )

        with patch(
            "local_verify.pdf.extract_pdf",
            wraps=extract_pdf,
        ) as mocked_extract:
            result = verify_pdf_quotes(
                path=self.source,
                candidates=[
                    {
                        "candidate_id": "claim-1",
                        "page_number": 1,
                        "quote": "Invoice total 125",
                    },
                    {
                        "candidate_id": "claim-2",
                        "page_number": 2,
                        "quote": "Payment received 125",
                    },
                ],
            )

        self.assertEqual(mocked_extract.call_count, 1)
        self.assertEqual(result["candidate_count"], 2)
        self.assertEqual(
            [item["status"] for item in result["results"]],
            ["exact_match", "exact_match"],
        )

        expected_hash = hashlib.sha256(self.source.read_bytes()).hexdigest()
        self.assertEqual(result["source"]["sha256"], expected_hash)
        self.assertTrue(
            all(
                item["source_sha256"] == expected_hash
                for item in result["results"]
            )
        )

    def test_normalized_match_is_reported(self):
        _write_pdf(self.source, ["Payment DUE 125"])

        result = verify_pdf_quotes(
            path=self.source,
            candidates=[
                {
                    "candidate_id": "normalized-1",
                    "page_number": 1,
                    "quote": "payment due 125",
                }
            ],
        )

        self.assertEqual(result["results"][0]["status"], "normalized_match")

    def test_fabricated_quote_and_wrong_page_are_not_found(self):
        _write_pdf(
            self.source,
            ["FIRST PAGE: Invoice total 125", "SECOND PAGE: Payment received"],
        )

        result = verify_pdf_quotes(
            path=self.source,
            candidates=[
                {
                    "candidate_id": "fabricated",
                    "page_number": 1,
                    "quote": "The invoice was approved by the court",
                },
                {
                    "candidate_id": "wrong-page",
                    "page_number": 2,
                    "quote": "Invoice total 125",
                },
            ],
        )

        self.assertEqual(
            [item["status"] for item in result["results"]],
            ["not_found", "not_found"],
        )

    def test_page_without_native_text_is_not_evaluated(self):
        _write_pdf(self.source, [None])

        result = verify_pdf_quotes(
            path=self.source,
            candidates=[
                {
                    "candidate_id": "scan-page",
                    "page_number": 1,
                    "quote": "Any proposed text",
                }
            ],
        )

        item = result["results"][0]
        self.assertEqual(item["status"], "page_not_readable")
        self.assertEqual(item["quote_evaluation"], "not_evaluated")
        self.assertEqual(item["page_extraction_status"], "no_native_text")

    def test_expected_hash_mismatch_marks_all_candidates_source_changed(self):
        _write_pdf(self.source, ["Invoice total 125"])

        result = verify_pdf_quotes(
            path=self.source,
            expected_sha256="0" * 64,
            candidates=[
                {
                    "candidate_id": "claim-1",
                    "page_number": 1,
                    "quote": "Invoice total 125",
                },
                {
                    "candidate_id": "claim-2",
                    "page_number": 1,
                    "quote": "Another quotation",
                },
            ],
        )

        self.assertEqual(
            [item["status"] for item in result["results"]],
            ["source_changed", "source_changed"],
        )
        self.assertTrue(
            all(
                item["quote_evaluation"] == "not_evaluated"
                for item in result["results"]
            )
        )

    def test_out_of_range_page_is_rejected(self):
        _write_pdf(self.source, ["Only page"])

        with self.assertRaisesRegex(ValueError, "outside the PDF page range"):
            verify_pdf_quotes(
                path=self.source,
                candidates=[
                    {
                        "candidate_id": "bad-page",
                        "page_number": 2,
                        "quote": "Only page",
                    }
                ],
            )

    def test_empty_batch_is_rejected_before_pdf_extraction(self):
        with patch("local_verify.pdf.extract_pdf") as mocked_extract:
            with self.assertRaisesRegex(ValueError, "at least one"):
                verify_pdf_quotes(path=self.source, candidates=[])

        mocked_extract.assert_not_called()

    def test_more_than_100_candidates_is_rejected_before_extraction(self):
        candidates = [
            {
                "candidate_id": f"claim-{index}",
                "page_number": 1,
                "quote": "A proposed quotation",
            }
            for index in range(101)
        ]

        with patch("local_verify.pdf.extract_pdf") as mocked_extract:
            with self.assertRaisesRegex(ValueError, "limit of 100"):
                verify_pdf_quotes(path=self.source, candidates=candidates)

        mocked_extract.assert_not_called()

    def test_invalid_candidate_schema_is_rejected_before_extraction(self):
        invalid_candidates = [
            {
                "candidate_id": "bad",
                "page_number": 1,
                "quote": "A quotation",
                "unexpected": "field",
            }
        ]

        with patch("local_verify.pdf.extract_pdf") as mocked_extract:
            with self.assertRaisesRegex(ValueError, "exactly"):
                verify_pdf_quotes(
                    path=self.source,
                    candidates=invalid_candidates,
                )

        mocked_extract.assert_not_called()

    def test_duplicate_candidate_ids_are_rejected_before_extraction(self):
        candidate = {
            "candidate_id": "duplicate",
            "page_number": 1,
            "quote": "A quotation",
        }

        with patch("local_verify.pdf.extract_pdf") as mocked_extract:
            with self.assertRaisesRegex(ValueError, "duplicate"):
                verify_pdf_quotes(
                    path=self.source,
                    candidates=[candidate, candidate.copy()],
                )

        mocked_extract.assert_not_called()

    def test_invalid_expected_hash_is_rejected_before_extraction(self):
        with patch("local_verify.pdf.extract_pdf") as mocked_extract:
            with self.assertRaisesRegex(ValueError, "lowercase SHA-256"):
                verify_pdf_quotes(
                    path=self.source,
                    expected_sha256="not-a-hash",
                    candidates=[
                        {
                            "candidate_id": "claim-1",
                            "page_number": 1,
                            "quote": "A quotation",
                        }
                    ],
                )

        mocked_extract.assert_not_called()

    def test_invalid_pdf_fails_closed(self):
        self.source.write_bytes(b"this is not a valid PDF")

        with self.assertRaises(PDFExtractionError):
            verify_pdf_quotes(
                path=self.source,
                candidates=[
                    {
                        "candidate_id": "claim-1",
                        "page_number": 1,
                        "quote": "A quotation",
                    }
                ],
            )


    def test_boolean_page_number_is_rejected_before_extraction(self):
        with patch("local_verify.pdf.extract_pdf") as mocked_extract:
            with self.assertRaisesRegex(ValueError, "positive integer"):
                verify_pdf_quotes(
                    path=self.source,
                    candidates=[
                        {
                            "candidate_id": "claim-bool",
                            "page_number": True,
                            "quote": "A quotation",
                        }
                    ],
                )

        mocked_extract.assert_not_called()

    def test_overlong_quote_is_rejected_before_extraction(self):
        with patch("local_verify.pdf.extract_pdf") as mocked_extract:
            with self.assertRaisesRegex(ValueError, "10,000 characters"):
                verify_pdf_quotes(
                    path=self.source,
                    candidates=[
                        {
                            "candidate_id": "claim-long",
                            "page_number": 1,
                            "quote": "x" * 10_001,
                        }
                    ],
                )

        mocked_extract.assert_not_called()

    def test_blank_candidate_id_is_rejected_before_extraction(self):
        with patch("local_verify.pdf.extract_pdf") as mocked_extract:
            with self.assertRaisesRegex(ValueError, "candidate_id"):
                verify_pdf_quotes(
                    path=self.source,
                    candidates=[
                        {
                            "candidate_id": "   ",
                            "page_number": 1,
                            "quote": "A quotation",
                        }
                    ],
                )

        mocked_extract.assert_not_called()


if __name__ == "__main__":
    unittest.main()
