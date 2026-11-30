import json
import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from atenex_nova.legal_evidence.domain.models import InstrumentVersion, LegalPassage
from compile_legal_temporal_metadata import (
    scoped_matches,
    verify_candidate_date,
    verify_review_receipt,
)
from prepare_legal_corpus import sha256


def fixture():
    unit = {"source_sha256": "source", "extraction_sha256": "extract", "raw_char_start": 12,
            "raw_char_end": 18, "quote": "345678"}
    passage = LegalPassage("p", "s", "g", InstrumentVersion("v", "i", "source"),
                           "extract", 10, 15, "12345")
    return unit, passage


def test_subject_binding_never_expands_to_entire_window_or_version():
    unit, passage = fixture()
    result = scoped_matches(unit, [passage])
    assert result == [{"passage_id": "p", "matched_subject_raw_char_start": 12,
                       "matched_subject_raw_char_end": 15, "passage_contains_entire_unit": False}]


def test_same_coordinates_on_another_extraction_do_not_bind():
    unit, passage = fixture()
    with pytest.raises(ValueError, match="no inventory overlap"):
        scoped_matches(unit, [replace(passage, extraction_id="other")])


def test_changed_subject_text_is_rejected_even_with_matching_source_identity():
    unit, passage = fixture()
    with pytest.raises(ValueError, match="bytes differ"):
        scoped_matches({**unit, "quote": "WRONG!"}, [passage])


@pytest.mark.parametrize("target", ["review", "bindings", "freeze"])
def test_review_files_cannot_be_reissued_without_original_pinned_receipt(tmp_path, target):
    paths = {name: tmp_path / (name + ".json") for name in ("proposal", "review", "bindings", "freeze")}
    paths["proposal"].write_text('{"date":"2023-11-23"}')
    paths["bindings"].write_text('{"subject":"D-268"}')
    review = {"proposal_sha256": sha256(paths["proposal"]),
              "subject_bindings_sha256": sha256(paths["bindings"])}
    paths["review"].write_text(json.dumps(review))
    freeze = {"status": "Verified", "review_sha256": sha256(paths["review"]),
              "subject_bindings_sha256": sha256(paths["bindings"])}
    paths["freeze"].write_text(json.dumps(freeze))
    pin = sha256(paths["freeze"])
    verify_review_receipt(*paths.values(), pin)
    # Even harmless whitespace changes invalidate the original frozen identity.
    paths[target].write_text(paths[target].read_text() + " ")
    with pytest.raises(ValueError, match="receipt"):
        verify_review_receipt(*paths.values(), pin)


@pytest.mark.parametrize("days, expected", [(1, "2023-11-23"), (120, "2024-03-21")])
def test_candidate_calendar_is_checked_without_promoting_legal_validity(days, expected):
    publication = {"temporal_role": "publication", "date": "2023-11-22", "evidence_unit_ids": ["pub"]}
    arithmetic = None if days == 1 else {
        "operation": "date + timedelta(days=120)", "base_date": "2023-11-22",
        "computed_date": expected, "publication_day_counted": False}
    fact = {"proposed_formal_onset": {"date": expected}, "relative_rule": arithmetic,
            "evidence_unit_ids": ["pub", "rule"]}
    judgment = {"diagnostic_candidate_onset": expected, "date_arithmetic": arithmetic}
    verify_candidate_date(fact, judgment, {"pub": publication})
    with pytest.raises(ValueError, match="differs between"):
        verify_candidate_date(fact, {**judgment, "diagnostic_candidate_onset": "2099-01-01"}, {"pub": publication})
    # A mutually changed proposal/review still must pass the calendar check.
    wrong = {**fact, "proposed_formal_onset": {"date": "2024-03-20"}}
    wrong_arithmetic = None if days == 1 else {**arithmetic, "computed_date": "2024-03-20"}
    wrong["relative_rule"] = wrong_arithmetic
    with pytest.raises(ValueError, match="calendar calculation"):
        verify_candidate_date(wrong, {"diagnostic_candidate_onset": "2024-03-20",
                                     "date_arithmetic": wrong_arithmetic}, {"pub": publication})
