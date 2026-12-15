"""P1 reranker: checkpoint per evidence profile, overflow windows, whole questions and length-sorted batches."""

from __future__ import annotations

from itertools import pairwise
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from atenex_nova.application.passage_rerankers import (
    RerankerKind,
    RerankerSettings,
    effective_reranker_model,
)
from atenex_nova.infrastructure.rerankers.cross_encoder import (
    CrossEncoderScorer,
    passage_reranker_from_settings,
    shared_cross_encoder_scorer,
)
from atenex_nova.shared.config.settings import Settings

torch = pytest.importorskip("torch")

CLS, SEP, PAD = 1, 2, 0
TARGET = "usucapion"


class _Tokenizer:
    """Whitespace tokenizer with the pair, truncation and overflow-window subset of the HF API."""

    def __init__(self, model_max_length: int | None = None) -> None:
        self.vocabulary: dict[str, int] = {}
        self.truncations: list[object] = []
        if model_max_length is not None:
            self.model_max_length = model_max_length

    def _ids(self, words: list[str]) -> list[int]:
        return [self.vocabulary.setdefault(word, len(self.vocabulary) + 10) for word in words]

    def __call__(self, question: Any, text: Any, truncation: object = False, max_length: int | None = None,
                 stride: int = 0, return_overflowing_tokens: bool = False, **kwargs: object) -> dict[str, Any]:
        assert isinstance(question, str), "pairs are encoded one by one"
        self.truncations.append(truncation)
        q, t = self._ids(question.split()), self._ids(text.split())

        def pair(passage: list[int]) -> list[int]:
            return [CLS, *q, SEP, *passage, SEP]

        if truncation == "only_second":
            assert max_length is not None
            room = max_length - len(q) - 3
            assert room > 0, "the passage needs room: the question must never be cut to make it"
            if return_overflowing_tokens:
                step = room - stride
                starts = range(0, max(1, len(t) - stride), step)
                windows = [pair(t[start:start + room]) for start in starts]
                return {"input_ids": windows, "attention_mask": [[1] * len(window) for window in windows]}
            t = t[:room]
        elif truncation not in (False, None):
            raise AssertionError(f"unexpected truncation mode: {truncation}")
        ids = pair(t)
        return {"input_ids": ids, "attention_mask": [1] * len(ids)}

    def pad(self, encoded: list[dict[str, Any]], padding: bool = True, return_tensors: str = "pt") -> dict[str, Any]:
        width = max(len(item["input_ids"]) for item in encoded)
        return {"input_ids": torch.tensor([item["input_ids"] + [PAD] * (width - len(item["input_ids"]))
                                           for item in encoded])}


class _Model:
    """Logit = occurrences of the target word; records the true length of every pair of every batch."""

    def __init__(self, tokenizer: _Tokenizer) -> None:
        self._tokenizer = tokenizer
        self._param = torch.nn.Parameter(torch.zeros(1))
        self.batches: list[list[int]] = []
        self.rows: list[list[int]] = []

    def parameters(self) -> Any:
        yield self._param

    def __call__(self, input_ids: Any) -> SimpleNamespace:
        self.batches.append([int(value) for value in (input_ids != PAD).sum(dim=1)])
        self.rows += [[int(value) for value in row if int(value) != PAD] for row in input_ids]
        target = self._tokenizer.vocabulary.get(TARGET, -1)
        return SimpleNamespace(logits=(input_ids == target).sum(dim=1).float().unsqueeze(1))


def _scorer(overflow: str, *, max_length: int = 16, batch_size: int = 8, model_max_length: int | None = None,
            **options: int) -> tuple[CrossEncoderScorer, _Tokenizer, _Model]:
    tokenizer = _Tokenizer(model_max_length)
    model = _Model(tokenizer)
    scorer = CrossEncoderScorer("fake", max_length=max_length, batch_size=batch_size, device="cpu",
                                overflow=overflow, **options)
    scorer._loaded = (torch, tokenizer, model)
    return scorer, tokenizer, model


