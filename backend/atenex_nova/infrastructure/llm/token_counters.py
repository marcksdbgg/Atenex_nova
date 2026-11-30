"""Token counters for the window-sized evidence packer (``evidence_token_counter``).

- ``chars3``: ``ceil(len(text) / 3)``; no model download, deliberately pessimistic for Spanish and English prose
  with modern tokenizers (about 3.5-4.5 characters per token), so a pack sized with it fits the real window;
- ``tokenizer``: exact counts with a local Hugging Face tokenizer (``evidence_tokenizer``: path or model id already in
  the local cache; nothing is downloaded at request time if the cache holds it).

The window budget keeps a safety ratio (``EvidenceBudgetPolicy.safety_ratio``) on top of either counter.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache
from typing import Any

TokenCounter = Callable[[str], int]


def chars3(text: str) -> int:
    return (len(text) + 2) // 3


@lru_cache(maxsize=4)
def _tokenizer(name: str) -> Any:
    from transformers import AutoTokenizer

    return AutoTokenizer.from_pretrained(name)


def token_counter_from_settings(settings: Any) -> tuple[str, TokenCounter]:
    """(label for the audit, counting function) configured by ``evidence_token_counter``."""
    if settings.evidence_token_counter == "tokenizer":
        name = settings.evidence_tokenizer
        if not name:
            raise ValueError("evidence_token_counter=tokenizer needs evidence_tokenizer")
        tokenizer = _tokenizer(str(name))

        def count(text: str) -> int:
            return len(tokenizer(text, add_special_tokens=False)["input_ids"])

        return f"tokenizer:{name}", count
    return "chars3", chars3
