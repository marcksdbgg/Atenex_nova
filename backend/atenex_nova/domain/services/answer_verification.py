"""Verification and abstention for evidence-grounded answers over any corpus (AJ-06 pieces, corpus-agnostic).

Input: a response in the shared shape ``{answer, claims[{text, citations[{passage_id, quote}]}], insufficiency}``
(v1 typed quotes, or v2 quotes rebuilt from sentence ids) and the passages that were actually supplied. Four checks:

1. **Citation verifier**: a citation is *anchored* when its passage was supplied and its quote is literal text of that
   passage up to whitespace runs (``resolve_quote(..., allow_whitespace=True)``). Matching after removing ALL
   whitespace is not an anchor: it may regroup digits (``1 2`` -> ``12``; AJ-03 gap G4).
2. **Numeric/polarity guard** on each anchored citation (``claim_quote_guard``); only *strong numeric* warnings
   (a claim number absent from the quote and from the whole passage, or digit regrouping) are used by the policy.
3. **Discrepancy candidates**: two anchored quotes of different passages cited for one claim that state disjoint
   numbers of the same category (deadline or amount). A candidate is a flag for the reader, never a resolution.
4. **Sufficiency/coverage signal** (no requirement list is available in general): parsed response, share of claims
   with at least one anchored citation, the model's own insufficiency declaration, and (optionally) a semantic
   claim-support judgement supplied by the caller.

The abstention policy maps these signals to ``answer`` | ``qualified`` | ``abstain``. ``qualified`` means the answer is
shown with its warnings or its declared insufficiency. Structural support is not semantic support: an anchored claim
can still misstate its quote. Defaults keep the pipeline unchanged (mode ``off``).

Contract v3 lets a claim declare that it rests on the model's own knowledge. Those claims (``own_knowledge_claims``)
are outside the citation checks: they need no citation, are not counted in the anchored ratio and are never removed
or turned into an abstention; they only make the decision ``qualified`` (``own_knowledge_claims``; with no passage
claim at all, ``own_knowledge_only``). Claims that rest on passages keep every check above.

Pure domain code: no I/O, no model.
"""

from __future__ import annotations

import os
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Literal

from atenex_nova.domain.services.claim_quote_guard import (
    ClaimQuoteWarning,
    guard_claim_against_quote,
    numbers,
)
from atenex_nova.domain.services.quote_anchor import resolve_quote

SupportLabel = Literal["full", "partial", "none", "unknown"]
Decision = Literal["answer", "qualified", "abstain"]

DEFAULT_ABSTENTION_MESSAGE = (
    "No puedo responder con respaldo verificable: los pasajes recuperados no sustentan una respuesta.")


class VerificationMode(StrEnum):
    OFF = "off"  # nothing computed (default, previous behaviour)
    REPORT = "report"  # assessment attached; response unchanged
    ENFORCE = "enforce"  # assessment attached; abstention applied and unanchored claims removed


@dataclass(frozen=True)
class VerificationPolicy:
    mode: VerificationMode = VerificationMode.OFF
    # Abstain when fewer than this share of the listed claims has an anchored citation (0 disables the rule;
    # a response without any anchored claim always abstains).
    min_anchored_claim_ratio: float = 0.5
    # Strong numeric warnings: False -> ``qualified``; True -> ``abstain``.
    abstain_on_strong_numeric: bool = False
    # Semantic judgements (when supplied): claims judged ``none`` on every anchored citation count as unsupported.
    use_semantic_support: bool = False
    abstention_message: str = DEFAULT_ABSTENTION_MESSAGE

    def __post_init__(self) -> None:
        if not 0 <= self.min_anchored_claim_ratio <= 1:
            raise ValueError("min_anchored_claim_ratio must be within [0, 1]")

    @classmethod
    def from_environment(cls, environ: Mapping[str, str] | None = None) -> VerificationPolicy:
        """``ATENEX_ANSWER_VERIFICATION`` (off|report|enforce), ``ATENEX_ANSWER_MIN_ANCHORED_RATIO``,
        ``ATENEX_ANSWER_ABSTAIN_ON_STRONG_NUMERIC`` (true|false)."""
        env = os.environ if environ is None else environ
        mode = VerificationMode((env.get("ATENEX_ANSWER_VERIFICATION") or "off").strip().lower())
        ratio = float(env.get("ATENEX_ANSWER_MIN_ANCHORED_RATIO") or 0.5)
        strict = (env.get("ATENEX_ANSWER_ABSTAIN_ON_STRONG_NUMERIC") or "false").strip().lower() in {"1", "true", "yes"}
        return cls(mode=mode, min_anchored_claim_ratio=ratio, abstain_on_strong_numeric=strict)


@dataclass(frozen=True)
class CitationCheck:
    claim_index: int
    citation_index: int
    passage_id: str | None
    anchor: str  # exact | whitespace_only | all_whitespace_only | absent | passage_unavailable | malformed
    warnings: tuple[ClaimQuoteWarning, ...] = ()
    semantic_support: SupportLabel = "unknown"

    @property
    def anchored(self) -> bool:
        return self.anchor in {"exact", "whitespace_only"}

    @property
    def strong_numeric(self) -> bool:
        return any(w.strong for w in self.warnings)


