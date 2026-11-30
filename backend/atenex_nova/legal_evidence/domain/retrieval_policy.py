"""Legal profile of the evidence-ranking policies (Peruvian legal corpus).

The mechanism (RRF, de-duplication, source-role prior, rewrite cleaning) is corpus-independent and lives in
``atenex_nova.domain.services.evidence_ranking``. This module supplies the validated legal rewrite prompt and the
demoted legal document roles, and keeps the original call signatures used by the experiments.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

from atenex_nova.application.policies.corpus_profiles.legal_pe import (  # corpus data, same objects
    DEMOTED_ROLES,
    REWRITE_PROMPT,
)
from atenex_nova.domain.services import evidence_ranking as _ranking
from atenex_nova.domain.services.evidence_ranking import (
    DEDUP_JACCARD,
    DEDUP_SHINGLE,
    POOL_SIZE,
    ROLE_SHIFT,
    RRF_K,
    RetrievalPolicy,
    clean_rewrite,
    deduplicate,
    first_stage,
    order_by_scores,
    rank_order,
    rrf,
    shingles,
)

__all__ = [
    "DEDUP_JACCARD", "DEDUP_SHINGLE", "DEMOTED_ROLES", "POOL_SIZE", "REWRITE_PROMPT", "ROLE_SHIFT", "RRF_K",
    "RetrievalPolicy", "apply_role_prior", "clean_rewrite", "deduplicate", "first_stage", "order_by_scores",
    "post_process", "rank_order", "rewrite_request", "rrf", "shingles",
]


def rewrite_request(question: str) -> str:
    return _ranking.rewrite_request(REWRITE_PROMPT, question)


def apply_role_prior(ranked: Sequence[str], role_of: Mapping[str, str] | Callable[[str], str],
                     shift: int = ROLE_SHIFT) -> list[str]:
    return _ranking.apply_role_prior(ranked, role_of, DEMOTED_ROLES, shift)


def post_process(policy: RetrievalPolicy, reranked: Sequence[str], text_of: Mapping[str, str] | Callable[[str], str],
                 role_of: Mapping[str, str] | Callable[[str], str]) -> list[str]:
    return _ranking.post_process(policy, reranked, text_of, role_of, DEMOTED_ROLES)
