from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from agent_kit import document_text
from scripts import reset_case


class RenderMissingPagesTests(unittest.TestCase):
    def test_partial_existing_render_is_replaced_with_complete_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            inbox = Path(temp)
            pdf = inbox / "CASE-001.pdf"
            pdf.write_bytes(b"synthetic pdf source bytes")
            pages = inbox / "pages"
            pages.mkdir()
            (pages / "CASE-001-p1.png").write_bytes(b"stale-page-one")

            def fake_run(command, **kwargs):
                prefix = Path(command[-1])
                for page_number in (1, 2, 3):
                    Path(f"{prefix}-{page_number}.png").write_bytes(
                        f"rendered-page-{page_number}".encode()
                    )
                return SimpleNamespace(returncode=0, stdout="", stderr=b"")

            def fake_which(name):
                return None if name == "pdfinfo" else "/fake/poppler/pdftoppm"

            with (
                mock.patch.object(reset_case.shutil, "which", side_effect=fake_which),
                mock.patch.object(reset_case.subprocess, "run", side_effect=fake_run),
            ):
                reset_case.render_missing_pages(inbox)

            self.assertEqual(
                {1, 2, 3},
                {
                    int(path.stem.rsplit("-p", 1)[1])
                    for path in pages.glob("CASE-001-p*.png")
                },
            )
            self.assertEqual((3, True), document_text.page_count_info(pdf))
            manifest = json.loads(
                (pages / "CASE-001.render.json").read_text(encoding="utf-8")
            )
            self.assertTrue(manifest["complete"])
            self.assertEqual([1, 2, 3], [item["page"] for item in manifest["pages"]])

    def test_non_contiguous_successful_render_does_not_create_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            inbox = root / "workspace" / "inbox"
            inbox.mkdir(parents=True)
            pdf = inbox / "CASE-002.pdf"
            pdf.write_bytes(b"synthetic pdf source bytes")
            pages = inbox / "pages"
            pages.mkdir()

            def fake_run(command, **kwargs):
                prefix = Path(command[-1])
                Path(f"{prefix}-1.png").write_bytes(b"page-one")
                Path(f"{prefix}-3.png").write_bytes(b"page-three")
                return SimpleNamespace(returncode=0, stdout="", stderr=b"")

            def fake_which(name):
                return None if name == "pdfinfo" else "/fake/poppler/pdftoppm"

            with (
                mock.patch.object(reset_case.shutil, "which", side_effect=fake_which),
                mock.patch.object(reset_case.subprocess, "run", side_effect=fake_run),
            ):
                reset_case.render_missing_pages(inbox)

            self.assertFalse((pages / "CASE-002.render.json").exists())
            self.assertEqual((0, False), document_text.page_count_info(pdf))
            with self.assertRaises(document_text.DocumentError):
                document_text.page_image(root, "CASE-002", 1)


if __name__ == "__main__":
    unittest.main()
