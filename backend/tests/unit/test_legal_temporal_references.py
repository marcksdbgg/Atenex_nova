"""Different provisions must not silently inherit the alleged fact date."""

from dataclasses import replace
from datetime import date

import pytest

from atenex_nova.legal_evidence.application.assess_evidence import assess_evidence
from atenex_nova.legal_evidence.application.build_bundle import build_bundle
from atenex_nova.legal_evidence.domain.assessment import EvidencePlan
from atenex_nova.legal_evidence.domain.models import (
    InstrumentVersion,
    LegalPassage,
    TemporalReference,
    TimeWindow,
)


def inventory():
    window = TimeWindow(date(2023, 11, 23), date(2024, 1, 1), ("fixture-interval",))
    version = InstrumentVersion("v", "fixture", "sha", window, window)
    return {key: LegalPassage(key, "s", "g", version, "extract", 0, 5, "Texto")
            for key in ("a", "b")}


def build(refs=(), *, candidates=("a", "b")):
    return build_bundle(
        query_id="q", snapshot_id="s", generation_id="g", candidates=candidates,
        inventory=inventory(), relations=(), count_tokens=lambda ps: len(ps),
        tokenizer_id="fixture", token_budget=10, fact_date=date(2020, 1, 1),
        known_at=date(2023, 12, 1), temporal_references=refs,
    )


def evaluate(bundle, alternatives=(frozenset({"a", "b"}),)):
    return assess_evidence(
        plan=EvidencePlan("q", "s", "g", "review", alternatives, check_temporal_scope=True),
        bundle=bundle, inventory=inventory(), retrieved_ids=frozenset(p.id for p in bundle.passages),
    )


def reference(key, kind="procedural_act", when=date(2023, 12, 1)):
    return TemporalReference(key, kind, when, ("fixture-event-selection",))


def test_fact_and_recorded_dates_cannot_substitute_missing_event():
    result = build()
    assert {(issue.kind, issue.source_id) for issue in result.issues} == {
        ("valid_time_unknown", "a"), ("valid_time_unknown", "b"),
    }
    assert result.fact_date == date(2020, 1, 1)
    assert evaluate(result).status == "incomplete"


def test_each_passage_uses_its_own_event_and_retains_outside_evidence():
    result = build((reference("a"), reference("b", "execution_start", date(2023, 11, 22))))
    assert {(issue.kind, issue.source_id) for issue in result.issues} == {("valid_time_outside", "b")}
    assert [p.id for p in result.passages] == ["a", "b"]
    assessed = evaluate(result)
    assert {(gap.kind, gap.target_id) for gap in assessed.chains[0].gaps} == {("valid_time_outside", "b")}
    assert evaluate(result, (frozenset({"a"}),)).status == "covered_by_plan"


@pytest.mark.parametrize("ref", [
    TemporalReference("a", "unknown", date(2023, 12, 1), ("basis",)),
    TemporalReference("a", "procedural_act", None, ("basis",)),
    TemporalReference("a", "procedural_act", date(2023, 12, 1)),
])
def test_missing_event_date_or_selection_basis_stays_unknown(ref):
    result = build((ref,), candidates=("a",))
    assert result.valid_time_at("a") is None
    assert evaluate(result, (frozenset({"a"}),)).status == "incomplete"


def test_explicit_fact_reference_and_event_identity_are_auditable():
    act = build((reference("a"),), candidates=("a",))
    fact = build((reference("a", "fact", date(2020, 1, 1)),), candidates=("a",))
    assert act.content_hash != fact.content_hash
    assert fact.valid_time_at("a") == fact.fact_date
    assert evaluate(act, (frozenset({"a"}),)).status == "covered_by_plan"
    assert evaluate(fact, (frozenset({"a"}),)).status == "incomplete"
    refs = (reference("a"), reference("b", "decision"))
    assert build(refs).content_hash == build(tuple(reversed(refs))).content_hash


def test_duplicate_and_unknown_passage_bindings_are_rejected():
    with pytest.raises(ValueError, match="Duplicate"):
        build((reference("a"), reference("a", "fact")))
    with pytest.raises(ValueError, match="inventory"):
        build((reference("absent"),))
    with pytest.raises(ValueError, match="Duplicate"):
        replace(build(), temporal_references=(reference("a"), reference("a")))
    with pytest.raises(ValueError, match="inventory"):
        evaluate(replace(build(), temporal_references=(reference("absent"),)))


def test_omitted_passage_still_has_its_explicit_reference_in_assessment():
    result = build((reference("a"), reference("b", "notification")), candidates=("a",))
    gaps = evaluate(result).chains[0].gaps
    assert [(gap.kind, gap.target_id) for gap in gaps] == [("retrieval_miss", "b")]


def test_unpacked_temporal_binding_cannot_cross_generations():
    sources = inventory()
    sources["b"] = replace(sources["b"], generation_id="old")
    with pytest.raises(ValueError, match="generation"):
        build_bundle(
            query_id="q", snapshot_id="s", generation_id="g", candidates=("a",),
            inventory=sources, relations=(), count_tokens=lambda ps: len(ps),
            tokenizer_id="fixture", token_budget=10, temporal_references=(reference("b"),),
        )
