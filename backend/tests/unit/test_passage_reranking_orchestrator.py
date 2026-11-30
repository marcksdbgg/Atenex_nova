"""Passage reranker in the documentary chat path (retrieval orchestrator) and the scorer overflow modes."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from atenex_nova.application.orchestrators import retrieval_orchestrator as module
from atenex_nova.application.orchestrators.retrieval_orchestrator import (
    RetrievalOrchestrator,
    SearchHit,
)
from atenex_nova.domain.entities.query import Query
from atenex_nova.infrastructure.rerankers.cross_encoder import (
    CrossEncoderScorer,
    shared_cross_encoder_scorer,
)
from atenex_nova.shared.config.settings import Settings


def _query(text: str = "pregunta tecleada", retrieval: str = "") -> Query:
    return Query(id="q", collection_id="c", text=text, normalized_text=text, language="es", intent="exact",
                 route_mode="factual_local", retrieval_text=retrieval)


def _hit(source_id: str, score: float, text: str, source_type: str = "chunk") -> SearchHit:
    return SearchHit(id=source_id, source_type=source_type, source_id=source_id, document_id="d", title="T",
                     snippet=text[:10], score=score, rank=0, metadata={"source_text": text})


def _orchestrator(settings: Settings, factory=None) -> RetrievalOrchestrator:
    orchestrator = RetrievalOrchestrator.__new__(RetrievalOrchestrator)
    orchestrator._settings = settings
    orchestrator._passage_reranker_factory = factory
    orchestrator._passage_rerank_audit = None
    return orchestrator


class _Table:
    def __init__(self, texts, table):
        self.texts, self.table, self.calls = dict(texts), table, []

    def scores(self, question, ids):
        self.calls.append((question, list(ids)))
        return [self.table[self.texts[key]] for key in ids]


def test_pool_is_cut_by_fused_score_and_ordered_by_reranker_scores_only():
    made: list[_Table] = []

    def factory(texts):
        made.append(_Table(texts, {"uno completo": 0.1, "dos completo": 3.0, "tres completo": 2.0,
                                   "cuatro completo": 9.0}))
        return made[-1]

    settings = Settings(_env_file=None, retrieval_pool_size=3)
    orchestrator = _orchestrator(settings, factory)
    hits = [_hit("c1", 0.9, "uno completo"), _hit("c2", 0.8, "dos completo"), _hit("c3", 0.7, "tres completo"),
            _hit("c4", 0.1, "cuatro completo"), _hit("c1", 0.2, "uno completo")]  # duplicate key, lower score
    ranked = orchestrator._rank_hits(_query(retrieval="pregunta contextualizada"), hits, "factual_local", limit=2)
    reranker = made[0]
    question, ids = reranker.calls[0]
    assert question == "pregunta contextualizada"  # Query.retrieval_query
    assert ids == ["chunk:c1", "chunk:c2", "chunk:c3"]  # c4 is outside the pool of 3
    assert reranker.texts["chunk:c1"] == "uno completo"  # full source text, not the excerpt
    assert [hit.source_id for hit in ranked] == ["c2", "c3"]
    assert [hit.rank for hit in ranked] == [1, 2]
    assert ranked[0].metadata["passage_reranker_score"] == 3.0
    assert ranked[0].metadata["first_stage_score"] == 0.8
    assert ranked[0].score > ranked[1].score > 0
    audit = orchestrator._passage_rerank_audit
    assert audit is not None and audit["pool_size"] == 3 and audit["candidates"] == 5


def test_post_processing_runs_after_passage_reranking_on_full_texts():
    text = "el acta carecerá de eficacia sólo si no existe certeza sobre las personas que intervinieron en ella"
    settings = Settings(_env_file=None, retrieval_near_duplicate_jaccard=0.9)
    orchestrator = _orchestrator(settings, lambda texts: _Table(texts, {text: 1.0, text.upper(): 2.0, "otro": 0.0}))
    hits = [_hit("a", 0.9, text), _hit("b", 0.8, text.upper()), _hit("c", 0.7, "otro")]
    ranked = orchestrator._rank_hits(_query(), hits, "factual_local", limit=10)
    assert [hit.source_id for hit in ranked] == ["b", "c"]  # "a" duplicates the higher-ranked "b"


def test_reranker_failure_keeps_first_stage_order_and_is_audited():
    class _Broken:
        def scores(self, question, ids):
            raise RuntimeError("cuda out of memory")

    orchestrator = _orchestrator(Settings(_env_file=None, strict_mode=False), lambda texts: _Broken())
    ranked = orchestrator._rank_hits(_query(), [_hit("x", 0.2, "x"), _hit("y", 0.5, "y")], "factual_local", 5)
    assert [hit.source_id for hit in ranked] == ["y", "x"]
    assert orchestrator._passage_rerank_audit["error"] == "RuntimeError"


def test_settings_path_uses_the_shared_scorer_and_counts_truncations(monkeypatch):
    calls: list[tuple] = []

    class _FakeScorer:
        def score_with_stats(self, question, texts):
            return [float(len(text)) for text in texts], 1

    def fake_shared(model, max_length, batch_size, device, *, overflow):
        calls.append((model, max_length, batch_size, device, overflow))
        return _FakeScorer()

    monkeypatch.setattr(module, "shared_cross_encoder_scorer", fake_shared)
    settings = Settings(_env_file=None, passage_reranker="cross_encoder", passage_reranker_model="m",
                        passage_reranker_device="cpu")
    orchestrator = _orchestrator(settings)
    ranked = orchestrator._rank_hits(_query(), [_hit("s", 0.9, "corto"), _hit("l", 0.1, "mucho más largo")],
                                     "factual_local", limit=5)
    assert calls == [("m", 1024, 16, "cpu", "truncate")]
    assert [hit.source_id for hit in ranked] == ["l", "s"]
    assert orchestrator._passage_rerank_audit["truncated_pairs"] == 1
    assert orchestrator._passage_rerank_audit["model"] == "m"


def test_chunk_first_stage_is_widened_only_on_the_passage_path():
    legacy = _orchestrator(Settings(_env_file=None))
    assert (legacy._chunk_candidate_limit(40), legacy._chunk_candidate_limit(20)) == (40, 20)
    active = _orchestrator(Settings(_env_file=None, passage_reranker="cross_encoder", retrieval_pool_size=100))
    assert (active._chunk_candidate_limit(40), active._chunk_candidate_limit(20)) == (100, 100)
    # the Q5 post-processing test builds orchestrators without these attributes: legacy behaviour
    bare = RetrievalOrchestrator.__new__(RetrievalOrchestrator)
    bare._settings = SimpleNamespace()
    assert bare._passage_reranking_active() is False


def test_shared_scorer_is_one_instance_per_configuration():
    first = shared_cross_encoder_scorer("model-x", 1024, 8, "cpu", overflow="truncate")
    assert shared_cross_encoder_scorer("model-x", 1024, 8, "cpu", overflow="truncate") is first
    assert shared_cross_encoder_scorer("model-x", 512, 8, "cpu", overflow="truncate") is not first
    assert first._loaded is None  # nothing is loaded until the first score


class _Batch(dict):
    pass


class _FakeTokenizer:
    """Whitespace tokenizer with the subset of the HF API the scorer uses."""

    def __call__(self, question, text, truncation=False, max_length=None, **kwargs):
        if isinstance(question, list):
            raise AssertionError("truncate mode encodes pair by pair")
        q, t = question.split(), text.split()
        if truncation == "only_second":
            t = t[: max(0, max_length - len(q) - 3)]
        return {"input_ids": [0, *range(len(q)), 1, *range(len(t)), 2]}

    def pad(self, encoded, padding=True, return_tensors="pt"):
        import torch

        width = max(len(item["input_ids"]) for item in encoded)
        ids = [item["input_ids"] + [0] * (width - len(item["input_ids"])) for item in encoded]
        return _Batch(input_ids=torch.tensor(ids))


class _FakeModel:
    def __init__(self, torch):
        self._torch = torch
        self._param = torch.nn.Parameter(torch.zeros(1))

    def parameters(self):
        yield self._param

    def __call__(self, input_ids):
        lengths = (input_ids != 0).sum(dim=1).float().unsqueeze(1)
        return SimpleNamespace(logits=lengths)


def test_truncate_mode_cuts_over_long_pairs_and_error_mode_rejects_them():
    torch = pytest.importorskip("torch")
    texts = ["corto texto", " ".join(["palabra"] * 40)]
    scorer = CrossEncoderScorer("fake", max_length=16, batch_size=8, device="cpu", overflow="truncate")
    scorer._loaded = (torch, _FakeTokenizer(), _FakeModel(torch))
    scores, truncated = scorer.score_with_stats("una pregunta", texts)
    assert truncated == 1 and len(scores) == 2 and max(scores) <= 16
    assert scorer("una pregunta", texts) == scores
    strict = CrossEncoderScorer("fake", max_length=16, batch_size=8, device="cpu")
    assert strict.overflow == "error"
