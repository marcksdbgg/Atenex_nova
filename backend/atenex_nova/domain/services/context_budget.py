"""Evidence budget sized to the context window of the model that will answer (any provider).

The fixed 3,000-token pack of the pilot was a property of qwen3:8b at ``num_ctx 8192``, not of the method. The
chat-vs-atenex-v1 diagnosis showed that evidence coverage, not answer writing, limited Atenex: with the complete gold
evidence in the pack the large model was right 7/7, without it 0/5. So the evidence budget follows the window:

    evidence = (context window - reserved output - prompt without evidence) x safety ratio, optionally capped

Evidence has priority over everything except the answer itself: the instruction and question are charged first
(they are needed), the output reservation is the model's answer plus thinking, and everything else goes to evidence.
The safety ratio absorbs the difference between the packing tokenizer and the model's own tokenizer. A cap
(``max_evidence_tokens``) exists only as an explicit cost ceiling; it is not a default.

Pure domain code: windows come from the infrastructure (model tables, provider APIs or the configured ``num_ctx``).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ContextLimits:
    """What one model call can hold: the whole window (input + output) and the output it must keep free."""

    context_tokens: int
    reserved_output_tokens: int
    source: str = "declared"  # where the window came from: provider API, model table, configured num_ctx...

    def __post_init__(self) -> None:
        if self.context_tokens < 1 or self.reserved_output_tokens < 0:
            raise ValueError("context window must be positive and the output reservation non-negative")
        if self.reserved_output_tokens >= self.context_tokens:
            raise ValueError("output reservation does not leave room for any input")


@dataclass(frozen=True)
class EvidenceBudgetPolicy:
    safety_ratio: float = 0.85
    max_evidence_tokens: int | None = None
    min_evidence_tokens: int = 512

    def __post_init__(self) -> None:
        if not 0 < self.safety_ratio <= 1:
            raise ValueError("safety ratio must be in (0, 1]")
        if self.max_evidence_tokens is not None and self.max_evidence_tokens < self.min_evidence_tokens:
            raise ValueError("evidence cap below the minimum evidence budget")
        if self.min_evidence_tokens < 1:
            raise ValueError("minimum evidence budget must be positive")


class ContextWindowTooSmallError(ValueError):
    """The model cannot hold the prompt, the reserved answer and a minimum of evidence."""


def evidence_token_budget(limits: ContextLimits, prompt_overhead_tokens: int,
                          policy: EvidenceBudgetPolicy | None = None) -> int:
    """Tokens available for the evidence block once the answer and the prompt without evidence are reserved."""
    policy = policy or EvidenceBudgetPolicy()
    if prompt_overhead_tokens < 0:
        raise ValueError("prompt overhead cannot be negative")
    free = limits.context_tokens - limits.reserved_output_tokens - prompt_overhead_tokens
    budget = int(free * policy.safety_ratio)
    if policy.max_evidence_tokens is not None:
        budget = min(budget, policy.max_evidence_tokens)
    if budget < policy.min_evidence_tokens:
        raise ContextWindowTooSmallError(
            f"window {limits.context_tokens} leaves {budget} evidence tokens (< {policy.min_evidence_tokens}) after "
            f"{limits.reserved_output_tokens} output and {prompt_overhead_tokens} prompt tokens")
    return budget
