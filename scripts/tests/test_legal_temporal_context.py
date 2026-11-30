import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from atenex_nova.legal_evidence.domain.models import InstrumentVersion, LegalPassage
from legal_temporal_context import (
    choose_unit_cover,
    question_temporal_projection,
    reviewed_temporal_context,
    temporal_context,
)


def fixture():
    unit = {"unit_id": "rule", "source_sha256": "source", "extraction_sha256": "extract",
            "raw_char_start": 10, "raw_char_end": 16, "quote": "ABCDEF"}
    fact = {"fact_id": "f", "subject_bindings": [{"unit_id": "rule"}],
            "evidence_unit_ids": ["rule"], "support_only_unit_ids": [],
            "hard_filter_allowed": False, "overwrite_valid_time": False,
            "applicability_to_case": "unknown", "end_date": None, "end_status": "unknown",
            "temporal_role": "publication", "assertion": "fecha documental",
            "observed_date": "2023-11-22", "formal_onset_candidate": None,
            "date_arithmetic": None, "scope_limit": "one clause only"}
    passage = LegalPassage("a", "s", "g", InstrumentVersion("v", "i", "source"),
                           "extract", 10, 14, "ABCD")
    return {"facts": [fact], "evidence_units": [unit]}, passage


def test_missing_one_character_cannot_expose_temporal_assertion():
    metadata, a = fixture()
    b = replace(a, id="b", start=14, end=15, text="E")
    visible, diagnostic = temporal_context(metadata, [a, b])
    assert not visible
    assert diagnostic == [{"fact_id": "f", "kind": "temporal_proof_not_packed", "missing_unit_ids": ["rule"]}]


def test_overlapping_windows_can_jointly_supply_complete_exact_proof():
    metadata, a = fixture()
    b = replace(a, id="b", start=12, end=16, text="CDEF")
    visible, diagnostic = temporal_context(metadata, [a, b])
    assert not diagnostic
    assert len(visible) == 1
    assert visible[0]["applicability_to_case"] == "unknown"
    assert visible[0]["formal_onset_candidate"] is None
    assert visible[0]["subject_intersections"][0]["packed_intersections"] == [
        {"passage_id": "a", "start": 10, "end": 14}, {"passage_id": "b", "start": 12, "end": 16}]


@pytest.mark.parametrize("wrong", ["source", "extraction"])
def test_another_source_or_extraction_cannot_complete_proof(wrong):
    metadata, a = fixture()
    b = replace(a, id="b", start=12, end=16, text="CDEF")
    b = replace(b, version=replace(b.version, source_sha256="other")) if wrong == "source" else replace(b, extraction_id="other")
    assert not temporal_context(metadata, [a, b])[0]


def test_quote_tampering_is_not_a_successful_interval_match():
    metadata, a = fixture()
    with pytest.raises(ValueError, match="proof text differs"):
        temporal_context(metadata, [replace(a, text="XXXX")])


def test_proof_cover_prefers_existing_exact_anchor_without_creating_passages():
    metadata, a = fixture()
    exact = replace(a, id="exact", start=10, end=16, text="ABCDEF")
    wider = replace(a, id="wide", start=9, end=17, text="xABCDEFx")
    assert choose_unit_cover(metadata["evidence_units"][0], [a, wider, exact]) == ["exact"]


def test_proof_cover_retains_gap_instead_of_filling_it_with_nearby_source():
    metadata, a = fixture()
    b = replace(a, id="b", start=15, end=16, text="F")
    assert choose_unit_cover(metadata["evidence_units"][0], [a, b]) is None
    b = replace(b, start=14, end=16, text="EF")
    assert choose_unit_cover(metadata["evidence_units"][0], [a, b]) == ["a", "b"]


def registry_fixture():
    metadata, a = fixture()
    group = {**metadata["facts"][0], "group_id": "g", "subject_unit_id": "rule",
             "required_all_of_unit_ids": ["rule"], "assertion": "MATERIAL OUTCOME MUST NOT LEAK"}
    identity = {"unit_id": "rule", "container_instrument": "law", "documentary_role": "outer_article",
                "target_instrument_or_article": None}
    return {"evidence_units": metadata["evidence_units"], "groups": [group], "identities": [identity]}, a


def test_reviewed_projection_requires_full_proof_and_never_copies_material_assertion():
    registry, a = registry_fixture()
    assert reviewed_temporal_context(registry, [a])[0] == []
    a = replace(a, end=16, text="ABCDEF")
    visible, diagnostic = reviewed_temporal_context(registry, [a])
    assert not diagnostic
    assert len(visible) == 1
    assert "MATERIAL" not in str(visible)
    assert visible[0]["observed_date"] == "2023-11-22"
    assert visible[0]["subject_intersections"] == [["a", 10, 16]]


def test_missing_identity_suppresses_even_a_complete_source_quote():
    registry, a = registry_fixture()
    registry["identities"] = []
    visible, diagnostics = reviewed_temporal_context(registry, [replace(a, end=16, text="ABCDEF")])
    assert visible == []
    assert diagnostics[0]["kind"] == "temporal_identity_missing"


def test_question_projection_preserves_disputed_modality_without_interpretation():
    case = {"temporal_mentions": [{"type": "claimed_date", "assertion_mode": "disputed",
        "anchor": {"quote": "ayer", "raw_char_start": 0, "raw_char_end": 4},
        "date": {"iso_date": None, "precision": "relative"}, "interpretation": "DO NOT COPY"}]}
    projection = question_temporal_projection(case)
    assert projection["mentions"][0]["assertion_mode"] == "disputed"
    assert projection["governing_event"] == "unknown"
    assert "DO NOT COPY" not in str(projection)