@dataclass(frozen=True)
class DiscrepancyCandidate:
    claim_index: int
    category: str
    passages: tuple[str, str]
    values: tuple[tuple[str, ...], tuple[str, ...]]


@dataclass(frozen=True)
class AnswerAssessment:
    parsed: bool
    claims: int
    anchored_claims: int
    semantically_unsupported_claims: int
    citations: tuple[CitationCheck, ...]
    discrepancies: tuple[DiscrepancyCandidate, ...]
    insufficiency_declared: bool
    decision: Decision
    reasons: tuple[str, ...]
    unanchored_claim_indices: tuple[int, ...] = field(default_factory=tuple)
    judgement: Literal["not_a_correctness_judgement"] = "not_a_correctness_judgement"
    # Contract v3: claims declared as the model's own knowledge. Not part of ``claims`` nor of the anchored ratio.
    own_knowledge_claim_indices: tuple[int, ...] = field(default_factory=tuple)

    @property
    def anchored_claim_ratio(self) -> float | None:
        return None if self.claims == 0 else self.anchored_claims / self.claims

    def to_dict(self) -> dict[str, Any]:
        return {
            "parsed": self.parsed, "claims": self.claims, "anchored_claims": self.anchored_claims,
            "anchored_claim_ratio": self.anchored_claim_ratio,
            "semantically_unsupported_claims": self.semantically_unsupported_claims,
            "insufficiency_declared": self.insufficiency_declared, "decision": self.decision,
            "reasons": list(self.reasons), "unanchored_claim_indices": list(self.unanchored_claim_indices),
            "own_knowledge_claim_indices": list(self.own_knowledge_claim_indices),
            "citations": [{"claim_index": c.claim_index, "citation_index": c.citation_index,
                           "passage_id": c.passage_id, "anchor": c.anchor, "semantic_support": c.semantic_support,
                           "strong_numeric": c.strong_numeric,
                           "warnings": [{"kind": w.kind, "token": w.token, "category": w.category,
                                         "in_passage": w.in_passage, "strong": w.strong} for w in c.warnings]}
                          for c in self.citations],
            "discrepancies": [{"claim_index": d.claim_index, "category": d.category, "passages": list(d.passages),
                               "values": [list(v) for v in d.values]} for d in self.discrepancies],
            "judgement": self.judgement,
        }


def _claims(response: Mapping[str, Any]) -> list[Any]:
    claims = response.get("claims")
    return claims if isinstance(claims, list) else []


def _check_citation(claim_text: str, citation: object, passages: Mapping[str, str], claim_index: int,
                    citation_index: int) -> CitationCheck:
    if not (isinstance(citation, dict) and isinstance(citation.get("passage_id"), str)
            and isinstance(citation.get("quote"), str)):
        return CitationCheck(claim_index, citation_index, None, "malformed")
    passage_id, quote = citation["passage_id"], citation["quote"]
    text = passages.get(passage_id)
    if text is None:
        return CitationCheck(claim_index, citation_index, passage_id, "passage_unavailable")
    result = guard_claim_against_quote(claim_text, quote, text)
    anchor = result.quote_anchor
    if anchor in {"exact", "whitespace_only"} and not resolve_quote(text, quote, allow_whitespace=True):
        anchor = "absent"  # defensive: the guard and the resolver must agree
    return CitationCheck(claim_index, citation_index, passage_id, anchor, result.warnings)


def _values(quote: str, category: str) -> frozenset[str]:
    return frozenset(key for _, cat, keys in numbers(" ".join(quote.split())) if cat == category for key in keys)


def discrepancy_candidates(claim_index: int, cited: Sequence[tuple[str, str]]) -> list[DiscrepancyCandidate]:
    """Pairs of anchored quotes from different passages that state disjoint deadline or amount values."""
    found: list[DiscrepancyCandidate] = []
    for category in ("deadline", "amount"):
        by_passage: dict[str, frozenset[str]] = {}
        for passage_id, quote in cited:
            values = _values(quote, category)
            if values:
                by_passage[passage_id] = by_passage.get(passage_id, frozenset()) | values
        keys = sorted(by_passage)
        for i, first in enumerate(keys):
            for second in keys[i + 1:]:
                if not by_passage[first] & by_passage[second]:
                    found.append(DiscrepancyCandidate(claim_index, category, (first, second),
                                                      (tuple(sorted(by_passage[first])),
                                                       tuple(sorted(by_passage[second])))))
    return found


