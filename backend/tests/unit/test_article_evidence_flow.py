"""Flow «closed-book draft -> cited articles -> answer»: official article texts join the ranked passages as labelled
evidence of a contract-v3 answer, and the draft itself never reaches the answering prompt."""

from __future__ import annotations

import json
from typing import Any

import pytest

from atenex_nova.application.article_evidence import (
    ArticleEvidence,
    DraftArticleEvidence,
    article_title,
)
from atenex_nova.application.orchestrators.answer_orchestrator import AnswerOrchestrator
from atenex_nova.application.orchestrators.retrieval_orchestrator import SearchResult
from atenex_nova.application.policies.context_packing_policy import EvidencePack
from atenex_nova.application.policies.corpus_profiles.legal_pe import DRAFT_PROMPT, LEGAL_PE_PROFILE
from atenex_nova.application.policies.corpus_profiles.legal_pe_norms import LEGAL_PE_NORM_CATALOG
from atenex_nova.domain.entities.evidence_item import EvidenceItem
from atenex_nova.domain.entities.query import Query
from atenex_nova.domain.services.sentence_citation import RESPONSE_SCHEMAS, AnswerContract
from atenex_nova.domain.value_objects.evidence_profile import EvidenceProfile
from atenex_nova.domain.value_objects.structural_index import IndexedArticle, NormSummary
from atenex_nova.infrastructure.indexes.sqlite_structural_index import SqliteStructuralIndex
from atenex_nova.infrastructure.llm.llm_gateway import LLMGenerationResult
from atenex_nova.shared.config.settings import Settings
from atenex_nova.shared.exceptions.base import ServiceUnavailableError

QUESTION = ("Juan causa un daño a Pedro por culpa. Según el artículo 1969 del Código Civil, ¿quién debe probar "
            "la falta de culpa?\nA) Pedro\nB) Juan\nC) El juez")
DRAFT = ("Respuesta: C\nBORRADOR-SECRETO: la carga corresponde al autor conforme al artículo 1969 del Código Civil; "
         "además se aplican los artículos 1970 y 1985 del mismo código y el artículo 200 de la Constitución.")
ARTICLES = {
    ("CC", "1969"): "Artículo 1969.- Aquel que por dolo o culpa causa un daño a otro está obligado a indemnizarlo. "
                    "El descargo por falta de dolo o culpa corresponde a su autor.",
    ("CC", "1970"): "Artículo 1970.- Aquel que mediante un bien riesgoso causa un daño a otro está obligado a "
                    "repararlo.",
    ("CC", "1985"): "Artículo 1985.-   La indemnización comprende las consecuencias que deriven de la acción.\n\n\n\n"
                    "El monto devenga intereses legales desde la fecha en que se produjo el daño.",
}
PASSAGE = ("La responsabilidad extracontractual subjetiva exige dolo o culpa del autor del daño. "
           "La jurisprudencia presume la culpa y traslada la carga de la prueba al autor.")


class MemoryIndex:
    def __init__(self, articles: dict[tuple[str, str], str], collection_id: str = "c") -> None:
        self.collection_id, self.articles = collection_id, articles
        self.reads = 0

    def norm_keys(self, collection_id: str) -> tuple[str, ...]:
        return tuple(sorted({n for n, _ in self.articles})) if collection_id == self.collection_id else ()

    def summary(self, collection_id: str, norm_key: str) -> NormSummary | None:
        if collection_id != self.collection_id or norm_key not in {n for n, _ in self.articles}:
            return None
        return NormSummary(norm_key, LEGAL_PE_NORM_CATALOG.name(norm_key), f"doc-{norm_key}", 3, 2122, True, 1.0)

    def article(self, collection_id: str, norm_key: str, article: str) -> IndexedArticle | None:
        self.reads += 1
        text = self.articles.get((norm_key, article)) if collection_id == self.collection_id else None
        return None if text is None else IndexedArticle(norm_key, article, text, 0, len(text))


