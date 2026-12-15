"""Evidence ranking for any corpus: hybrid first stage (H0) and the rewrite + de-duplication + source-role policy (Q5).

Validated on the Peruvian legal corpus (``experiments/retrieval-lay-v1``: lay questions over 95 documents, recall@10
with BGE-FT +5.6 pp [+0.5, +13.6], original questions +1.3 pp; development data, fragile). The mechanism is
corpus-independent: first stage fused over the typed question AND a vocabulary rewrite produced by a generator
(BM25 + dense each, RRF k=60, equal weights), reranked with the TYPED question, near-duplicate removal (word
5-shingle Jaccard >= 0.9), then a prior that moves candidates from secondary source roles 5 positions down. The rewrite
template and the demoted roles come from a corpus profile. Behaviour matches the frozen experiment code (``lib.py``:
``ranks_of``, ``rrf``, ``dedup``, ``role_prior``; ``rewrite.py``: output cleaning).

Pure domain code: no I/O, no model.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Collection, Mapping, Sequence
from enum import StrEnum


class RetrievalPolicy(StrEnum):
    H0 = "h0"
    Q5 = "q5"


RRF_K = 60
POOL_SIZE = 100
DEDUP_JACCARD = 0.9
DEDUP_SHINGLE = 5
ROLE_SHIFT = 5

_THINK = re.compile(r"<think>.*?</think>", re.S)


def rewrite_request(template: str, question: str) -> str:
    """Fill a corpus profile's rewrite template (placeholder ``{question}``)."""
    return template.replace("{question}", question)


def clean_rewrite(content: str, question: str) -> str:
    """Rewriter output minus any think block, stripped; an empty rewrite falls back to the typed question."""
    return _THINK.sub("", content).strip() or question


def rank_order(scores: Sequence[float]) -> list[int]:
    """Corpus indices by (-score, corpus index)."""
    return sorted(range(len(scores)), key=lambda i: (-scores[i], i))


def rrf(rank_lists: Sequence[Sequence[int]], weights: Sequence[float],
        k: int = RRF_K) -> tuple[list[int], list[float]]:
    """Weighted reciprocal rank fusion over whole-corpus rankings; ties by corpus index."""
    if not rank_lists or len(rank_lists) != len(weights):
        raise ValueError("one weight per ranking is required")
    n = len(rank_lists[0])
    if any(len(r) != n for r in rank_lists):
        raise ValueError("rankings must cover the same corpus")
    fused = [0.0] * n
    for rank, weight in zip(rank_lists, weights, strict=True):
        for position, i in enumerate(rank, 1):
            fused[i] += weight / (k + position)
    return sorted(range(n), key=lambda i: (-fused[i], i)), fused


def first_stage(score_lists: Sequence[Sequence[float]], weights: Sequence[float] | None = None,
                pool_size: int = POOL_SIZE) -> list[int]:
    """Top ``pool_size`` corpus indices of the RRF fusion of several score vectors (equal weights by default)."""
    order, _ = rrf([rank_order(s) for s in score_lists], weights or [1.0] * len(score_lists))
    return order[:pool_size]


def fuse_ranked_lists(ranked_lists: Sequence[Sequence[str]], weights: Sequence[float] | None = None,
                      k: int = RRF_K) -> dict[str, float]:
    """Reciprocal rank fusion of TRUNCATED rankings (top-L ids per list, best first), as an index returns them.

    ``score(id) = sum_lists weight / (k + rank)``; an id absent from a list gets nothing from it. Each list counts an
    id once (its first position), so a repeated id is never double counted. The mapping keeps first-appearance order;
    sort by ``(-score, first appearance)`` for a deterministic ranking (``order_fused``). With equal weights and
    whole-corpus lists this is ``rrf``.
    """
    if weights is None:
        weights = [1.0] * len(ranked_lists)
    if len(weights) != len(ranked_lists):
        raise ValueError("one weight per ranking is required")
    if k < 1:
        raise ValueError("k must be positive")
    fused: dict[str, float] = {}
    for ranking, weight in zip(ranked_lists, weights, strict=True):
        seen: set[str] = set()
        position = 0
        for item in ranking:
            if item in seen:
                continue
            seen.add(item)
            position += 1
            fused[item] = fused.get(item, 0.0) + weight / (k + position)
    return fused


def order_fused(fused: Mapping[str, float]) -> list[str]:
    """Ids of ``fuse_ranked_lists`` by (-score, first appearance)."""
    position = {item: index for index, item in enumerate(fused)}
    return sorted(fused, key=lambda item: (-fused[item], position[item]))


def order_by_scores(pool: Sequence[str], scores: Sequence[float]) -> list[str]:
    """Reranked pool: (-score, pool position)."""
    if len(pool) != len(scores):
        raise ValueError("one score per pool candidate is required")
    return [pool[i] for i in sorted(range(len(pool)), key=lambda i: (-scores[i], i))]


def _words(text: str) -> list[str]:
    folded = "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))
    return re.findall(r"\w+", folded)


def shingles(text: str, k: int = DEDUP_SHINGLE) -> set[tuple[str, ...]]:
    words = _words(text)
    if len(words) < k:
        return {tuple(words)}
    return {tuple(words[i:i + k]) for i in range(len(words) - k + 1)}


def deduplicate(ranked: Sequence[str], text_of: Mapping[str, str] | Callable[[str], str],
                threshold: float = DEDUP_JACCARD) -> list[str]:
    """Drop a candidate whose shingle Jaccard with a retained higher-ranked candidate is >= threshold."""
    lookup = text_of if callable(text_of) else text_of.__getitem__
    kept: list[str] = []
    kept_shingles: list[set[tuple[str, ...]]] = []
    for pid in ranked:
        a = shingles(lookup(pid))
        if any(len(a & b) / len(a | b) >= threshold for b in kept_shingles if a or b):
            continue
        kept.append(pid)
        kept_shingles.append(a)
    return kept


def apply_role_prior(ranked: Sequence[str], role_of: Mapping[str, str] | Callable[[str], str],
                     demoted_roles: Collection[str], shift: int = ROLE_SHIFT) -> list[str]:
    """Stable re-sort with key position + shift + 0.5 for candidates whose source role is demoted (others keep position).

    Source roles are corpus metadata (e.g. primary norm vs. manual, specification vs. tutorial); which roles are
    secondary is decided by the corpus profile, never inferred here.
    """
    lookup = role_of if callable(role_of) else role_of.__getitem__
    key = {pid: (p + shift + 0.5 if lookup(pid) in demoted_roles else float(p)) for p, pid in enumerate(ranked, 1)}
    return sorted(ranked, key=lambda pid: key[pid])


def post_process(policy: RetrievalPolicy, reranked: Sequence[str], text_of: Mapping[str, str] | Callable[[str], str],
                 role_of: Mapping[str, str] | Callable[[str], str], demoted_roles: Collection[str]) -> list[str]:
    """H0: unchanged. Q5: near-duplicate removal, then the source-role prior."""
    if policy is RetrievalPolicy.H0:
        return list(reranked)
    return apply_role_prior(deduplicate(reranked, text_of), role_of, demoted_roles)
