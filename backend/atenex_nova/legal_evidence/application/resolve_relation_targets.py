"""Attach documented targets to reviewed relations whose destination was unknown.

A resolution is data produced outside this module (document, span and quote). This
use case only verifies that the proposed target exists in the same generation and
contains the quoted text, then returns new relation objects. Relations that cannot
be resolved keep ``target_id=None`` and their reason; nothing is invented and an
already reviewed target is never overwritten.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Literal

from atenex_nova.legal_evidence.domain.models import LegalPassage, LegalRelation

ResolutionStatus = Literal["resolved", "located_outside_generation", "unresolved"]


@dataclass(frozen=True)
class RelationResolution:
    relation_id: str
    status: ResolutionStatus
    reason: str
    target_id: str | None = None
    target_quote: str = ""
    scope_note: str = ""

    def __post_init__(self) -> None:
        if not self.relation_id or not self.reason.strip():
            raise ValueError("A resolution needs a relation and a reason")
        if self.status == "resolved":
            if not self.target_id or not self.target_quote.strip():
                raise ValueError("A resolved target needs a passage and its quoted evidence")
        elif self.target_id is not None:
            raise ValueError("Only a resolved relation may carry a target passage")


@dataclass(frozen=True)
class RelationResolutionReport:
    relations: tuple[LegalRelation, ...]
    resolved: tuple[str, ...]
    located_outside_generation: tuple[str, ...]
    unresolved: tuple[str, ...]
    untouched_unresolved: tuple[str, ...]


def apply_relation_resolutions(
    relations: Sequence[LegalRelation],
    resolutions: Sequence[RelationResolution],
    inventory: Mapping[str, LegalPassage],
) -> RelationResolutionReport:
    by_id = {relation.id: relation for relation in relations}
    if len(by_id) != len(relations):
        raise ValueError("Duplicate relation identities")
    proposals = {resolution.relation_id: resolution for resolution in resolutions}
    if len(proposals) != len(resolutions):
        raise ValueError("Duplicate resolution for one relation")
    if not proposals.keys() <= by_id.keys():
        raise ValueError("Resolution names an unknown relation")
    output: list[LegalRelation] = []
    groups: dict[str, list[str]] = {"resolved": [], "located_outside_generation": [], "unresolved": []}
    untouched: list[str] = []
    for relation in relations:
        proposal = proposals.get(relation.id)
        if proposal is None:
            if relation.target_id is None:
                untouched.append(relation.id)
            output.append(relation)
            continue
        if relation.target_id is not None:
            raise ValueError("Refusing to overwrite a reviewed relation target")
        groups[proposal.status].append(relation.id)
        if proposal.status != "resolved":
            output.append(relation)
            continue
        source = inventory.get(relation.source_id)
        target = inventory.get(proposal.target_id or "")
        if source is None or target is None:
            raise ValueError("Resolved relation endpoints must exist in the inventory")
        if (target.snapshot_id, target.generation_id) != (source.snapshot_id, source.generation_id):
            raise ValueError("Resolved target belongs to another snapshot or generation")
        if target.id == source.id:
            raise ValueError("A relation cannot resolve to its own source")
        if proposal.target_quote not in target.text:
            raise ValueError("Target passage does not contain the quoted evidence")
        scope = relation.scope if not proposal.scope_note else (
            relation.scope + " | Destino resuelto (AJ-05): " + proposal.scope_note)
        output.append(replace(relation, target_id=target.id, scope=scope))
    return RelationResolutionReport(
        tuple(output), tuple(groups["resolved"]), tuple(groups["located_outside_generation"]),
        tuple(groups["unresolved"]), tuple(untouched))
