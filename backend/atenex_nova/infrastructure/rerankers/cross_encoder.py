"""Hugging Face cross-encoder adapter for the ``PassageReranker`` port and the settings-driven factory.

``CrossEncoderScorer`` loads a sequence-classification checkpoint with one logit (BGE reranker, MiniLM cross-encoders,
their fine-tuned versions) lazily on first use, scores (question, passage) pairs in batches with fp32 weights and fp16
autocast on CUDA (fp32 on CPU), and by default (``overflow="error"``, the experiments' setting) rejects any pair over
``max_length`` tokens instead of truncating it: a cut passage can lose the exception or condition that makes it
evidence. The product chat path uses ``overflow="truncate"``: an over-long pair is re-encoded with the passage cut to
``max_length`` (``truncation="only_second"``, as the AJ-10 BGE-FT runs did) and counted by ``score_with_stats``.
``overflow="windows"`` keeps the whole passage instead: it is scored as overlapping token windows
(``return_overflowing_tokens`` with ``stride=window_overlap``), every window next to the whole question, and the
passage takes its best window's score.

The question is never truncated in any mode. When it leaves fewer than the passage reserve
(``min(min_passage_tokens, max_length // 2)`` tokens) the pair limit of that request is raised to
``question + reserve``, up to the model's own limit; beyond that the request is rejected with a ``ValueError``.
In the ``truncate`` and ``windows`` modes the encoded units are scored in batches sorted by length (less padding) and
the scores are returned in the caller's order. Attention uses the transformers default (SDPA on current versions).

``CrossEncoderPassageReranker`` maps passage ids to texts for the scorer. ``passage_reranker_from_settings`` builds
the reranker selected by ``RerankerSettings`` (``none`` returns ``None``: the caller injects its own reranker or uses
``PoolOrderReranker``). ``shared_cross_encoder_scorer`` keeps one scorer per configuration for the whole process, so
the per-request documentary orchestrators load each model once.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from atenex_nova.application.evidence_answer import PassageReranker
from atenex_nova.application.passage_rerankers import (
    RerankerKind,
    RerankerSettings,
    TwoStagePassageReranker,
)

PairScorer = Callable[[str, Sequence[str]], Sequence[float]]

__all__ = ["CrossEncoderPassageReranker", "CrossEncoderScorer", "PairScorer", "RerankStats",
           "passage_reranker_from_settings", "shared_cross_encoder_scorer"]


@dataclass
class CrossEncoderScorer:
    model: str
    max_length: int = 512
    batch_size: int = 16
    device: str = "cuda"
    # "error" rejects over-long pairs, "truncate" cuts the passage, "windows" scores overlapping passage windows
    overflow: str = field(default="error", kw_only=True)
    window_overlap: int = field(default=64, kw_only=True)
    min_passage_tokens: int = field(default=128, kw_only=True)
    _loaded: tuple[Any, Any, Any] | None = field(default=None, init=False, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)

    def _load(self) -> tuple[Any, Any, Any]:
        with self._lock:
            if self._loaded is None:
                import torch
                from transformers import AutoModelForSequenceClassification, AutoTokenizer

                device = self.device if self.device != "cuda" or torch.cuda.is_available() else "cpu"
                tokenizer = AutoTokenizer.from_pretrained(self.model)
                model = AutoModelForSequenceClassification.from_pretrained(self.model, dtype=torch.float32)
                if model.config.num_labels != 1:
                    raise ValueError(f"{self.model}: a one-logit cross-encoder is required")
                self._loaded = (torch, tokenizer, model.to(device).eval())
            return self._loaded

    def __call__(self, question: str, texts: Sequence[str]) -> list[float]:
        return self.score_with_stats(question, texts)[0]

    def score_with_stats(self, question: str, texts: Sequence[str]) -> tuple[list[float], int]:
        """Scores plus the number of pairs cut to the pair limit (always 0 with ``overflow="error"``/``"windows"``)."""
        stats = self.score_detailed(question, texts)
        return stats.scores, stats.truncated_pairs

    def score_detailed(self, question: str, texts: Sequence[str]) -> RerankStats:
        """Scores with the overflow accounting of this call (cut pairs, windowed pairs, effective pair limit)."""
        torch, tokenizer, model = self._load()
        device = next(model.parameters()).device
        if self.overflow == "error":
            scores: list[float] = []
            for start in range(0, len(texts), self.batch_size):
                chunk = list(texts[start:start + self.batch_size])
                batch = tokenizer([question] * len(chunk), chunk, truncation=False, padding=True, return_tensors="pt")
                if batch["input_ids"].shape[1] > self.max_length:
                    raise ValueError(f"(question, passage) pair over {self.max_length} tokens; not truncated")
                scores += self._logits(torch, model, device, batch)
            return RerankStats(scores, pair_limit=self.max_length)

        limit = self._pair_limit(tokenizer, model, question)
        units: list[tuple[int, dict[str, Any]]] = []  # (text index, encoded pair or window)
        truncated = windowed = 0
        for index, text in enumerate(texts):
            item = tokenizer(question, text, truncation=False)
            if len(item["input_ids"]) <= limit:
                units.append((index, _features(item)))
            elif self.overflow == "windows":
                windowed += 1
                units.extend((index, window) for window in self._windows(tokenizer, question, text, limit))
            else:  # cut the passage, keep the question whole
                truncated += 1
                units.append((index, _features(tokenizer(question, text, truncation="only_second",
                                                         max_length=limit))))
        # length-sorted batches: pairs of similar length share a batch, so little of each batch is padding
        order = sorted(range(len(units)), key=lambda position: (len(units[position][1]["input_ids"]), position))
        unit_scores = [0.0] * len(units)
        for start in range(0, len(order), self.batch_size):
            positions = order[start:start + self.batch_size]
            batch = tokenizer.pad([units[position][1] for position in positions], padding=True, return_tensors="pt")
            for position, value in zip(positions, self._logits(torch, model, device, batch), strict=True):
                unit_scores[position] = value
        best: list[float | None] = [None] * len(texts)
        for (index, _unit), value in zip(units, unit_scores, strict=True):
            current = best[index]
            best[index] = value if current is None or value > current else current
        return RerankStats([float(value) for value in best if value is not None], truncated_pairs=truncated,
                           windowed_pairs=windowed, windows=len(units) - (len(texts) - windowed) if windowed else 0,
                           pair_limit=limit)

    @staticmethod
    def _logits(torch: Any, model: Any, device: Any, batch: Any) -> list[float]:
        with torch.inference_mode(), torch.autocast(device.type, dtype=torch.float16, enabled=device.type == "cuda"):
            logits = model(**{k: v.to(device) for k, v in batch.items()}).logits[:, 0].float()
        return [float(value) for value in logits.cpu().tolist()]

    def _pair_limit(self, tokenizer: Any, model: Any, question: str) -> int:
        """Token limit of the pairs of this request: ``max_length``, raised when the question needs the room."""
        question_tokens = len(tokenizer(question, "", truncation=False)["input_ids"])  # question + special tokens
        reserve = max(1, min(self.min_passage_tokens, self.max_length // 2))
        needed = question_tokens + reserve
        if needed <= self.max_length:
            return self.max_length
        hard_limit = _model_token_limit(tokenizer, model)
        if hard_limit is not None and needed > hard_limit:
            raise ValueError(
                f"the question takes {question_tokens} tokens and leaves no room for a passage within the reranker's "
                f"limit of {hard_limit}; the question is never truncated"
            )
        return needed

    def _windows(self, tokenizer: Any, question: str, text: str, limit: int) -> list[dict[str, Any]]:
        """The passage as overlapping token windows, each encoded next to the whole question."""
        question_tokens = len(tokenizer(question, "", truncation=False)["input_ids"])
        room = max(1, limit - question_tokens)
        stride = max(0, min(self.window_overlap, (room - 1) // 2))
        encoded = tokenizer(question, text, truncation="only_second", max_length=limit, stride=stride,
                            return_overflowing_tokens=True)
        ids = encoded["input_ids"]
        if not ids or isinstance(ids[0], int):  # a tokenizer without overflow support returned one cut pair
            return [_features(encoded)]
        windows: list[dict[str, Any]] = []
        for position, window_ids in enumerate(ids):
            window: dict[str, Any] = {"input_ids": list(window_ids)}
            for name in ("attention_mask", "token_type_ids"):
                values = encoded.get(name) if hasattr(encoded, "get") else None
                if values is not None:
                    window[name] = list(values[position])
            windows.append(window)
        return windows


@dataclass(frozen=True)
class RerankStats:
    """Scores of one scorer call and how its over-long pairs were handled."""

    scores: list[float]
    truncated_pairs: int = 0
    windowed_pairs: int = 0
    windows: int = 0
    pair_limit: int = 0


def _features(item: Any) -> dict[str, Any]:
    """Model inputs of one encoded pair (drops bookkeeping such as ``overflow_to_sample_mapping``)."""
    return {name: item[name] for name in ("input_ids", "attention_mask", "token_type_ids") if name in item}


def _model_token_limit(tokenizer: Any, model: Any) -> int | None:
    """The model's own sequence limit when it declares one (tokenizer limit and/or position embeddings)."""
    limits: list[int] = []
    tokenizer_limit = getattr(tokenizer, "model_max_length", None)
    if isinstance(tokenizer_limit, int) and 0 < tokenizer_limit < 1_000_000:
        limits.append(tokenizer_limit)
    positions = getattr(getattr(model, "config", None), "max_position_embeddings", None)
    if isinstance(positions, int) and positions > 0:
        limits.append(positions)
    return min(limits) if limits else None


