import shutil
import tempfile
import unittest
from pathlib import Path

from agent_kit import second_reader as s

REPO = Path(__file__).resolve().parents[2]
CASE = REPO / "cases" / "meridian-invoice-audit" / "documents"


class SecondReaderTests(unittest.TestCase):
    def test_compare(self):
        text = "Total Detention:   $38,300.00 on August 11, 2026"
        self.assertEqual("confirmed", s.compare("total detention: $38,300.00", text))
        self.assertEqual("figures_confirmed", s.compare("Detention was $38,300.00", text))
        self.assertEqual("mismatch", s.compare("Total Detention: $88,300.00", text))
        self.assertEqual("unconfirmed", s.compare("Payment was refused", text))
        self.assertEqual("unavailable", s.compare("anything", "  "))

    @unittest.skipUnless(shutil.which("pdftotext"), "needs Poppler")
    def test_catches_a_misread_amount_on_a_real_case_page(self):
        with tempfile.TemporaryDirectory() as root:
            inbox = Path(root) / "workspace" / "inbox"
            inbox.mkdir(parents=True)
            shutil.copy(CASE / "APEX-0001.pdf", inbox)
            document = {"file": "APEX-0001.pdf", "modality": "pdf"}
            good = s.check(Path(root), document, "APEX-0001", 1, "Amount Due: $3,607.50.")
            bad = s.check(Path(root), document, "APEX-0001", 1, "Amount Due: $8,607.50.")
        self.assertEqual("confirmed", good)
        self.assertEqual("mismatch", bad)

    @unittest.skipUnless(
        shutil.which("pdftoppm") and shutil.which("tesseract"),
        "needs Poppler and Tesseract",
    )
    def test_300dpi_ocr_reads_scanned_pod_figures_accurately(self):
        with tempfile.TemporaryDirectory() as root:
            inbox = Path(root) / "workspace" / "inbox"
            inbox.mkdir(parents=True)
            shutil.copy(CASE / "APEX-0003.pdf", inbox)
            document = {"file": "APEX-0003.pdf", "modality": "pdf"}
            good = s.check(
                Path(root),
                document,
                "APEX-0003",
                1,
                "Detention: 18.5 hours @ $195/hr = $3,607.50",
            )
            bad = s.check(
                Path(root),
                document,
                "APEX-0003",
                1,
                "Detention: 18.5 hours @ $195/hr = $8,607.50",
            )
        self.assertIn(good, ("confirmed", "figures_confirmed"))
        self.assertEqual("mismatch", bad)


if __name__ == "__main__":
    unittest.main()
