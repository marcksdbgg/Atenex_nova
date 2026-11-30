"""Local Ollama ``TextGenerator`` for evidence answers and query rewrites (parameters of the validated experiments).

- answers (``json_output=True``): ``/api/generate`` with ``format: json``, think off, ``num_ctx`` (default 8192),
  ``num_predict`` (default 768), ``temperature 0.2`` and the configured seed (R pilot, answer-v2);
- rewrites (``json_output=False``): ``/api/chat`` with think off, ``temperature 0``, ``seed 418``,
  ``num_predict 512`` (retrieval-lay-v1).

The model name is pinned by configuration and, when a digest is given, checked against ``/api/tags`` before the
first call. Only the local service is used; no remote endpoint is accepted. ``context_limits()`` reports the
configured window (``num_ctx`` is what Ollama allocates; longer prompts are truncated by the server), checked against
the model's native context length when ``check_native_context`` is set.
"""

from __future__ import annotations

import json
import urllib.request
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

from atenex_nova.domain.services.context_budget import ContextLimits
from atenex_nova.infrastructure.llm.model_limits import ollama_context_limits, ollama_native_context

ANSWER_OPTIONS = {"num_ctx": 8192, "num_predict": 768, "temperature": 0.2}
REWRITE_OPTIONS = {"temperature": 0, "seed": 418, "num_predict": 512}
_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


@dataclass
class OllamaGenerator:
    base_url: str = "http://127.0.0.1:11434"
    model: str = "qwen3:8b"
    model_digest: str | None = None
    answer_seed: int = 418
    timeout: float = 600.0
    num_ctx: int = 8192
    num_predict: int = 768
    check_native_context: bool = False
    _checked: bool = field(default=False, init=False, repr=False)

    def __post_init__(self) -> None:
        if urlparse(self.base_url).hostname not in _LOCAL_HOSTS:
            raise ValueError("OllamaGenerator uses only the local Ollama service")

    def _post(self, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(self.base_url + path, data=data, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            value = json.load(response)
        if not isinstance(value, dict):
            raise TypeError("Ollama response is not an object")
        return value

    def _check_model(self) -> None:
        if self._checked or self.model_digest is None:
            return
        models = self._post("/api/tags").get("models", [])
        digest = next((m.get("digest") for m in models if m.get("name") == self.model), None)
        if digest != self.model_digest:
            raise RuntimeError(f"Ollama model {self.model} does not match the pinned digest")
        self._checked = True

    def context_limits(self) -> ContextLimits:
        native = ollama_native_context(self.base_url, self.model) if self.check_native_context else None
        return ollama_context_limits(self.num_ctx, self.num_predict, native=native)

    def generate(self, prompt: str, *, json_output: bool) -> str:
        self._check_model()
        if json_output:
            raw = self._post("/api/generate", {"model": self.model, "prompt": prompt, "stream": False, "think": False,
                                               "format": "json",
                                               "options": {**ANSWER_OPTIONS, "num_ctx": self.num_ctx,
                                                           "num_predict": self.num_predict,
                                                           "seed": self.answer_seed}})
            text = raw.get("response", "")
        else:
            raw = self._post("/api/chat", {"model": self.model, "messages": [{"role": "user", "content": prompt}],
                                           "stream": False, "think": False, "options": REWRITE_OPTIONS})
            text = (raw.get("message") or {}).get("content", "")
        if not isinstance(text, str):
            raise TypeError("Ollama output is not text")
        return text
