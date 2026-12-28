"""Tests for the dependency-free local verification primitives."""
from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from local_verify.core import normalize_text, sha256_file, verify_page_quote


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
            "page_text": "The invoice total is $125.00.",
            "quote": "The invoice total is $125.00.",
        }
        values.update(overrides)
        return verify_page_quote(**values)

    def test_sha256_file_reads_source_bytes(self):
        self.assertEqual(sha256_file(self.source), self.digest)

    def test_exact_match(self):
        self.assertEqual(self.verify()["status"], "exact_match")

    def test_normalized_match_allows_case_and_whitespace(self):
        result = self.verify(
            page_text="THE invoice   total is $125.00.",
            quote="The invoice total is $125.00.",
        )
        self.assertEqual(result["status"], "normalized_match")

    def test_normalization_handles_smart_quotes_and_unicode(self):
        self.assertEqual(normalize_text("“Cafe\u0301”\u00a0—  OK"), '"Café" - ok')

    def test_not_found(self):
        self.assertEqual(self.verify(quote="The invoice total is $126.00.")["status"], "not_found")

    def test_unreadable_page(self):
        self.assertEqual(self.verify(page_text=None)["status"], "page_not_readable")
        self.assertEqual(self.verify(page_text="  ")["status"], "page_not_readable")

    def test_changed_source_fails_closed_before_quote_check(self):
        self.source.write_bytes(b"changed-source")
        self.assertEqual(self.verify()["status"], "source_changed")

    def test_multiple_occurrences_are_reported_not_hidden(self):
        result = self.verify(page_text="ABC ABC", quote="ABC")
        self.assertEqual(result["status"], "exact_match")
        self.assertEqual(result["match_count"], 2)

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