class FakeGenerator:
    """Answers the draft prompt with ``DRAFT`` and any other prompt with the v3 ``answer`` body."""

    def __init__(self, answer: dict[str, Any] | None = None, *, draft: str | Exception = DRAFT) -> None:
        self.answer, self.draft, self.calls = answer or {}, draft, []

    async def generate(self, prompt, max_tokens=2048, temperature=0.3, stop=None, *, json_schema=None, effort=None,
                       max_output_tokens=None):
        is_draft = prompt.startswith(DRAFT_PROMPT.split("{question}")[0])
        self.calls.append({"kind": "draft" if is_draft else "answer", "prompt": prompt, "effort": effort,
                           "max_output_tokens": max_output_tokens, "json_schema": json_schema})
        if is_draft:
            if isinstance(self.draft, Exception):
                raise self.draft
            return LLMGenerationResult(text=self.draft, prompt_tokens=120, completion_tokens=80, thinking_tokens=40)
        return LLMGenerationResult(text=json.dumps(self.answer, ensure_ascii=False), prompt_tokens=2000,
                                   completion_tokens=400, thinking_tokens=150)


def _provider(generator: FakeGenerator, index: MemoryIndex | None = None, **kwargs) -> DraftArticleEvidence:
    return DraftArticleEvidence(generator, index or MemoryIndex(ARTICLES), LEGAL_PE_NORM_CATALOG, DRAFT_PROMPT,
                                **kwargs)


# --- use case -----------------------------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_articles_come_from_the_question_then_the_draft_and_the_draft_is_not_returned():
    generator = FakeGenerator()
    evidence = await _provider(generator).collect(QUESTION, "c")
    call, = generator.calls
    assert call["prompt"] == DRAFT_PROMPT.replace("{question}", QUESTION)  # the same question, closed book
    assert (call["effort"], call["max_output_tokens"], call["json_schema"]) == ("high", 32000, None)
    assert [t.title for t in evidence.texts] == [
        "Código Civil (D. Leg. 295), artículo 1969", "Código Civil (D. Leg. 295), artículo 1970",
        "Código Civil (D. Leg. 295), artículo 1985"]
    assert evidence.texts[0].text == ARTICLES[("CC", "1969")]
    # whitespace runs of the stored article are collapsed for the prompt
    assert evidence.texts[2].text == ("Artículo 1985.- La indemnización comprende las consecuencias que deriven de "
                                      "la acción.\n\nEl monto devenga intereses legales desde la fecha en que se "
                                      "produjo el daño.")
    trace = evidence.trace
    assert trace["status"] == "ok" and trace["citations"] == {"question": 1, "draft": 4}
    assert [(a["alias"], a["norm"], a["article"], a["source"], a["attribution"]) for a in trace["articles"]] == [
        ("a1", "CC", "1969", "question", "following"),  # cited by both: listed once, from the question
        ("a2", "CC", "1970", "draft", "same"), ("a3", "CC", "1985", "draft", "same")]
    assert trace["articles"][0]["document_id"] == "doc-CC"
    assert trace["unresolved"] == [{"norm": "CONST", "article": "200", "source": "draft", "status": "unresolvable",
                                    "reason": "norm_not_indexed"}]
    assert trace["draft"] == {"effort": "high", "prompt_tokens": 120, "completion_tokens": 80, "thinking_tokens": 40}
    assert (evidence.prompt_tokens, evidence.completion_tokens) == (120, 80)
    # nothing the provider returns carries the draft
    assert "BORRADOR-SECRETO" not in json.dumps(trace, ensure_ascii=False)
    assert all("BORRADOR-SECRETO" not in t.text + t.title for t in evidence.texts)


