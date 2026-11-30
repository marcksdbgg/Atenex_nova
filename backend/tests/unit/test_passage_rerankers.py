"""Pluggable PassageReranker implementations (application/passage_rerankers.py, infrastructure/rerankers)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from atenex_nova.application.evidence_answer import (
    AnswerSettings,
    AnswerWithEvidence,
    EvidenceCorpus,
)
from atenex_nova.application.passage_rerankers import (
    PoolOrderReranker,
    RerankerKind,
    RerankerSettings,
    TwoStagePassageReranker,
)
from atenex_nova.application.policies.evidence_profiles import GENERIC_ES_PROFILE
from atenex_nova.domain.services.evidence_ranking import order_by_scores
from atenex_nova.infrastructure.rerankers.cross_encoder import (
    CrossEncoderPassageReranker,
    CrossEncoderScorer,
    passage_reranker_from_settings,
)


class _Fixed:
    """Reranker whose score for an id is a fixed table value; records the ids it was asked to score."""

    def __init__(self, table):
        self.table, self.calls = table, []

    def scores(self, question, ids):
        self.calls.append(list(ids))
        return [self.table[i] for i in ids]


def test_pool_order_keeps_first_stage_order():
    ids = ["c", "a", "b"]
    assert order_by_scores(ids, PoolOrderReranker().scores("q", ids)) == ids


def test_two_stage_resorts_only_the_first_stage_head():
    ids = [f"p{i}" for i in range(6)]
    first = _Fixed({"p0": 1, "p1": 6, "p2": 5, "p3": 4, "p4": 3, "p5": 2})   # order p1 p2 p3 p4 p5 p0
    second = _Fixed({"p1": 0.1, "p2": 0.9, "p3": 0.5})                     # head p1 p2 p3 -> p2 p3 p1
    reranker = TwoStagePassageReranker(first, second, depth=3)
    ordered = order_by_scores(ids, reranker.scores("q", ids))
    assert ordered == ["p2", "p3", "p1", "p4", "p5", "p0"]
    assert first.calls == [ids] and second.calls == [["p1", "p2", "p3"]]  # second model sees only the head


def test_two_stage_with_depth_over_pool_and_ties_by_first_order():
    ids = ["a", "b", "c"]
    first = _Fixed({"a": 1, "b": 1, "c": 2})
    second = _Fixed({"a": 0.0, "b": 0.0, "c": 0.0})  # all tied: keep the first stage order c a b
    ordered = order_by_scores(ids, TwoStagePassageReranker(first, second, depth=10).scores("q", ids))
    assert ordered == ["c", "a", "b"]


def test_two_stage_rejects_wrong_score_count():
    class Bad:
        def scores(self, question, ids):
            return [1.0]
    with pytest.raises(ValueError):
        TwoStagePassageReranker(Bad(), _Fixed({}), depth=2).scores("q", ["a", "b"])


def test_settings_from_environment_and_validation():
    assert RerankerSettings.from_environment({}).kind is RerankerKind.NONE
    s = RerankerSettings.from_environment({"ATENEX_PASSAGE_RERANKER": "two_stage", "ATENEX_PASSAGE_RERANKER_MODEL": "/m/student",
                                           "ATENEX_PASSAGE_RERANKER_SECOND_MODEL": "/m/bge", "ATENEX_PASSAGE_RERANKER_DEPTH": "20",
                                           "ATENEX_PASSAGE_RERANKER_DEVICE": "cpu"})
    assert (s.kind, s.model, s.second_model, s.depth, s.max_length, s.second_max_length, s.device) == (
        RerankerKind.TWO_STAGE, "/m/student", "/m/bge", 20, 512, 1024, "cpu")
    with pytest.raises(ValueError):
        RerankerSettings(kind=RerankerKind.CROSS_ENCODER)
    with pytest.raises(ValueError):
        RerankerSettings(kind=RerankerKind.TWO_STAGE, model="/m/a")
    with pytest.raises(ValueError):
        RerankerSettings.from_environment({"ATENEX_PASSAGE_RERANKER": "laya"})


def test_factory_builds_selected_reranker_with_injected_scorers():
    texts = {"a": "uno", "b": "dos dos", "c": "tres tres tres"}
    made = []

    def factory(model, max_length, batch, device):
        made.append((model, max_length, batch, device))
        return lambda q, ts: [float(len(t)) if model == "first" else -float(len(t)) for t in ts]

    assert passage_reranker_from_settings(RerankerSettings(), texts, factory) is None
    single = passage_reranker_from_settings(RerankerSettings(RerankerKind.CROSS_ENCODER, "first"), texts, factory)
    assert isinstance(single, CrossEncoderPassageReranker)
    assert order_by_scores(["a", "b", "c"], single.scores("q", ["a", "b", "c"])) == ["c", "b", "a"]
    two = passage_reranker_from_settings(RerankerSettings(RerankerKind.TWO_STAGE, "first", "second", depth=2), texts, factory)
    assert order_by_scores(["a", "b", "c"], two.scores("q", ["a", "b", "c"])) == ["b", "c", "a"]
    assert made[-2:] == [("first", 512, 16, "cuda"), ("second", 1024, 16, "cuda")]


def test_cross_encoder_reranker_rejects_unknown_passage():
    with pytest.raises(KeyError):
        CrossEncoderPassageReranker({"a": "x"}, lambda q, ts: [0.0] * len(ts)).scores("q", ["a", "z"])


def test_two_stage_plugs_into_generic_use_case():
    texts = {"a": "Texto A suficientemente largo.", "b": "Texto B suficientemente largo.", "c": "Texto C largo."}

    class Lex:
        def scores(self, query):
            return [3.0, 2.0, 1.0]

    class Gen:
        def generate(self, prompt, *, json_output):
            return "{}"

    class Packer:
        def pack(self, question, ordered):
            return []
    first, second = _Fixed({"a": 1, "b": 2, "c": 3}), _Fixed({"c": 0.0, "b": 1.0})
    corpus = EvidenceCorpus(("a", "b", "c"), texts, {"a": "x", "b": "x", "c": "x"})
    use_case = AnswerWithEvidence(GENERIC_ES_PROFILE, corpus, Lex(), Lex(), TwoStagePassageReranker(first, second, 2),
                                  Gen(), Packer(), AnswerSettings())
    ordered, _ = use_case.retrieve("¿pregunta?")
    assert ordered == ["b", "c", "a"]


_STUDENT = Path(os.path.expanduser("~/.cache/huggingface/hub/models--cross-encoder--mmarco-mMiniLMv2-L12-H384-v1/snapshots/"
                                   "1427fd652930e4ba29e8149678df786c240d8825"))


@pytest.mark.skipif(not _STUDENT.is_dir(), reason="local MiniLM cross-encoder not cached")
def test_cross_encoder_scorer_real_model_on_cpu_and_no_truncation():
    pytest.importorskip("torch")
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    scorer = CrossEncoderScorer(str(_STUDENT), max_length=512, batch_size=2, device="cpu")
    q = "¿Cuál es el plazo de prescripción de la acción penal?"
    s = scorer(q, ["La acción penal prescribe en un plazo igual al máximo de la pena.", "El mercado abre a las nueve."])
    assert len(s) == 2 and s[0] > s[1]
    with pytest.raises(ValueError):
        CrossEncoderScorer(str(_STUDENT), max_length=16, device="cpu")(q, ["texto largo " * 20])
