"""Literal quotes and the verification decision from the sentence-id contract to the public answer payload."""

from __future__ import annotations

import json
from typing import Any

import pytest

from atenex_nova.application.orchestrators.answer_orchestrator import AnswerOrchestrator
from atenex_nova.application.orchestrators.retrieval_orchestrator import SearchResult
from atenex_nova.application.policies.context_packing_policy import EvidencePack
from atenex_nova.domain.entities.answer import Answer
from atenex_nova.domain.entities.evidence_item import EvidenceItem
from atenex_nova.domain.entities.query import Query
from atenex_nova.presentation.api.mappers.answer_mapper import (
    answer_response,
    sentence_answer_details,
)
from atenex_nova.shared.config.settings import Settings

CHUNK = ("Código Procesal Civil, texto único ordenado vigente.\n\nLa apelación se interpone en el plazo de 3 días "
         "desde la notificación. El juez concede el recurso con efecto suspensivo cuando la ley lo dispone.\n")
OTHER = "El plazo para contestar la demanda es de 30 días hábiles contados desde el emplazamiento válido."


class _Gateway:
    def __init__(self, body: dict[str, Any] | str):
        self.body = body
        self.prompts: list[str] = []

    async def generate(self, prompt, max_tokens=2048, temperature=0.3, stop=None, *, json_schema=None):
        self.prompts.append(prompt)
        return self.body if isinstance(self.body, str) else json.dumps(self.body, ensure_ascii=False)


def _items() -> list[EvidenceItem]:
    return [
        EvidenceItem(id="e1", query_id="q", source_type="chunk", source_id="chunk-1", score=1.0, rank=1,
                     document_id="doc-1", page_number=3, title="Código Procesal",
                     snippet="La apelación se interpone en el plazo de 3 días", text=CHUNK,
                     metadata={"source_text": CHUNK, "heading_path": ["Libro", "Título"]}),
        EvidenceItem(id="e2", query_id="q", source_type="chunk", source_id="chunk-2", score=0.9, rank=2,
                     document_id="doc-2", page_number=7, title="Otra norma", snippet=OTHER, text=OTHER,
                     metadata={"source_text": OTHER}),
    ]


def _search() -> SearchResult:
    query = Query(id="q", collection_id="c", text="¿Plazo de apelación?", normalized_text="plazo de apelacion",
                  language="es", intent="exact", route_mode="factual_local")
    return SearchResult(query=query, hits=[], evidence_pack=EvidencePack(query_id="q", route_mode="factual_local",
                                                                         items=_items()), route_reason="r")


def _orchestrator(monkeypatch, gateway, **overrides) -> AnswerOrchestrator:
    values: dict[str, Any] = {"answer_citation_contract": "sentence_ids", "evidence_budget_mode": "window",
                              "llm_backend": "anthropic", "llm_model": "claude-opus-5-5", "strict_mode": False}
    values.update(overrides)
    settings = Settings(_env_file=None, **values)
    monkeypatch.setattr("atenex_nova.application.orchestrators.answer_orchestrator.get_settings", lambda: settings)
    return AnswerOrchestrator(generator=gateway)


TWO_CLAIMS = {"answer": "Tres días.", "insufficiency": None, "claims": [
    {"text": "La apelación se interpone en 3 días.", "citations": [
        {"passage_id": "p1", "sentence_ids": ["p1.s2"]}]},
    {"text": "Afirmación sin oración válida.", "citations": [{"passage_id": "p2", "sentence_ids": ["p2.s9"]}]}]}


@pytest.mark.asyncio
async def test_citations_carry_literal_quotes_and_direct_offsets_in_window_mode(monkeypatch):
    orchestrator = _orchestrator(monkeypatch, _Gateway(TWO_CLAIMS))
    called: list[str] = []

    async def no_llm_verification(*args, **kwargs):
        called.append("llm")
        return None

    monkeypatch.setattr(orchestrator, "_verify_with_llm", no_llm_verification)
    bundle = await orchestrator.compose(_search())
    assert called == []  # the [n]-marker LLM check is not used for sentence-id answers
    assert len(bundle.citations) == 1
    citation = bundle.citations[0]
    quote = "La apelación se interpone en el plazo de 3 días desde la notificación."
    assert citation.quote == quote and citation.snippet == quote
    assert CHUNK[citation.char_start:citation.char_end] == quote  # offsets into the whole chunk text
    assert (citation.claim_index, citation.sentence_ids, citation.anchor, citation.source_id) == (
        0, ["p1.s2"], "exact", "chunk-1")
    assert (citation.document_id, citation.page_number, citation.heading_path) == ("doc-1", 3, ["Libro", "Título"])


