"""A generated draft and its source anchors, without legal truth certification."""

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Literal


def _text(value: str) -> bool:
    return isinstance(value, str) and bool(value.strip())


@dataclass(frozen=True)
class DraftCitation:
    passage_id: str
    quote: str

    def __post_init__(self) -> None:
        # Blank quotations are retained as invalid citations by the verifier.
        if not _text(self.passage_id) or not isinstance(self.quote, str):
            raise ValueError("Citation requires a passage ID and literal string")


@dataclass(frozen=True)
class ResponseClaim:
    id: str
    text: str
    citations: tuple[DraftCitation, ...] = ()

    def __post_init__(self) -> None:
        if not _text(self.id) or not _text(self.text):
            raise ValueError("Claim identity and text cannot be empty")
        if type(self.citations) is not tuple or any(not isinstance(c, DraftCitation) for c in self.citations):
            raise ValueError("Claim citations must be an immutable typed sequence")


@dataclass(frozen=True)
class ResponseDraft:
    query_id: str
    bundle_hash: str
    answer: str
    claims: tuple[ResponseClaim, ...]
    insufficiency: str | None = None

    def __post_init__(self) -> None:
        if not _text(self.query_id) or not _text(self.bundle_hash) or not isinstance(self.answer, str):
            raise ValueError("Draft requires query, bundle and answer identity")
        if type(self.claims) is not tuple or any(not isinstance(c, ResponseClaim) for c in self.claims):
            raise ValueError("Draft claims must be an immutable typed sequence")
        if len({c.id for c in self.claims}) != len(self.claims):
            raise ValueError("Duplicate claim identity")
        if self.insufficiency is not None and not _text(self.insufficiency):
            raise ValueError("Insufficiency must be nonempty text or unknown")

    @property
    def content_hash(self) -> str:
        body = json.dumps(asdict(self), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(body.encode()).hexdigest()


@dataclass(frozen=True)
class CitationLocation:
    passage_id: str
    snapshot_id: str
    generation_id: str
    version_id: str
    source_sha256: str
    extraction_id: str
    start: int
    end: int
    original_quote: str
    match_kind: Literal["exact", "whitespace_only"]


CitationStatus = Literal["exact", "whitespace_only", "ambiguous", "invalid_quote", "outside_bundle"]


@dataclass(frozen=True)
class CitationCheck:
    citation_index: int
    requested: DraftCitation
    status: CitationStatus
    locations: tuple[CitationLocation, ...]


@dataclass(frozen=True)
class ClaimCitationCheck:
    claim_id: str
    citations: tuple[CitationCheck, ...]
    has_unique_anchors: bool
    semantic_support: Literal["not_evaluated"] = "not_evaluated"


@dataclass(frozen=True)
class ResponseCitationCheck:
    query_id: str
    bundle_hash: str
    response_hash: str
    whitespace_equivalence_enabled: bool
    claims: tuple[ClaimCitationCheck, ...]
    # None for no listed claims. This never covers unlisted claims in answer prose.
    listed_claims_have_unique_anchors: bool | None
    prose_claim_coverage: Literal["not_evaluated"] = "not_evaluated"
    legal_correctness: Literal["not_evaluated"] = "not_evaluated"