@pytest.mark.asyncio
async def test_limits_and_audit_copy_of_the_draft():
    limited = await _provider(FakeGenerator(), limit=2, max_chars=40).collect(QUESTION, "c")
    assert [a["article"] for a in limited.trace["articles"]] == ["1969", "1970"]
    assert all(len(t.text) == 40 for t in limited.texts) and limited.trace["articles"][0]["truncated"] is True
    audited = await _provider(FakeGenerator(), keep_draft=True).collect(QUESTION, "c")
    assert audited.trace["draft_text"] == DRAFT  # only when prompts are stored for audit


@pytest.mark.asyncio
async def test_without_an_index_no_draft_is_generated_and_a_failed_draft_keeps_the_question_citations():
    generator = FakeGenerator()
    nothing = await _provider(generator).collect(QUESTION, "another-collection")
    assert nothing == ArticleEvidence(trace={"status": "no_structural_index"}) and generator.calls == []

    failing = FakeGenerator(draft=ServiceUnavailableError("llm", "down"))
    evidence = await _provider(failing).collect(QUESTION, "c")
    assert [a["article"] for a in evidence.trace["articles"]] == ["1969"]
    assert evidence.trace["status"] == "draft_failed" and evidence.trace["draft"]["error"] == "ServiceUnavailableError"
    assert evidence.trace["citations"] == {"question": 1, "draft": 0}


def test_article_titles_and_profile_requirements():
    assert article_title("Código Civil (D. Leg. 295)", "TP-IV") == (
        "Código Civil (D. Leg. 295), artículo IV del Título Preliminar")
    assert LEGAL_PE_PROFILE.supports_article_evidence and "{question}" in DRAFT_PROMPT
    with pytest.raises(ValueError, match="draft template"):
        EvidenceProfile("x", LEGAL_PE_PROFILE.instructions, "{question}", draft_template="sin marcador")
    with pytest.raises(ValueError, match="placeholder"):
        DraftArticleEvidence(FakeGenerator(), MemoryIndex({}), LEGAL_PE_NORM_CATALOG, "sin marcador")


# --- wired next to the answer orchestrator -------------------------------------------------------------------------

ANSWER = {"analysis": "Rige el artículo 1969 del Código Civil: el descargo corresponde al autor.", "claims": [
    {"text": "El descargo por falta de culpa corresponde al autor del daño.", "basis": "passages",
     "citations": [{"passage_id": "a1", "sentence_ids": ["a1.s2"]}]},
    {"text": "La jurisprudencia presume la culpa.", "basis": "passages",
     "citations": [{"passage_id": "p1", "sentence_ids": ["p1.s2"]}]}],
    "answer": "Respuesta: B", "insufficiency": None}


def _search(passages: int = 1) -> SearchResult:
    items = [EvidenceItem(id=f"e{n}", query_id="q", source_type="chunk", source_id=f"c{n}", score=1.0, rank=n + 1,
                          document_id=f"doc-{n}", page_number=n + 1, title=f"Compendio {n}", snippet="extracto",
                          text=PASSAGE if n == 0 else f"Relleno número {n}: " + "texto sin relación alguna. " * 40,
                          metadata={"source_text": PASSAGE if n == 0 else ""}) for n in range(passages)]
    query = Query(id="q", collection_id="c", text=QUESTION, normalized_text=QUESTION.lower(), language="es",
                  intent="exact", route_mode="factual_local")
    pack = EvidencePack(query_id="q", route_mode="factual_local", items=items, selected_count=len(items),
                        packing="window", token_counter="chars3")
    return SearchResult(query=query, hits=[], evidence_pack=pack, route_reason="r")


def _settings(**overrides) -> Settings:
    values: dict[str, Any] = {"answer_citation_contract": "sentence_ids_v3", "evidence_budget_mode": "window",
                              "evidence_profile": "legal-pe", "llm_backend": "anthropic",
                              "llm_model": "claude-sonnet-5-5", "strict_mode": True}
    values.update(overrides)
    return Settings(_env_file=None, **values)


