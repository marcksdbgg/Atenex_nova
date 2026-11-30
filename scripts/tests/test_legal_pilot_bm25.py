"""Multi-span qrels must stay conjunctive, with complete alternative chains."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from run_legal_pilot_bm25 import coverage


def span(start, end):
    return {"document_id": "d", "source_sha256": "s", "extraction_sha256": "x",
            "version_id": "s", "start": start, "end": end}


def test_partial_multispan_unit_is_not_a_complete_alternative():
    units = {"u": {"spans": [span(0, 5), span(10, 15)]}}
    case = {"answerability": "answerable", "alternative_complete_evidence_sets": [["u"]]}
    assert coverage(case, [span(0, 5)], units) == {"cei": 0, "cc": 0}
    assert coverage(case, [span(0, 5), span(10, 15)], units) == {"cei": 1, "cc": 1}


def test_alternative_complete_chain_can_survive_missing_first_chain():
    units = {"u": {"spans": [span(0, 5), span(10, 15)]}, "v": {"spans": [span(20, 25)]}}
    case = {"answerability": "answerable", "alternative_complete_evidence_sets": [["u"], ["v"]]}
    assert coverage(case, [span(20, 25)], units) == {"cei": 1, "cc": 1}


def test_wrong_extraction_cannot_cover_identical_offsets():
    units = {"u": {"spans": [span(0, 5)]}}
    case = {"answerability": "answerable", "alternative_complete_evidence_sets": [["u"]]}
    assert coverage(case, [{**span(0, 5), "extraction_sha256": "another"}], units)["cc"] == 0


def test_nonanswerable_questions_are_not_scored_as_retrieval_failures():
    assert coverage({"answerability": "insufficient"}, [], {}) == {"cei": None, "cc": None}