@pytest.mark.asyncio
async def test_report_mode_maps_the_decision_to_verdict_and_issues(monkeypatch):
    orchestrator = _orchestrator(monkeypatch, _Gateway(TWO_CLAIMS), answer_verification="report")
    bundle = await orchestrator.compose(_search())
    assert bundle.verification.verdict.value == "partially_verified"  # qualified: one claim is not anchored
    assert bundle.verification.issues == ["unanchored_claims"]
    assert bundle.verification.grounding_score == 0.5
    assert [c.anchor for c in bundle.citations] == ["exact"]
    claims, verification = sentence_answer_details(bundle.answer.evidence_trace)
    assert verification is not None and verification.mode == "report" and verification.decision == "qualified"
    assert verification.anchored_claim_ratio == 0.5 and verification.reasons == ["unanchored_claims"]
    assert claims is not None and [(c.index, c.anchored) for c in claims] == [(0, True), (1, False)]


@pytest.mark.asyncio
async def test_fully_anchored_answer_is_verified(monkeypatch):
    body = {"answer": "Tres días.", "insufficiency": None, "claims": [TWO_CLAIMS["claims"][0]]}
    bundle = await _orchestrator(monkeypatch, _Gateway(body), answer_verification="report").compose(_search())
    assert bundle.verification.verdict.value == "verified" and bundle.verification.issues == []


@pytest.mark.asyncio
async def test_numeric_discrepancy_becomes_source_discrepancy(monkeypatch):
    body = {"answer": "Plazo.", "insufficiency": None, "claims": [
        {"text": "El plazo es de 3 días.", "citations": [
            {"passage_id": "p1", "sentence_ids": ["p1.s2"]}, {"passage_id": "p2", "sentence_ids": ["p2.s1"]}]}]}
    bundle = await _orchestrator(monkeypatch, _Gateway(body), answer_verification="report").compose(_search())
    assert "source_discrepancy" in bundle.verification.issues
    _claims, verification = sentence_answer_details(bundle.answer.evidence_trace)
    assert verification is not None and verification.discrepancies[0].category == "deadline"


@pytest.mark.asyncio
async def test_enforced_abstention_has_no_citations_and_survives_strict_mode(monkeypatch):
    body = {"answer": "No sé.", "insufficiency": "Los pasajes no tratan la pregunta.", "claims": [
        {"text": "Algo sin respaldo.", "citations": [{"passage_id": "p1", "sentence_ids": ["p1.s99"]}]}]}
    orchestrator = _orchestrator(monkeypatch, _Gateway(body), answer_verification="enforce", strict_mode=True)
    bundle = await orchestrator.compose(_search())
    assert bundle.citations == []
    assert bundle.verification.verdict.value == "unverified"
    assert "insufficient_evidence" in bundle.verification.issues
    assert bundle.answer.text.startswith("No puedo responder con respaldo verificable")
    claims, verification = sentence_answer_details(bundle.answer.evidence_trace)
    assert verification is not None and verification.mode == "enforce" and verification.decision == "abstain"
    assert verification.insufficiency == "Los pasajes no tratan la pregunta."
    assert claims == []


def test_marker_answers_have_no_claims_or_verification_and_one_mapper_serves_both_routes():
    answer = Answer(id="a", query_id="q", plan_type="direct_answer", text="Texto [1]", verdict="verified",
                    evidence_trace={"selected_count": 1})
    payload = answer_response(answer=answer, query_id="q", collection_id="c", query="¿?", normalized_query="",
                              language="es", intent="exact", route_mode="exact", route_reason="", plan_type="p",
                              citations=[], evidence_items=_items())
    assert payload.claims is None and payload.verification is None
    assert "source_text" not in payload.evidence[0].metadata
    from atenex_nova.presentation.api.routers import answers, queries

    assert answers.answer_response is queries.answer_response
