"""Locate evidence losses against a reviewed plan without generating legal claims."""

from collections.abc import Mapping, Set
from typing import Literal

from atenex_nova.legal_evidence.domain.assessment import (
    ChainAssessment,
    EvidenceAssessment,
    EvidenceGap,
    EvidencePlan,
)
from atenex_nova.legal_evidence.domain.models import LegalEvidenceBundle, LegalPassage


def assess_evidence(
    *,
    plan: EvidencePlan,
    bundle: LegalEvidenceBundle,
    inventory: Mapping[str, LegalPassage],
    retrieved_ids: Set[str],
    known_fact_ids: Set[str] = frozenset(),
    defective_passage_ids: Set[str] = frozenset(),
) -> EvidenceAssessment:
    """Check all alternative chains; a lost distractor cannot invalidate another.

    Inventory must be the complete manifest of this generation, not its retrieved
    subset. Only then can absence mean missing_source. Quality flags and facts
    come from explicit upstream checks, not model confidence. A reviewed plan is
    required even when every named passage happens to be present. Dataset gold
    plans may be supplied for evaluation only; do not inject them into retrieval.
    """
    if (plan.query_id, plan.snapshot_id, plan.generation_id) != (
        bundle.query_id, bundle.snapshot_id, bundle.generation_id
    ):
        raise ValueError("Plan and bundle identities differ")
    for key, item in inventory.items():
        if (key, item.snapshot_id, item.generation_id) != (
            item.id, bundle.snapshot_id, bundle.generation_id
        ):
            raise ValueError("Inventory identity or generation differs")
    if not retrieved_ids <= inventory.keys() or not defective_passage_ids <= inventory.keys():
        raise ValueError("Retrieval and quality flags must reference inventory passages")
    if not {ref.passage_id for ref in bundle.temporal_references} <= inventory.keys():
        raise ValueError("Temporal references must identify inventory passages")
    for item in bundle.passages:
        if inventory.get(item.id) != item:
            raise ValueError("Packed passage differs from the generation inventory")

    common = [EvidenceGap("missing_fact", fact) for fact in sorted(plan.required_fact_ids - known_fact_ids)]
    if not plan.review_id or not plan.review_id.strip():
        common.append(EvidenceGap("unreviewed_plan", plan.query_id))
    if not plan.alternatives:
        common.append(EvidenceGap("unknown_requirements", plan.query_id))
    packed = {passage.id: passage for passage in bundle.passages}
    chains: list[ChainAssessment] = []
    covered: list[int] = []
    for index, chain in enumerate(plan.alternatives):
        gaps: list[EvidenceGap] = []
        for passage_id in sorted(chain):
            passage = inventory.get(passage_id)
            if passage is None:
                gaps.append(EvidenceGap("missing_source", passage_id))
                continue
            if passage_id in defective_passage_ids:
                gaps.append(EvidenceGap("defective_text", passage_id))
            if passage_id not in packed:
                kind = "not_packed" if passage_id in retrieved_ids else "retrieval_miss"
                # Attribute budget loss only when the builder recorded it.
                if any(issue.kind == "evidence_budget" and issue.target_id == passage_id for issue in bundle.issues):
                    kind = "evidence_budget"
                gaps.append(EvidenceGap(kind, passage_id))
            if plan.check_temporal_scope:
                for label, window, when in (
                    ("valid_time", passage.version.valid_time, bundle.valid_time_at(passage_id)),
                    ("recorded_time", passage.version.recorded_time, bundle.known_at),
                ):
                    state = window.assess(when)
                    if state != "compatible":
                        gaps.append(EvidenceGap(label + "_" + state, passage_id))
        # A candidate conflict remains unresolved even if both passages fit. No
        # majority vote or date ordering is treated as a legal resolution.
        for issue in bundle.issues:
            if issue.source_id in chain and issue.kind in {
                "conflict_candidate", "unresolved_reference", "unreviewed_relation",
                "dependency_not_packed", "relation_provenance_not_packed", "depth_budget", "node_budget",
            }:
                gaps.append(EvidenceGap(issue.kind, issue.target_id or issue.source_id, issue.detail))
        distinct = tuple(dict.fromkeys(gaps))
        chains.append(ChainAssessment(tuple(sorted(chain)), distinct))
        if not distinct:
            covered.append(index)
    unknown_plan = any(gap.kind in {"unreviewed_plan", "unknown_requirements"} for gap in common)
    status: Literal["unknown", "covered_by_plan", "incomplete"]
    status = "unknown" if unknown_plan else "covered_by_plan" if covered and not common else "incomplete"
    return EvidenceAssessment(plan.query_id, bundle.content_hash, plan.review_id, status,
                              tuple(chains), tuple(common), tuple(covered))
