import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from legal_experiment_core import (
    citation_metrics,
    cost_per_correct,
    covered,
    digest,
    evidence_metrics,
    make_bundle,
    paired_group_bootstrap,
    validate_bundle,
)


class EvidenceContracts(unittest.TestCase):
    def setUp(self):
        self.unit = {"id": "a", "document_id": "doc", "source_sha256": "s", "extraction_sha256": "x",
                     "version_id": "v1", "start": 10, "end": 30, "weight": 1}
        self.units = {name: {**self.unit, "id": name, "start": i * 30, "end": i * 30 + 20}
                      for i, name in enumerate("abcd")}
        self.case = {"id": "q", "question": "Pregunta", "answerability": "answerable",
                     "required_evidence_sets": [["a", "b"], ["c", "d"]]}

    def test_alternatives_not_union(self):
        self.assertEqual(evidence_metrics(self.case, [self.units[k] for k in "ab"], self.units), {"cei": 1, "cc": 1})
        self.assertEqual(evidence_metrics(self.case, [self.units[k] for k in "ac"], self.units), {"cei": .5, "cc": 0})

    def test_partial_span_does_not_hide_missing_exception(self):
        self.assertFalse(covered(self.unit, [{**self.unit, "end": 29}]))
        self.assertTrue(covered(self.unit, [{**self.unit, "end": 20}, {**self.unit, "start": 20}]))
        self.assertFalse(covered(self.unit, [{**self.unit, "end": 20}, {**self.unit, "start": 21}]))

    def test_wrong_version_source_or_extraction_no_credit(self):
        for field in ("version_id", "source_sha256", "extraction_sha256"):
            self.assertFalse(covered(self.unit, [{**self.unit, field: "wrong"}]))

    def test_duplicates_do_not_inflate(self):
        self.assertEqual(evidence_metrics(self.case, [self.units["a"]] * 10, self.units), {"cei": .5, "cc": 0})

    def test_empty_answerable_rejected_insufficient_null(self):
        case = {**self.case, "required_evidence_sets": []}
        with self.assertRaises(ValueError):
            evidence_metrics(case, [], self.units)
        self.assertEqual(evidence_metrics({**case, "answerability": "insufficient"}, [], self.units), {"cei": None, "cc": None})

    def test_weights_predeclared_positive(self):
        self.units["a"]["weight"] = 3
        self.assertEqual(evidence_metrics(self.case, [self.units["a"]], self.units)["cei"], .75)
        self.units["a"]["weight"] = -1
        with self.assertRaises(ValueError):
            evidence_metrics(self.case, [], self.units)

    def test_bundle_determinism_and_generation_isolation(self):
        dataset = {"snapshot_id": "s", "dataset_version": "d", "generation_id": "g", "passages": [self.unit]}
        bundle = make_bundle(dataset, self.case, [self.unit], "H0", 100, "canonical")
        validate_bundle(bundle, dataset)
        self.assertEqual(bundle, make_bundle(dataset, self.case, [self.unit], "H0", 100, "canonical"))
        with self.assertRaises(ValueError):
            validate_bundle(bundle, {**dataset, "snapshot_id": "other"})
        tampered = copy.deepcopy(bundle)
        tampered["passages"][0]["end"] = 999
        with self.assertRaises(ValueError):
            validate_bundle(tampered, dataset)

    def test_fabricated_citation_and_changed_number_negation(self):
        ps = [{"id": "p", "text": "No procede. Plazo de 15 días."}]
        for quote in ["Procede.", "Plazo de 10 días."]:
            self.assertEqual(citation_metrics([{"passage_id": "p", "quote": quote}], ps)["anchor_precision"], 0)
        self.assertEqual(citation_metrics([{"passage_id": "fake", "quote": "No procede."}], ps)["anchor_precision"], 0)
        valid = citation_metrics([{"passage_id": "p", "quote": "No procede."}], ps)
        self.assertEqual(valid["anchor_precision"], 1)
        self.assertIsNone(valid["claim_support_precision"])  # an inverted claim with a real quote still needs review
        self.assertIsNone(citation_metrics([], ps)["anchor_precision"])

    def test_cost_zero_success_and_unknown_not_free(self):
        self.assertIsNone(cost_per_correct(10, 0))
        self.assertIsNone(cost_per_correct(None, 3))
        self.assertEqual(cost_per_correct(10, 2), 5)

    def test_paired_bootstrap_nulls_and_groups(self):
        rows = [{"group_id": "g1", "a": {"cc": 0}, "b": {"cc": 1}},
                {"group_id": "g1", "a": {"cc": 0}, "b": {"cc": 1}},
                {"group_id": "g2", "a": {"cc": None}, "b": {"cc": None}}]
        result = paired_group_bootstrap(rows, "a", "b", "cc", repetitions=100)
        self.assertEqual(result["groups"], 1)
        self.assertEqual(result["ci95"], [1, 1])
        self.assertFalse(result["confirmatory"])
        self.assertEqual(digest({"b": 1, "a": 2}), digest({"a": 2, "b": 1}))


if __name__ == "__main__":
    unittest.main()
