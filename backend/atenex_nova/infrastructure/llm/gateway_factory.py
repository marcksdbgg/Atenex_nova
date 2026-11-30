"""One place that turns settings into an ``LLMGateway`` (Ollama, llama.cpp, OpenAI-compatible or Anthropic)."""

from __future__ import annotations

from atenex_nova.infrastructure.llm.anthropic_adapter import AnthropicAdapter
from atenex_nova.infrastructure.llm.llm_gateway import LlamaCppAdapter, LLMGateway, OllamaAdapter
from atenex_nova.infrastructure.llm.openai_compatible_adapter import OpenAICompatibleAdapter
from atenex_nova.shared.config.settings import Settings


def build_llm_gateway(settings: Settings) -> LLMGateway:
    api_key = settings.llm_api_key.get_secret_value() if settings.llm_api_key else None
    if settings.llm_backend == "anthropic":
        return AnthropicAdapter(model=settings.llm_model, api_key=api_key,
                                timeout_seconds=settings.llm_timeout_seconds, effort=settings.llm_effort)
    if settings.llm_backend == "openai_compatible":
        return OpenAICompatibleAdapter(base_url=settings.llm_url, model=settings.llm_model, api_key=api_key,
                                       timeout_seconds=settings.llm_timeout_seconds,
                                       token_parameter=settings.llm_token_parameter)
    if settings.llm_backend == "llamacpp":
        return LlamaCppAdapter(url=settings.llm_url, required=settings.llm_required)
    return OllamaAdapter(url=settings.llm_url, model=settings.llm_model, required=settings.llm_required)
