"""Use case: answer one question over any passage corpus with a configurable retrieval policy and answer contract.

Order of operations (each step is a port; nothing here loads models or opens files):

1. first stage over the whole corpus: lexical (BM25) and dense scores of the typed question (H0), plus, under Q5, of a
   vocabulary rewrite produced by the generator with the corpus profile's template; RRF k=60, top 100;
2. reranking of that pool with the TYPED question;
3. Q5 only: near-duplicate removal and the source-role prior (roles listed by the corpus profile);
4. packing of the ordered evidence (port);
5. prompt for the chosen answer contract with the profile's instruction, generation by any provider behind the
   ``TextGenerator`` port (Ollama, Anthropic, an OpenAI-compatible endpoint), and (v2) literal quotes rebuilt from
   sentence ids;
6. optional verification (``verification=VerificationPolicy(...)`` or ``VerificationPolicy.from_environment()``,
   ``ATENEX_ANSWER_VERIFICATION=off|report|enforce``; off by default): citation anchors, strong numeric guard,
   numeric discrepancy candidates, optional semantic judge, and the abstention decision
   (``domain.services.answer_verification``).

A corpus profile carries everything that is corpus-specific: the instruction texts, the rewrite template and the
demoted source roles. The Peruvian legal profile (``legal_evidence``) is the only validated one; a profile for another
corpus must be validated on that corpus before it is enabled by default.

Evidence budget: ``EvidenceBudget.FIXED`` keeps the pilot's 3,000-token pack; ``EvidenceBudget.WINDOW`` sizes the pack
to the context window of the answering model (``window_sized_packer``; generators expose ``context_limits()``), with
evidence taking everything the window leaves after the prompt and the reserved answer
(``ATENEX_EVIDENCE_BUDGET=window``, optional cost ceiling ``ATENEX_MAX_EVIDENCE_TOKENS``).

Defaults are the pilot behaviour (H0, v1). The validated improvements are enabled with
``AnswerSettings(retrieval_policy=RetrievalPolicy.Q5, answer_contract=AnswerContract.V2)`` or the environment
(``ATENEX_RETRIEVAL_POLICY=q5``, ``ATENEX_ANSWER_CONTRACT=v2``; the earlier ``ATENEX_LEGAL_*`` names are accepted).
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Protocol

from atenex_nova.domain.services.answer_verification import (
    SupportLabel,
    VerificationMode,
    VerificationPolicy,
    assess_answer,
    enforce,
)
from atenex_nova.domain.services.context_budget import ContextLimits, EvidenceBudgetPolicy
from atenex_nova.domain.services.evidence_packing import WindowSizedPacker
from atenex_nova.domain.services.evidence_ranking import (
    POOL_SIZE,
    RetrievalPolicy,
    clean_rewrite,
    first_stage,
    order_by_scores,
    post_process,
    rewrite_request,
)
from atenex_nova.domain.services.sentence_citation import (
    AnswerContract,
    EvidencePassage,
    build_prompt,
    build_response,
    build_response_v3,
    index_passages,
    own_knowledge_claim_indices,
    render_v1,
    render_v2,
)
from atenex_nova.domain.value_objects.evidence_profile import EvidenceProfile

__all__ = [
    "AnswerSettings", "AnswerWithEvidence", "ContextAwareGenerator", "CorpusScorer", "EvidenceAnswer",
    "EvidenceBudget", "EvidenceCorpus", "EvidencePacker", "EvidenceProfile", "PassageReranker", "TextGenerator",
    "contract_renderer", "window_sized_packer",
]


class CorpusScorer(Protocol):
    """Scores of one query for every corpus passage, in corpus order (BM25 or dense)."""

    def scores(self, query: str) -> Sequence[float]: ...


class PassageReranker(Protocol):
    def scores(self, question: str, passage_ids: Sequence[str]) -> Sequence[float]: ...


class TextGenerator(Protocol):
    """Raw text of any generation provider; ``json_output`` asks for a single JSON object."""

    def generate(self, prompt: str, *, json_output: bool) -> str: ...


class ContextAwareGenerator(TextGenerator, Protocol):
    """A generator that knows its context window (whole window and the output it keeps for the answer)."""

    def context_limits(self) -> ContextLimits: ...


class EvidencePacker(Protocol):
    def pack(self, question: str, ordered_passage_ids: Sequence[str]) -> Sequence[EvidencePassage]: ...


class EvidenceBudget(StrEnum):
    FIXED = "fixed"    # pilot: 3,000 tokens whatever the model
    WINDOW = "window"  # sized to the answering model's context window, evidence first


def _setting(env: Mapping[str, str], name: str, default: str) -> str:
    value = env.get(f"ATENEX_{name}") or env.get(f"ATENEX_LEGAL_{name}") or default
    return value.strip().lower()


@dataclass(frozen=True)
class AnswerSettings:
    retrieval_policy: RetrievalPolicy = RetrievalPolicy.H0
    answer_contract: AnswerContract = AnswerContract.V1
    pool_size: int = POOL_SIZE
    evidence_budget: EvidenceBudget = EvidenceBudget.FIXED
    max_evidence_tokens: int | None = None

    @classmethod
    def from_environment(cls, environ: Mapping[str, str] | None = None) -> AnswerSettings:
        env = os.environ if environ is None else environ
        cap = _setting(env, "MAX_EVIDENCE_TOKENS", "")
        return cls(retrieval_policy=RetrievalPolicy(_setting(env, "RETRIEVAL_POLICY", "h0")),
                   answer_contract=AnswerContract(_setting(env, "ANSWER_CONTRACT", "v1")),
                   evidence_budget=EvidenceBudget(_setting(env, "EVIDENCE_BUDGET", "fixed")),
                   max_evidence_tokens=int(cap) if cap else None)


def contract_renderer(contract: AnswerContract) -> Callable[[Sequence[EvidencePassage]], str]:
    """The evidence block exactly as the prompt of ``contract`` renders it (v2 adds sentence ids)."""
    if contract is AnswerContract.V1:
        return render_v1
    return lambda passages: render_v2(index_passages(passages))


def window_sized_packer(profile: EvidenceProfile, settings: AnswerSettings, passages: Mapping[str, EvidencePassage],
                        count_tokens: Callable[[str], int], limits: ContextLimits, *,
                        policy: EvidenceBudgetPolicy | None = None, candidate_limit: int = 100) -> WindowSizedPacker:
    """Packer whose budget is what ``limits`` leaves after the contract's prompt for the question and the answer."""
    contract = settings.answer_contract
    instruction = profile.instructions[contract]
    if policy is None:
        policy = EvidenceBudgetPolicy(max_evidence_tokens=settings.max_evidence_tokens)
    return WindowSizedPacker(
        passages, count_tokens, limits,
        prompt_without_evidence=lambda q: build_prompt(contract, q, [], instruction=instruction)[0],
        policy=policy, candidate_limit=candidate_limit, render=contract_renderer(contract))


