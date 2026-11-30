"""Corpus-independent evidence pipeline: profiles, Anthropic adapter, and both documentary orchestrator options."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any, ClassVar

import pytest

from atenex_nova.application.evidence_answer import (
    AnswerSettings,
    AnswerWithEvidence,
    EvidenceCorpus,
    EvidenceProfile,
)
from atenex_nova.application.orchestrators.answer_orchestrator import AnswerOrchestrator
from atenex_nova.application.orchestrators.retrieval_orchestrator import (
    RetrievalOrchestrator,
    SearchHit,
    SearchResult,
)
from atenex_nova.application.policies.context_packing_policy import ContextPackingPolicy
from atenex_nova.application.policies.evidence_profiles import GENERIC_ES_PROFILE, get_profile
from atenex_nova.domain.entities.evidence_item import EvidenceItem
from atenex_nova.domain.entities.query import Query
from atenex_nova.domain.services.evidence_ranking import RetrievalPolicy
from atenex_nova.domain.services.sentence_citation import (
    RESPONSE_SCHEMAS,
    AnswerContract,
    EvidencePassage,
)
from atenex_nova.domain.value_objects.identifiers import new_id
from atenex_nova.infrastructure.llm.anthropic_adapter import (
    AnthropicAdapter,
    AnthropicTextGenerator,
    IncompleteAnthropicGenerationError,
    build_request,
)
from atenex_nova.legal_evidence.application.answer_legal_question import LEGAL_PE_PROFILE
from atenex_nova.shared.config.settings import Settings
from atenex_nova.shared.exceptions.base import ServiceUnavailableError

# --- profiles and the generic use case ---------------------------------------------------------------------------


def test_profiles_are_complete_and_only_legal_demotes_roles_by_default():
    assert get_profile("generic-es") is GENERIC_ES_PROFILE and not GENERIC_ES_PROFILE.demoted_roles
    assert get_profile("legal-pe") is LEGAL_PE_PROFILE and "guía o manual oficial" in LEGAL_PE_PROFILE.demoted_roles
    assert get_profile("generic-es", ("tutorial",)).demoted_roles == frozenset({"tutorial"})
    assert "derecho" not in GENERIC_ES_PROFILE.instructions[AnswerContract.V2].lower()
    with pytest.raises(ValueError):
        get_profile("other")
    with pytest.raises(ValueError):
        EvidenceProfile("x", {AnswerContract.V1: "a"}, "{question}")


def test_generic_settings_names_take_precedence_over_legal_names():
    env = {"ATENEX_RETRIEVAL_POLICY": "q5", "ATENEX_LEGAL_RETRIEVAL_POLICY": "h0", "ATENEX_LEGAL_ANSWER_CONTRACT": "v2"}
    settings = AnswerSettings.from_environment(env)
    assert settings.retrieval_policy is RetrievalPolicy.Q5 and settings.answer_contract is AnswerContract.V2


class _Gen:
    def __init__(self):
        self.calls: list[tuple[str, bool]] = []

    def generate(self, prompt, *, json_output):
        self.calls.append((prompt, json_output))
        if not json_output:
            return "consulta reescrita"
        return json.dumps({"answer": "Sí.", "claims": [{"text": "t", "citations": [
            {"passage_id": "p1", "sentence_ids": ["p1.s1"]}]}], "insufficiency": None})


class _Scorer:
    def scores(self, query):
        return [1.0, 0.5, 0.0] if query != "consulta reescrita" else [0.0, 0.5, 1.0]


class _Reranker:
    def scores(self, question, ids):
        return [1.0 for _ in ids]


class _Packer:
    texts: ClassVar[dict[str, str]] = {"a": "Primera oración suficientemente larga del pasaje A.", "b": "Texto B bastante largo también aquí.",
             "c": "Texto C bastante largo también aquí."}

    def pack(self, question, ordered):
        return [EvidencePassage(p, self.texts[p], "0" * 64, 1, 1) for p in ordered[:2]]


def test_generic_use_case_uses_profile_rewrite_template_and_separate_rewriter():
    rewriter, answerer = _Gen(), _Gen()
    profile = EvidenceProfile("t", GENERIC_ES_PROFILE.instructions, "Reescribe: {question}", frozenset({"manual"}))
    corpus = EvidenceCorpus(("a", "b", "c"), _Packer.texts, {"a": "manual", "b": "norma", "c": "norma"})
    use_case = AnswerWithEvidence(profile, corpus, _Scorer(), _Scorer(), _Reranker(), answerer, _Packer(),
                                  AnswerSettings(RetrievalPolicy.Q5, AnswerContract.V2), rewriter=rewriter)
    result = use_case("¿pregunta?")
    assert rewriter.calls == [("Reescribe: ¿pregunta?", False)] and [c[1] for c in answerer.calls] == [True]
    assert result.ordered_passage_ids[-1] == "a"  # demoted by the profile's role list
    assert result.response["claims"][0]["citations"][0]["quote"] == _Packer.texts[result.packed_passage_ids[0]]


# --- Anthropic adapter --------------------------------------------------------------------------------------------


class _Messages:
    def __init__(self, reply: dict[str, Any]):
        self.reply, self.params = reply, []

    def create(self, **params):
        self.params.append(params)
        return self.reply


def _reply(text: str, stop: str = "end_turn") -> dict[str, Any]:
    return {"id": "msg_1", "model": "claude-x", "stop_reason": stop, "content": [
        {"type": "thinking", "thinking": ""}, {"type": "text", "text": text}],
        "usage": {"input_tokens": 10, "output_tokens": 5}}


def test_request_uses_effort_and_schema_and_never_sampling_parameters():
    params = build_request("claude-x", "hola", max_tokens=100, effort="medium",
                           json_schema=RESPONSE_SCHEMAS[AnswerContract.V2], stop=["<END>"])
    assert params["output_config"]["effort"] == "medium"
    assert params["output_config"]["format"]["type"] == "json_schema"
    assert params["stop_sequences"] == ["<END>"] and "temperature" not in params
    assert params["messages"] == [{"role": "user", "content": "hola"}]


def test_text_generator_returns_text_blocks_and_rejects_refusals_and_non_json():
    messages = _Messages(_reply('{"answer": "x"}'))
    gen = AnthropicTextGenerator("claude-x", client=SimpleNamespace(messages=messages))
    assert gen.generate("p", json_output=True) == '{"answer": "x"}'
    assert gen.last_result.prompt_tokens == 10 and "format" not in messages.params[0].get("output_config", {})
    messages.reply = _reply("no es json")
    with pytest.raises(ValueError):
        gen.generate("p", json_output=True)
    messages.reply = _reply("", stop="refusal")
    with pytest.raises(IncompleteAnthropicGenerationError):
        gen.generate("p", json_output=False)


@pytest.mark.asyncio
async def test_async_adapter_adds_thinking_headroom_and_hides_sdk_errors():
    class _AsyncMessages:
        def __init__(self):
            self.params = []

        async def create(self, **params):
            self.params.append(params)
            if params["messages"][0]["content"] == "boom":
                raise RuntimeError("secret detail")
            return _reply("respuesta [1]")

    messages = _AsyncMessages()
    adapter = AnthropicAdapter("claude-x", thinking_headroom=1000, client=SimpleNamespace(messages=messages))
    result = await adapter.generate("hola", max_tokens=200, temperature=0.9)
    assert result.text == "respuesta [1]" and messages.params[0]["max_tokens"] == 1200
    with pytest.raises(ServiceUnavailableError) as exc:
        await adapter.generate("boom")
    assert "secret detail" not in str(exc.value)


# --- documentary answer orchestrator: sentence-id contract ---------------------------------------------------------


class _SentenceGateway:
    def __init__(self):
        self.prompts: list[str] = []

    async def generate(self, prompt, max_tokens=2048, temperature=0.3, stop=None):
        self.prompts.append(prompt)
        if "VERDICT:" in prompt and "GROUNDING_SCORE:" in prompt:
            return "VERDICT: verified\nGROUNDING_SCORE: 0.9\nISSUES: none"
        body = {"answer": "El plazo es de tres días.", "insufficiency": None, "claims": [
            {"text": "La apelación se interpone en tres días.", "citations": [
                {"passage_id": "p2", "sentence_ids": ["p2.s1"]}]},
            {"text": "Afirmación con id inexistente.", "citations": [
                {"passage_id": "p1", "sentence_ids": ["p1.s9"]}]}]}
        return "```json\n" + json.dumps(body, ensure_ascii=False) + "\n```"


@pytest.mark.asyncio
async def test_sentence_id_contract_renders_markers_and_keeps_literal_quotes(monkeypatch):
    settings = Settings(_env_file=None, answer_citation_contract="sentence_ids")
    monkeypatch.setattr("atenex_nova.application.orchestrators.answer_orchestrator.get_settings", lambda: settings)
    generator = _SentenceGateway()
    orchestrator = AnswerOrchestrator(generator=generator)
    query = Query(id=new_id(), collection_id="c", text="¿Plazo de apelación?", normalized_text="plazo apelacion",
                  language="es", intent="exact", route_mode="factual_local")
    snippets = ["Otro tema sin relación con la consulta del usuario aquí.",
                "La apelación se interpone en el plazo de tres días desde la notificación."]
    items = [EvidenceItem(id=new_id(), query_id=query.id, source_type="chunk", source_id=f"c{i}",
                          score=1.0 - i / 10, rank=i + 1, document_id=f"doc-{i}", title=f"T{i}", snippet=s)
             for i, s in enumerate(snippets)]
    pack = ContextPackingPolicy().build(query.id, query.route_mode, items, token_budget=600)
    bundle = await orchestrator.compose(SearchResult(query=query, hits=[], evidence_pack=pack, route_reason="r"))
    assert "[p1.s1]" in bundle.prompt and "pN.sM" in bundle.prompt
    trace = bundle.answer.evidence_trace["sentence_citations"]
    quotes = [c["quote"] for c in trace["response"]["claims"][0]["citations"]]
    expected_index = next(i for i, item in enumerate(pack.items, 1) if item.snippet == snippets[1])
    assert quotes == [snippets[1]] and f"[{expected_index}]" in bundle.draft_text
    assert "Afirmación con id inexistente." in bundle.draft_text.splitlines()[-1]
    assert "[" not in bundle.draft_text.splitlines()[-1]  # an unknown id yields no marker
    assert bundle.answer.evidence_trace["generation_attempts"] == 1


# --- documentary retrieval orchestrator: Q5 post-processing -------------------------------------------------------


def _hit(i: int, snippet: str, role: str | None = None) -> SearchHit:
    return SearchHit(id=f"h{i}", source_type="chunk", source_id=f"c{i}", document_id="d", title="", snippet=snippet,
                     score=1.0 - i / 100, rank=i, metadata={"source_role": role} if role else {})


def test_retrieval_post_processing_removes_near_duplicates_and_demotes_roles():
    orchestrator = RetrievalOrchestrator.__new__(RetrievalOrchestrator)
    orchestrator._settings = SimpleNamespace(retrieval_near_duplicate_jaccard=0.9,
                                             retrieval_demoted_source_roles=["manual"], retrieval_role_shift=5)
    text = "el acta carecerá de eficacia sólo si no existe certeza sobre las personas que intervinieron"
    hits = [_hit(1, "texto del manual con explicación práctica de la norma", "manual"), _hit(2, text),
            _hit(3, text.upper())] + [_hit(i, f"otro pasaje distinto número {i} con texto propio") for i in range(4, 9)]
    ranked = orchestrator._post_process_hits(hits)
    keys = [h.source_id for h in ranked]
    assert "c3" not in keys and keys[0] == "c2" and keys.index("c1") == 5
    assert hits[0].metadata["retrieval_near_duplicates_removed"] == ["chunk:c3"]  # recorded on the first kept hit


# --- packing -------------------------------------------------------------------------------------------------------


def test_greedy_packer_skips_windows_that_do_not_fit_and_continues():
    from atenex_nova.domain.services.evidence_packing import GreedyTokenPacker

    passages = {k: EvidencePassage(k, t, "0" * 64, 1, 1) for k, t in
                {"a": "uno dos", "b": " ".join(["x"] * 50), "c": "tres cuatro", "d": "cinco"}.items()}
    packer = GreedyTokenPacker(passages, lambda text: len(text.split()), token_budget=20, candidate_limit=3)
    assert [p.id for p in packer.pack("q", ["a", "b", "c", "d"])] == ["a", "c"]  # b too long, d beyond the limit
