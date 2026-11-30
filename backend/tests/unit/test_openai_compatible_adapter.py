"""Network contract checks; never contact an external provider."""

import asyncio
import json

import httpx
import pytest

from atenex_nova.infrastructure.llm.openai_compatible_adapter import (
    IncompleteGenerationError,
    OpenAICompatibleAdapter,
)
from atenex_nova.shared.exceptions.base import ServiceUnavailableError


def reply(**overrides):
    return {"model": "pinned-model", "choices": [{"message": {"content": "cita\n exacta"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 4}, **overrides}


@pytest.mark.asyncio
async def test_exact_prompt_credentials_and_reported_usage():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json=reply(), headers={"x-request-id": "trace-1"})

    adapter = OpenAICompatibleAdapter(base_url="http://local.test/v1/", model="pinned-model", api_key="test-key",
                                      transport=httpx.MockTransport(handler))
    result = await adapter.generate("evidencia\n original", max_tokens=9, temperature=.2, stop=["END"])
    assert len(calls) == 1
    assert str(calls[0].url) == "http://local.test/v1/chat/completions"
    assert calls[0].headers["Authorization"] == "Bearer test-key"
    assert json.loads(calls[0].content) == {"model": "pinned-model", "messages": [{"role": "user", "content": "evidencia\n original"}],
                                          "max_completion_tokens": 9, "temperature": .2, "stream": False, "stop": ["END"]}
    assert (result.text, result.prompt_tokens, result.completion_tokens, result.request_id) == ("cita\n exacta", 12, 4, "trace-1")


@pytest.mark.asyncio
async def test_missing_usage_stays_unknown_and_legacy_limit_is_explicit():
    def handler(request):
        assert "Authorization" not in request.headers
        body = json.loads(request.content)
        assert body["max_tokens"] == 7 and "max_completion_tokens" not in body
        return httpx.Response(200, json=reply(usage=None))

    adapter = OpenAICompatibleAdapter(base_url="http://local.test/v1", model="m", token_parameter="max_tokens",
                                      transport=httpx.MockTransport(handler))
    result = await adapter.generate("q", max_tokens=7)
    assert result.prompt_tokens is None and result.completion_tokens is None


@pytest.mark.asyncio
@pytest.mark.parametrize("reason", ["length", "content_filter", "tool_calls"])
async def test_incomplete_result_preserves_usage_but_never_returns_success(reason):
    data = reply()
    data["choices"][0]["finish_reason"] = reason
    adapter = OpenAICompatibleAdapter(base_url="http://local.test/v1", model="m",
                                      transport=httpx.MockTransport(lambda _: httpx.Response(200, json=data)))
    with pytest.raises(IncompleteGenerationError) as error:
        await adapter.generate("q")
    assert error.value.result.completion_tokens == 4
    assert error.value.result.text == "cita\n exacta"


@pytest.mark.asyncio
@pytest.mark.parametrize("data", [{}, reply(usage={"prompt_tokens": True}), reply(choices=[]),
                                      reply(choices=[{"message": {"content": None}, "finish_reason": "stop"}])])
async def test_malformed_response_is_explicit(data):
    adapter = OpenAICompatibleAdapter(base_url="http://local.test/v1", model="m",
                                      transport=httpx.MockTransport(lambda _: httpx.Response(200, json=data)))
    with pytest.raises(ServiceUnavailableError, match="Malformed"):
        await adapter.generate("q")


@pytest.mark.asyncio
async def test_http_failure_has_no_retry_and_no_body_or_secret_in_error():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(429, text="private document and credential")

    adapter = OpenAICompatibleAdapter(base_url="http://local.test/v1", model="m", transport=httpx.MockTransport(handler))
    with pytest.raises(ServiceUnavailableError, match="HTTP 429") as error:
        await adapter.generate("q")
    assert len(calls) == 1 and "private document" not in str(error.value)


@pytest.mark.asyncio
async def test_total_timeout_and_cancellation_propagation():
    started = asyncio.Event()

    async def handler(request):
        started.set()
        await asyncio.Event().wait()

    adapter = OpenAICompatibleAdapter(base_url="http://local.test/v1", model="m", timeout_seconds=.02,
                                      transport=httpx.MockTransport(handler))
    with pytest.raises(ServiceUnavailableError, match="timeout"):
        await adapter.generate("q")
    started.clear()
    task = asyncio.create_task(adapter.generate("q"))
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


@pytest.mark.asyncio
async def test_configured_orchestrator_uses_the_adapter_and_masks_key(monkeypatch):
    from atenex_nova.application.orchestrators.answer_orchestrator import AnswerOrchestrator
    from atenex_nova.shared.config.settings import Settings

    settings = Settings(_env_file=None, llm_backend="openai_compatible", llm_url="http://local.test/v1",
                        llm_model="pinned", llm_api_key="private-test-key", llm_token_parameter="max_tokens")
    assert "private-test-key" not in repr(settings)

    def handler(request):
        assert request.headers["Authorization"] == "Bearer private-test-key"
        assert json.loads(request.content)["model"] == "pinned"
        assert json.loads(request.content)["max_tokens"] == 8
        return httpx.Response(200, json=reply())

    monkeypatch.setattr("atenex_nova.infrastructure.llm.gateway_factory.OpenAICompatibleAdapter",
                        lambda **kwargs: OpenAICompatibleAdapter(**kwargs, transport=httpx.MockTransport(handler)))
    orchestrator = object.__new__(AnswerOrchestrator)
    orchestrator._settings = settings
    gateway = orchestrator._build_generator(settings.llm_backend)
    assert (await gateway.generate("q", max_tokens=8)).text == "cita\n exacta"