@dataclass(frozen=True)
class EvidenceCorpus:
    passage_ids: tuple[str, ...]
    texts: Mapping[str, str]
    document_roles: Mapping[str, str]

    def __post_init__(self) -> None:
        if len(set(self.passage_ids)) != len(self.passage_ids):
            raise ValueError("duplicate passage id in corpus")
        missing = [p for p in self.passage_ids if p not in self.texts or p not in self.document_roles]
        if missing:
            raise ValueError(f"corpus passage without text or source role: {missing[0]}")


@dataclass(frozen=True)
class EvidenceAnswer:
    settings: AnswerSettings
    question: str
    retrieval_query: str | None
    ordered_passage_ids: tuple[str, ...]
    packed_passage_ids: tuple[str, ...]
    prompt: str
    raw_output: str
    response: dict[str, Any] | None
    citation_traces: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    # Verification (``VerificationPolicy.mode`` report/enforce): assessment of the model response and, under
    # enforce, the model response before the abstention/claim filter was applied (``response`` is what is shown).
    assessment: dict[str, Any] | None = None
    model_response: dict[str, Any] | None = None


class SupportJudge(Protocol):
    def judge_response(self, response: Mapping[str, Any] | None,
                       passages: Mapping[str, str]) -> Mapping[tuple[int, int], SupportLabel]: ...


