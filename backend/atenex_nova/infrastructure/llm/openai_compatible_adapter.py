"""Explicit text-only Chat Completions adapter for a configured endpoint.

No provider fallback, automatic retry, token estimate, or model selection. Endpoint
and model capabilities must be fixed by the caller before an experiment starts.
"""

from __future__ import annotations

import asyncio
import math
from dataclasses import dataclass
from typing import Any, Literal
from urllib.parse import urlsplit

import httpx

from atenex_nova.infrastructure.llm.llm_gateway import LLMGenerationResult
from atenex_nova.shared.exceptions.base import ServiceUnavailableError


@dataclass(frozen=True)
class ChatCompletionResult(LLMGenerationResult):
    finish_reason: str | None = None
    reported_model: str | None = None
    request_id: str | None = None


class IncompleteGenerationError(ServiceUnavailableError):
    """Preserve partial output and reported usage without returning it as success."""

    def __init__(self, result: ChatCompletionResult) -> None:
        super().__init__(service="llm", message=f"Incomplete chat completion: {result.finish_reason}")
        self.result = result


class OpenAICompatibleAdapter:
    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str | None = None,
        timeout_seconds: float = 120,
        token_parameter: Literal["max_completion_tokens", "max_tokens"] = "max_completion_tokens",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        url = urlsplit(base_url)
        if (url.scheme not in {"http", "https"} or not url.hostname or url.username
                or url.password or url.query or url.fragment):
            raise ValueError("Expected HTTP API base URL without credentials, query or fragment")
        if not model.strip() or not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("Model and finite positive timeout are required")
        if token_parameter not in {"max_completion_tokens", "max_tokens"}:
            raise ValueError("Unsupported output-token parameter")
        self._endpoint = base_url.rstrip("/") + "/chat/completions"
        self._model = model
        self._api_key = api_key
        self._timeout = timeout_seconds
        self._token_parameter = token_parameter
        self._transport = transport

    async def generate(
        self,
        prompt: str,
        max_tokens: int = 2048,
        temperature: float = 0.3,
        stop: list[str] | None = None,
        *,
        json_schema: dict[str, Any] | None = None,
    ) -> ChatCompletionResult:
        if type(max_tokens) is not int or max_tokens < 1 or not math.isfinite(temperature) or not 0 <= temperature <= 2:
            raise ValueError("Invalid generation budget or temperature")
        if stop is not None and (not 1 <= len(stop) <= 4 or any(not isinstance(s, str) or not s for s in stop)):
            raise ValueError("Expected one to four nonempty stop strings")
        payload: dict[str, Any] = {
            "model": self._model, "messages": [{"role": "user", "content": prompt}],
            self._token_parameter: max_tokens, "temperature": temperature, "stream": False,
        }
        if stop is not None:
            payload["stop"] = stop
        if json_schema is not None:  # structured outputs (the endpoint must support json_schema response formats)
            payload["response_format"] = {"type": "json_schema",
                                          "json_schema": {"name": "atenex_answer", "schema": json_schema,
                                                          "strict": True}}
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
        try:
            # The total deadline also bounds a peer sending small chunks indefinitely.
            async with asyncio.timeout(self._timeout):
                async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport,
                                             follow_redirects=False) as client:
                    response = await client.post(self._endpoint, json=payload, headers=headers)
                    response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise ServiceUnavailableError("llm", f"Chat completion HTTP {exc.response.status_code}") from None
        except (httpx.RequestError, TimeoutError):
            raise ServiceUnavailableError("llm", "Chat completion transport failure or timeout") from None
        # CancelledError deliberately propagates: cancellation must never trigger a retry.
        try:
            data = response.json()
            if not isinstance(data, dict) or not isinstance(data.get("choices"), list) or len(data["choices"]) != 1:
                raise ValueError("Expected exactly one completion")
            choice = data["choices"][0]
            message = choice["message"]
            content = message.get("content")
            reason = choice.get("finish_reason")
            if not isinstance(reason, str) or (content is not None and not isinstance(content, str)):
                raise ValueError("Invalid text completion")
            usage = data.get("usage")
            if usage is not None and not isinstance(usage, dict):
                raise ValueError("Invalid usage")

            def token_count(key: str) -> int | None:
                value = usage.get(key) if usage else None
                if value is not None and (type(value) is not int or value < 0):
                    raise ValueError("Invalid reported token count")
                return value

            reported_model = data.get("model")
            if reported_model is not None and not isinstance(reported_model, str):
                raise ValueError("Invalid reported model")
            result = ChatCompletionResult(
                text=content or "", prompt_tokens=token_count("prompt_tokens"),
                completion_tokens=token_count("completion_tokens"), finish_reason=reason,
                reported_model=reported_model, request_id=response.headers.get("x-request-id"),
            )
            if reason != "stop" or message.get("refusal") or message.get("tool_calls") or message.get("function_call"):
                raise IncompleteGenerationError(result)
            if not result.text.strip():
                raise ValueError("Empty completion")
            return result
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            raise ServiceUnavailableError("llm", "Malformed or empty chat completion response") from None
