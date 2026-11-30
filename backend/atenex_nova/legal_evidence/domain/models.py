"""Immutable legal evidence contracts. Calendar compatibility is not applicability."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import date
from typing import Literal


@dataclass(frozen=True)
class TimeWindow:
    """A half-open interval; missing boundaries remain unknown, not infinite."""

    start: date | None = None
    end: date | None = None
    provenance_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.start is not None and self.end is not None and self.start >= self.end:
            raise ValueError("Temporal interval must be nonempty")

    def assess(self, when: date | None) -> Literal["compatible", "outside", "unknown"]:
        if when is None or not self.provenance_ids:
            return "unknown"
        if (self.start is not None and when < self.start) or (self.end is not None and when >= self.end):
            return "outside"
        if self.start is None or self.end is None:
            return "unknown"
        return "compatible"


@dataclass(frozen=True)
class InstrumentVersion:
    id: str
    instrument_id: str
    source_sha256: str
    valid_time: TimeWindow = TimeWindow()
    recorded_time: TimeWindow = TimeWindow()
    territory: str | None = None
    authority_role: str = "unknown"


@dataclass(frozen=True)
class LegalPassage:
    id: str
    snapshot_id: str
    generation_id: str
    version: InstrumentVersion
    extraction_id: str
    start: int
    end: int
    text: str
    disposition_id: str | None = None
    page_start: int | None = None
    page_end: int | None = None

    def __post_init__(self) -> None:
        if not all((self.id, self.snapshot_id, self.generation_id, self.version.id, self.extraction_id)):
            raise ValueError("Passage identity cannot be empty")
        if self.start < 0 or self.end <= self.start or self.end - self.start != len(self.text):
            raise ValueError("Text must match the complete half-open source interval")
        if (self.page_start is None) != (self.page_end is None):
            raise ValueError("Both page bounds must be known or unknown")
        if self.page_start is not None and self.page_end is not None and not 1 <= self.page_start <= self.page_end:
            raise ValueError("Invalid physical page bounds")


RelationKind = Literal["refers_to", "defines", "exception", "replaces", "implements", "conflict_candidate"]


@dataclass(frozen=True)
class LegalRelation:
    id: str
    source_id: str
    target_id: str | None
    kind: RelationKind
    evidence_id: str
    evidence_quote: str
    reviewed: bool = False
    target_literal: str = ""
    scope: str = "unknown"


@dataclass(frozen=True)
class EvidenceIssue:
    kind: str
    source_id: str
    target_id: str | None = None
    detail: str = ""


TemporalEventKind = Literal[
    "fact", "procedural_act", "decision", "notification", "execution_start",
    "last_review_hearing", "deadline_start", "query", "unknown",
]


@dataclass(frozen=True)
class TemporalReference:
    """An explicit calendar comparison for one passage, not a rule of applicability.

    Basis IDs identify the upstream selection rationale. Their presence is not
    legal validation; the caller must preserve and review that rationale. Different
    provisions may require different events even within the same instrument.
    """

    passage_id: str
    event_kind: TemporalEventKind
    event_date: date | None
    selection_basis_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.passage_id or self.event_kind not in {
            "fact", "procedural_act", "decision", "notification", "execution_start",
            "last_review_hearing", "deadline_start", "query", "unknown",
        }:
            raise ValueError("Invalid temporal reference identity or event")
        if any(not value.strip() for value in self.selection_basis_ids):
            raise ValueError("Temporal selection basis cannot contain empty IDs")

    @property
    def comparison_date(self) -> date | None:
        if self.event_kind == "unknown" or not self.selection_basis_ids:
            return None
        return self.event_date


@dataclass(frozen=True)
class LegalEvidenceBundle:
    query_id: str
    snapshot_id: str
    generation_id: str
    fact_date: date | None
    known_at: date | None
    passages: tuple[LegalPassage, ...]
    relations: tuple[LegalRelation, ...]
    issues: tuple[EvidenceIssue, ...]
    tokenizer_id: str
    token_budget: int
    used_tokens: int
    temporal_references: tuple[TemporalReference, ...] = ()

    def __post_init__(self) -> None:
        if self.token_budget < 1 or not 0 <= self.used_tokens <= self.token_budget:
            raise ValueError("Invalid evidence budget")
        if len({p.id for p in self.passages}) != len(self.passages):
            raise ValueError("Duplicate passage IDs")
        if any(p.snapshot_id != self.snapshot_id or p.generation_id != self.generation_id for p in self.passages):
            raise ValueError("Mixed evidence generations")
        if len({ref.passage_id for ref in self.temporal_references}) != len(self.temporal_references):
            raise ValueError("Duplicate passage temporal references")

    def valid_time_at(self, passage_id: str) -> date | None:
        """Never fall back to fact_date or known_at for a missing event binding."""
        return next((ref.comparison_date for ref in self.temporal_references
                     if ref.passage_id == passage_id), None)

    def canonical_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                          default=lambda value: value.isoformat(), allow_nan=False)

    @property
    def content_hash(self) -> str:
        return hashlib.sha256(self.canonical_json().encode()).hexdigest()
