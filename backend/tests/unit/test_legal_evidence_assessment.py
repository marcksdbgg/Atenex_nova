"""Perturbations distinguish absence, retrieval, packing and alternative chains."""

from dataclasses import replace

import pytest

from atenex_nova.legal_evidence.application.assess_evidence import assess_evidence
from atenex_nova.legal_evidence.application.build_bundle import build_bundle
from atenex_nova.legal_evidence.domain.assessment import EvidencePlan
from atenex_nova.legal_evidence.domain.models import InstrumentVersion, LegalPassage, LegalRelation


def source(name):
    text = "Regla y excepción " + name
    return LegalPassage(name, "snapshot", "generation", InstrumentVersion("v", "law", "sha"),
                        "extraction", 0, len(text), text)


def assess(inventory_ids="abc", candidates="abc", alternatives=("ab",), budget=100, edges=(), **kwargs):
    inventory = {name: source(name) for name in inventory_ids}
    bundle = build_bundle(query_id="q", snapshot_id="snapshot", generation_id="generation",
                          candidates=list(candidates), inventory=inventory, relations=edges,
                          count_tokens=lambda ps: 10 * len(ps), tokenizer_id="test", token_budget=budget)
    plan = EvidencePlan("q", "snapshot", "generation", "review-v1",
                        tuple(frozenset(chain) for chain in alternatives))
    plan = replace(plan, **kwargs.pop("plan_changes", {}))
    return assess_evidence(plan=plan, bundle=bundle, inventory=inventory,
                           retrieved_ids=frozenset(candidates), **kwargs)


def kinds(result):
    return {gap.kind for chain in result.chains for gap in chain.gaps}


def test_complete_chain_and_removed_distractor_remain_covered():
    assert assess().status == "covered_by_plan"
    assert assess(inventory_ids="ab", candidates="ab").status == "covered_by_plan"


def test_source_removal_differs_from_retrieval_miss_and_packing_loss():
    absent = assess(inventory_ids="ac", candidates="ac")
    missed = assess(candidates="ac")
    budget = assess(budget=10)
    assert absent.status == missed.status == budget.status == "incomplete"
    assert kinds(absent) == {"missing_source"}
    assert kinds(missed) == {"retrieval_miss"}
    assert kinds(budget) == {"evidence_budget"}


def test_complete_alternative_prevents_false_abstention_when_first_loses_source():
    result = assess(inventory_ids="ac", candidates="ac", alternatives=("ab", "ac"))
    assert result.status == "covered_by_plan"
    assert result.covered_alternative_indices == (1,)
    assert result.chains[0].gaps[0].kind == "missing_source"


def test_facts_are_separate_and_resolve_only_when_supplied():
    changes = {"required_fact_ids": frozenset({"fact_date", "territory"})}
    result = assess(plan_changes=changes, known_fact_ids=frozenset({"territory"}))
    assert result.status == "incomplete"
    assert [(gap.kind, gap.target_id) for gap in result.common_gaps] == [("missing_fact", "fact_date")]
    assert assess(plan_changes=changes, known_fact_ids=frozenset({"fact_date", "territory"})).status == "covered_by_plan"


def test_corrupted_required_text_blocks_but_corrupted_distractor_does_not():
    assert kinds(assess(defective_passage_ids=frozenset({"b"}))) == {"defective_text"}
    assert assess(defective_passage_ids=frozenset({"c"})).status == "covered_by_plan"


def test_unknown_temporal_scope_only_blocks_the_track_that_requires_it():
    assert assess().status == "covered_by_plan"
    result = assess(plan_changes={"check_temporal_scope": True})
    assert result.status == "incomplete"
    assert kinds(result) == {"valid_time_unknown", "recorded_time_unknown"}


def test_conflict_candidate_is_not_resolved_by_packing_both_sources():
    edge = LegalRelation("conflict", "a", "b", "conflict_candidate", "a", "Regla", True)
    result = assess(edges=(edge,))
    assert result.status == "incomplete"
    assert kinds(result) == {"conflict_candidate"}


def test_unreviewed_or_absent_plan_does_not_certify_sufficiency():
    assert assess(plan_changes={"review_id": None}).status == "unknown"
    assert assess(alternatives=()).status == "unknown"
    with pytest.raises(ValueError, match="nonempty"):
        assess(alternatives=("",))


def test_snapshot_mismatch_and_stale_inventory_are_rejected():
    with pytest.raises(ValueError, match="identities"):
        assess(plan_changes={"generation_id": "old"})
    with pytest.raises(ValueError, match="inventory"):
        assess(defective_passage_ids=frozenset({"nonexistent"}))
