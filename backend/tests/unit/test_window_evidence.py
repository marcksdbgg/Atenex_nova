"""Window-sized evidence in the documentary chat path: ranked limit, token counters, history against the window."""

from __future__ import annotations

import pytest

from atenex_nova.application.orchestrators.answer_orchestrator import AnswerOrchestrator
from atenex_nova.application.orchestrators.retrieval_orchestrator import RetrievalOrchestrator
from atenex_nova.domain.entities.evidence_item import EvidenceItem
from atenex_nova.infrastructure.llm.token_counters import chars3, token_counter_from_settings
from atenex_nova.shared.config.settings import Settings


def _retrieval(settings: Settings) -> RetrievalOrchestrator:
    orchestrator = RetrievalOrchestrator.__new__(RetrievalOrchestrator)
    orchestrator._settings = settings
    return orchestrator


def _answer(settings: Settings) -> AnswerOrchestrator:
    orchestrator = AnswerOrchestrator.__new__(AnswerOrchestrator)
    orchestrator._settings = settings
    return orchestrator


def test_ranked_limit_is_the_route_limit_or_the_whole_pool_in_window_mode():
    assert _retrieval(Settings(_env_file=None))._ranked_limit("exact") == 8
    window = Settings(_env_file=None, evidence_budget_mode="window", retrieval_pool_size=100)
    assert _retrieval(window)._ranked_limit("exact") == 100
    assert _retrieval(window)._ranked_limit("multi_hop") == 100


def test_evidence_items_carry_the_whole_text_and_keep_the_excerpt():
    item = EvidenceItem(id="e", query_id="q", source_type="chunk", source_id="c", score=1.0, rank=1)
    assert item.text == ""
    from atenex_nova.application.orchestrators.retrieval_orchestrator import SearchHit

    hit = SearchHit(id="c", source_type="chunk", source_id="c", document_id="d", title="T", snippet="extracto",
                    score=1.0, rank=1, metadata={"source_text": "texto completo del fragmento"})
    assert RetrievalOrchestrator._generation_text(hit) == "texto completo del fragmento"
    hit.metadata = {}
    assert RetrievalOrchestrator._generation_text(hit) == "extracto"


def test_token_counters():
    assert chars3("") == 0 and chars3("abc") == 1 and chars3("abcd") == 2
    label, count = token_counter_from_settings(Settings(_env_file=None))
    assert label == "chars3" and count("abcdef") == 2
    with pytest.raises(ValueError, match="evidence_tokenizer"):
        Settings(_env_file=None, evidence_token_counter="tokenizer")


def test_history_is_charged_against_the_window_not_a_fixed_limit():
    legacy = _answer(Settings(_env_file=None))
    assert legacy._max_prompt_tokens() == 8000 and legacy._prompt_tokens("x" * 400) == 100
    window = _answer(Settings(_env_file=None, evidence_budget_mode="window", llm_context_tokens=32768,
                              evidence_answer_reserve_tokens=4096))
    assert window._max_prompt_tokens() == 32768 - 4096
    assert window._prompt_tokens("x" * 300) == 100  # chars3
    anthropic = _answer(Settings(_env_file=None, evidence_budget_mode="window", llm_backend="anthropic",
                                 llm_model="claude-opus-5-5"))
    # the reserve is the larger of answer reserve + thinking headroom and the absolute output cap (32,000)
    assert anthropic._max_prompt_tokens() == 1_000_000 - 32_000
    small_cap = _answer(Settings(_env_file=None, evidence_budget_mode="window", llm_backend="anthropic",
                                 llm_model="claude-opus-5-5", llm_max_output_tokens=4096))
    assert small_cap._max_prompt_tokens() == 1_000_000 - 4096 - 8000
