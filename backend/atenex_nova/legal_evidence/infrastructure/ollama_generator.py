"""Re-export of the corpus-independent local Ollama ``TextGenerator`` (kept for the experiment scripts)."""

from atenex_nova.infrastructure.llm.ollama_text_generator import (
    ANSWER_OPTIONS,
    REWRITE_OPTIONS,
    OllamaGenerator,
)

__all__ = ["ANSWER_OPTIONS", "REWRITE_OPTIONS", "OllamaGenerator"]
