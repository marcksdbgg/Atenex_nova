"""Reasoning per call on the Anthropic gateway: effort, output cap, thinking tokens; and what settings select."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import ValidationError

from atenex_nova.application.orchestrators.answer_orchestrator import AnswerOrchestrator
from atenex_nova.application.orchestrators.retrieval_orchestrator import SearchResult
from atenex_nova.application.policies.context_packing_policy import EvidencePack
from atenex_nova.domain.entities.evidence_item import EvidenceItem
from atenex_nova.domain.entities.query import Query
from atenex_nova.infrastructure.llm.anthropic_adapter import (
    EFFORT_LEVELS,
    AnthropicAdapter,
    build_request,
    parse_message,
)
from atenex_nova.infrastructure.llm.gateway_factory import build_llm_gateway
from atenex_nova.infrastructure.llm.llm_gateway import (
    LLMGenerationResult,
    supports_effort,
    supports_max_output_tokens,
)
from atenex_nova.shared.config.settings import Settings

TEXT = ("La apelación se interpone en el plazo de tres días desde la notificación. "
        "El juez concede el recurso con efecto suspensivo cuando la ley lo dispone.")
BODY = {"answer": "Tres días.", "claims": [{"text": "La apelación se interpone en tres días.", "citations": [
    {"passage_id": "p1", "sentence_ids": ["p1.s1"]}]}], "insufficiency": None}


def _message(text: str = "hola", usage: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"id": "msg_1", "model": "claude-x", "stop_reason": "end_turn",
            "content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": text}],
            "usage": usage if usage is not None else {"input_tokens": 10, "output_tokens": 5}}


class _Messages:
    def __init__(self, usage: dict[str, Any] | None = None):
        self.params: list[dict[str, Any]] = []
        self.usage = usage

    async def create(self, **params):
        self.params.append(params)
        return _message(usage=self.usage)


def _adapter(messages: _Messages, **kwargs) -> AnthropicAdapter:
    return AnthropicAdapter("claude-sonnet-5-5", client=SimpleNamespace(messages=messages), **kwargs)


def test_request_never_carries_thinking_or_sampling_parameters():
    for effort in EFFORT_LEVELS:
        params = build_request("claude-sonnet-5-5", "p", max_tokens=32000, effort=effort)
        assert params["output_config"] == {"effort": effort} and params["max_tokens"] == 32000
        assert not {"thinking", "temperature", "top_p", "top_k", "budget_tokens"} & set(params)
    assert "output_config" not in build_request("claude-sonnet-5-5", "p", max_tokens=10, effort=None)
    with pytest.raises(ValueError, match="unknown effort"):
        build_request("claude-sonnet-5-5", "p", max_tokens=10, effort="extreme")
    with pytest.raises(ValueError, match="max_tokens"):
        build_request("claude-sonnet-5-5", "p", max_tokens=0, effort="low")


@pytest.mark.asyncio
async def test_effort_and_output_cap_are_chosen_per_call():
    messages = _Messages()
    adapter = _adapter(messages, effort="low", thinking_headroom=8000)
    await adapter.generate("reformula", max_tokens=512, temperature=0.0)
    await adapter.generate("responde", max_tokens=4096, temperature=0.15, effort="xhigh", max_output_tokens=32000)
    await adapter.generate("borrador", max_tokens=2048, effort="high")
    rewrite, answer, draft = messages.params
    assert rewrite["output_config"] == {"effort": "low"} and rewrite["max_tokens"] == 512 + 8000
    assert answer["output_config"] == {"effort": "xhigh"} and answer["max_tokens"] == 32000  # absolute, no headroom
    assert draft["output_config"] == {"effort": "high"} and draft["max_tokens"] == 2048 + 8000
    for params in messages.params:
        assert not {"thinking", "temperature", "top_p"} & set(params)
    with pytest.raises(ValueError, match="unknown effort"):
        await adapter.generate("p", effort="turbo")
    with pytest.raises(ValueError, match="unknown effort"):
        _adapter(messages, effort="turbo")


@pytest.mark.asyncio
async def test_thinking_tokens_are_recorded_only_when_the_api_reports_them():
    with_thinking = _Messages({"input_tokens": 100, "output_tokens": 700,
                               "output_tokens_details": {"thinking_tokens": 463}})
    result = await _adapter(with_thinking).generate("p")
    assert (result.prompt_tokens, result.completion_tokens, result.thinking_tokens) == (100, 700, 463)
    assert (await _adapter(_Messages()).generate("p")).thinking_tokens is None
    zero = parse_message(_message(usage={"input_tokens": 1, "output_tokens": 2,
                                         "output_tokens_details": {"thinking_tokens": 0}}))
    assert zero.thinking_tokens == 0
    malformed = parse_message(_message(usage={"input_tokens": 1, "output_tokens": 2,
                                              "output_tokens_details": {"thinking_tokens": "many"}}))
    assert malformed.thinking_tokens is None


def test_settings_separate_answer_draft_and_rewrite_efforts():
    settings = Settings(_env_file=None)
    assert (settings.llm_effort, settings.llm_draft_effort, settings.retrieval_rewrite_effort) == (
        "xhigh", "high", "low")
    assert settings.llm_max_output_tokens == 32000
    for effort in EFFORT_LEVELS:
        assert Settings(_env_file=None, llm_effort=effort).llm_effort == effort
    with pytest.raises(ValidationError):
        Settings(_env_file=None, llm_effort="extreme")
    with pytest.raises(ValidationError):
        Settings(_env_file=None, retrieval_rewrite_effort="none")


def test_gateway_factory_defaults_to_the_rewrite_effort():
    pytest.importorskip("anthropic")
    settings = Settings(_env_file=None, llm_backend="anthropic", llm_model="claude-sonnet-5-5",
                        llm_api_key="test-key-not-used", retrieval_rewrite_effort="medium")
    gateway = build_llm_gateway(settings)
    assert isinstance(gateway, AnthropicAdapter)
    # a call that states no effort (the retrieval rewrite) must not inherit the answer effort
    assert gateway._effort == "medium" != settings.llm_effort
    assert supports_effort(gateway) and supports_max_output_tokens(gateway)


def test_reasoning_capabilities_need_named_keywords():
    class _Plain:
        async def generate(self, prompt, max_tokens=2048, temperature=0.3, stop=None, *, json_schema=None): ...

    class _Kwargs:
        async def generate(self, prompt, **kwargs): ...

    assert not supports_effort(_Plain()) and not supports_max_output_tokens(_Plain())
    assert not supports_effort(_Kwargs()) and not supports_max_output_tokens(_Kwargs())
    assert not supports_effort(object())


class _ReasoningGateway:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def generate(self, prompt, max_tokens=2048, temperature=0.3, stop=None, *, json_schema=None, effort=None,
                       max_output_tokens=None):
        self.calls.append({"max_tokens": max_tokens, "effort": effort, "max_output_tokens": max_output_tokens})
        return LLMGenerationResult(text=json.dumps(BODY, ensure_ascii=False), prompt_tokens=900,
                                   completion_tokens=300, thinking_tokens=189)


def _search() -> SearchResult:
    item = EvidenceItem(id="e0", query_id="q", source_type="chunk", source_id="c0", score=1.0, rank=1,
                        document_id="doc-0", page_number=1, title="Código Procesal", snippet="extracto",
                        text=TEXT, metadata={"source_text": TEXT})
    query = Query(id="q", collection_id="c", text="¿Cuál es el plazo?", normalized_text="cual es el plazo",
                  language="es", intent="exact", route_mode="factual_local")
    pack = EvidencePack(query_id="q", route_mode="factual_local", items=[item], selected_count=1,
                        packing="window", token_counter="chars3")
    return SearchResult(query=query, hits=[], evidence_pack=pack, route_reason="r")


@pytest.mark.asyncio
async def test_answer_call_uses_answer_effort_output_cap_and_records_thinking(monkeypatch):
    settings = Settings(_env_file=None, answer_citation_contract="sentence_ids", evidence_budget_mode="window",
                        llm_backend="anthropic", llm_model="claude-sonnet-5-5", llm_effort="max",
                        llm_max_output_tokens=24000)
    monkeypatch.setattr("atenex_nova.application.orchestrators.answer_orchestrator.get_settings", lambda: settings)
    gateway = _ReasoningGateway()
    bundle = await AnswerOrchestrator(generator=gateway).compose(_search())
    assert gateway.calls == [{"max_tokens": 4096, "effort": "max", "max_output_tokens": 24000}]
    trace = bundle.answer.evidence_trace
    assert trace["sentence_citations"]["generation"] == {"effort": "max", "max_output_tokens": 24000,
                                                         "thinking_tokens": 189}
    assert trace["synthesis_stages"][0]["thinking_tokens"] == 189
    assert (bundle.answer.input_token_count, bundle.answer.output_token_count) == (900, 300)