@dataclass
class AnswerWithEvidence:
    profile: EvidenceProfile
    corpus: EvidenceCorpus
    lexical: CorpusScorer
    dense: CorpusScorer
    reranker: PassageReranker
    generator: TextGenerator
    packer: EvidencePacker
    settings: AnswerSettings = field(default_factory=AnswerSettings)
    rewriter: TextGenerator | None = None  # defaults to ``generator``
    # Citation verifier, numeric guard, discrepancy candidates and abstention policy (off by default).
    verification: VerificationPolicy = field(default_factory=VerificationPolicy)
    support_judge: SupportJudge | None = None  # consulted only when ``verification.use_semantic_support``

    def retrieve(self, question: str) -> tuple[list[str], str | None]:
        lists = [self.lexical.scores(question), self.dense.scores(question)]
        rewrite = None
        if self.settings.retrieval_policy is RetrievalPolicy.Q5:
            rewriter = self.rewriter or self.generator
            raw = rewriter.generate(rewrite_request(self.profile.rewrite_template, question), json_output=False)
            rewrite = clean_rewrite(raw, question)
            lists += [self.lexical.scores(rewrite), self.dense.scores(rewrite)]
        if any(len(s) != len(self.corpus.passage_ids) for s in lists):
            raise ValueError("scorer output does not cover the corpus")
        pool = [self.corpus.passage_ids[i] for i in first_stage(lists, pool_size=self.settings.pool_size)]
        reranked = order_by_scores(pool, self.reranker.scores(question, pool))
        ordered = post_process(self.settings.retrieval_policy, reranked, self.corpus.texts,
                               self.corpus.document_roles, self.profile.demoted_roles)
        return ordered, rewrite

    def answer(self, question: str, packed: Sequence[EvidencePassage]) -> tuple[str, str, dict[str, Any] | None,
                                                                              list[dict[str, Any]]]:
        """Prompt, raw output, response and citation traces for already packed evidence."""
        contract = self.settings.answer_contract
        prompt, index = build_prompt(contract, question, packed, instruction=self.profile.instructions[contract])
        raw = self.generator.generate(prompt, json_output=True)
        try:
            body: object = json.loads(raw)
        except ValueError:
            body = None
        if contract is AnswerContract.V3:
            response, traces = build_response_v3(body, index)
        elif contract is AnswerContract.V2:
            response, traces = build_response(body, index)
        else:
            response, traces = (body if isinstance(body, dict) else None), []
        return prompt, raw, response, traces

    def __call__(self, question: str) -> EvidenceAnswer:
        ordered, rewrite = self.retrieve(question)
        packed = list(self.packer.pack(question, ordered))
        prompt, raw, response, traces = self.answer(question, packed)
        assessment, shown, model_response = self.verify(response, packed)
        return EvidenceAnswer(self.settings, question, rewrite, tuple(ordered), tuple(p.id for p in packed),
                              prompt, raw, shown, tuple(traces), assessment, model_response)

    def verify(self, response: dict[str, Any] | None, packed: Sequence[EvidencePassage]
               ) -> tuple[dict[str, Any] | None, dict[str, Any] | None, dict[str, Any] | None]:
        """(assessment, response to show, model response if it was changed) under the verification policy."""
        policy = self.verification
        if policy.mode is VerificationMode.OFF:
            return None, response, None
        passages = {p.id: p.text for p in packed}
        judged = (self.support_judge.judge_response(response, passages)
                  if policy.use_semantic_support and self.support_judge is not None else None)
        own_knowledge = (own_knowledge_claim_indices(response)
                         if self.settings.answer_contract is AnswerContract.V3 else ())
        assessment = assess_answer(response, passages, policy, judged, own_knowledge_claims=own_knowledge)
        if policy.mode is VerificationMode.REPORT:
            return assessment.to_dict(), response, None
        return assessment.to_dict(), enforce(response, assessment, policy), response
