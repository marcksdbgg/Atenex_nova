"""Integrity regressions for immutable source snapshots and page boundaries."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prepare_legal_corpus import (
    extract,
    freeze,
    sha256,
    split_pdf_text,
    verify_snapshot,
)
from summarize_legal_extraction import summarize


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.corpus = self.root / "original"
        (self.corpus / "00_catalogo").mkdir(parents=True)
        (self.corpus / "98_texto_extraido").mkdir()
        (self.corpus / "source.pdf").write_bytes(b"test fixture, not a real PDF")
        (self.corpus / "98_texto_extraido/source.txt").write_text("No procede.\n")
        self.doc = {"id": "TEST-1", "archivo": "source.pdf",
                    "texto": "98_texto_extraido/source.txt", "paginas": 1,
                    "sha256": sha256(self.corpus / "source.pdf")}
        self.write_catalog()
        (self.corpus / "00_catalogo/indice.html").write_text(
            '<article data-search="TEST-1 test"><a href="../source.pdf">PDF</a>'
            '<a href="../98_texto_extraido/source.txt">TXT</a></article>')

    def write_catalog(self):
        (self.corpus / "00_catalogo/catalogo.json").write_text(
            json.dumps({"documentos": [self.doc]}))

    def test_freeze_is_idempotent_and_preserves_bytes(self):
        target = freeze(self.corpus, self.root / "snapshots")
        self.assertEqual(target, freeze(self.corpus, self.root / "snapshots"))
        self.assertEqual((target / "inputs/98_texto_extraido/source.txt").read_bytes(),
                         (self.corpus / "98_texto_extraido/source.txt").read_bytes())
        verify_snapshot(target)

    def test_snapshot_survives_original_change_but_identity_changes(self):
        target = freeze(self.corpus, self.root / "snapshots")
        (self.corpus / "98_texto_extraido/source.txt").write_text("Procede.\n")
        other = freeze(self.corpus, self.root / "snapshots")
        self.assertNotEqual(target, other)
        verify_snapshot(target)

    def test_contaminated_snapshot_is_rejected(self):
        target = freeze(self.corpus, self.root / "snapshots")
        (target / "inputs/source.pdf").write_bytes(b"modified")
        with self.assertRaisesRegex(ValueError, "contamination"):
            verify_snapshot(target)

    def test_bad_original_hash_prevents_publication(self):
        (self.corpus / "source.pdf").write_bytes(b"changed original")
        with self.assertRaisesRegex(ValueError, "reconciliation"):
            freeze(self.corpus, self.root / "snapshots")
        self.assertFalse((self.root / "snapshots").exists())

    def test_output_inside_original_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "disjoint"):
            freeze(self.corpus, self.corpus / "snapshots")

    def test_traversal_and_symlink_escape_rejected(self):
        self.doc["archivo"] = "../outside.pdf"
        self.write_catalog()
        with self.assertRaisesRegex(ValueError, "Outside corpus"):
            freeze(self.corpus, self.root / "snapshots")
        self.doc["archivo"] = "source.pdf"
        self.write_catalog()
        (self.corpus / "source.pdf").unlink()
        (self.root / "outside.pdf").write_bytes(b"outside")
        (self.corpus / "source.pdf").symlink_to(self.root / "outside.pdf")
        with self.assertRaisesRegex(ValueError, "Outside corpus"):
            freeze(self.corpus, self.root / "snapshots")

    def test_blank_page_is_preserved(self):
        self.assertEqual(split_pdf_text("first\f\fthird\f", 3), ["first", "", "third"])
        with self.assertRaisesRegex(ValueError, "separator mismatch"):
            split_pdf_text("one page", 3)

    def test_manifest_tampering_is_rejected(self):
        target = freeze(self.corpus, self.root / "snapshots")
        path = target / "manifest.json"
        data = json.loads(path.read_text())
        data["files"] = {}
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "identity mismatch"):
            verify_snapshot(target)

    def test_extraction_resume_preserves_exact_offsets_and_rejects_corruption(self):
        self.doc["paginas"] = 2
        self.write_catalog()
        snapshot = freeze(self.corpus, self.root / "snapshots")
        with patch("prepare_legal_corpus.tool_version", return_value="fixture-v1"), \
                patch("prepare_legal_corpus.pdf_pages", return_value=2), \
                patch("prepare_legal_corpus.run", return_value=("No procede.\n\f30 días\n\f", "")):
            dest = extract(snapshot, self.root / "extractions", max_pages=1)
            first = dest / "TEST-1/page-0001.json"
            checkpoint = first.read_bytes()
            self.assertFalse((dest / "TEST-1/document.json").exists())
            self.assertEqual(dest, extract(snapshot, self.root / "extractions"))
            self.assertEqual(checkpoint, first.read_bytes())
            document = json.loads((dest / "TEST-1/document.json").read_text())
            text = (dest / "TEST-1/document.txt").read_text()
            for page in document["pages"]:
                self.assertEqual(page["text"], text[page["char_start"]:page["char_end"]])
                self.assertFalse(page["benchmark_eligible"])
            summary = summarize(snapshot, dest)["summary"]
            self.assertEqual(summary["pages_processed"], 2)
            self.assertEqual(summary["expert_reviewed_pages"], 0)
            self.assertEqual(summary["benchmark_eligible_documents"], 0)
            row = json.loads(first.read_text())
            row["text"] = "Procede.\n"
            first.write_text(json.dumps(row))
            with self.assertRaisesRegex(ValueError, "Corrupt checkpoint"):
                extract(snapshot, self.root / "extractions")
            with self.assertRaisesRegex(ValueError, "Invalid checkpoint"):
                summarize(snapshot, dest)

    def test_blank_digital_text_without_spanish_ocr_fails_explicitly(self):
        snapshot = freeze(self.corpus, self.root / "snapshots")
        with patch("prepare_legal_corpus.tool_version", return_value="fixture-v1"), \
                patch("prepare_legal_corpus.pdf_pages", return_value=1), \
                patch("prepare_legal_corpus.run", return_value=("\f", "")), \
                self.assertRaisesRegex(ValueError, "Spanish tessdata"):
            extract(snapshot, self.root / "extractions")

    def test_extraction_must_not_modify_frozen_input(self):
        snapshot = freeze(self.corpus, self.root / "snapshots")
        with self.assertRaisesRegex(ValueError, "disjoint"):
            extract(snapshot, snapshot / "outputs")


if __name__ == "__main__":
    unittest.main()
