"""Answer contract v2 in the documentary chat path: full passages, structured output, chat history, single call."""

from __future__ import annotations

import json
from typing import Any, ClassVar

import httpx
import pytest

from atenex_nova.application.orchestrators.answer_orchestrator import (
    ANSWER_V2_PROMPT_VERSION,
    AnswerOrchestrator,
)
from atenex_nova.application.orchestrators.retrieval_orchestrator import SearchResult
from atenex_nova.application.policies.context_packing_policy import EvidencePack
from atenex_nova.application.policies.evidence_profiles import GENERIC_ES_PROFILE
from atenex_nova.domain.entities.evidence_item import EvidenceItem
from atenex_nova.domain.entities.query import Query
from atenex_nova.domain.services.sentence_citation import (
    HISTORY_HEADER,
    RESPONSE_SCHEMAS,
    AnswerContract,
    EvidencePassage,
    build_prompt,
)
from atenex_nova.infrastructure.llm.anthropic_adapter import AnthropicAdapter
from atenex_nova.infrastructure.llm.llm_gateway import (
    LlamaCppAdapter,
    OllamaAdapter,
    supports_json_schema,
)
from atenex_nova.infrastructure.llm.openai_compatible_adapter import OpenAICompatibleAdapter
from atenex_nova.shared.config.settings import Settings

SCHEMA = RESPONSE_SCHEMAS[AnswerContract.V2]


# --- sentence_citation.build_prompt: history keyword -------------------------------------------------------------


def test_build_prompt_without_history_is_byte_identical():
    passages = [EvidencePassage("a", "Primera oración del pasaje con texto suficiente. Segunda oración del pasaje.",
                                "f" * 64, 1, 2)]
    for contract in AnswerContract:
        instruction = GENERIC_ES_PROFILE.instructions[contract]
        base, base_index = build_prompt(contract, "¿Pregunta?", passages, instruction=instruction)
        for history in (None, [], [("user", "  ")]):
            again, index = build_prompt(contract, "¿Pregunta?", passages, instruction=instruction, history=history)
            assert again == base and index == base_index
        if contract is AnswerContract.V3:  # evidence first, question last (tests/unit/test_answer_contract_v3.py)
            assert base.startswith("TEXTOS:\n[p1] ") and base.endswith("\n\nPREGUNTA:\n¿Pregunta?")
            continue
        expected_head = instruction + "\n\nPREGUNTA:\n¿Pregunta?\n\nPASAJES:\n"
        assert base.startswith(expected_head)


def test_build_prompt_shows_history_between_instruction_and_question():
    prompt, _ = build_prompt(AnswerContract.V2, "¿Y el plazo?", [], instruction="INSTRUCCIÓN",
                             history=[("user", "¿Qué es la apelación?"), ("assistant", "Un recurso.")])
    assert prompt == ("INSTRUCCIÓN\n\n" + HISTORY_HEADER + "\nUsuario: ¿Qué es la apelación?\nAsistente: Un recurso."
                      "\n\nPREGUNTA:\n¿Y el plazo?\n\nPASAJES:\n")


# --- adapters: optional json_schema capability --------------------------------------------------------------------


class _AsyncMessages:
    def __init__(self):
        self.params: list[dict[str, Any]] = []

    async def create(self, **params):
        self.params.append(params)
        return {"content": [{"type": "text", "text": "{}"}], "stop_reason": "end_turn",
                "usage": {"input_tokens": 1, "output_tokens": 1}}


@pytest.mark.asyncio
async def test_anthropic_adapter_passes_the_schema_as_structured_output():
    messages = _AsyncMessages()
    adapter = AnthropicAdapter("claude-opus-5-5", client=type("C", (), {"messages": messages})(), effort="medium")
    await adapter.generate("p", max_tokens=100, json_schema=SCHEMA)
    await adapter.generate("p", max_tokens=100)
    assert messages.params[0]["output_config"] == {"effort": "medium",
                                                   "format": {"type": "json_schema", "schema": SCHEMA}}
    assert messages.params[1]["output_config"] == {"effort": "medium"}


