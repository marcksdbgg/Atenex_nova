"""Legal scope stays unknown unless supported; missing dependencies stay visible."""

from dataclasses import replace
from datetime import date

import pytest

from atenex_nova.legal_evidence.application.build_bundle import build_bundle
from atenex_nova.legal_evidence.domain.models import (
    InstrumentVersion,
    LegalPassage,
    LegalRelation,
    TimeWindow,
)


def passage(name: str, text: str = "Texto y excepción") -> LegalPassage:
    return LegalPassage(name, "snapshot", "gen", InstrumentVersion("v", "law", "sha"),
                        "extract", 0, len(text), text)


def bundle(inventory, edges=(), **overrides):
    return build_bundle(query_id="q", snapshot_id="snapshot", generation_id="gen", candidates=["a"],
                        inventory=inventory, relations=edges, count_tokens=lambda ps: len(ps) * 10,
                        tokenizer_id="test-counter", token_budget=overrides.pop("token_budget", 100), **overrides)


def test_unknown_dates_preserved_and_hash_independent_of_generator():
    a = passage("a")
    first = bundle({"a": a})
    assert first.passages == (a,)
    assert {issue.kind for issue in first.issues} == {"valid_time_unknown", "recorded_time_unknown"}
    assert first.content_hash == bundle({"a": a}).content_hash


def test_supported_temporal_boundaries_are_half_open_without_infinite_nulls():
    window = TimeWindow(date(2020, 1, 1), date(2021, 1, 1), ("evidence",))
    assert window.assess(date(2020, 1, 1)) == "compatible"
    assert window.assess(date(2021, 1, 1)) == "outside"
    assert replace(window, end=None).assess(date(2021, 1, 1)) == "unknown"
    assert replace(window, provenance_ids=()).assess(date(1900, 1, 1)) == "unknown"


def test_reviewed_exception_expands_and_cycle_is_bounded():
    inventory = {name: passage(name) for name in "ab"}
    edges = [LegalRelation("ab", "a", "b", "exception", "a", "excepción", True),
             LegalRelation("ba", "b", "a", "refers_to", "b", "Texto", True)]
    result = bundle(inventory, edges)
    assert [p.id for p in result.passages] == ["a", "b"]
    assert len(result.relations) == 2


def test_missing_or_unreviewed_edge_never_invents_target():
    a = passage("a")
    edges = [LegalRelation("unresolved", "a", None, "refers_to", "a", "Texto", True, "artículo ausente"),
             LegalRelation("unreviewed", "a", "b", "exception", "a", "Texto", False)]
    result = bundle({"a": a}, edges)
    assert {i.kind for i in result.issues} >= {"unresolved_reference", "unreviewed_relation"}
    assert result.passages == (a,)


def test_budget_loss_is_explicit_and_not_sufficiency():
    inventory = {name: passage(name) for name in "ab"}
    edge = LegalRelation("ab", "a", "b", "exception", "a", "Texto", True)
    result = bundle(inventory, [edge], token_budget=10)
    assert [p.id for p in result.passages] == ["a"]
    assert {i.kind for i in result.issues} >= {"evidence_budget", "dependency_not_packed"}


def test_incorrect_relation_quote_and_generation_are_rejected():
    a, b = passage("a"), passage("b")
    edge = LegalRelation("ab", "a", "b", "exception", "a", "inventado", True)
    assert bundle({"a": a, "b": b}, [edge]).passages == (a,)
    with pytest.raises(ValueError, match="Mixed"):
        bundle({"a": replace(a, generation_id="other")})


def test_depth_and_node_limits_record_unvisited_dependencies():
    inventory = {name: passage(name) for name in "abc"}
    edges = [LegalRelation("ab", "a", "b", "refers_to", "a", "Texto", True),
             LegalRelation("bc", "b", "c", "exception", "b", "Texto", True)]
    assert "depth_budget" in {i.kind for i in bundle(inventory, edges, max_depth=0).issues}
    assert "node_budget" in {i.kind for i in bundle(inventory, edges, max_nodes=1).issues}
