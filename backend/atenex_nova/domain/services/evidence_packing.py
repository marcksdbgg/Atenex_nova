"""Token-budget evidence packing for any corpus (the pilot packing policy, without relation expansion).

Greedy in rank order over the first ``candidate_limit`` candidates; each passage is a whole window; a window that
does not fit is skipped and packing continues with the next one. Tokens are counted on the exact rendered evidence
block (``render`` of the selected passages), so the budget binds what the generator receives. Pilot policy:
budget 3000 tokens, Qwen3-Reranker tokenizer, candidate limit 100 (``pilot240-common-packing-policy-v1``).

``WindowSizedPacker`` is the same greedy policy with the budget computed per question from the context window of the
model that will answer (``context_budget.evidence_token_budget``): the prompt without evidence is counted first, then
the evidence takes everything the window leaves after the reserved answer. With a large window the candidate pool,
not the budget, ends the pack.

Pure domain code: the tokenizer is injected as a counting function.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

from atenex_nova.domain.services.context_budget import (
    ContextLimits,
    EvidenceBudgetPolicy,
    evidence_token_budget,
)
from atenex_nova.domain.services.sentence_citation import EvidencePassage, render_v1


@dataclass(frozen=True)
class GreedyTokenPacker:
    passages: Mapping[str, EvidencePassage]
    count_tokens: Callable[[str], int]
    token_budget: int = 3000
    candidate_limit: int = 100
    render: Callable[[Sequence[EvidencePassage]], str] = render_v1

    def __post_init__(self) -> None:
        if self.token_budget < 1 or self.candidate_limit < 1:
            raise ValueError("positive token budget and candidate limit are required")

    def pack(self, question: str, ordered_passage_ids: Sequence[str]) -> list[EvidencePassage]:
        del question  # packing depends only on rank order and size
        candidates = [self.passages[p] for p in ordered_passage_ids[:self.candidate_limit]]
        # Exact shortcut (large windows): every prefix of the full render is no longer than the full render, so
        # if all candidates fit, greedy would take all of them.
        if candidates and self.count_tokens(self.render(candidates)) <= self.token_budget:
            return candidates
        selected: list[EvidencePassage] = []
        for passage_id in ordered_passage_ids[:self.candidate_limit]:
            candidate = self.passages[passage_id]
            if self.count_tokens(self.render([*selected, candidate])) <= self.token_budget:
                selected.append(candidate)
        return selected


@dataclass(frozen=True)
class WindowSizedPacker:
    """Greedy packing whose budget is what the answering model's window leaves for evidence.

    ``prompt_without_evidence`` returns the exact prompt the generator would receive for the question with no
    passages (instruction, contract, question); its tokens are charged before the evidence.
    """

    passages: Mapping[str, EvidencePassage]
    count_tokens: Callable[[str], int]
    limits: ContextLimits
    prompt_without_evidence: Callable[[str], str]
    policy: EvidenceBudgetPolicy = field(default_factory=EvidenceBudgetPolicy)
    candidate_limit: int = 100
    render: Callable[[Sequence[EvidencePassage]], str] = render_v1

    def budget(self, question: str) -> int:
        overhead = self.count_tokens(self.prompt_without_evidence(question))
        return evidence_token_budget(self.limits, overhead, self.policy)

    def pack(self, question: str, ordered_passage_ids: Sequence[str]) -> list[EvidencePassage]:
        return GreedyTokenPacker(self.passages, self.count_tokens, token_budget=self.budget(question),
                                 candidate_limit=self.candidate_limit, render=self.render).pack(question,
                                                                                                ordered_passage_ids)
