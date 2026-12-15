"""Context windows of the answering models, from the provider when it can tell, else from a dated table.

Order of resolution (first that answers wins):

1. an explicit configured window (``llm_context_tokens``; for Ollama this IS the window, because the server
   allocates ``num_ctx`` tokens and silently truncates longer prompts);
2. the provider: Anthropic Models API ``max_input_tokens``; Ollama ``/api/show`` ``<arch>.context_length`` (the
   model's native maximum, used only to reject a configured ``num_ctx`` above it);
3. ``KNOWN_CONTEXT_TOKENS`` (checked 2026-11-13 against the Anthropic model table; Qwen3 model card).

The result is a ``ContextLimits`` whose ``source`` records where the window came from, so every run manifest can say
why its evidence budget had the size it had.
"""

from __future__ import annotations

import json
import urllib.request
from typing import Any

from atenex_nova.domain.services.context_budget import (
    ContextLimits,
    EvidenceBudgetPolicy,
    evidence_token_budget,
)

KNOWN_CONTEXT_TOKENS: dict[str, int] = {
    "claude-fable-5-2": 1_000_000,
    "claude-opus-5-5": 1_000_000,
    "claude-opus-5": 1_000_000,
    "claude-sonnet-5-5": 1_000_000,
    "claude-haiku-5-5": 1_000_000,
    "claude-haiku-4-5": 200_000,
    "qwen3:8b": 40_960,
}
OLLAMA_DEFAULT_NUM_CTX = 8192  # what Atenex sends when nothing is configured (the validated answer runs)


def known_context_tokens(model: str) -> int | None:
    return KNOWN_CONTEXT_TOKENS.get(model)


def anthropic_context_limits(model: str, reserved_output_tokens: int, *, client: Any = None,
                             configured: int | None = None) -> ContextLimits:
    if configured:
        return ContextLimits(configured, reserved_output_tokens, "configured")
    if client is not None:
        try:
            window = int(client.models.retrieve(model).max_input_tokens)
            return ContextLimits(window, reserved_output_tokens, "anthropic models api")
        except Exception:  # network or SDK shape: fall back to the dated table
            pass
    known = known_context_tokens(model)
    if known is None:
        raise ValueError(f"unknown context window for {model}; configure llm_context_tokens")
    return ContextLimits(known, reserved_output_tokens, "model table 2026-11-13")


def ollama_native_context(base_url: str, model: str, timeout: float = 30.0) -> int | None:
    """``<arch>.context_length`` reported by ``/api/show`` (None if the server does not report it)."""
    request = urllib.request.Request(base_url.rstrip("/") + "/api/show", data=json.dumps({"model": model}).encode(),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        info = json.load(response).get("model_info") or {}
    lengths = [int(v) for k, v in info.items() if k.endswith(".context_length")]
    return lengths[0] if lengths else None


def ollama_context_limits(num_ctx: int, reserved_output_tokens: int, *, native: int | None = None) -> ContextLimits:
    if native is not None and num_ctx > native:
        raise ValueError(f"num_ctx {num_ctx} exceeds the model's native context length {native}")
    return ContextLimits(num_ctx, reserved_output_tokens, "configured num_ctx")


ANTHROPIC_THINKING_HEADROOM = 8000  # AnthropicAdapter default: thinking tokens count against max_tokens


def settings_context_limits(settings: Any) -> ContextLimits:
    """Window of the documentary answer path from ``Settings`` (no network): configured, else the model table.

    The reserved output is the answer reserve plus, for Anthropic, the thinking headroom the adapter adds; Anthropic
    answers are sent with the absolute cap ``llm_max_output_tokens`` (thinking included), so the reserve is never
    smaller than that cap.
    """
    reserve = int(settings.evidence_answer_reserve_tokens)
    if settings.llm_backend == "anthropic":
        reserve = max(reserve + ANTHROPIC_THINKING_HEADROOM, int(getattr(settings, "llm_max_output_tokens", 0)))
    if settings.llm_context_tokens:
        return ContextLimits(int(settings.llm_context_tokens), reserve, "configured")
    window = known_context_tokens(settings.llm_model)
    if window is None:
        raise ValueError(f"evidence_budget_mode=window needs llm_context_tokens for model {settings.llm_model}")
    if settings.llm_backend in {"ollama", "llamacpp", "openai_compatible"}:
        # a self-hosted server allocates its configured window, not the model's native maximum
        raise ValueError("evidence_budget_mode=window with a self-hosted model needs llm_context_tokens (num_ctx)")
    return ContextLimits(window, reserve, "model table 2026-11-13")


def settings_evidence_budget(settings: Any) -> int | None:
    """Evidence tokens for the documentary path, or None to keep the per-route budget."""
    if settings.evidence_budget_mode != "window":
        return None
    policy = EvidenceBudgetPolicy(max_evidence_tokens=settings.evidence_max_tokens)
    return evidence_token_budget(settings_context_limits(settings), int(settings.evidence_prompt_allowance_tokens),
                                 policy)


def check_evidence_budget_settings(settings: Any) -> None:
    """Fail at startup, not inside the first answer, when ``evidence_budget_mode=window`` cannot size the budget.

    Raises ``ValueError`` (unknown window, self-hosted model without ``llm_context_tokens``) or
    ``ContextWindowTooSmallError`` (the window leaves no room for evidence).
    """
    if settings.evidence_budget_mode == "window":
        settings_evidence_budget(settings)