QUESTION = "plazo usucapión"
LONG_PASSAGE = " ".join(["relleno"] * 34 + [TARGET] + ["final"] * 5)  # the answer is near the end


def test_truncate_cuts_the_passage_and_windows_keeps_the_part_that_answers() -> None:
    cut, _tokenizer, _model = _scorer("truncate")
    stats = cut.score_detailed(QUESTION, ["corto texto", LONG_PASSAGE])
    assert stats.scores == [0.0, 0.0]  # the cut passage lost the sentence that answers
    assert (stats.truncated_pairs, stats.windowed_pairs, stats.pair_limit) == (1, 0, 16)

    windowed, tokenizer, model = _scorer("windows", window_overlap=2)
    stats = windowed.score_detailed(QUESTION, ["corto texto", LONG_PASSAGE])
    assert stats.scores == [0.0, 1.0]  # best window wins
    assert (stats.truncated_pairs, stats.windowed_pairs) == (0, 1)
    assert stats.windows >= 4
    assert windowed.score_with_stats(QUESTION, ["corto texto", LONG_PASSAGE]) == ([0.0, 1.0], 0)
    question_ids = tokenizer._ids(QUESTION.split())
    assert all(row[1:1 + len(question_ids)] == question_ids for row in model.rows)  # whole question in every window
    assert all(len(row) <= 16 for row in model.rows)


def test_consecutive_windows_overlap_so_no_sentence_is_lost_at_a_cut() -> None:
    scorer, tokenizer, model = _scorer("windows", window_overlap=3)
    passage = " ".join(f"w{n}" for n in range(30))
    scorer.score_detailed(QUESTION, [passage])
    passages = [row[4:-1] for row in model.rows]  # CLS q q SEP … SEP
    by_start = sorted(passages, key=lambda ids: ids[0])
    for previous, current in pairwise(by_start):
        assert previous[-3:] == current[:3]
    covered = {token for window in passages for token in window}
    assert covered == set(tokenizer._ids(passage.split()))  # the whole passage is scored


def test_the_question_is_never_truncated_and_the_pair_limit_grows_for_a_long_question() -> None:
    long_question = " ".join(f"q{n}" for n in range(20))  # 23 tokens with specials, over max_length=16
    for overflow in ("truncate", "windows"):
        scorer, tokenizer, model = _scorer(overflow, model_max_length=64, min_passage_tokens=4)
        stats = scorer.score_detailed(long_question, ["corto", LONG_PASSAGE])
        assert stats.pair_limit == 27  # question + reserve of min(4, 16 // 2) passage tokens
        question_ids = tokenizer._ids(long_question.split())
        assert all(row[1:21] == question_ids for row in model.rows)
        assert "longest_first" not in tokenizer.truncations and True not in tokenizer.truncations
        assert len(stats.scores) == 2

    scorer, _tokenizer, _model = _scorer("truncate", model_max_length=24, min_passage_tokens=4)
    with pytest.raises(ValueError, match="the question is never truncated"):
        scorer.score_detailed(long_question, ["corto"])
    # a short question keeps the configured limit
    scorer, _tokenizer, _model = _scorer("truncate", model_max_length=64)
    assert scorer.score_detailed(QUESTION, ["corto"]).pair_limit == 16


def test_batches_are_sorted_by_length_and_scores_come_back_in_the_callers_order() -> None:
    scorer, _tokenizer, model = _scorer("truncate", max_length=64, batch_size=2)
    texts = [" ".join(["a"] * 30), TARGET, " ".join(["b"] * 10 + [TARGET, TARGET]), "c c", " ".join(["d"] * 20)]
    stats = scorer.score_detailed(QUESTION, texts)
    assert stats.scores == [0.0, 1.0, 2.0, 0.0, 0.0]
    flat = [length for batch in model.batches for length in batch]
    assert flat == sorted(flat)  # similar lengths share a batch
    assert [len(batch) for batch in model.batches] == [2, 2, 1]
    assert scorer.score_detailed(QUESTION, []).scores == []