def _orchestrator(monkeypatch, generator, settings: Settings | None = None, *, provider="default"):
    settings = settings or _settings()
    monkeypatch.setattr("atenex_nova.application.orchestrators.answer_orchestrator.get_settings", lambda: settings)
    if provider == "default":
        provider = _provider(generator, draft_effort=settings.llm_draft_effort)
    return AnswerOrchestrator(generator=generator, article_evidence=provider)


@pytest.mark.asyncio
async def test_answer_prompt_holds_the_articles_as_labelled_evidence_and_never_the_draft(monkeypatch):
    generator = FakeGenerator(ANSWER)
    bundle = await _orchestrator(monkeypatch, generator).compose(_search())
    draft_call, answer_call = generator.calls
    assert (draft_call["kind"], draft_call["effort"]) == ("draft", "high")
    assert (answer_call["kind"], answer_call["effort"], answer_call["max_output_tokens"]) == ("answer", "xhigh", 32000)
    assert answer_call["json_schema"] == RESPONSE_SCHEMAS[AnswerContract.V3]
    prompt = answer_call["prompt"]
    # the draft proposed the articles, but neither its text nor its letter travels to the answering prompt
    assert "BORRADOR-SECRETO" not in prompt and "Respuesta: C" not in prompt and DRAFT not in prompt
    assert prompt.startswith("TEXTOS:\n[a1] Código Civil (D. Leg. 295), artículo 1969\n[a1.s1] Artículo 1969.-")
    assert "[a2] Código Civil (D. Leg. 295), artículo 1970\n" in prompt
    assert "[a3] Código Civil (D. Leg. 295), artículo 1985\n" in prompt
    assert "[p1] fuente=Compendio 0 páginas=1-1\n[p1.s1] La responsabilidad extracontractual" in prompt
    order = [prompt.index(mark) for mark in ("[a1]", "[a3]", "[p1]", "\n---\n", "Eres un especialista", "PREGUNTA:")]
    assert order == sorted(order) and prompt.endswith("PREGUNTA:\n" + QUESTION)
    assert bundle.prompt == prompt

    # strict mode passes: the article quote anchors the claim although it is not a Citation row
    assert bundle.answer.text.splitlines() == [
        "Respuesta: B", "El descargo por falta de culpa corresponde al autor del daño. [a1]",
        "La jurisprudencia presume la culpa. [1]"]
    assert bundle.answer.verdict == "verified" and bundle.answer.grounding_score == 1.0
    assert [(c.document_id, c.claim_index) for c in bundle.citations] == [("doc-0", 1)]
    trace = bundle.answer.evidence_trace["sentence_citations"]
    assert trace["official_texts"] == 3 and trace["passages_dropped_for_window"] == 0
    assert trace["article_evidence"]["status"] == "ok"
    assert trace["response"]["claims"][0]["citations"] == [
        {"passage_id": "a1", "quote": "El descargo por falta de dolo o culpa corresponde a su autor."}]
    assert "BORRADOR-SECRETO" not in json.dumps(bundle.answer.evidence_trace, ensure_ascii=False)
    # the draft's tokens are charged to the answer
    assert (bundle.answer.input_token_count, bundle.answer.output_token_count) == (2000 + 120, 400 + 80)


@pytest.mark.asyncio
async def test_an_article_only_answer_passes_strict_mode_and_a_failing_provider_does_not_break_the_answer(monkeypatch):
    only_article = {**ANSWER, "claims": ANSWER["claims"][:1]}
    bundle = await _orchestrator(monkeypatch, FakeGenerator(only_article)).compose(_search())
    assert bundle.citations == [] and bundle.answer.verdict == "verified"

    class _Broken:
        async def collect(self, question: str, collection_id: str) -> ArticleEvidence:
            raise RuntimeError("index unreadable")

    passages_only = {**ANSWER, "claims": ANSWER["claims"][1:]}
    generator = FakeGenerator(passages_only)
    bundle = await _orchestrator(monkeypatch, generator, provider=_Broken()).compose(_search())
    assert [call["kind"] for call in generator.calls] == ["answer"]
    assert generator.calls[0]["prompt"].startswith("TEXTOS:\n[p1] fuente=Compendio 0")
    assert bundle.answer.evidence_trace["sentence_citations"]["article_evidence"] == {
        "status": "failed", "error": "RuntimeError"}


