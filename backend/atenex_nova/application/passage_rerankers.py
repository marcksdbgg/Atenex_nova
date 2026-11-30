"""Pluggable ``PassageReranker`` implementations for the generic evidence pipeline, chosen by settings.

The use case (``evidence_answer.AnswerWithEvidence``) only sees the ``PassageReranker`` port: one score per pool
candidate, ordered by ``order_by_scores`` (descending score, ties by first-stage position). This module provides the
model-independent compositions; model adapters live in ``infrastructure/rerankers``.

- ``PoolOrderReranker``: keeps the first-stage (RRF) order; no model call (H0).
- ``TwoStagePassageReranker``: a cheap first reranker scores the whole pool; a stronger second reranker re-sorts only
  the first reranker's top ``depth``; the rest keeps the first reranker's order. Measured in the Peruvian legal pilot
  (AJ-09, ``experiments/aj09-closure-v1``) with a distilled MiniLM student first and the fine-tuned BGE second at
  depth 30: same evidence coverage as the BGE alone on the tuning split, at a fraction of its latency. Validated only
  on that corpus; another corpus must be validated before it is enabled by default.

Settings (environment, all optional; the default ``none`` keeps the pilot behaviour of injecting a reranker by hand):

- ``ATENEX_PASSAGE_RERANKER``: ``none`` | ``cross_encoder`` | ``two_stage``
- ``ATENEX_PASSAGE_RERANKER_MODEL``: local path or model id of the (first) cross-encoder
- ``ATENEX_PASSAGE_RERANKER_SECOND_MODEL``: second cross-encoder (``two_stage`` only)
- ``ATENEX_PASSAGE_RERANKER_DEPTH``: candidates re-sorted by the second model (default 30)
- ``ATENEX_PASSAGE_RERANKER_MAX_LENGTH`` / ``..._SECOND_MAX_LENGTH``: token limits; longer inputs are rejected, never
  truncated (defaults 512 and 1024)
- ``ATENEX_PASSAGE_RERANKER_BATCH_SIZE`` (default 16), ``ATENEX_PASSAGE_RERANKER_DEVICE`` (default ``cuda``)
- ``ATENEX_PASSAGE_RERANKER_OVERFLOW``: ``error`` (default here: experiments reject over-long pairs) or ``truncate``

``RerankerSettings.from_settings`` reads the same values from the application ``Settings`` (the product chat path),
where ``passage_reranker_max_length`` defaults to 1024 and ``passage_reranker_overflow`` to ``truncate``.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from atenex_nova.application.evidence_answer import PassageReranker

__all__ = ["PoolOrderReranker", "RerankerKind", "RerankerSettings", "TwoStagePassageReranker"]


class RerankerKind(StrEnum):
    NONE = "none"
    CROSS_ENCODER = "cross_encoder"
    TWO_STAGE = "two_stage"


def _env(env: Mapping[str, str], name: str, default: str) -> str:
    value = env.get(f"ATENEX_PASSAGE_RERANKER{name}")
    return default if value is None or not value.strip() else value.strip()


@dataclass(frozen=True)
class RerankerSettings:
    kind: RerankerKind = RerankerKind.NONE
    model: str | None = None
    second_model: str | None = None
    depth: int = 30
    max_length: int = 512
    second_max_length: int = 1024
    batch_size: int = 16
    device: str = "cuda"
    overflow: str = field(default="error", kw_only=True)  # "error" | "truncate"

    def __post_init__(self) -> None:
        if self.kind is not RerankerKind.NONE and not self.model:
            raise ValueError(f"reranker '{self.kind.value}' needs a model")
        if self.kind is RerankerKind.TWO_STAGE and not self.second_model:
            raise ValueError("two_stage reranker needs a second model")
        if self.depth < 1 or self.batch_size < 1 or self.max_length < 1 or self.second_max_length < 1:
            raise ValueError("depth, batch size and token limits must be positive")
        if self.overflow not in {"error", "truncate"}:
            raise ValueError("overflow must be 'error' or 'truncate'")

    @classmethod
    def from_environment(cls, environ: Mapping[str, str] | None = None) -> RerankerSettings:
        env = os.environ if environ is None else environ
        return cls(kind=RerankerKind(_env(env, "", "none").lower()),
                   model=_env(env, "_MODEL", "") or None,
                   second_model=_env(env, "_SECOND_MODEL", "") or None,
                   depth=int(_env(env, "_DEPTH", "30")),
                   max_length=int(_env(env, "_MAX_LENGTH", "512")),
                   second_max_length=int(_env(env, "_SECOND_MAX_LENGTH", "1024")),
                   batch_size=int(_env(env, "_BATCH_SIZE", "16")),
                   device=_env(env, "_DEVICE", "cuda"),
                   overflow=_env(env, "_OVERFLOW", "error").lower())

    @classmethod
    def from_settings(cls, settings: Any) -> RerankerSettings:
        """The reranker configured in the application ``Settings`` (``passage_reranker*`` fields)."""
        return cls(kind=RerankerKind(str(settings.passage_reranker).lower()),
                   model=settings.passage_reranker_model or None,
                   second_model=settings.passage_reranker_second_model or None,
                   depth=int(settings.passage_reranker_depth),
                   max_length=int(settings.passage_reranker_max_length),
                   second_max_length=int(settings.passage_reranker_second_max_length),
                   batch_size=int(settings.passage_reranker_batch_size),
                   device=str(settings.passage_reranker_device),
                   overflow=str(settings.passage_reranker_overflow))


class PoolOrderReranker:
    """Keeps the first-stage order (no model call)."""

    def scores(self, question: str, passage_ids: Sequence[str]) -> Sequence[float]:
        n = len(passage_ids)
        return [float(n - i) for i in range(n)]


def _order(ids: Sequence[str], scores: Sequence[float]) -> list[int]:
    if len(scores) != len(ids):
        raise ValueError("reranker returned a different number of scores than candidates")
    return sorted(range(len(ids)), key=lambda i: (-scores[i], i))


@dataclass
class TwoStagePassageReranker:
    """First reranker over the whole pool; second reranker re-sorts the first's top ``depth`` only.

    Returned scores are rank-derived (not model probabilities): the second stage's order for the head, then the first
    stage's order for the tail, so ``order_by_scores`` reproduces the two-stage ranking exactly.
    """

    first: PassageReranker
    second: PassageReranker
    depth: int = 30

    def __post_init__(self) -> None:
        if self.depth < 1:
            raise ValueError("depth must be positive")

    def scores(self, question: str, passage_ids: Sequence[str]) -> Sequence[float]:
        ids = list(passage_ids)
        first_order = _order(ids, self.first.scores(question, ids))
        head = first_order[: self.depth]
        head_ids = [ids[i] for i in head]
        second_order = _order(head_ids, self.second.scores(question, head_ids))
        n = len(ids)
        result = [0.0] * n
        for rank, j in enumerate(second_order):
            result[head[j]] = float(2 * n - rank)
        for rank, i in enumerate(first_order[self.depth:], start=len(head)):
            result[i] = float(n - rank)
        return result
