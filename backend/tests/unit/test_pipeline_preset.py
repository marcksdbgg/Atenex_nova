"""Pipeline presets: ``legacy`` keeps every default, ``recommended`` fills only fields not set explicitly."""

from __future__ import annotations

import pytest
from fastapi import FastAPI

from atenex_nova.application.passage_rerankers import RerankerKind, RerankerSettings
from atenex_nova.infrastructure.llm.model_limits import check_evidence_budget_settings
from atenex_nova.shared.config.settings import RECOMMENDED_PIPELINE_SETTINGS, Settings

LEGACY_VALUES = {
    "answer_citation_contract": "markers",
    "retrieval_generative_rewrite": False,
    "retrieval_near_duplicate_jaccard": None,
    "retrieval_demoted_source_roles": [],
    "retrieval_pool_size": 100,
    "passage_reranker": "none",
    "passage_reranker_model": "BAAI/bge-reranker-v2-m3",
    "passage_reranker_max_length": 1024,
    "passage_reranker_overflow": "truncate",
    "evidence_budget_mode": "route",
    "evidence_max_tokens": None,
    "answer_verification": "off",
    "evidence_profile": "generic-es",
}


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch):
    import os

    for name in list(os.environ):
        if name.upper().startswith("ATENEX_"):
            monkeypatch.delenv(name, raising=False)


def test_recommended_is_the_product_default(monkeypatch):
    monkeypatch.delenv("ATENEX_PIPELINE_PRESET", raising=False)
    settings = Settings(_env_file=None)
    assert settings.pipeline_preset == "recommended"
    for name, value in RECOMMENDED_PIPELINE_SETTINGS.items():
        assert getattr(settings, name) == value, name


def test_legacy_changes_nothing():
    settings = Settings(_env_file=None, pipeline_preset="legacy")
    assert {name: getattr(settings, name) for name in LEGACY_VALUES} == LEGACY_VALUES


def test_recommended_fills_every_preset_field():
    settings = Settings(_env_file=None, pipeline_preset="recommended")
    for name, value in RECOMMENDED_PIPELINE_SETTINGS.items():
        assert getattr(settings, name) == value, name
    # not in the preset: the profile's roles apply and the pool bounds the evidence
    assert settings.retrieval_demoted_source_roles == []
    assert settings.evidence_max_tokens is None
    # preset values do not count as explicitly set
    assert "answer_citation_contract" not in settings.model_fields_set


def test_recommended_preset_table_is_complete():
    assert RECOMMENDED_PIPELINE_SETTINGS == {
        "answer_citation_contract": "sentence_ids",
        "retrieval_generative_rewrite": True,
        "retrieval_near_duplicate_jaccard": 0.9,
        "retrieval_pool_size": 100,
        "passage_reranker": "cross_encoder",
        "passage_reranker_model": "BAAI/bge-reranker-v2-m3",
        "passage_reranker_max_length": 1024,
        "passage_reranker_overflow": "truncate",
        "evidence_budget_mode": "window",
        "answer_verification": "report",
        "evidence_profile": "generic-es",
    }


def test_explicit_constructor_values_win_over_the_preset():
    settings = Settings(_env_file=None, pipeline_preset="recommended", answer_verification="enforce",
                        passage_reranker="none", retrieval_near_duplicate_jaccard=None)
    assert settings.answer_verification == "enforce"
    assert settings.passage_reranker == "none"
    assert settings.retrieval_near_duplicate_jaccard is None
    assert settings.answer_citation_contract == "sentence_ids"


def test_environment_values_win_over_the_preset(monkeypatch):
    monkeypatch.setenv("ATENEX_PIPELINE_PRESET", "recommended")
    monkeypatch.setenv("ATENEX_ANSWER_VERIFICATION", "enforce")
    monkeypatch.setenv("ATENEX_PASSAGE_RERANKER_MODEL", "/models/fine-tuned-bge")
    monkeypatch.setenv("ATENEX_EVIDENCE_BUDGET_MODE", "route")
    settings = Settings(_env_file=None)
    assert settings.answer_verification == "enforce"
    assert settings.passage_reranker_model == "/models/fine-tuned-bge"
    assert settings.evidence_budget_mode == "route"
    assert settings.passage_reranker == "cross_encoder"


def test_passage_reranker_environment_names_are_settings_fields(monkeypatch):
    for name, value in {"": "two_stage", "_MODEL": "first", "_SECOND_MODEL": "second", "_DEPTH": "12",
                        "_MAX_LENGTH": "256", "_SECOND_MAX_LENGTH": "768", "_BATCH_SIZE": "4", "_DEVICE": "cpu",
                        "_OVERFLOW": "error"}.items():
        monkeypatch.setenv(f"ATENEX_PASSAGE_RERANKER{name}", value)
    monkeypatch.setenv("ATENEX_RETRIEVAL_POOL_SIZE", "40")
    settings = Settings(_env_file=None)
    assert RerankerSettings.from_settings(settings) == RerankerSettings(
        kind=RerankerKind.TWO_STAGE, model="first", second_model="second", depth=12, max_length=256,
        second_max_length=768, batch_size=4, device="cpu", overflow="error")
    assert settings.retrieval_pool_size == 40


def test_from_settings_defaults_and_from_environment_defaults_differ_only_where_documented():
    product = RerankerSettings.from_settings(Settings(_env_file=None, passage_reranker="cross_encoder"))
    assert product.kind is RerankerKind.CROSS_ENCODER
    assert (product.model, product.max_length, product.overflow) == ("BAAI/bge-reranker-v2-m3", 1024, "truncate")
    experiment = RerankerSettings.from_environment({})
    assert experiment == RerankerSettings()
    assert (experiment.max_length, experiment.overflow) == (512, "error")


def test_window_mode_is_checked_without_network():
    check_evidence_budget_settings(Settings(_env_file=None, pipeline_preset="legacy"))  # route mode: nothing to check
    with pytest.raises(ValueError, match="llm_context_tokens"):  # the recommended default on Ollama needs the window
        check_evidence_budget_settings(Settings(_env_file=None))
    with pytest.raises(ValueError, match="llm_context_tokens"):
        check_evidence_budget_settings(Settings(_env_file=None, evidence_budget_mode="window"))
    check_evidence_budget_settings(Settings(_env_file=None, evidence_budget_mode="window",
                                            llm_context_tokens=32768))
    check_evidence_budget_settings(Settings(_env_file=None, evidence_budget_mode="window",
                                            llm_backend="anthropic", llm_model="claude-opus-5-5"))


@pytest.mark.asyncio
async def test_application_refuses_to_start_with_an_unsized_window(monkeypatch):
    import atenex_nova.main as main_module

    created: list[bool] = []

    async def fake_create_all_tables() -> None:
        created.append(True)

    monkeypatch.setattr(main_module, "get_settings",
                        lambda: Settings(_env_file=None, pipeline_preset="recommended"))
    monkeypatch.setattr(main_module, "create_all_tables", fake_create_all_tables)
    with pytest.raises(RuntimeError, match="evidence budget"):
        async with main_module.lifespan(FastAPI()):
            pass
    assert created == []
