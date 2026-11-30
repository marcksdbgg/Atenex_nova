"""Legacy schema conversion must not lose alternatives or promote seen material."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from normalize_legal_pilot import normalize_case


def legacy_case():
    return {"case_id": "case-1", "question": "Question", "split": "development",
        "review_status": "Verified", "adjudication": {"status": "Verified"},
        "answerability": "answerable", "acceptable_answer": "Answer",
        "required_claims": [{"claim_id": "c1", "claim": "Claim", "supporting_unit_ids": ["u1", "u2"]}],
        "alternative_minimal_complete_evidence_sets": [["u1", "u2"], ["u3"]],
        "supporting_context_unit_ids": ["u4"]}


def test_legacy_alternatives_stay_separate_and_context_is_retained():
    result = normalize_case(legacy_case(), "batch1", {f"batch1::u{i}" for i in range(1, 5)})
    assert result["alternative_complete_evidence_sets"] == [["batch1::u1", "batch1::u2"], ["batch1::u3"]]
    assert result["additional_context_evidence_unit_ids"] == ["batch1::u4"]
    assert result["required_claims"][0]["text"] == "Claim"


def test_refusal_context_is_not_promoted_to_sufficient_evidence():
    case = legacy_case()
    case.update(answerability="insufficient", alternative_minimal_complete_evidence_sets=[])
    result = normalize_case(case, "batch1", {f"batch1::u{i}" for i in range(1, 5)})
    assert result["alternative_complete_evidence_sets"] == []
    assert result["abstention_support_sets"] == []
    assert result["additional_context_evidence_unit_ids"] == ["batch1::u4"]


def test_unresolved_evidence_cannot_be_silently_dropped():
    with pytest.raises(ValueError, match="unresolved"):
        normalize_case(legacy_case(), "batch1", {"batch1::u1", "batch1::u2"})


def test_seen_cases_cannot_be_exported_as_held_out():
    case = legacy_case()
    case["split"] = "test"
    with pytest.raises(ValueError, match="development"):
        normalize_case(case, "batch1", set())


def test_alternative_specific_claim_bindings_are_preserved():
    case = legacy_case()
    case["alternative_complete_evidence_sets"] = [
        {"unit_ids": ["u1", "u2"], "claim_evidence_map": {"c1": ["u1", "u2"]}},
        {"unit_ids": ["u3"], "claim_evidence_map": {"c1": ["u3"]}},
    ]
    result = normalize_case(case, "batch1", {f"batch1::u{i}" for i in range(1, 5)})
    assert result["alternative_evidence_annotations"][1]["claim_evidence_map"] == {"case-1::c1": ["batch1::u3"]}


def test_temporal_reference_annotations_do_not_become_retrieval_facts():
    case = legacy_case()
    case.update(
        fact_date="2020-01-01", query_mode="conditional_temporal_analysis",
        temporal_event=[{"kind": "procedural_act", "date": "2023-11-23"}],
        temporal_scope={"actual_applicability": "unknown"},
        stipulated_scenario_facts=["No prior appeal"],
        facts_established_by_provided_sources=["Reference answer content"],
    )
    result = normalize_case(case, "batch1", {f"batch1::u{i}" for i in range(1, 5)})
    assert result["fact_date"] == "2020-01-01"
    assert result["facts"] == {}
    for key in ("query_mode", "temporal_event", "temporal_scope", "stipulated_scenario_facts",
                "facts_established_by_provided_sources"):
        assert result["reference_annotations"][key] == case[key]


def test_explicit_packet_absence_needs_no_fabricated_normative_anchor():
    case = legacy_case()
    case.update(answerability="insufficient", alternative_minimal_complete_evidence_sets=[],
                required_claims=[{"claim_id": "absence", "text": "Correction absent from supplied sources",
                                  "evidence_unit_ids": []}],
                packet_scope_evidence={"manifest_sha256": "frozen", "question_quote": "Correction not supplied"})
    result = normalize_case(case, "batch1", {"batch1::u4"})
    assert result["required_claims"][0]["evidence_unit_ids"] == []
    assert result["alternative_complete_evidence_sets"] == []
    assert result["reference_annotations"]["packet_scope_evidence"] == case["packet_scope_evidence"]
    assert result["facts"] == {}