@pytest.mark.asyncio
async def test_openai_compatible_adapter_sends_a_strict_response_format():
    bodies = []

    def handler(request):
        bodies.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}]})

    adapter = OpenAICompatibleAdapter(base_url="http://local.test/v1", model="m",
                                      transport=httpx.MockTransport(handler))
    await adapter.generate("p", max_tokens=5, json_schema=SCHEMA)
    await adapter.generate("p", max_tokens=5)
    assert bodies[0]["response_format"] == {"type": "json_schema", "json_schema": {
        "name": "atenex_answer", "schema": SCHEMA, "strict": True}}
    assert "response_format" not in bodies[1]


class _Response:
    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, object]:
        return {"response": "{}", "content": "{}"}


class _RecordingClient:
    payloads: ClassVar[list[dict[str, Any]]] = []

    def __init__(self, timeout: float) -> None:
        del timeout

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args: object) -> None:
        return None

    async def post(self, url: str, json: dict[str, Any]) -> _Response:
        type(self).payloads.append(json)
        return _Response()


@pytest.mark.asyncio
async def test_ollama_and_llamacpp_pass_the_schema(monkeypatch):
    monkeypatch.setattr("atenex_nova.infrastructure.llm.llm_gateway.httpx.AsyncClient", _RecordingClient)
    _RecordingClient.payloads = []
    await OllamaAdapter().generate("p", max_tokens=5, json_schema=SCHEMA)
    await OllamaAdapter().generate("p", max_tokens=5)
    await LlamaCppAdapter().generate("p", max_tokens=5, json_schema=SCHEMA)
    ollama_schema, ollama_plain, llamacpp = _RecordingClient.payloads
    assert ollama_schema["format"] == SCHEMA and "format" not in ollama_plain
    assert llamacpp["json_schema"] == SCHEMA


def test_supports_json_schema_detects_the_capability():
    class Plain:
        async def generate(self, prompt, max_tokens=2048, temperature=0.3, stop=None):
            return None

    class Flexible:
        async def generate(self, prompt, **kwargs):
            return None

    assert supports_json_schema(OllamaAdapter()) and supports_json_schema(Flexible())
    assert not supports_json_schema(Plain()) and not supports_json_schema(object())


# --- documentary answer orchestrator -------------------------------------------------------------------------------


class _SchemaGateway:
    def __init__(self, body: dict[str, Any]):
        self.body = body
        self.calls: list[dict[str, Any]] = []

    async def generate(self, prompt, max_tokens=2048, temperature=0.3, stop=None, *, json_schema=None):
        self.calls.append({"prompt": prompt, "max_tokens": max_tokens, "json_schema": json_schema})
        if "VERDICT:" in prompt and "GROUNDING_SCORE:" in prompt:
            return "VERDICT: verified\nGROUNDING_SCORE: 0.9\nISSUES: none"
        return json.dumps(self.body, ensure_ascii=False)


FULL = ("La apelación se interpone en el plazo de tres días desde la notificación. "
        "El juez concede el recurso con efecto suspensivo cuando la ley lo dispone.")


def _items(count: int = 2) -> list[EvidenceItem]:
    items = []
    for index in range(count):
        items.append(EvidenceItem(id=f"e{index}", query_id="q", source_type="chunk", source_id=f"c{index}",
                                  score=1.0, rank=index + 1, document_id=f"doc-{index}", page_number=index + 1,
                                  title=f"Código Procesal {index}", snippet="extracto corto de visualización",
                                  text=FULL if index == 0 else f"Documento distinto número {index} sin relación.",
                                  metadata={"source_text": FULL if index == 0 else f"Documento {index}."}))
    return items


def _search(items: list[EvidenceItem], route_mode: str = "factual_local") -> SearchResult:
    query = Query(id="q", collection_id="c", text="¿Y cuál es el plazo?", normalized_text="y cual es el plazo",
                  language="es", intent="exact", route_mode=route_mode)
    pack = EvidencePack(query_id="q", route_mode=route_mode, items=items, selected_count=len(items),
                        packing="window", token_counter="chars3")
    return SearchResult(query=query, hits=[], evidence_pack=pack, route_reason="r")


BODY = {"answer": "Tres días.", "claims": [{"text": "La apelación se interpone en tres días.", "citations": [
    {"passage_id": "p1", "sentence_ids": ["p1.s1"]}]}], "insufficiency": None}


def _orchestrator(monkeypatch, gateway, **overrides) -> AnswerOrchestrator:
    settings = Settings(_env_file=None, answer_citation_contract="sentence_ids", evidence_budget_mode="window",
                        llm_backend="anthropic", llm_model="claude-opus-5-5", **overrides)
    monkeypatch.setattr("atenex_nova.application.orchestrators.answer_orchestrator.get_settings", lambda: settings)
    return AnswerOrchestrator(generator=gateway)


