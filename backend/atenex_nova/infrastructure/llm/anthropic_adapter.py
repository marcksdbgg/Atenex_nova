"""Anthropic Messages API generation for Atenex (official ``anthropic`` SDK, imported lazily).

Two adapters over the same request builder, so the experiments and the product send identical requests:

- ``AnthropicTextGenerator``: the synchronous ``TextGenerator`` port of the evidence-answer use case. With
  ``json_output=True`` and a ``json_schema`` it uses structured outputs (``output_config.format``), the Anthropic
  counterpart of Ollama's ``format: json``;
- ``AnthropicAdapter``: the asynchronous ``LLMGateway`` used by the documentary answer orchestrator
  (``ATENEX_LLM_BACKEND=anthropic``).

Current models (Sonnet 5.5, Opus 5.5) think adaptively and reject sampling parameters and explicit thinking
configuration (``thinking: disabled`` and ``budget_tokens`` return HTTP 400), so neither ``temperature``/``top_p`` nor
``thinking`` is ever sent: depth is set only with ``output_config.effort``, per adapter (default) or per call.
Thinking tokens count against ``max_tokens``: a call either states the visible-answer budget (``max_tokens``, to which
``thinking_headroom`` is added) or the absolute output cap (``max_output_tokens``, thinking included). The thinking
tokens the API reports (``usage.output_tokens_details.thinking_tokens``) are kept on the result. The API key is read
from the argument or ``ANTHROPIC_API_KEY`` by the SDK and is never logged. A refusal or a truncated answer raises
``ServiceUnavailableError`` with the partial text attached instead of being returned as success.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from atenex_nova.domain.services.context_budget import ContextLimits
from atenex_nova.infrastructure.llm.llm_gateway import LLMGenerationResult
from atenex_nova.infrastructure.llm.model_limits import anthropic_context_limits
from atenex_nova.shared.exceptions.base import ServiceUnavailableError

DEFAULT_MODEL = "claude-opus-5-5"
DEFAULT_MAX_TOKENS = 16000
EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")


@dataclass(frozen=True)
class AnthropicResult(LLMGenerationResult):
    stop_reason: str | None = None
    reported_model: str | None = None
    request_id: str | None = None


class IncompleteAnthropicGenerationError(ServiceUnavailableError):
    def __init__(self, result: AnthropicResult) -> None:
        super().__init__(service="llm", message=f"Anthropic generation stopped with {result.stop_reason}")
        self.result = result


def build_request(model: str, prompt: str, *, max_tokens: int, effort: str | None,
                  json_schema: Mapping[str, Any] | None = None, stop: list[str] | None = None) -> dict[str, Any]:
    """Messages API parameters for one single-turn text request.

    ``max_tokens`` is the absolute output cap (thinking included). No ``thinking`` block and no sampling parameter is
    built: on the current models thinking is adaptive and ``effort`` is its only control.
    """
    if effort is not None and effort not in EFFORT_LEVELS:
        raise ValueError(f"unknown effort {effort!r}; expected one of {', '.join(EFFORT_LEVELS)}")
    if type(max_tokens) is not int or max_tokens < 1:
        raise ValueError("max_tokens must be a positive integer")
    params: dict[str, Any] = {"model": model, "max_tokens": max_tokens,
                              "messages": [{"role": "user", "content": prompt}]}
    output_config: dict[str, Any] = {}
    if effort:
        output_config["effort"] = effort
    if json_schema is not None:
        output_config["format"] = {"type": "json_schema", "schema": dict(json_schema)}
    if output_config:
        params["output_config"] = output_config
    if stop:
        params["stop_sequences"] = list(stop)
    return params


def thinking_tokens(usage: Mapping[str, Any]) -> int | None:
    """``usage.output_tokens_details.thinking_tokens`` when the API reports it (already part of ``output_tokens``)."""
    details = usage.get("output_tokens_details")
    value = details.get("thinking_tokens") if isinstance(details, Mapping) else None
    return value if type(value) is int and value >= 0 else None


def parse_message(message: Any) -> AnthropicResult:
    """Text blocks of a Messages API response (SDK object or dict) plus usage; refusals and truncation raise."""
    data = message if isinstance(message, Mapping) else message.model_dump()
    text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
    usage = data.get("usage") or {}
    result = AnthropicResult(text=text, prompt_tokens=usage.get("input_tokens"),
                             completion_tokens=usage.get("output_tokens"), thinking_tokens=thinking_tokens(usage),
                             stop_reason=data.get("stop_reason"), reported_model=data.get("model"),
                             request_id=data.get("id"))
    if result.stop_reason not in {"end_turn", "stop_sequence"} or not text.strip():
        raise IncompleteAnthropicGenerationError(result)
    return result


def _client(api_key: str | None, timeout: float, *, asynchronous: bool) -> Any:
    try:
        import anthropic  # type: ignore[import-not-found,unused-ignore]  # optional dependency
    except ImportError as exc:  # pragma: no cover - depends on the environment
        raise ServiceUnavailableError("llm", "the anthropic package is not installed") from exc
    cls = anthropic.AsyncAnthropic if asynchronous else anthropic.Anthropic
    return cls(api_key=api_key, timeout=timeout) if api_key else cls(timeout=timeout)


class AnthropicTextGenerator:
    """Synchronous ``TextGenerator`` for the evidence-answer use case."""

    def __init__(self, model: str = DEFAULT_MODEL, *, json_schema: Mapping[str, Any] | None = None,
                 effort: str | None = "medium", max_tokens: int = DEFAULT_MAX_TOKENS, api_key: str | None = None,
                 timeout: float = 600.0, client: Any = None, context_tokens: int | None = None) -> None:
        self.model, self.json_schema, self.effort, self.max_tokens = model, json_schema, effort, max_tokens
        self._client = client if client is not None else _client(api_key, timeout, asynchronous=False)
        self._context_tokens = context_tokens
        self.last_result: AnthropicResult | None = None

    def context_limits(self) -> ContextLimits:
        """Window from the configuration, else the Models API, else the dated table; ``max_tokens`` is reserved."""
        return anthropic_context_limits(self.model, self.max_tokens, client=self._client,
                                        configured=self._context_tokens)

    def request(self, prompt: str, *, json_output: bool) -> dict[str, Any]:
        return build_request(self.model, prompt, max_tokens=self.max_tokens, effort=self.effort,
                             json_schema=self.json_schema if json_output else None)

    def generate(self, prompt: str, *, json_output: bool) -> str:
        self.last_result = parse_message(self._client.messages.create(**self.request(prompt, json_output=json_output)))
        if json_output and self.json_schema is None:
            json.loads(self.last_result.text)  # fail loudly rather than pass non-JSON on as a response
        return self.last_result.text


class AnthropicAdapter:
    """Asynchronous ``LLMGateway`` for the documentary answer orchestrator.

    ``effort`` is the default of calls that do not state one; ``generate(..., effort=...)`` overrides it for that
    call (the answer, the closed-book draft and the retrieval rewrite run at different depths over one adapter).
    """

    def __init__(self, model: str = DEFAULT_MODEL, *, api_key: str | None = None, timeout_seconds: float = 120.0,
                 effort: str | None = "medium", thinking_headroom: int = 8000, client: Any = None) -> None:
        if effort is not None and effort not in EFFORT_LEVELS:
            raise ValueError(f"unknown effort {effort!r}; expected one of {', '.join(EFFORT_LEVELS)}")
        self._model, self._effort, self._headroom = model, effort, thinking_headroom
        self._client = client if client is not None else _client(api_key, timeout_seconds, asynchronous=True)

    async def generate(self, prompt: str, max_tokens: int = 2048, temperature: float = 0.3,
                       stop: list[str] | None = None, *,
                       json_schema: Mapping[str, Any] | None = None, effort: str | None = None,
                       max_output_tokens: int | None = None) -> AnthropicResult:
        """One request. ``max_tokens`` is the visible-answer budget (``thinking_headroom`` is added on top);
        ``max_output_tokens``, when given, is sent as the absolute cap instead (thinking included)."""
        del temperature  # sampling parameters are rejected by current models; effort controls depth
        cap = max_output_tokens if max_output_tokens is not None else max_tokens + self._headroom
        params = build_request(self._model, prompt, max_tokens=cap, effort=effort or self._effort,
                               json_schema=json_schema, stop=stop)
        try:
            message = await self._client.messages.create(**params)
        except ServiceUnavailableError:
            raise
        except Exception as exc:  # SDK errors carry no prompt text; keep only the class name
            raise ServiceUnavailableError("llm", f"Anthropic request failed: {type(exc).__name__}") from None
        return parse_message(message)