def assess_answer(response: Mapping[str, Any] | None, passages: Mapping[str, str], policy: VerificationPolicy,
                  semantic_support: Mapping[tuple[int, int], SupportLabel] | None = None, *,
                  own_knowledge_claims: Collection[int] = ()) -> AnswerAssessment:
    """Verify every listed claim and citation against the supplied passages and decide answer/qualified/abstain.

    ``passages`` maps the passage ids used in the response to their exact supplied text. ``semantic_support``
    (optional) maps (claim index, citation index) to a judgement produced by a separate judge port.
    ``own_knowledge_claims`` (contract v3) lists the claim indices declared as own knowledge: they are skipped by
    every citation check and reported apart; an answer that has them is never an abstention.
    """
    if not isinstance(response, Mapping):
        return AnswerAssessment(False, 0, 0, 0, (), (), False, "abstain", ("unparsed_response",))
    insufficiency = response.get("insufficiency")
    declared = isinstance(insufficiency, str) and bool(insufficiency.strip())
    checks: list[CitationCheck] = []
    discrepancies: list[DiscrepancyCandidate] = []
    anchored_claims = semantic_unsupported = 0
    claim_count = 0
    unanchored: list[int] = []
    strong = False
    exempt = set(own_knowledge_claims)
    own_knowledge: list[int] = []
    for ci, claim in enumerate(_claims(response)):
        if ci in exempt:
            own_knowledge.append(ci)
            continue
        if not isinstance(claim, dict) or not isinstance(claim.get("text"), str):
            claim_count += 1
            unanchored.append(ci)
            continue
        claim_count += 1
        raw_citations = claim.get("citations")
        citations: list[Any] = raw_citations if isinstance(raw_citations, list) else []
        claim_checks = []
        for ki, citation in enumerate(citations):
            check = _check_citation(claim["text"], citation, passages, ci, ki)
            if semantic_support and (ci, ki) in semantic_support:
                check = CitationCheck(check.claim_index, check.citation_index, check.passage_id, check.anchor,
                                      check.warnings, semantic_support[(ci, ki)])
            claim_checks.append(check)
        checks += claim_checks
        anchored = [c for c in claim_checks if c.anchored]
        if not anchored:
            unanchored.append(ci)
            continue
        anchored_claims += 1
        strong = strong or any(c.strong_numeric for c in anchored)
        if policy.use_semantic_support and all(c.semantic_support == "none" for c in anchored):
            semantic_unsupported += 1
        discrepancies += discrepancy_candidates(
            ci, [(c.passage_id or "", citations[c.citation_index]["quote"]) for c in anchored])
    reasons: list[str] = []
    supported = anchored_claims - semantic_unsupported
    decision: Decision
    if supported == 0 and own_knowledge:
        # v3: the model answered from its own knowledge. Shown, labelled and never an abstention; passage claims
        # without an anchor (if any) are reported and, under ``enforce``, removed.
        decision = "qualified"
        reasons.append("own_knowledge_claims" if claim_count else "own_knowledge_only")
        if declared:
            reasons.append("insufficiency_declared")
        if unanchored:
            reasons += ["no_anchored_claims", "unanchored_claims"]
    elif supported == 0:
        decision = "abstain"
        reasons.append("declared_insufficiency_without_anchored_claims" if declared else "no_anchored_claims")
    elif (policy.min_anchored_claim_ratio and supported / claim_count < policy.min_anchored_claim_ratio
          and not own_knowledge):
        decision = "abstain"
        reasons.append("anchored_claim_ratio_below_minimum")
    elif strong and policy.abstain_on_strong_numeric and not own_knowledge:
        decision = "abstain"
        reasons.append("strong_numeric_warning")
    else:
        decision = "answer"
        if declared:
            reasons.append("insufficiency_declared")
        if strong:
            reasons.append("strong_numeric_warning")
        if discrepancies:
            reasons.append("numeric_discrepancy_candidate")
        if unanchored:
            reasons.append("unanchored_claims")
        if semantic_unsupported:
            reasons.append("semantically_unsupported_claims")
        if own_knowledge:
            reasons.append("own_knowledge_claims")
        if reasons:
            decision = "qualified"
    return AnswerAssessment(True, claim_count, anchored_claims, semantic_unsupported, tuple(checks),
                            tuple(discrepancies), declared, decision, tuple(reasons), tuple(unanchored),
                            own_knowledge_claim_indices=tuple(own_knowledge))


def enforce(response: Mapping[str, Any] | None, assessment: AnswerAssessment,
            policy: VerificationPolicy) -> dict[str, Any]:
    """Response shown to the user under ``enforce``: abstention text, or the answer without unanchored claims.

    Nothing is rewritten: kept claims and quotes are the model's (or the system-copied) originals.
    """
    if assessment.decision == "abstain" or not isinstance(response, Mapping):
        declared = response.get("insufficiency") if isinstance(response, Mapping) else None
        reason = declared.strip() if isinstance(declared, str) and declared.strip() else ", ".join(assessment.reasons)
        return {"answer": policy.abstention_message, "claims": [], "insufficiency": reason,
                "verification_decision": "abstain"}
    drop = set(assessment.unanchored_claim_indices)
    kept = [c for i, c in enumerate(_claims(response)) if i not in drop]
    return {**response, "claims": kept, "verification_decision": assessment.decision}
