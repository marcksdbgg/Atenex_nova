"""Evidence budget sized to the answering model's context window (generic, any provider)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from atenex_nova.application.evidence_answer import (
    AnswerSettings,
    EvidenceBudget,
    contract_renderer,
    window_sized_packer,
)
from atenex_nova.application.policies.context_packing_policy import ContextPackingPolicy
from atenex_nova.application.policies.evidence_profiles import get_profile
from atenex_nova.domain.entities.evidence_item import EvidenceItem
from atenex_nova.domain.services.context_budget import (
    ContextLimits,
    ContextWindowTooSmallError,
    EvidenceBudgetPolicy,
    evidence_token_budget,
)
from atenex_nova.domain.services.evidence_packing import GreedyTokenPacker, WindowSizedPacker
from atenex_nova.domain.services.sentence_citation import AnswerContract, EvidencePassage
from atenex_nova.infrastructure.llm.anthropic_adapter import AnthropicTextGenerator
from atenex_nova.infrastructure.llm.model_limits import (
    anthropic_context_limits,
    ollama_context_limits,
    settings_context_limits,
    settings_evidence_budget,
)
from atenex_nova.infrastructure.llm.ollama_text_generator import OllamaGenerator
from atenex_nova.shared.config.settings import Settings


def words(text: str) -> int:
    return len(text.split())


def corpus(n: int, size: int = 100) -> dict[str, EvidencePassage]:
    return {f"p{i}": EvidencePassage(f"p{i}", " ".join([f"palabra{i}"] * size) + ".", f"sha{i % 3}", 1, 1)
            for i in range(n)}


def test_budget_is_window_minus_output_minus_prompt_times_safety() -> None:
    limits = ContextLimits(10_000, 1_000)
    assert evidence_token_budget(limits, 500, EvidenceBudgetPolicy(safety_ratio=1.0)) == 8_500
    assert evidence_token_budget(limits, 500, EvidenceBudgetPolicy(safety_ratio=0.5)) == 4_250
    assert evidence_token_budget(limits, 500, EvidenceBudgetPolicy(safety_ratio=1.0, max_evidence_tokens=2_000)) == 2_000


def test_window_too_small_fails_explicitly() -> None:
    with pytest.raises(ContextWindowTooSmallError):
        evidence_token_budget(ContextLimits(2_000, 1_500), 400)
    with pytest.raises(ValueError):
        ContextLimits(1_000, 1_000)


def test_larger_window_packs_more_evidence_in_rank_order() -> None:
    passages = corpus(60, size=300)
    ordered = list(passages)
    small = WindowSizedPacker(passages, words, ContextLimits(8_192, 768), lambda q: "instrucción " + q,
                              EvidenceBudgetPolicy(safety_ratio=1.0))
    large = WindowSizedPacker(passages, words, ContextLimits(1_000_000, 16_000), lambda q: "instrucción " + q,
                              EvidenceBudgetPolicy(safety_ratio=1.0))
    few, many = small.pack("q", ordered), large.pack("q", ordered)
    assert 0 < len(few) < len(many) == 60  # the candidate pool, not the budget, ends the large pack
    assert [p.id for p in few] == ordered[:len(few)]


def test_window_packer_equals_greedy_with_the_computed_budget() -> None:
    passages = corpus(30, size=37)
    packer = WindowSizedPacker(passages, words, ContextLimits(3_000, 500), lambda q: q * 3)
    budget = packer.budget("pregunta")
    assert packer.pack("pregunta", list(passages)) == GreedyTokenPacker(passages, words, budget).pack(
        "pregunta", list(passages))


def test_use_case_factory_charges_the_contract_prompt_and_renders_like_the_prompt() -> None:
    profile = get_profile("generic-es")
    passages = corpus(10)
    settings = AnswerSettings(answer_contract=AnswerContract.V2, evidence_budget=EvidenceBudget.WINDOW)
    packer = window_sized_packer(profile, settings, passages, words, ContextLimits(5_000, 1_000))
    overhead = words(profile.instructions[AnswerContract.V2])
    assert packer.budget("una pregunta") < int((5_000 - 1_000 - overhead) * 0.85) + 1
    assert packer.render is not contract_renderer(AnswerContract.V1)
    assert "p1.s1" in packer.render(list(passages.values())[:1])  # v2 sentence ids are counted


def test_settings_from_environment() -> None:
    s = AnswerSettings.from_environment({"ATENEX_EVIDENCE_BUDGET": "window", "ATENEX_MAX_EVIDENCE_TOKENS": "40000"})
    assert s.evidence_budget is EvidenceBudget.WINDOW and s.max_evidence_tokens == 40_000
    assert AnswerSettings.from_environment({}).evidence_budget is EvidenceBudget.FIXED


def test_ollama_generator_reports_and_sends_its_window(monkeypatch: pytest.MonkeyPatch) -> None:
    gen = OllamaGenerator(num_ctx=32_768, num_predict=2_048)
    assert gen.context_limits() == ContextLimits(32_768, 2_048, "configured num_ctx")
    sent = {}

    def fake_post(path: str, body: dict | None = None) -> dict:
        sent.update(body or {})
        return {"response": "{}"}

    monkeypatch.setattr(gen, "_post", fake_post)
    gen.generate("x", json_output=True)
    assert sent["options"]["num_ctx"] == 32_768 and sent["options"]["num_predict"] == 2_048
    with pytest.raises(ValueError):
        ollama_context_limits(65_536, 768, native=40_960)


def test_anthropic_window_from_models_api_then_table() -> None:
    api = SimpleNamespace(models=SimpleNamespace(retrieve=lambda model: SimpleNamespace(max_input_tokens=200_000)))
    assert anthropic_context_limits("claude-opus-5-5", 16_000, client=api).context_tokens == 200_000

    def broken(model: str) -> None:
        raise RuntimeError("offline")

    offline = SimpleNamespace(models=SimpleNamespace(retrieve=broken))
    limits = AnthropicTextGenerator("claude-opus-5-5", client=offline).context_limits()
    assert (limits.context_tokens, limits.reserved_output_tokens) == (1_000_000, 16_000)
    with pytest.raises(ValueError):
        anthropic_context_limits("unknown-model", 1_000, client=offline)


def test_documentary_settings_budget() -> None:
    route = Settings(_env_file=None)
    assert settings_evidence_budget(route) is None
    local = Settings(_env_file=None, evidence_budget_mode="window", llm_backend="ollama", llm_context_tokens=16_384)
    assert settings_evidence_budget(local) == int((16_384 - 4_096 - 2_500) * 0.85)
    remote = Settings(_env_file=None, evidence_budget_mode="window", llm_backend="anthropic",
                      llm_model="claude-opus-5-5", evidence_max_tokens=60_000)
    assert settings_context_limits(remote).reserved_output_tokens == 32_000  # the absolute output cap
    small_cap = remote.model_copy(update={"llm_max_output_tokens": 4_096})
    assert settings_context_limits(small_cap).reserved_output_tokens == 4_096 + 8_000
    assert settings_evidence_budget(remote) == 60_000
    with pytest.raises(ValueError):  # a self-hosted server must declare num_ctx
        settings_evidence_budget(Settings(_env_file=None, evidence_budget_mode="window", llm_backend="ollama"))


def test_documentary_packer_caps_can_be_lifted() -> None:
    items = [EvidenceItem(id=f"e{i}", query_id="q", source_type="chunk", source_id=f"c{i}", score=1.0 - i / 100,
                          rank=i + 1, document_id="d1", snippet=f"texto {i} " + " ".join(f"w{i}x{j}" for j in range(30)))
             for i in range(30)]
    capped = ContextPackingPolicy().build("q", "factual_local", items)
    lifted = ContextPackingPolicy().build("q", "factual_local", items, token_budget=100_000, max_items=30,
                                          max_per_document=30)
    assert len(capped.items) <= 4 < len(lifted.items)
