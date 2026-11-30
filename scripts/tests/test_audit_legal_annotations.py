"""Reviewer claims are untrusted until checked against independently extracted text."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from audit_legal_annotations import audit


class AnnotationAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.packet = self.root / "packet.json"
        self.packet.write_text(json.dumps({"snapshot_id": "fixture", "cases": [{"id": "case"}]}))
        self.annotations = self.root / "annotations.json"
        self.citation = {"document_id": "doc", "source_sha256": "hash", "physical_pdf_page": 2,
                         "source_path": "/untrusted/path/must-not-be-opened", "quote": "No procede."}
        self.manifest = {"snapshot_id": "fixture", "reconciliation": {"documents": [
            {"id": "doc", "source_sha256": "hash", "source_path": "original.pdf", "pages_declared": 2}]}}

    def evaluate(self):
        self.annotations.write_text(json.dumps({"snapshot_id": "fixture", "cases": [
            {"case_id": "case", "answerability": "answerable",
             "alternative_complete_evidence_sets": [[self.citation]]}]}))
        with patch("audit_legal_annotations.verify_snapshot", return_value=self.manifest), \
                patch("audit_legal_annotations.run", return_value=("Portada\fNo procede.\f", "")) as tool:
            result = audit(self.root, self.packet, self.annotations)
            self.assertEqual(tool.call_args.args[0][-2], self.root / "inputs/original.pdf")
            return result

    def test_independent_source_and_page_match(self):
        self.assertEqual(self.evaluate()["failed_cases"], [])

    def test_wrong_page_fails_even_if_quote_exists_elsewhere(self):
        self.citation["physical_pdf_page"] = 1
        self.assertEqual(self.evaluate()["failed_cases"], ["case"])

    def test_changed_negation_fails_despite_self_reported_verification(self):
        self.citation.update(quote="Sí procede.", quote_exact_in_own_extraction=True)
        self.assertEqual(self.evaluate()["failed_cases"], ["case"])


if __name__ == "__main__":
    unittest.main()