@pytest.mark.asyncio
async def test_ranked_passages_give_way_before_the_articles_when_the_window_is_full(monkeypatch):
    # window 9,600 - reserve 8,512 = 1,088 prompt tokens (chars3): room for the articles, the instruction, the
    # question and the first passage, not for the filler passages the retrieval budget did not expect to share
    settings = _settings(llm_context_tokens=9600, evidence_answer_reserve_tokens=512, llm_max_output_tokens=8512,
                         strict_mode=False)
    generator = FakeGenerator({**ANSWER, "claims": ANSWER["claims"][:1]})
    bundle = await _orchestrator(monkeypatch, generator, settings).compose(_search(passages=4))
    prompt = generator.calls[-1]["prompt"]
    assert len(prompt) // 3 + 1 <= 1088
    assert "[a1]" in prompt and "[a3]" in prompt and "[p4]" not in prompt
    trace = bundle.answer.evidence_trace["sentence_citations"]
    assert trace["official_texts"] == 3 and trace["passages_dropped_for_window"] >= 1


def test_the_flow_is_wired_only_for_v3_with_a_profile_that_supports_it(monkeypatch, tmp_path):
    def build(**overrides) -> AnswerOrchestrator:
        settings = _settings(structural_index_path=tmp_path / "structural.sqlite3", **overrides)
        monkeypatch.setattr("atenex_nova.application.orchestrators.answer_orchestrator.get_settings",
                            lambda: settings)
        return AnswerOrchestrator(generator=FakeGenerator())

    wired = build()._article_evidence
    assert isinstance(wired, DraftArticleEvidence) and isinstance(wired._index, SqliteStructuralIndex)
    assert (wired._effort, wired._max_output_tokens, wired._limit, wired._max_chars) == ("high", 32000, 12, 5000)
    assert build(evidence_profile="generic-es")._article_evidence is None  # off outside the legal profile
    assert build(answer_citation_contract="sentence_ids")._article_evidence is None
    assert build(structural_article_evidence="off")._article_evidence is None
    assert not (tmp_path / "structural.sqlite3").exists()  # wiring the flow creates no file


@pytest.mark.asyncio
async def test_default_wiring_reads_the_sqlite_sidecar_end_to_end(monkeypatch, tmp_path):
    from atenex_nova.application.structural_index_builder import StructuralIndexBuilder

    path = tmp_path / "structural.sqlite3"
    code = "".join(f"Artículo {n}.- Regla {n} del código.\n\n" for n in range(1, 1969)) + "".join(
        ARTICLES[("CC", str(n))] + "\n\n" for n in (1969, 1970)) + "DISPOSICIONES FINALES\n"
    assert StructuralIndexBuilder(SqliteStructuralIndex(path), LEGAL_PE_NORM_CATALOG).index_norm(
        "c", "CC", code, document_id="doc-cc") is not None
    settings = _settings(structural_index_path=path)
    monkeypatch.setattr("atenex_nova.application.orchestrators.answer_orchestrator.get_settings", lambda: settings)
    generator = FakeGenerator({**ANSWER, "claims": ANSWER["claims"][:1]})
    bundle = await AnswerOrchestrator(generator=generator).compose(_search())
    assert [call["kind"] for call in generator.calls] == ["draft", "answer"]
    articles = bundle.answer.evidence_trace["sentence_citations"]["article_evidence"]["articles"]
    assert [(a["alias"], a["article"], a["document_id"]) for a in articles] == [
        ("a1", "1969", "doc-cc"), ("a2", "1970", "doc-cc")]
    assert "[a1.s2] El descargo por falta de dolo o culpa corresponde a su autor." in generator.calls[-1]["prompt"]
