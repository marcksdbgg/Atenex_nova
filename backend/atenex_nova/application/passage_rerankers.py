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
- ``ATENEX_PASSAGE_RERANKER_OVERFLOW``: ``error`` (default here: experiments reject over-long pairs), ``truncate``
  (cut the passage) or ``windows`` (score the passage as overlapping token windows, best window wins)
- ``ATENEX_PASSAGE_RERANKER_WINDOW_OVERLAP`` (default 64 tokens), ``ATENEX_PASSAGE_RERANKER_MIN_PASSAGE_TOKENS``
  (default 128): the question is never cut; tokens reserved for the passage when the question is long

``RerankerSettings.from_settings`` reads the same values from the application ``Settings`` (the product chat path),
where ``passage_reranker_max_length`` defaults to 1024 and ``passage_reranker_overflow`` to ``truncate``. There the
model can also be chosen per evidence profile (``passage_reranker_profile_models``: a fine-tuned checkpoint for the
corpus of that profile); a local checkpoint path named that way must exist.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

from atenex_nova.application.evidence_answer import PassageReranker

__all__ = ["PoolOrderReranker", "RerankerKind", "RerankerSettings", "TwoStagePassageReranker",
           "effective_reranker_model"]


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
    overflow: str = field(default="error", kw_only=True)  # "error" | "truncate" | "windows"
    window_overlap: int = field(default=64, kw_only=True)
    min_passage_tokens: int = field(default=128, kw_only=True)

    def __post_init__(self) -> None:
        if self.kind is not RerankerKind.NONE and not self.model:
            raise ValueError(f"reranker '{self.kind.value}' needs a model")
        if self.kind is RerankerKind.TWO_STAGE and not self.second_model:
            raise ValueError("two_stage reranker needs a second model")
        if self.depth < 1 or self.batch_size < 1 or self.max_length < 1 or self.second_max_length < 1:
            raise ValueError("depth, batch size and token limits must be positive")
        if self.overflow not in {"error", "truncate", "windows"}:
            raise ValueError("overflow must be 'error', 'truncate' or 'windows'")
        if self.window_overlap < 0 or self.min_passage_tokens < 1:
            raise ValueError("window overlap must be non-negative and the passage reserve positive")

    def scorer_options(self) -> dict[str, int]:
        """Scorer keyword arguments that differ from the scorer defaults (window overlap, passage reserve)."""
        options: dict[str, int] = {}
        if self.window_overlap != 64:
            options["window_overlap"] = self.window_overlap
        if self.min_passage_tokens != 128:
            options["min_passage_tokens"] = self.min_passage_tokens
        return options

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
                   overflow=_env(env, "_OVERFLOW", "error").lower(),
                   window_overlap=int(_env(env, "_WINDOW_OVERLAP", "64")),
                   min_passage_tokens=int(_env(env, "_MIN_PASSAGE_TOKENS", "128")))

    @classmethod
    def from_settings(cls, settings: Any) -> RerankerSettings:
        """The reranker configured in the application ``Settings`` (``passage_reranker*`` fields)."""
        return cls(kind=RerankerKind(str(settings.passage_reranker).lower()),
                   model=effective_reranker_model(settings) or None,
                   second_model=settings.passage_reranker_second_model or None,
                   depth=int(settings.passage_reranker_depth),
                   max_length=int(settings.passage_reranker_max_length),
                   second_max_length=int(settings.passage_reranker_second_max_length),
                   batch_size=int(settings.passage_reranker_batch_size),
                   device=str(settings.passage_reranker_device),
                   overflow=str(settings.passage_reranker_overflow),
                   window_overlap=int(getattr(settings, "passage_reranker_window_overlap", 64)),
                   min_passage_tokens=int(getattr(settings, "passage_reranker_min_passage_tokens", 128)))


def effective_reranker_model(settings: Any) -> str | None:
    """Reranker of the active evidence profile (``passage_reranker_profile_models``), else ``passage_reranker_model``.

    A profile entry that names a local path (absolute, ``./``, ``../`` or ``~``) must be an existing directory: a
    fine-tuned checkpoint that is missing is a configuration error, not a reason to fall back to another model.
    """
    by_profile = getattr(settings, "passage_reranker_profile_models", None) or {}
    profile = str(getattr(settings, "evidence_profile", "") or "")
    configured = by_profile.get(profile) if isinstance(by_profile, Mapping) else None
    if not configured or not str(configured).strip():
        model = getattr(settings, "passage_reranker_model", None)
        return str(model) if model else None
    model = str(configured).strip()
    if model.startswith(("/", "./", "../", "~")) and not Path(model).expanduser().is_dir():
        raise ValueError(f"passage reranker checkpoint of profile '{profile}' not found: {model}")
    return model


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
