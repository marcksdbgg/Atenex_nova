"""One mapping from answers (fresh or reloaded from history) to the public ``AnswerResponse``.

Used by ``POST /queries/answer`` and ``GET /answers/{id}``, so both expose the same fields: literal quotes on
sentence-id citations, and the claims and verification decision derived from ``evidence_trace.sentence_citations``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from atenex_nova.domain.entities.answer import Answer
from atenex_nova.domain.entities.citation import Citation
from atenex_nova.domain.entities.evidence_item import EvidenceItem
from atenex_nova.domain.services.sentence_citation import BASIS_OWN_KNOWLEDGE, claim_basis
from atenex_nova.presentation.api.dto.schemas import (
    AnswerClaimResponse,
    AnswerDiscrepancyResponse,
    AnswerResponse,
    AnswerVerificationResponse,
    CitationResponse,
    QueryHitResponse,
    compact_evidence_metadata,
)


def citation_response(citation: Citation) -> CitationResponse:
    return CitationResponse(
        id=citation.id,
        answer_id=citation.answer_id,
        document_id=citation.document_id,
        page_number=citation.page_number,
        node_id=citation.node_id,
        char_start=citation.char_start,
        char_end=citation.char_end,
        snippet=citation.snippet,
        bbox=citation.bbox,
        heading_path=citation.heading_path,
        page_asset_path=citation.page_asset_path,
        quote=citation.quote,
        claim_index=citation.claim_index,
        sentence_ids=list(citation.sentence_ids),
        anchor=citation.anchor,
        source_id=citation.source_id,
    )


def evidence_response(item: EvidenceItem) -> QueryHitResponse:
    return QueryHitResponse(
        id=item.id,
        source_type=item.source_type,
        source_id=item.source_id,
        document_id=item.document_id,
        title=item.title,
        snippet=item.snippet,
        score=item.score,
        rank=item.rank,
        page_number=item.page_number,
        metadata=compact_evidence_metadata(item.metadata),
    )


def _int_list(value: object) -> list[int]:
    return [int(v) for v in value if isinstance(v, int)] if isinstance(value, list) else []


def sentence_answer_details(
    evidence_trace: Mapping[str, Any] | None,
) -> tuple[list[AnswerClaimResponse] | None, AnswerVerificationResponse | None]:
    """Claims and verification of a sentence-id answer (``None, None`` for marker answers)."""
    trace = (evidence_trace or {}).get("sentence_citations")
    if not isinstance(trace, Mapping):
        return None, None
    shown = trace.get("shown_response")
    response = shown if isinstance(shown, Mapping) else trace.get("response")
    raw_verification = trace.get("verification")
    verification_data = raw_verification if isinstance(raw_verification, Mapping) else None

    claims: list[AnswerClaimResponse] | None = None
    raw_claims = response.get("claims") if isinstance(response, Mapping) else None
    if isinstance(raw_claims, list):
        unanchored = set(_int_list(verification_data.get("unanchored_claim_indices"))) if verification_data else set()
        v3 = trace.get("contract") == "sentence_ids_v3"
        claims = []
        for index, claim in enumerate(raw_claims):
            if not isinstance(claim, Mapping) or not isinstance(claim.get("text"), str):
                continue
            citations = claim.get("citations")
            anchored: bool | None = None
            if verification_data is not None:
                # an enforced response keeps only anchored claims; a reported one is checked by index
                anchored = True if isinstance(shown, Mapping) else index not in unanchored
            basis = claim_basis(claim) if v3 else None
            if basis == BASIS_OWN_KNOWLEDGE:
                anchored = None  # own knowledge is declared, not verified against the passages
            claims.append(AnswerClaimResponse(index=index, text=claim["text"],
                                              citation_count=len(citations) if isinstance(citations, list) else 0,
                                              anchored=anchored, basis=basis))

    verification: AnswerVerificationResponse | None = None
    if verification_data is not None:
        insufficiency = response.get("insufficiency") if isinstance(response, Mapping) else None
        ratio = verification_data.get("anchored_claim_ratio")
        verification = AnswerVerificationResponse(
            mode=str(trace.get("verification_mode") or "report"),
            decision=str(verification_data.get("decision") or "abstain"),
            anchored_claim_ratio=float(ratio) if isinstance(ratio, int | float) else None,
            claims=int(verification_data.get("claims") or 0),
            anchored_claims=int(verification_data.get("anchored_claims") or 0),
            reasons=[str(reason) for reason in verification_data.get("reasons") or []],
            discrepancies=[
                AnswerDiscrepancyResponse(
                    claim_index=int(item.get("claim_index", 0)),
                    category=str(item.get("category", "")),
                    passages=[str(p) for p in item.get("passages") or []],
                    values=[[str(v) for v in values] for values in item.get("values") or []],
                )
                for item in verification_data.get("discrepancies") or []
                if isinstance(item, Mapping)
            ],
            insufficiency=insufficiency.strip() if isinstance(insufficiency, str) and insufficiency.strip() else None,
        )
    return claims, verification


def answer_response(
    *,
    answer: Answer,
    query_id: str,
    collection_id: str,
    query: str,
    normalized_query: str,
    language: str,
    intent: str,
    route_mode: str,
    route_reason: str,
    plan_type: str,
    citations: Iterable[Citation],
    evidence_items: Iterable[EvidenceItem],
) -> AnswerResponse:
    claims, verification = sentence_answer_details(answer.evidence_trace)
    return AnswerResponse(
        answer_id=answer.id,
        query_id=query_id,
        collection_id=collection_id,
        query=query,
        normalized_query=normalized_query,
        language=language,
        intent=intent,
        route_mode=route_mode,
        route_reason=route_reason,
        plan_type=plan_type,
        answer=answer.text,
        verdict=answer.verdict,
        grounding_score=answer.grounding_score,
        prompt_version=answer.prompt_version,
        verification_issues=answer.verification_issues,
        evidence_trace=answer.evidence_trace,
        full_prompt=answer.full_prompt,
        input_token_count=answer.input_token_count,
        output_token_count=answer.output_token_count,
        chat_history_used=answer.chat_history_used,
        chat_history_json=answer.chat_history_json,
        citations=[citation_response(citation) for citation in citations],
        evidence=[evidence_response(item) for item in evidence_items],
        claims=claims,
        verification=verification,
    )
