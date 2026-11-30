"""Contracts for checking an explicit, reviewed evidence plan.

These contracts do not infer legal requirements from a question. A complete
chain means complete relative to its reviewed plan, never universal sufficiency.
"""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class EvidencePlan:
    query_id: str
    snapshot_id: str
    generation_id: str
    review_id: str | None
    alternatives: tuple[frozenset[str], ...]
    required_fact_ids: frozenset[str] = frozenset()
    check_temporal_scope: bool = False

    def __post_init__(self) -> None:
        if not all((self.query_id, self.snapshot_id, self.generation_id)):
            raise ValueError("Plan identity cannot be empty")
        if any(not chain or any(not item for item in chain) for chain in self.alternatives):
            raise ValueError("Evidence alternatives must be nonempty")
        if len(set(self.alternatives)) != len(self.alternatives):
            raise ValueError("Duplicate evidence alternatives")


@dataclass(frozen=True)
class EvidenceGap:
    kind: str
    target_id: str
    detail: str = ""


@dataclass(frozen=True)
class ChainAssessment:
    evidence_ids: tuple[str, ...]
    gaps: tuple[EvidenceGap, ...]


@dataclass(frozen=True)
class EvidenceAssessment:
    query_id: str
    bundle_hash: str
    review_id: str | None
    status: Literal["covered_by_plan", "incomplete", "unknown"]
    chains: tuple[ChainAssessment, ...]
    common_gaps: tuple[EvidenceGap, ...]
    covered_alternative_indices: tuple[int, ...]
