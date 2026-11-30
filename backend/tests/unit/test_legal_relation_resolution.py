"""AJ-05: unknown relation targets are resolved only with quoted evidence."""

import pytest

from atenex_nova.legal_evidence.application.build_bundle import build_bundle
from atenex_nova.legal_evidence.application.resolve_relation_targets import (
    RelationResolution,
    apply_relation_resolutions,
)
from atenex_nova.legal_evidence.domain.models import (
    InstrumentVersion,
    LegalPassage,
    LegalRelation,
)


def passage(pid, text, generation="g"):
    return LegalPassage(pid, "s", generation, InstrumentVersion("v-" + pid, "law", "sha"),
                        "x", 0, len(text), text)


INVENTORY = {
    "art283": passage("art283", "decidirá siguiendo el trámite previsto en el artículo 274"),
    "art274": passage("art274", "3. El Juez se pronunciará previa realización de una audiencia"),
    "art268": passage("art268", "superior a cinco años"),
    "other": passage("other", "texto ajeno", generation="other-generation"),
}
RELATIONS = (
    LegalRelation("R04", "art283", None, "refers_to", "art283", "artículo 274", True, "CPP 274"),
    LegalRelation("R02", "art268", None, "replaces", "art268", "superior a cinco", True, "268 previo"),
    LegalRelation("N02", "art283", None, "refers_to", "art283", "trámite", True, "Calendario Oficial"),
    LegalRelation("DONE", "art283", "art268", "refers_to", "art283", "trámite", True, "268"),
)


def resolved(target="art274", quote="previa realización de una audiencia", **changes):
    values = dict(relation_id="R04", status="resolved", reason="nota editorial", target_id=target,
                  target_quote=quote, scope_note="numeral 3")
    values.update(changes)
    return RelationResolution(**values)


def test_resolved_target_is_attached_and_the_rest_keep_their_reason():
    report = apply_relation_resolutions(RELATIONS, [
        resolved(),
        RelationResolution("R02", "located_outside_generation", "texto solo en otra edición"),
        RelationResolution("N02", "unresolved", "instrumento ausente del corpus"),
    ], INVENTORY)
    by_id = {r.id: r for r in report.relations}
    assert by_id["R04"].target_id == "art274"
    assert by_id["R04"].scope.endswith("Destino resuelto (AJ-05): numeral 3")
    assert by_id["R04"].target_literal == "CPP 274" and by_id["R04"].reviewed
    assert by_id["R02"] == RELATIONS[1] and by_id["N02"] == RELATIONS[2]
    assert by_id["DONE"] == RELATIONS[3]
    assert (report.resolved, report.located_outside_generation, report.unresolved) == (
        ("R04",), ("R02",), ("N02",))
    assert report.untouched_unresolved == ()
    assert [r.id for r in report.relations] == [r.id for r in RELATIONS]


def test_relations_without_any_resolution_are_reported_untouched():
    report = apply_relation_resolutions(RELATIONS, [resolved()], INVENTORY)
    assert report.untouched_unresolved == ("R02", "N02")
    assert RELATIONS[0].target_id is None  # inputs are never mutated


@pytest.mark.parametrize(("resolution", "message"), [
    (resolved(quote="texto que el destino no contiene"), "does not contain the quoted evidence"),
    (resolved(target="missing"), "must exist in the inventory"),
    (resolved(target="other", quote="texto ajeno"), "another snapshot or generation"),
    (resolved(target="art283", quote="trámite"), "its own source"),
    (resolved(relation_id="DONE", target="art274"), "overwrite a reviewed relation target"),
    (resolved(relation_id="UNKNOWN"), "unknown relation"),
])
def test_unsupported_resolutions_are_rejected(resolution, message):
    with pytest.raises(ValueError, match=message):
        apply_relation_resolutions(RELATIONS, [resolution], INVENTORY)


def test_duplicate_resolutions_are_rejected():
    with pytest.raises(ValueError, match="Duplicate resolution"):
        apply_relation_resolutions(RELATIONS, [resolved(), resolved()], INVENTORY)


@pytest.mark.parametrize("arguments", [
    dict(relation_id="R04", status="resolved", reason="x", target_id=None, target_quote="q"),
    dict(relation_id="R04", status="resolved", reason="x", target_id="art274", target_quote=" "),
    dict(relation_id="R04", status="unresolved", reason="x", target_id="art274"),
    dict(relation_id="R04", status="located_outside_generation", reason="x", target_id="art274"),
    dict(relation_id="R04", status="unresolved", reason=" "),
])
def test_resolution_contract(arguments):
    with pytest.raises(ValueError):
        RelationResolution(**arguments)


def test_expansion_reaches_resolved_target_and_keeps_unresolved_visible():
    arguments = dict(query_id="q", snapshot_id="s", generation_id="g", candidates=["art283"],
                     inventory={k: v for k, v in INVENTORY.items() if k != "other"},
                     count_tokens=lambda ps: len(ps), tokenizer_id="t", token_budget=10)
    before = build_bundle(relations=RELATIONS[:1] + RELATIONS[2:3], **arguments)
    assert [p.id for p in before.passages] == ["art283"]
    assert sum(i.kind == "unresolved_reference" for i in before.issues) == 2
    report = apply_relation_resolutions(RELATIONS[:1] + RELATIONS[2:3], [
        resolved(), RelationResolution("N02", "unresolved", "instrumento ausente")], INVENTORY)
    after = build_bundle(relations=report.relations, **arguments)
    assert [p.id for p in after.passages] == ["art283", "art274"]
    unresolved = [i.detail for i in after.issues if i.kind == "unresolved_reference"]
    assert unresolved == ["Calendario Oficial"]
