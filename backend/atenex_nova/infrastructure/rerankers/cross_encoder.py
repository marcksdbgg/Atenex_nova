"""Hugging Face cross-encoder adapter for the ``PassageReranker`` port and the settings-driven factory.

``CrossEncoderScorer`` loads a sequence-classification checkpoint with one logit (BGE reranker, MiniLM cross-encoders,
their fine-tuned versions) lazily on first use, scores (question, passage) pairs in batches with fp32 weights and fp16
autocast on CUDA (fp32 on CPU), and by default (``overflow="error"``, the experiments' setting) rejects any pair over
``max_length`` tokens instead of truncating it: a cut passage can lose the exception or condition that makes it
evidence. The product chat path uses ``overflow="truncate"``: an over-long pair is re-encoded with the passage cut to
``max_length`` (``truncation="only_second"``, as the AJ-10 BGE-FT runs did) and counted by ``score_with_stats``.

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

__all__ = ["CrossEncoderPassageReranker", "CrossEncoderScorer", "PairScorer", "passage_reranker_from_settings",
           "shared_cross_encoder_scorer"]


@dataclass
class CrossEncoderScorer:
    model: str
    max_length: int = 512
    batch_size: int = 16
    device: str = "cuda"
    overflow: str = field(default="error", kw_only=True)  # "error" rejects over-long pairs, "truncate" cuts them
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
        """Scores plus the number of pairs cut to ``max_length`` (always 0 with ``overflow="error"``)."""
        torch, tokenizer, model = self._load()
        device = next(model.parameters()).device
        scores: list[float] = []
        truncated = 0
        for start in range(0, len(texts), self.batch_size):
            chunk = list(texts[start:start + self.batch_size])
            if self.overflow == "truncate":
                batch, cut = self._truncated_batch(tokenizer, question, chunk)
                truncated += cut
            else:
                batch = tokenizer([question] * len(chunk), chunk, truncation=False, padding=True, return_tensors="pt")
                if batch["input_ids"].shape[1] > self.max_length:
                    raise ValueError(f"(question, passage) pair over {self.max_length} tokens; not truncated")
            with torch.inference_mode(), torch.autocast(device.type, dtype=torch.float16, enabled=device.type == "cuda"):
                logits = model(**{k: v.to(device) for k, v in batch.items()}).logits[:, 0].float()
            scores += logits.cpu().tolist()
        return scores, truncated

    def _truncated_batch(self, tokenizer: Any, question: str, chunk: list[str]) -> tuple[Any, int]:
        encoded = [tokenizer(question, text, truncation=False) for text in chunk]
        cut = 0
        for j, item in enumerate(encoded):
            if len(item["input_ids"]) > self.max_length:
                cut += 1
                try:  # cut the passage, keep the question whole
                    encoded[j] = tokenizer(question, chunk[j], truncation="only_second", max_length=self.max_length)
                except Exception:  # the question alone exceeds the limit
                    encoded[j] = tokenizer(question, chunk[j], truncation="longest_first", max_length=self.max_length)
        return tokenizer.pad(encoded, padding=True, return_tensors="pt"), cut


_SHARED_SCORERS: dict[tuple[str, int, int, str, str], CrossEncoderScorer] = {}
_SHARED_LOCK = threading.Lock()


def shared_cross_encoder_scorer(model: str, max_length: int, batch_size: int, device: str, *,
                                overflow: str = "error") -> CrossEncoderScorer:
    """One lazily loaded scorer per (model, max_length, batch size, device, overflow) for the whole process."""
    key = (model, max_length, batch_size, device, overflow)
    with _SHARED_LOCK:
        scorer = _SHARED_SCORERS.get(key)
        if scorer is None:
            scorer = CrossEncoderScorer(model, max_length, batch_size, device, overflow=overflow)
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
    make = scorer_factory or (lambda model, max_length, batch, device: CrossEncoderScorer(model, max_length, batch, device,
                                                                                         overflow=overflow))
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