def test_error_mode_still_rejects_over_long_pairs() -> None:
    scorer = CrossEncoderScorer("fake", max_length=16, batch_size=8, device="cpu")
    assert (scorer.overflow, scorer.window_overlap, scorer.min_passage_tokens) == ("error", 64, 128)

    class _BatchTokenizer:
        def __call__(self, questions: list[str], texts: list[str], **kwargs: object) -> dict[str, Any]:
            width = max(len(q.split()) + len(t.split()) + 3 for q, t in zip(questions, texts, strict=True))
            return {"input_ids": torch.ones((len(texts), width), dtype=torch.long)}

    tokenizer = _Tokenizer()
    scorer._loaded = (torch, _BatchTokenizer(), _Model(tokenizer))
    with pytest.raises(ValueError, match="not truncated"):
        scorer(QUESTION, [LONG_PASSAGE])
    assert scorer(QUESTION, ["corto texto"]) == [0.0]


def test_reranker_model_is_chosen_by_evidence_profile(tmp_path: Path) -> None:
    checkpoint = tmp_path / "bge-ft" / "checkpoint-epoch-08"
    checkpoint.mkdir(parents=True)
    models = {"legal-pe": str(checkpoint)}
    legal = Settings(_env_file=None, passage_reranker="cross_encoder", evidence_profile="legal-pe",
                     passage_reranker_profile_models=models, passage_reranker_max_length=768,
                     passage_reranker_overflow="windows", passage_reranker_window_overlap=32,
                     passage_reranker_min_passage_tokens=200)
    assert effective_reranker_model(legal) == str(checkpoint)
    configured = RerankerSettings.from_settings(legal)
    assert (configured.kind, configured.model, configured.max_length) == (RerankerKind.CROSS_ENCODER, str(checkpoint), 768)
    assert (configured.overflow, configured.window_overlap, configured.min_passage_tokens) == ("windows", 32, 200)
    assert configured.scorer_options() == {"window_overlap": 32, "min_passage_tokens": 200}

    generic = Settings(_env_file=None, passage_reranker="cross_encoder", passage_reranker_profile_models=models)
    assert effective_reranker_model(generic) == "BAAI/bge-reranker-v2-m3"  # another profile keeps the default model
    assert RerankerSettings.from_settings(generic).scorer_options() == {}

    missing = Settings(_env_file=None, passage_reranker="cross_encoder", evidence_profile="legal-pe",
                       passage_reranker_profile_models={"legal-pe": str(tmp_path / "no-such-checkpoint")})
    with pytest.raises(ValueError, match="checkpoint of profile 'legal-pe' not found"):
        RerankerSettings.from_settings(missing)
    hub_id = Settings(_env_file=None, evidence_profile="legal-pe",
                      passage_reranker_profile_models={"legal-pe": "BAAI/bge-reranker-v2-m3"})
    assert effective_reranker_model(hub_id) == "BAAI/bge-reranker-v2-m3"  # a model id is not checked on disk
    with pytest.raises(ValueError, match="overflow"):
        RerankerSettings(kind=RerankerKind.CROSS_ENCODER, model="m", overflow="summarise")


def test_window_options_reach_the_scorer_and_the_shared_cache_key() -> None:
    built = passage_reranker_from_settings(
        RerankerSettings(RerankerKind.CROSS_ENCODER, "m", overflow="windows", window_overlap=16, min_passage_tokens=32),
        {"a": "texto"})
    assert built is not None
    scorer = built.scorer  # type: ignore[attr-defined]
    assert (scorer.overflow, scorer.window_overlap, scorer.min_passage_tokens) == ("windows", 16, 32)
    first = shared_cross_encoder_scorer("model-p1", 1024, 8, "cpu", overflow="windows", window_overlap=16)
    assert shared_cross_encoder_scorer("model-p1", 1024, 8, "cpu", overflow="windows", window_overlap=16) is first
    assert shared_cross_encoder_scorer("model-p1", 1024, 8, "cpu", overflow="windows", window_overlap=32) is not first
    assert first._loaded is None
