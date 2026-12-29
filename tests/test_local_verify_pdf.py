"""Synthetic PDF tests for the local pypdf snapshot adapter."""
from __future__ import annotations

import hashlib
import tempfile
import unittest
from unittest import mock as _verisight_mock
from pathlib import Path
from unittest.mock import Mock, patch

from pypdf import PdfReader as RealPdfReader
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from local_verify.pdf import (
    EncryptedPDFError,
    PDFExtractionError,
    PDFResourceLimitError,
    SourceChangedError,
    extract_pdf,
    verify_pdf_quote,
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
    font_map = DictionaryObject({NameObject("/F1"): font_ref})
    resources = DictionaryObject({NameObject("/Font"): font_map})
    page[NameObject("/Resources")] = resources

    # Fixture strings intentionally use a simple PDF literal-string-safe alphabet.
    content = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("ascii")
    stream = DecodedStreamObject()
    stream.set_data(content)
    page[NameObject("/Contents")] = writer._add_object(stream)


def _write_pdf(path: Path, page_texts: list[str | None], password: str | None = None) -> None:
    writer = PdfWriter()
    for text in page_texts:
        _add_text_page(writer, text)
    if password is not None:
        writer.encrypt(user_password=password)
    with path.open("wb") as stream:
        writer.write(stream)


class LocalPDFAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)

    def test_extracts_text_and_preserves_physical_page_order(self):
        source = self.root / "two-pages.pdf"
        _write_pdf(source, ["FIRST PAGE INVOICE TOTAL 125", "SECOND PAGE PAYMENT RECEIVED"])
        result = extract_pdf(source)

        self.assertEqual(result["page_count"], 2)
        self.assertEqual([page["page_number"] for page in result["pages"]], [1, 2])
        self.assertIn("FIRST PAGE INVOICE TOTAL 125", result["pages"][0]["text"])
        self.assertIn("SECOND PAGE PAYMENT RECEIVED", result["pages"][1]["text"])
        self.assertEqual(result["parser"]["name"], "pypdf")
        self.assertEqual(result["source"]["sha256"], hashlib.sha256(source.read_bytes()).hexdigest())
        self.assertEqual(result["source"]["processing_basis"], "hashed_local_snapshot")

    def test_parser_reads_snapshot_even_if_original_path_is_replaced_after_copy(self):
        source = self.root / "snapshot.pdf"
        _write_pdf(source, ["ORIGINAL SNAPSHOT TEXT"])
        original_hash = hashlib.sha256(source.read_bytes()).hexdigest()

        def replace_path_then_parse(snapshot, strict=False):
            _write_pdf(source, ["REPLACED PATH TEXT"])
            snapshot.seek(0)
            return RealPdfReader(snapshot, strict=strict)

        with patch("local_verify.pdf.PdfReader", side_effect=replace_path_then_parse):
            result = extract_pdf(source)

        self.assertEqual(result["source"]["sha256"], original_hash)
        self.assertIn("ORIGINAL SNAPSHOT TEXT", result["pages"][0]["text"])
        self.assertNotIn("REPLACED PATH TEXT", result["pages"][0]["text"])

    def test_no_text_page_is_flagged_without_claiming_it_is_blank(self):
        source = self.root / "scan-like.pdf"
        _write_pdf(source, [None])
        result = extract_pdf(source)

        self.assertEqual(result["pages"][0]["extraction_status"], "no_native_text")
        self.assertEqual(result["pages"][0]["text"], "")
        self.assertIn(
            {"code": "no_native_text_layer", "page": 1},
            result["warnings"],
        )
        self.assertTrue(any("may be scanned" in item for item in result["limitations"]))

    def test_invalid_pdf_fails_closed(self):
        source = self.root / "not-really-a-pdf.pdf"
        source.write_bytes(b"this is not a PDF")
        with self.assertRaises(PDFExtractionError):
            extract_pdf(source)

    def test_encrypted_pdf_is_not_decrypted_or_prompted(self):
        source = self.root / "encrypted.pdf"
        _write_pdf(source, ["CONFIDENTIAL"], password="not-used")
        with self.assertRaises(EncryptedPDFError):
            extract_pdf(source)

    def test_wrong_extension_is_rejected(self):
        source = self.root / "document.txt"
        source.write_text("plain text", encoding="utf-8")
        with self.assertRaises(PDFExtractionError):
            extract_pdf(source)

    def test_source_change_during_snapshot_copy_is_detected(self):
        source = self.root / "changing.pdf"
        _write_pdf(source, ["SOURCE SNAPSHOT"])
        with patch(
            "local_verify.pdf._file_signature",
            side_effect=[(1, 2, 3, 4, 5), (1, 2, 3, 999, 5)],
        ):
            with self.assertRaises(SourceChangedError):
                extract_pdf(source)
    def test_snapshot_is_closed_when_copy_is_interrupted(self):
        source = self.root / "interrupted.pdf"
        _write_pdf(source, ["INTERRUPT DURING SNAPSHOT"])

        snapshot = Mock()
        snapshot.write.side_effect = KeyboardInterrupt

        with patch(
            "local_verify.pdf.tempfile.SpooledTemporaryFile",
            return_value=snapshot,
        ):
            with self.assertRaises(KeyboardInterrupt):
                extract_pdf(source)

        snapshot.close.assert_called_once_with()

    def test_missing_file_is_rejected(self):
        with self.assertRaises(PDFExtractionError):
            extract_pdf(self.root / "missing.pdf")

    def test_source_size_limit_fails_before_parser(self):
        source = self.root / "oversized.pdf"
        source.write_bytes(b"x" * 32)
        with patch("local_verify.pdf.MAX_PDF_BYTES", 16):
            with self.assertRaises(PDFResourceLimitError):
                extract_pdf(source)

    def test_page_count_limit_is_enforced(self):
        source = self.root / "too-many-pages.pdf"
        _write_pdf(source, ["ONE PAGE"])
        with patch("local_verify.pdf.MAX_PDF_PAGES", 0):
            with self.assertRaises(PDFResourceLimitError):
                extract_pdf(source)

    def test_public_entrypoint_extracts_and_verifies_against_same_snapshot(self):
        source = self.root / "invoice-entrypoint.pdf"
        _write_pdf(source, ["INVOICE TOTAL IS 125 DOLLARS"])
        result = verify_pdf_quote(
            path=source,
            page_number=1,
            quote="INVOICE TOTAL IS 125 DOLLARS",
        )
        self.assertEqual(result["schema_version"], 1)
        self.assertEqual(result["verification_basis"], "pdf_snapshot_extracted_text")
        self.assertEqual(result["status"], "exact_match")
        self.assertEqual(result["quote_evaluation"], "performed")
        self.assertEqual(result["page_extraction_status"], "text_extracted")
        self.assertEqual(result["parser"]["name"], "pypdf")
        self.assertIsNotNone(result["page_text_sha256"])
        self.assertEqual(result["match_index_space"], "extracted_page_text")

    def test_public_entrypoint_flags_a_page_without_native_text_as_not_evaluated(self):
        source = self.root / "scanned-entrypoint.pdf"
        _write_pdf(source, [None])
        result = verify_pdf_quote(
            path=source,
            page_number=1,
            quote="A quote that is not available",
        )
        self.assertEqual(result["verification_basis"], "pdf_snapshot_extracted_text")
        self.assertEqual(result["status"], "page_not_readable")
        self.assertEqual(result["quote_evaluation"], "not_evaluated")
        self.assertIsNone(result["match_count"])
        self.assertEqual(result["page_extraction_status"], "no_native_text")

    def test_public_entrypoint_expected_hash_mismatch_is_not_evaluated(self):
        source = self.root / "hash-mismatch.pdf"
        _write_pdf(source, ["KNOWN SOURCE CONTENT"])
        result = verify_pdf_quote(
            path=source,
            page_number=1,
            quote="KNOWN SOURCE CONTENT",
            expected_sha256="0" * 64,
        )
        self.assertEqual(result["verification_basis"], "pdf_snapshot_extracted_text")
        self.assertEqual(result["status"], "source_changed")
        self.assertEqual(result["quote_evaluation"], "not_evaluated")
        self.assertIsNone(result["match_count"])
        self.assertIsNone(result["match_spans"])

    def test_public_entrypoint_rejects_out_of_range_page(self):
        source = self.root / "one-page.pdf"
        _write_pdf(source, ["ONLY PAGE"])
        with self.assertRaises(ValueError):
            verify_pdf_quote(
                path=source,
                page_number=2,
                quote="ONLY PAGE",
            )


    def test_public_entrypoint_rejects_invalid_expected_hash_before_pdf_parse(self):
        source = self.root / "invalid-expected-hash.pdf"
        _write_pdf(source, ["SHOULD NOT BE PARSED"])
        with patch("local_verify.pdf.extract_pdf") as extract:
            with self.assertRaises(ValueError):
                verify_pdf_quote(
                    path=source,
                    page_number=1,
                    quote="SHOULD NOT BE PARSED",
                    expected_sha256="invalid",
                )
        extract.assert_not_called()

    def test_memory_error_aborts_pdf_extraction(self):
        source = self.root / "memory-error.pdf"
        _write_pdf(source, ["TRIGGER MEMORY ERROR"])

        class MemoryErrorPage:
            def extract_text(self):
                raise MemoryError("simulated memory exhaustion")

        class FakeReader:
            is_encrypted = False
            pages = [MemoryErrorPage()]

        with patch("local_verify.pdf.PdfReader", return_value=FakeReader()):
            with self.assertRaises(PDFExtractionError) as raised:
                extract_pdf(source)

        self.assertIsInstance(raised.exception.__cause__, MemoryError)


    def test_memory_error_during_snapshot_copy_is_wrapped_and_snapshot_is_closed(self):
        source = self.root / "snapshot-memory-error.pdf"
        _write_pdf(source, ["SIMULATED SNAPSHOT MEMORY ERROR"])

        class FailingSnapshot:
            def __init__(self):
                self.closed = False

            def write(self, _chunk):
                raise MemoryError("simulated snapshot memory exhaustion")

            def close(self):
                self.closed = True

        snapshot = FailingSnapshot()
        with _verisight_mock.patch(
            "local_verify.pdf.tempfile.SpooledTemporaryFile",
            return_value=snapshot,
        ):
            with self.assertRaises(PDFExtractionError) as raised:
                extract_pdf(source)

        self.assertTrue(snapshot.closed)
        self.assertIsInstance(raised.exception.__cause__, MemoryError)

if __name__ == "__main__":
    unittest.main()
