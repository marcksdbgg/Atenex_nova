"""Synthetic integrity fixtures, never adjudicated legal gold."""

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evaluate_legal_evidence import evaluate


class EvidenceEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.dataset = {
            "snapshot_id": "fixture", "cases": [
                {"id": "case", "required_evidence_sets": [["a", "b"], ["c"]]}],
            "evidence": [{"id": "a", "quote": "No procede. Plazo: 30 días."},
                         {"id": "b", "quote": "La excepción requiere condición B."},
                         {"id": "c", "quote": "Cadena alternativa completa."}]}
        self.run = {"case_id": "case", "snapshot_id": "fixture",
                    "retrieved_evidence_ids": ["a", "b"], "evidence_ids": ["a", "b"],
                    "citations": [{"evidence_id": "a", "quote": "No procede. Plazo: 30 días."},
                                  {"evidence_id": "b", "quote": "La excepción requiere condición B."}]}

    def score(self, run=None):
        return evaluate(self.dataset, [self.run if run is None else run])["per_case"][0]

    def test_valid_citations_do_not_certify_legal_correctness(self):
        result = self.score()
        self.assertTrue(result["structural_evidence_pass"])
        self.assertIsNone(result["primary_success"])
        self.assertIsNone(result["claim_support"])

    def test_alternative_complete_set_is_sufficient(self):
        self.run.update(retrieved_evidence_ids=["c"], evidence_ids=["c"],
                        citations=[{"evidence_id": "c", "quote": "Cadena alternativa completa."}])
        self.assertTrue(self.score()["complete_set_cited"])
        self.assertEqual(self.score()["best_alternative_recall"], 1)

    def test_incomplete_chain_does_not_pass(self):
        self.run["citations"].pop()
        self.assertFalse(self.score()["structural_evidence_pass"])

    def test_fabricated_citation_and_changed_number_fail(self):
        for citation in [{"evidence_id": "invented", "quote": "No procede."},
                         {"evidence_id": "a", "quote": "No procede. Plazo: 31 días."},
                         {"evidence_id": "a", "quote": "Sí procede. Plazo: 30 días."}]:
            with self.subTest(citation=citation):
                run = copy.deepcopy(self.run)
                run["citations"][0] = citation
                self.assertFalse(self.score(run)["structural_evidence_pass"])
                self.assertTrue(self.score(run)["invalid_citations"])

    def test_wrong_snapshot_fails(self):
        self.run["snapshot_id"] = "different"
        with self.assertRaisesRegex(ValueError, "snapshot"):
            self.score()

    def test_partial_and_duplicate_runs_fail(self):
        for runs in ([], [self.run, self.run]):
            with self.assertRaises(ValueError):
                evaluate(self.dataset, runs)

    def test_duplicate_retrieval_ids_fail(self):
        self.run["retrieved_evidence_ids"].append("a")
        with self.assertRaisesRegex(ValueError, "Duplicate evidence"):
            self.score()


if __name__ == "__main__":
    unittest.main()