_SHARED_SCORERS: dict[tuple[str, int, int, str, str, int, int], CrossEncoderScorer] = {}
_SHARED_LOCK = threading.Lock()


def shared_cross_encoder_scorer(model: str, max_length: int, batch_size: int, device: str, *,
                                overflow: str = "error", window_overlap: int = 64,
                                min_passage_tokens: int = 128) -> CrossEncoderScorer:
    """One lazily loaded scorer per (model, max_length, batch size, device, overflow options) for the whole process."""
    key = (model, max_length, batch_size, device, overflow, window_overlap, min_passage_tokens)
    with _SHARED_LOCK:
        scorer = _SHARED_SCORERS.get(key)
        if scorer is None:
            scorer = CrossEncoderScorer(model, max_length, batch_size, device, overflow=overflow,
                                        window_overlap=window_overlap, min_passage_tokens=min_passage_tokens)
            _SHARED_SCORERS[key] = scorer
        return scorer


@dataclass
class CrossEncoderPassageReranker:
    texts: Mapping[str, str]
    scorer: PairScorer

    def scores(self, question: str, passage_ids: Sequence[str]) -> Sequence[float]:
        missing = [p for p in passage_ids if p not in self.texts]
        if missing:
            raise KeyError(f"passage without text: {missing[0]}")
        result = list(self.scorer(question, [self.texts[p] for p in passage_ids]))
        if len(result) != len(passage_ids):
            raise ValueError("scorer returned a different number of scores than passages")
        return result


def passage_reranker_from_settings(
    settings: RerankerSettings, texts: Mapping[str, str],
    scorer_factory: Callable[[str, int, int, str], PairScorer] | None = None,
) -> PassageReranker | None:
    """The reranker selected by ``settings`` over ``texts`` (``None`` for ``RerankerKind.NONE``)."""
    overflow = getattr(settings, "overflow", "error")
    options = settings.scorer_options() if hasattr(settings, "scorer_options") else {}
    make = scorer_factory or (lambda model, max_length, batch, device: CrossEncoderScorer(model, max_length, batch, device,
                                                                                         overflow=overflow, **options))
    if settings.kind is RerankerKind.NONE:
        return None
    assert settings.model is not None
    first = CrossEncoderPassageReranker(texts, make(settings.model, settings.max_length, settings.batch_size,
                                                    settings.device))
    if settings.kind is RerankerKind.CROSS_ENCODER:
        return first
    assert settings.second_model is not None
    second = CrossEncoderPassageReranker(texts, make(settings.second_model, settings.second_max_length,
                                                     settings.batch_size, settings.device))
    return TwoStagePassageReranker(first, second, settings.depth)