@pytest.mark.asyncio
async def test_window_mode_v2_uses_full_passages_titles_schema_and_history(monkeypatch):
    gateway = _SchemaGateway(BODY)
    orchestrator = _orchestrator(monkeypatch, gateway)
    history = [{"role": "user", "content": "¿Qué recurso procede?"}, {"role": "assistant", "content": "La apelación."}]
    bundle = await orchestrator.compose(_search(_items()), chat_history=history)
    call = gateway.calls[0]
    assert call["json_schema"] == SCHEMA and call["max_tokens"] == 4096
    prompt = call["prompt"]
    assert "[p1] fuente=Código Procesal 0 páginas=1-1" in prompt
    assert "[p1.s1] La apelación se interpone en el plazo de tres días desde la notificación." in prompt
    assert "extracto corto" not in prompt
    assert "Usuario: ¿Qué recurso procede?\nAsistente: La apelación." in prompt
    assert prompt.index(HISTORY_HEADER) < prompt.index("PREGUNTA:")
    trace = bundle.answer.evidence_trace["sentence_citations"]
    assert trace["passage_text"] == "full" and trace["structured_output"] is True and trace["history_turns"] == 2
    assert trace["response"]["claims"][0]["citations"][0]["quote"] == (
        "La apelación se interpone en el plazo de tres días desde la notificación.")
    assert bundle.answer.prompt_version == ANSWER_V2_PROMPT_VERSION
    assert bundle.answer.chat_history_used is True
    assert bundle.answer.evidence_trace["evidence_budget"]["packing"] == "window"


@pytest.mark.asyncio
async def test_history_is_dropped_oldest_first_when_the_window_is_full(monkeypatch):
    gateway = _SchemaGateway(BODY)
    orchestrator = _orchestrator(monkeypatch, gateway, llm_context_tokens=9200, evidence_answer_reserve_tokens=512,
                                 llm_max_output_tokens=8512)
    # anthropic reserve = 512 + 8000 thinking headroom (= the output cap set here): 688 prompt tokens (chars3) are
    # left; the prompt without history takes about 450, the long turn 300
    long_turn = {"role": "user", "content": "x" * 900}
    recent = {"role": "assistant", "content": "breve"}
    bundle = await orchestrator.compose(_search(_items(1)), chat_history=[long_turn, recent])
    prompt = gateway.calls[0]["prompt"]
    assert "Asistente: breve" in prompt and "x" * 900 not in prompt
    assert bundle.answer.evidence_trace["sentence_citations"]["history_turns"] == 1


@pytest.mark.asyncio
async def test_window_mode_uses_one_v2_call_even_for_staged_synthesis_plans(monkeypatch):
    gateway = _SchemaGateway(BODY)
    orchestrator = _orchestrator(monkeypatch, gateway)
    items = _items(4)
    monkeypatch.setattr(orchestrator._planner, "choose_plan", lambda pack: "global_synthesis")
    assert orchestrator._uses_staged_synthesis("global_synthesis", items)
    bundle = await orchestrator.compose(_search(items, route_mode="global"))
    generation_calls = [c for c in gateway.calls if "PASAJES:" in c["prompt"]]
    assert len(generation_calls) == 1
    assert bundle.answer.evidence_trace["synthesis_stages"][0]["stage"] == "sentence_ids"


@pytest.mark.asyncio
async def test_route_mode_v2_keeps_excerpts_and_omits_the_schema_for_plain_gateways(monkeypatch):
    class Plain:
        def __init__(self):
            self.prompts: list[str] = []

        async def generate(self, prompt, max_tokens=2048, temperature=0.3, stop=None):
            self.prompts.append(prompt)
            return json.dumps(BODY)

    settings = Settings(_env_file=None, answer_citation_contract="sentence_ids")
    monkeypatch.setattr("atenex_nova.application.orchestrators.answer_orchestrator.get_settings", lambda: settings)
    gateway = Plain()
    bundle = await AnswerOrchestrator(generator=gateway).compose(_search(_items()))
    assert "extracto corto de visualización" in gateway.prompts[0]
    assert bundle.answer.evidence_trace["sentence_citations"]["structured_output"] is False
