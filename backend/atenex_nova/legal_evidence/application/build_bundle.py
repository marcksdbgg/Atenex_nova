"""Build a bounded evidence bundle without asking a generator to select its sources."""

from collections import defaultdict, deque
from collections.abc import Callable, Collection, Mapping, Sequence
from datetime import date

from atenex_nova.legal_evidence.domain.models import (
    EvidenceIssue,
    LegalEvidenceBundle,
    LegalPassage,
    LegalRelation,
    TemporalReference,
)


def build_bundle(
    *,
    query_id: str,
    snapshot_id: str,
    generation_id: str,
    candidates: Sequence[str],
    inventory: Mapping[str, LegalPassage],
    relations: Sequence[LegalRelation],
    count_tokens: Callable[[tuple[LegalPassage, ...]], int],
    tokenizer_id: str,
    token_budget: int,
    fact_date: date | None = None,
    known_at: date | None = None,
    temporal_references: Sequence[TemporalReference] = (),
    expand: bool = True,
    max_depth: int = 3,
    max_nodes: int = 100,
    temporally_excluded: Collection[str] = (),
) -> LegalEvidenceBundle:
    """Keep unknown temporal scope, expand reviewed edges, expose every unmet edge.

    The inventory is supplied through an application boundary, not a DB dependency.
    Token counting includes the caller's exact serialization and must be deterministic.
    A complete reachable dependency group is preferred; if it cannot fit, retain its
    root when possible and explicitly report omitted dependencies. This does not
    certify sufficiency: the graph may itself be incomplete.

    ``temporally_excluded`` holds passages a caller removed with reviewed temporal
    metadata (see ``domain.temporal_resolution``). They are neither packed nor
    traversed, and each attempted use is reported as ``temporal_version_filtered``.
    The default keeps the previous behaviour byte for byte.
    """
    if token_budget < 1 or max_depth < 0 or max_nodes < 1:
        raise ValueError("Invalid expansion or packing limits")
    if any(key != value.id for key, value in inventory.items()):
        raise ValueError("Inventory key differs from passage identity")
    if len({relation.id for relation in relations}) != len(relations):
        raise ValueError("Duplicate relation identities")
    references = {ref.passage_id: ref for ref in temporal_references}
    if len(references) != len(temporal_references):
        raise ValueError("Duplicate passage temporal references")
    if not references.keys() <= inventory.keys():
        raise ValueError("Temporal references must identify inventory passages")
    if any(inventory[key].snapshot_id != snapshot_id or inventory[key].generation_id != generation_id
           for key in references):
        raise ValueError("Mixed snapshot or generation in temporal reference inventory")
    issues: list[EvidenceIssue] = []
    excluded = frozenset(temporally_excluded)
    outgoing: dict[str, list[LegalRelation]] = defaultdict(list)
    for relation in sorted(relations, key=lambda edge: edge.id):
        outgoing[relation.source_id].append(relation)
    selected: list[LegalPassage] = []
    selected_ids: set[str] = set()
    considered: set[str] = set()
    used_relations: dict[str, LegalRelation] = {}

    def lookup(passage_id: str) -> LegalPassage | None:
        passage = inventory.get(passage_id)
        if passage is not None and (passage.snapshot_id != snapshot_id or passage.generation_id != generation_id):
            raise ValueError("Mixed snapshot or generation in candidate/dependency inventory")
        return passage

    for candidate_id in dict.fromkeys(candidates):
        if candidate_id in selected_ids:
            continue
        queue = deque([(candidate_id, 0)])
        group: list[LegalPassage] = []
        seen: set[str] = set()
        while queue:
            passage_id, depth = queue.popleft()
            if passage_id in seen:
                continue
            seen.add(passage_id)
            if passage_id not in considered and len(considered) >= max_nodes:
                issues.append(EvidenceIssue("node_budget", candidate_id, passage_id))
                continue
            considered.add(passage_id)
            if passage_id in excluded:
                issues.append(EvidenceIssue("temporal_version_filtered", candidate_id, passage_id))
                continue
            passage = lookup(passage_id)
            if passage is None:
                issues.append(EvidenceIssue("missing_source", candidate_id, passage_id))
                continue
            if passage_id not in selected_ids:
                group.append(passage)
            if not expand:
                continue
            for relation in outgoing.get(passage_id, []):
                provenance = lookup(relation.evidence_id)
                if (not relation.reviewed or provenance is None or not relation.evidence_quote.strip()
                        or relation.evidence_quote not in provenance.text):
                    issues.append(EvidenceIssue("unreviewed_relation", passage_id, relation.target_id, relation.id))
                    continue
                used_relations[relation.id] = relation
                if relation.target_id is None:
                    issues.append(EvidenceIssue("unresolved_reference", passage_id, None, relation.target_literal))
                elif relation.kind == "conflict_candidate":
                    issues.append(EvidenceIssue("conflict_candidate", passage_id, relation.target_id, relation.id))
                    if depth < max_depth:
                        queue.append((relation.target_id, depth + 1))
                    elif relation.target_id not in seen:
                        issues.append(EvidenceIssue("depth_budget", passage_id, relation.target_id, relation.id))
                elif depth >= max_depth and relation.target_id not in seen:
                    issues.append(EvidenceIssue("depth_budget", passage_id, relation.target_id, relation.id))
                else:
                    queue.append((relation.target_id, depth + 1))
        proposed = tuple(selected + group)
        if count_tokens(proposed) <= token_budget:
            selected.extend(group)
            selected_ids.update(p.id for p in group)
        else:
            root = next((p for p in group if p.id == candidate_id), None)
            if root is not None and count_tokens((*selected, root)) <= token_budget:
                selected.append(root)
                selected_ids.add(root.id)
            for passage in group:
                if passage.id not in selected_ids:
                    issues.append(EvidenceIssue("evidence_budget", candidate_id, passage.id))
    for passage in selected:
        reference = references.get(passage.id)
        valid = passage.version.valid_time.assess(reference.comparison_date if reference else None)
        recorded = passage.version.recorded_time.assess(known_at)
        if valid != "compatible":
            issues.append(EvidenceIssue("valid_time_" + valid, passage.id))
        if recorded != "compatible":
            issues.append(EvidenceIssue("recorded_time_" + recorded, passage.id))
    # Expansion provenance may itself lie outside the pack: expose it, never claim closure.
    for relation in used_relations.values():
        if relation.evidence_id not in selected_ids:
            issues.append(EvidenceIssue("relation_provenance_not_packed", relation.source_id, relation.evidence_id, relation.id))
        if relation.target_id is not None and relation.target_id not in selected_ids:
            issues.append(EvidenceIssue("dependency_not_packed", relation.source_id, relation.target_id, relation.id))
    return LegalEvidenceBundle(
        query_id=query_id, snapshot_id=snapshot_id, generation_id=generation_id,
        fact_date=fact_date, known_at=known_at, passages=tuple(selected),
        relations=tuple(used_relations.values()), issues=tuple(dict.fromkeys(issues)),
        tokenizer_id=tokenizer_id, token_budget=token_budget, used_tokens=count_tokens(tuple(selected)),
        temporal_references=tuple(references[key] for key in sorted(references)),
    )
