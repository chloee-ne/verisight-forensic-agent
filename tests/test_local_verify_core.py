"""Tests for the dependency-free local verification primitives."""
from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from local_verify.core import normalize_text, sha256_file, verify_supplied_page_text_quote


class LocalVerificationCoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.source = Path(self.temp_dir.name) / "sample.pdf"
        self.source.write_bytes(b"synthetic-pdf-fixture")
        self.digest = hashlib.sha256(self.source.read_bytes()).hexdigest()

    def verify(self, **overrides):
        values = {
            "source_path": self.source,
            "expected_sha256": self.digest,
            "page_number": 1,
            "supplied_page_text": "The invoice total is $125.00.",
            "quote": "The invoice total is $125.00.",
        }
        values.update(overrides)
        return verify_supplied_page_text_quote(**values)

    def test_sha256_file_reads_source_bytes(self):
        self.assertEqual(sha256_file(self.source), self.digest)

    def test_exact_match_identifies_caller_supplied_text_basis(self):
        result = self.verify()
        self.assertEqual(result["status"], "exact_match")
        self.assertEqual(result["quote_evaluation"], "performed")
        self.assertEqual(result["match_count"], 1)
        self.assertEqual(result["match_spans"], [{"start": 0, "end": 29}])
        self.assertEqual(result["match_index_space"], "supplied_page_text")
        self.assertEqual(result["verification_basis"], "caller_supplied_page_text")

    def test_normalized_match_allows_case_and_whitespace(self):
        result = self.verify(
            supplied_page_text="THE invoice   total is $125.00.",
            quote="The invoice total is $125.00.",
        )
        self.assertEqual(result["status"], "normalized_match")
        self.assertEqual(result["match_index_space"], "normalized_supplied_page_text")
        self.assertEqual(result["match_count"], 1)
        self.assertEqual(len(result["match_spans"]), 1)

    def test_normalization_handles_smart_quotes_and_unicode(self):
        self.assertEqual(normalize_text("“Cafe\u0301”\u00a0—  OK"), '"café" - ok')

    def test_not_found_reports_completed_evaluation(self):
        result = self.verify(quote="The invoice total is $126.00.")
        self.assertEqual(result["status"], "not_found")
        self.assertEqual(result["quote_evaluation"], "performed")
        self.assertEqual(result["match_count"], 0)
        self.assertEqual(result["match_spans"], [])

    def test_unreadable_page_is_not_evaluated(self):
        result = self.verify(supplied_page_text=None)
        self.assertEqual(result["status"], "page_not_readable")
        self.assertEqual(result["quote_evaluation"], "not_evaluated")
        self.assertIsNone(result["match_count"])
        self.assertIsNone(result["match_spans"])
        self.assertEqual(self.verify(supplied_page_text="  ")["status"], "page_not_readable")

    def test_changed_source_fails_closed_without_claiming_zero_matches(self):
        self.source.write_bytes(b"changed-source")
        result = self.verify()
        self.assertEqual(result["status"], "source_changed")
        self.assertEqual(result["quote_evaluation"], "not_evaluated")
        self.assertIsNone(result["match_count"])
        self.assertIsNone(result["match_spans"])

    def test_multiple_occurrences_return_individual_non_overlapping_spans(self):
        result = self.verify(supplied_page_text="ABC ABC", quote="ABC")
        self.assertEqual(result["status"], "exact_match")
        self.assertEqual(result["match_count"], 2)
        self.assertEqual(
            result["match_spans"],
            [{"start": 0, "end": 3}, {"start": 4, "end": 7}],
        )

    def test_invalid_page_number_rejected(self):
        with self.assertRaises(ValueError):
            self.verify(page_number=True)
        with self.assertRaises(ValueError):
            self.verify(page_number=0)

    def test_invalid_expected_hash_rejected(self):
        with self.assertRaises(ValueError):
            self.verify(expected_sha256="not-a-hash")

    def test_empty_quote_rejected(self):
        with self.assertRaises(ValueError):
            self.verify(quote="  ")


if __name__ == "__main__":
    unittest.main()
