"""Typed surface warnings about a claim and the quotation offered for it.

A warning is a deterministic observation for a reviewer or for abstention logic.
It is never a correctness judgement, and the absence of warnings is never support:
the guard cannot read meaning, only compare literal numbers and a fixed marker list.
"""

from dataclasses import dataclass
from typing import Literal

GuardWarningKind = Literal[
    "passage_unavailable",
    "quote_not_anchored",
    "quote_digit_regrouping",
    "claim_number_absent_from_quote",
    "polarity_marker_only_in_claim",
    "polarity_marker_only_in_quote",
    "claim_without_citation",
]
NumberCategory = Literal["amount", "deadline", "article", "number"]
PolarityFamily = Literal["negation", "exception", "restriction"]
QuoteAnchorState = Literal[
    "exact", "whitespace_only", "all_whitespace_only", "absent", "passage_unavailable", "not_checked",
]


@dataclass(frozen=True)
class ClaimQuoteWarning:
    kind: GuardWarningKind
    # Literal number as written in the claim, or the polarity family concerned.
    token: str = ""
    category: NumberCategory | PolarityFamily | None = None
    # For a claim number missing from the quote: is it elsewhere in the passage?
    # None when the passage is unavailable or the question does not apply.
    in_passage: bool | None = None
    detail: str = ""


@dataclass(frozen=True)
class ClaimQuoteGuardResult:
    warnings: tuple[ClaimQuoteWarning, ...]
    quote_anchor: QuoteAnchorState
    judgement: Literal["not_a_correctness_judgement"] = "not_a_correctness_judgement"
    semantic_support: Literal["not_evaluated"] = "not_evaluated"
    # An empty warning list only means none of the listed surface patterns fired.
    absence_of_warnings_is_support: Literal[False] = False

    @property
    def needs_review(self) -> bool:
        return bool(self.warnings)


@dataclass(frozen=True)
class CitationGuardCheck:
    claim_id: str
    citation_index: int | None
    passage_id: str | None
    result: ClaimQuoteGuardResult


@dataclass(frozen=True)
class ResponseGuardReport:
    query_id: str
    bundle_hash: str
    response_hash: str
    checks: tuple[CitationGuardCheck, ...]
    judgement: Literal["not_a_correctness_judgement"] = "not_a_correctness_judgement"
    semantic_support: Literal["not_evaluated"] = "not_evaluated"
    legal_correctness: Literal["not_evaluated"] = "not_evaluated"
    absence_of_warnings_is_support: Literal[False] = False

    @property
    def warnings(self) -> tuple[tuple[str, int | None, ClaimQuoteWarning], ...]:
        return tuple((check.claim_id, check.citation_index, warning)
                     for check in self.checks for warning in check.result.warnings)

    @property
    def needs_review(self) -> bool:
        return any(check.result.warnings for check in self.checks)
