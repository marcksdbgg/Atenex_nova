"""Answer orchestration, verification and citation binding."""

import json
import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, TypedDict

from atenex_nova.application.article_evidence import (
    ArticleEvidence,
    ArticleEvidenceProvider,
    DraftArticleEvidence,
)
from atenex_nova.application.orchestrators.retrieval_orchestrator import SearchResult
from atenex_nova.application.policies.answer_planning_policy import AnswerPlanningPolicy
from atenex_nova.application.policies.context_packing_policy import generation_passage
from atenex_nova.application.policies.evidence_profiles import get_profile
from atenex_nova.application.policies.query_routing_policy import QueryRoutingPolicy
from atenex_nova.domain.entities.answer import Answer
from atenex_nova.domain.entities.citation import Citation
from atenex_nova.domain.entities.evidence_item import EvidenceItem
from atenex_nova.domain.services.answer_verification import (
    AnswerAssessment,
    VerificationMode,
    VerificationPolicy,
    assess_answer,
    enforce,
)
from atenex_nova.domain.services.sentence_citation import (
    BASIS_OWN_KNOWLEDGE,
    RESPONSE_SCHEMAS,
    AnswerContract,
    EvidencePassage,
    OfficialText,
    build_prompt,
    build_response,
    build_response_v3,
    claim_basis,
    own_knowledge_claim_indices,
)
from atenex_nova.domain.value_objects.identifiers import AnswerVerdict, new_id
from atenex_nova.infrastructure.llm.gateway_factory import build_llm_gateway
from atenex_nova.infrastructure.llm.llm_gateway import (
    LLMGateway,
    LLMGenerationResult,
    supports_effort,
    supports_json_schema,
    supports_max_output_tokens,
)
from atenex_nova.infrastructure.llm.model_limits import settings_context_limits
from atenex_nova.infrastructure.llm.token_counters import token_counter_from_settings
from atenex_nova.shared.config.settings import get_settings
from atenex_nova.shared.exceptions.base import ServiceUnavailableError, StrictModeViolationError
from atenex_nova.shared.logging.logger import get_logger

logger = get_logger(__name__)

ANSWER_V2_PROMPT_VERSION = "answer-v2-sentence-ids"
ANSWER_V3_PROMPT_VERSION = "answer-v3-sentence-ids"
OWN_KNOWLEDGE_MARKER = "[conocimiento propio]"  # shown after each claim the model declared as its own knowledge
# Verification reasons (domain/services/answer_verification.py) -> issue codes shown by the UI.
V2_REASON_ISSUES = {
    "no_anchored_claims": "unanchored_claims",
    "anchored_claim_ratio_below_minimum": "unanchored_claims",
    "unanchored_claims": "unanchored_claims",
    "declared_insufficiency_without_anchored_claims": "insufficiency_declared",
    "insufficiency_declared": "insufficiency_declared",
    "strong_numeric_warning": "strong_numeric_mismatch",
    "numeric_discrepancy_candidate": "source_discrepancy",
    "semantically_unsupported_claims": "semantically_unsupported_claims",
    "unparsed_response": "unparsed_response",
}

TOKEN_RE = re.compile(r"[\w\-]+", re.UNICODE)
CITATION_MARKER_RE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
CLAIM_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=(?:[A-ZÁÉÍÓÚÑ¿¡]|\d))")
SUPPORT_STOPWORDS = {
    "a",
    "al",
    "an",
    "and",
    "are",
    "as",
    "con",
    "como",
    "de",
    "del",
    "el",
    "en",
    "es",
    "esta",
    "este",
    "for",
    "from",
    "in",
    "is",
    "la",
    "las",
    "lo",
    "los",
    "of",
    "on",
    "or",
    "para",
    "por",
    "que",
    "se",
    "sin",
    "su",
    "sus",
    "the",
    "to",
    "un",
    "una",
    "with",
    "y",
}


class ClaimSupportRecord(TypedDict):
    claim: int
    text: str
    referenced_evidence_indices: list[int]
    valid_evidence_indices: list[int]
    citable_evidence_indices: list[int]
    support_by_evidence: dict[str, float]
    support_score: float
    supported: bool


class ClaimSupportAudit(TypedDict):
    claim_count: int
    cited_claims: int
    supported_claims: int
    citation_coverage: float
    support_coverage: float
    mean_lexical_support: float
    claims: list[ClaimSupportRecord]


PROMPT_FILES = {
    "direct_answer": "DIRECT_ANSWER_PROMPT.md",
    "hierarchical_synthesis": "HIERARCHICAL_MAP_PROMPT.md",
    "hierarchical_reduce": "HIERARCHICAL_REDUCE_PROMPT.md",
    "global_synthesis": "GLOBAL_SYNTHESIS_PROMPT.md",
    "argument_synthesis": "ARGUMENT_SYNTHESIS_PROMPT.md",
    "visual_grounded_synthesis": "VISUAL_GROUNDED_PROMPT.md",
    "verification": "VERIFICATION_PROMPT.md",
}


@dataclass(slots=True)
class VerificationResult:
    verdict: AnswerVerdict
    grounding_score: float
    issues: list[str]


@dataclass(slots=True)
class AnswerBundle:
    query_id: str
    collection_id: str
    query_text: str
    normalized_query: str
    query_language: str
    query_intent: str
    route_mode: str
    route_reason: str
    plan_type: str
    answer: Answer
    citations: list[Citation]
    evidence_items: list[EvidenceItem]
    prompt: str
    draft_text: str
    verification: VerificationResult


@dataclass(frozen=True, slots=True)
class ClaimBasisSummary:
    """Contract v3: what the shown claims rest on (own-knowledge claims need neither citation nor anchor)."""

    passage_claims: int
    anchored_passage_claims: int
    own_knowledge_claims: int


@dataclass(slots=True)
class StagedGeneration:
    """Final generation plus bounded metadata for a real map/reduce run."""

    result: LLMGenerationResult
    prompt: str
    stages: list[dict[str, object]]
    # Sentence-id contract only: citations rebuilt from the resolved sentence traces, and the verification
    # assessment when ``answer_verification`` is report/enforce.
    citations: list[Citation] | None = None
    assessment: AnswerAssessment | None = None
    verification_mode: VerificationMode = VerificationMode.OFF
    # Contract v3 only.
    claim_basis: ClaimBasisSummary | None = None
    # Tokens of calls made before the answer (the closed-book draft of the article evidence).
    extra_prompt_tokens: int = 0
    extra_completion_tokens: int = 0


class AnswerOrchestrator:
    """Create grounded answers from an evidence pack."""

    def __init__(self, generator: LLMGateway | None = None,
                 article_evidence: ArticleEvidenceProvider | None = None) -> None:
        settings = get_settings()
        self._settings = settings
        self._planner = AnswerPlanningPolicy()
        self._generator = generator or self._build_generator(settings.llm_backend)
        # Contract v3 only: official article texts found from a closed-book draft (``None`` = not used).
        self._article_evidence = article_evidence or self._build_article_evidence()

    async def compose(
        self,
        search_result: SearchResult,
        generation_profile: str = "standard",
        chat_history: list[Any] | None = None,
    ) -> AnswerBundle:
        plan_type = self._planner.choose_plan(search_result.evidence_pack)
        logger.info(
            f"Composing answer for query: '{search_result.query.text}' | "
            f"Routed Mode: {search_result.evidence_pack.route_mode} | "
            f"Plan Type: {plan_type} | Evidence Pack size: {len(search_result.evidence_pack.items)} hits"
        )

        sentence_trace: dict[str, object] | None = None
        # Sentence-id contract: one call for every plan when the window sizes the evidence (the whole pack fits one
        # prompt); with route budgets, staged map/reduce plans keep the marker prompts.
        contract = self._sentence_contract()
        use_sentence_ids = contract is not None and (
            self._window_mode() or not self._uses_staged_synthesis(plan_type, search_result.evidence_pack.items)
        )
        if use_sentence_ids and contract is not None:
            staged_generation, sentence_trace, chat_history = await self._generate_with_sentence_ids(
                search_result, plan_type, chat_history, contract=contract
            )
        else:
            # Chat history is charged against the prompt limit: 8000 tokens per route, or the answering model's
            # window minus its reserved output in window mode (evidence keeps priority; old turns go first).
            max_prompt_tokens = self._max_prompt_tokens()
            while chat_history and self._prompt_tokens(
                self._build_prompt(search_result, plan_type, generation_profile, chat_history)
            ) > max_prompt_tokens:
                chat_history = chat_history[1:]
            prompt = self._build_prompt(search_result, plan_type, generation_profile, chat_history)
            staged_generation = await self._generate_for_plan(
                search_result=search_result,
                plan_type=plan_type,
                generation_profile=generation_profile,
                chat_history=chat_history,
                fallback_prompt=prompt,
            )
        prompt = staged_generation.prompt
        gen_res = staged_generation.result
        draft_text = gen_res.text
        input_token_count = int(gen_res.prompt_tokens or 0) + staged_generation.extra_prompt_tokens
        output_token_count = int(gen_res.completion_tokens or 0) + staged_generation.extra_completion_tokens
        if staged_generation.citations is not None:  # sentence-id contract: literal quotes, not [n] markers
            citations = staged_generation.citations
        else:
            citations = self._bind_citations(search_result.evidence_pack.items, draft_text)
        answer_text = self._finalize_text(
            draft_text,
            citations,
            search_result.evidence_pack.route_mode,
            plan_type,
            search_result.query.language,
        )
        abstained = False
        if staged_generation.assessment is not None:
            verification = self._verification_from_assessment(staged_generation.assessment)
            abstained = (staged_generation.assessment.decision == "abstain"
                         and staged_generation.verification_mode is VerificationMode.ENFORCE)
        else:  # the LLM verification prompt reasons over [n] markers: marker contract only
            verification = await self._verify(search_result, answer_text, plan_type, citations,
                                              use_llm=not use_sentence_ids)
        attempts = 1

        # The repair prompt asks for marker prose; the sentence-id contract is not mixed with it.
        if not use_sentence_ids and self._should_retry_generation(verification, citations):
            repair_prompt = self._build_repair_prompt(
                prompt,
                verification.issues,
                search_result.query.language,
            )
            try:
                repaired_gen = await self._generate(repair_prompt, plan_type)
                repaired_draft = repaired_gen.text
                repaired_citations = self._bind_citations(search_result.evidence_pack.items, repaired_draft)
                repaired_answer = self._finalize_text(
                    repaired_draft,
                    repaired_citations,
                    search_result.evidence_pack.route_mode,
                    plan_type,
                    search_result.query.language,
                )
                repaired_verification = await self._verify(
                    search_result,
                    repaired_answer,
                    plan_type,
                    repaired_citations,
                )
                attempts = 2
                input_token_count += int(repaired_gen.prompt_tokens or 0)
                output_token_count += int(repaired_gen.completion_tokens or 0)
                repair_selected = self._is_better_attempt(
                    verification,
                    citations,
                    repaired_verification,
                    repaired_citations,
                )
                staged_generation.stages.append(
                    {
                        "stage": "verification_repair",
                        "selected": repair_selected,
                        "prompt_tokens": int(repaired_gen.prompt_tokens or 0),
                        "completion_tokens": int(repaired_gen.completion_tokens or 0),
                    }
                )
                if repair_selected:
                    prompt = repair_prompt
                    draft_text = repaired_draft
                    citations = repaired_citations
                    answer_text = repaired_answer
                    verification = repaired_verification
                    verification.issues = sorted(
                        set([*verification.issues, "regenerated_after_failed_verification"]),
                    )
            except ServiceUnavailableError:
                pass

        if "wrong_output_language" in verification.issues and search_result.query.language.startswith("es"):
            answer_text = (
                "No pude producir una respuesta en español suficientemente fundamentada "
                "con la evidencia recuperada. Reformula la pregunta o revisa los fragmentos disponibles."
            )
            citations = []
            verification = VerificationResult(
                verdict=AnswerVerdict.UNVERIFIED,
                grounding_score=0.0,
                issues=sorted(set([*verification.issues, "spanish_fallback_after_language_failure"])),
            )

        logger.info(
            f"Answer composition finished (attempts={attempts}) | Verdict: {verification.verdict} | "
            f"Grounding Score: {verification.grounding_score:.3f} | Citations: {len(citations)} | Issues: {verification.issues}"
        )

        self._enforce_strict_answer(answer_text, citations, verification, search_result.query.route_mode,
                                    abstained=abstained, claim_basis=staged_generation.claim_basis)

        serialized_history = []
        if chat_history:
            for msg in chat_history:
                if isinstance(msg, dict):
                    serialized_history.append(msg)
                else:
                    serialized_history.append({
                        "role": getattr(msg, "role", "user"),
                        "content": getattr(msg, "content", "")
                    })

        answer = Answer(
            id=new_id(),
            query_id=search_result.query.id,
            plan_type=plan_type,
            text=answer_text,
            grounding_score=verification.grounding_score,
            verdict=verification.verdict.value,
            prompt_version=("v2" if not use_sentence_ids else ANSWER_V3_PROMPT_VERSION
                            if contract is AnswerContract.V3 else ANSWER_V2_PROMPT_VERSION),
            draft_text=draft_text,
            verification_issues=verification.issues,
            evidence_trace={
                "route_reason": search_result.route_reason,
                "evidence_groups": search_result.evidence_pack.evidence_groups,
                "excluded_evidence_count": search_result.evidence_pack.excluded_count,
                "selected_count": search_result.evidence_pack.selected_count,
                "evidence_budget": self._evidence_budget_trace(search_result),
                "selected_evidence": [
                    self._serialize_evidence_item(item) for item in search_result.evidence_pack.items
                ],
                "generation_attempts": attempts,
                "synthesis_stages": staged_generation.stages,
                "citation_audit": self._build_citation_audit(
                    search_result.evidence_pack.items,
                    answer_text,
                    citations,
                ),
                "claim_audit": self._build_claim_support_audit(
                    search_result.evidence_pack.items,
                    answer_text,
                ),
                "prompt_trace": self._build_prompt_trace(
                    search_result=search_result,
                    plan_type=plan_type,
                    generation_profile=generation_profile,
                    prompt=prompt,
                ),
                **({"sentence_citations": sentence_trace} if sentence_trace is not None else {}),
            },
            full_prompt=prompt if self._settings.store_prompts else None,
            input_token_count=input_token_count,
            output_token_count=output_token_count,
            chat_history_used=bool(chat_history),
            chat_history_json=json.dumps(serialized_history) if chat_history else None,
        )
        return AnswerBundle(
            query_id=search_result.query.id,
            collection_id=search_result.query.collection_id,
            query_text=search_result.query.text,
            normalized_query=search_result.query.normalized_text,
            query_language=search_result.query.language,
            query_intent=search_result.query.intent,
            route_mode=search_result.query.route_mode,
            route_reason=search_result.route_reason,
            plan_type=plan_type,
            answer=answer,
            citations=citations,
            evidence_items=search_result.evidence_pack.items,
            prompt=prompt,
            draft_text=draft_text,
            verification=verification,
        )

    @staticmethod
    def _evidence_budget_trace(search_result: SearchResult) -> dict[str, object]:
        pack = search_result.evidence_pack
        return {"packing": pack.packing, "token_budget": pack.token_budget, "estimated_tokens": pack.estimated_tokens,
                "budget_utilization": pack.budget_utilization, "token_counter": pack.token_counter or "words",
                "selected_count": pack.selected_count, "excluded_count": pack.excluded_count}

    def _window_mode(self) -> bool:
        return self._settings.evidence_budget_mode == "window"

    def _max_prompt_tokens(self) -> int:
        if not self._window_mode():
            return 8000
        limits = settings_context_limits(self._settings)
        return limits.context_tokens - limits.reserved_output_tokens

    def _prompt_tokens(self, prompt: str) -> int:
        if not self._window_mode():
            return len(prompt) // 4
        return token_counter_from_settings(self._settings)[1](prompt)

    @staticmethod
    def _should_retry_generation(verification: VerificationResult, citations: list[Citation]) -> bool:
        if verification.verdict in {AnswerVerdict.UNVERIFIED, AnswerVerdict.CONFLICTING}:
            return True
        if verification.grounding_score < 0.55:
            return True
        return not citations

    @staticmethod
    def _is_better_attempt(
        previous: VerificationResult,
        previous_citations: list[Citation],
        current: VerificationResult,
        current_citations: list[Citation],
    ) -> bool:
        verdict_rank = {
            AnswerVerdict.UNVERIFIED: 0,
            AnswerVerdict.CONFLICTING: 1,
            AnswerVerdict.PARTIALLY_VERIFIED: 2,
            AnswerVerdict.VERIFIED: 3,
        }
        previous_tuple = (
            verdict_rank[previous.verdict],
            previous.grounding_score,
            len(previous_citations),
            -len(previous.issues),
        )
        current_tuple = (
            verdict_rank[current.verdict],
            current.grounding_score,
            len(current_citations),
            -len(current.issues),
        )
        return current_tuple > previous_tuple

    @staticmethod
    def _build_repair_prompt(prompt: str, issues: list[str], query_language: str) -> str:
        issue_text = ", ".join(issues) if issues else "low grounding"
        if query_language.startswith("es"):
            return (
                f"{prompt}\n\n"
                "### Corrección posterior a la verificación\n"
                f"El borrador anterior tuvo estos problemas: {issue_text}.\n"
                "Reescribe la respuesta exclusivamente en español y usa solo afirmaciones sostenidas "
                "por la evidencia. Coloca cada cita [1], [2] junto a la afirmación que respalda.\n"
                "No cites resúmenes sin documento ni relaciones del grafo como si fueran citas textuales. "
                "Si la evidencia no basta, dilo de forma explícita y breve.\n"
            )
        return (
            f"{prompt}\n\n"
            "### Verification Repair\n"
            f"The previous draft had these problems: {issue_text}.\n"
            "Regenerate the answer with only grounded claims, explicit inline citations like [1], [2], and clear uncertainty if evidence is insufficient.\n"
            "Do not add claims without support in the evidence block.\n"
        )

    def _uses_staged_synthesis(self, plan_type: str, items: list[EvidenceItem]) -> bool:
        staged_plans = {"hierarchical_synthesis", "global_synthesis", "argument_synthesis"}
        return plan_type in staged_plans and len(self._build_synthesis_groups(items)) >= 2

    def _sentence_contract(self) -> AnswerContract | None:
        """The sentence-id contract selected by ``answer_citation_contract`` (``None`` for the marker contract)."""
        version = self._settings.sentence_id_contract_version
        return None if version is None else AnswerContract(version)

    def _build_article_evidence(self) -> ArticleEvidenceProvider | None:
        """The «draft -> articles» use case when contract v3 is selected and the evidence profile supports it
        (a norm catalogue and a draft template: ``legal-pe``); ``structural_article_evidence=off`` disables it."""
        settings = self._settings
        if settings.sentence_id_contract_version != "v3" or settings.structural_article_evidence == "off":
            return None
        profile = get_profile(settings.evidence_profile)
        if profile.norm_catalog is None or profile.draft_template is None:
            return None
        from atenex_nova.infrastructure.indexes.sqlite_structural_index import SqliteStructuralIndex

        return DraftArticleEvidence(
            self._generator, SqliteStructuralIndex(settings.structural_index_path), profile.norm_catalog,
            profile.draft_template, draft_effort=settings.llm_draft_effort,
            max_output_tokens=int(settings.llm_max_output_tokens), limit=int(settings.structural_article_limit),
            max_chars=int(settings.structural_article_max_chars), keep_draft=bool(settings.store_prompts))

    async def _collect_article_evidence(self, search_result: SearchResult) -> ArticleEvidence | None:
        """Official article texts for a v3 answer; a failure leaves the answer with its ranked passages only."""
        if self._article_evidence is None:
            return None
        try:
            return await self._article_evidence.collect(search_result.query.text, search_result.query.collection_id)
        except Exception as exc:  # optional evidence: never the reason an answer fails
            logger.warning(f"Article evidence unavailable: {type(exc).__name__}")
            return ArticleEvidence(trace={"status": "failed", "error": type(exc).__name__})

    async def _generate_with_sentence_ids(
        self, search_result: SearchResult, plan_type: str, chat_history: list[Any] | None = None,
        *, contract: AnswerContract = AnswerContract.V2,
    ) -> tuple[StagedGeneration, dict[str, object], list[Any] | None]:
        """Sentence-id contract (answer-v2): numbered sentences in, literal quotes rebuilt by Atenex.

        Passages are the packed evidence units: whole texts in window mode (the pack was sized on exactly this block),
        display excerpts with route budgets; each is headed by its document title. Earlier chat turns are shown so a
        follow-up can be interpreted, oldest dropped first while the prompt exceeds the limit. Providers that support
        it constrain the output to ``RESPONSE_SCHEMAS[V2]``.

        The structured response is rendered back into marker prose (claim text + ``[n]`` of each evidence item whose
        sentences it cites) so binding, verification and audits run unchanged; the literal quotes and traces are kept
        in the evidence trace. Nothing is repaired: unknown sentence ids produce no marker. Returns the generation,
        the trace and the chat history actually shown.

        Contract v3 (``contract=AnswerContract.V3``) changes four things. The prompt shows the evidence first and
        the question last, and may carry official article texts (``[aN]``) found by the «draft -> articles» use
        case, ahead of the ranked passages (``[pN]``); they were not part of the retrieval budget, so the lowest
        ranked passages are dropped while the prompt exceeds the limit (articles last). Each claim declares its
        basis: ``own_knowledge`` claims carry no citation and are shown with ``[conocimiento propio]``. The
        structural assessment always runs (at least as ``report``), because the verdict and the strict-mode gate
        need to know which claims rest on passages. Article quotes are kept in the trace; they are not ``Citation``
        rows, which need a product document.
        """
        settings = self._settings
        v3 = contract is AnswerContract.V3
        profile = get_profile(settings.evidence_profile, tuple(settings.retrieval_demoted_source_roles))
        items = search_result.evidence_pack.items
        full_text = self._window_mode()
        passages = [generation_passage(item, str(number), full_text=full_text)
                    for number, item in enumerate(items, start=1)]
        article_evidence = await self._collect_article_evidence(search_result) if v3 else None
        official: list[OfficialText] = list(article_evidence.texts) if article_evidence else []
        instruction = profile.instructions[contract]
        history = self._history_turns(chat_history)
        shown_passages = list(passages)

        def render() -> tuple[str, list[Any]]:
            return build_prompt(contract, search_result.query.text, shown_passages, instruction=instruction,
                                history=history, official_texts=official)

        prompt, index = render()
        max_prompt_tokens = self._max_prompt_tokens()
        while history and self._prompt_tokens(prompt) > max_prompt_tokens:
            history = history[1:]
            chat_history = chat_history[1:] if chat_history else chat_history
            prompt, index = render()
        while v3 and (shown_passages or official) and self._prompt_tokens(prompt) > max_prompt_tokens:
            (shown_passages or official).pop()  # lowest-ranked passage first; article texts only when none is left
            prompt, index = render()
        max_tokens = int(settings.evidence_answer_reserve_tokens) if full_text else 1536
        schema = RESPONSE_SCHEMAS[contract] if supports_json_schema(self._generator) else None
        result = await self._generate_with_limits(prompt, max_tokens=max_tokens, temperature=0.15,
                                                  json_schema=schema)
        body = self._parse_json_object(result.text)
        response, traces = build_response_v3(body, index) if v3 else build_response(body, index)
        verification_trace: dict[str, object] | None = None
        shown, shown_traces = response, traces
        policy = VerificationPolicy(mode=VerificationMode(settings.answer_verification),
                                    min_anchored_claim_ratio=settings.answer_verification_min_anchored_ratio,
                                    abstain_on_strong_numeric=settings.answer_verification_abstain_on_strong_numeric)
        if v3 and policy.mode is VerificationMode.OFF:
            policy = replace(policy, mode=VerificationMode.REPORT)
        assessment: AnswerAssessment | None = None
        if policy.mode is not VerificationMode.OFF:
            supplied = {p.passage.id: p.passage.text for p in index} if v3 else {p.id: p.text for p in passages}
            assessment = assess_answer(response, supplied, policy,
                                       own_knowledge_claims=own_knowledge_claim_indices(response) if v3 else ())
            verification_trace = assessment.to_dict()
            if policy.mode is VerificationMode.ENFORCE:
                shown = enforce(response, assessment, policy)
                shown_traces = self._kept_claim_traces(traces, assessment.unanchored_claim_indices,
                                                       assessment.decision == "abstain")
        draft = result.text if shown is None else self._render_sentence_draft(shown, shown_traces,
                                                                               label_own_knowledge=v3)
        trace: dict[str, object] = {"contract": "sentence_ids_v3" if v3 else "sentence_ids",
                                    "profile": profile.name, "response": response,
                                    "traces": traces, "parsed": response is not None,
                                    "passage_text": "full" if full_text else "excerpt",
                                    "structured_output": schema is not None, "history_turns": len(history)}
        generation = self._generation_trace(result)
        if generation:
            trace["generation"] = generation
        if verification_trace is not None:
            trace["verification"] = verification_trace
            trace["verification_mode"] = policy.mode.value
            if shown is not response:
                trace["shown_response"] = shown
        claim_summary: ClaimBasisSummary | None = None
        if v3:
            claim_summary = self._claim_basis_summary(shown, assessment, policy.mode)
            trace["own_knowledge_claims"] = self._own_knowledge_claims(shown)
            trace["official_texts"] = len(official)
            trace["passages_dropped_for_window"] = len(passages) - len(shown_passages)
            if article_evidence is not None:
                trace["article_evidence"] = article_evidence.trace
        rendered = LLMGenerationResult(text=draft, prompt_tokens=result.prompt_tokens,
                                       completion_tokens=result.completion_tokens,
                                       thinking_tokens=getattr(result, "thinking_tokens", None))
        stage: dict[str, object] = {"stage": "sentence_ids", "plan": plan_type, "parsed": response is not None,
                                    **generation}
        citations = self._sentence_citations(items, passages, response, traces, assessment, policy.mode, full_text)
        staged = StagedGeneration(result=rendered, prompt=prompt, stages=[stage], citations=citations,
                                  assessment=assessment, verification_mode=policy.mode, claim_basis=claim_summary,
                                  extra_prompt_tokens=article_evidence.prompt_tokens if article_evidence else 0,
                                  extra_completion_tokens=(article_evidence.completion_tokens
                                                           if article_evidence else 0))
        return staged, trace, chat_history

    def _generation_trace(self, result: LLMGenerationResult) -> dict[str, object]:
        """Reasoning controls sent with the answer call and the thinking tokens the provider reported, if any."""
        generation: dict[str, object] = {}
        if supports_effort(self._generator):
            generation["effort"] = self._settings.llm_effort
        if supports_max_output_tokens(self._generator):
            generation["max_output_tokens"] = int(self._settings.llm_max_output_tokens)
        thinking = getattr(result, "thinking_tokens", None)
        if thinking is not None:
            generation["thinking_tokens"] = int(thinking)
        return generation

    @staticmethod
    def _own_knowledge_claims(shown: dict[str, Any] | None) -> list[dict[str, object]]:
        """Shown claims the model declared as its own knowledge (index in the shown response, and text)."""
        claims = shown.get("claims") if isinstance(shown, dict) else None
        return [{"index": index, "text": claim.get("text")}
                for index, claim in enumerate(claims if isinstance(claims, list) else [])
                if isinstance(claim, dict) and claim_basis(claim) == BASIS_OWN_KNOWLEDGE]

    @staticmethod
    def _claim_basis_summary(shown: dict[str, Any] | None, assessment: AnswerAssessment | None,
                             mode: VerificationMode) -> ClaimBasisSummary:
        claims = shown.get("claims") if isinstance(shown, dict) else None
        listed = claims if isinstance(claims, list) else []
        own = sum(1 for claim in listed if claim_basis(claim) == BASIS_OWN_KNOWLEDGE)
        passage = len(listed) - own
        anchored = assessment.anchored_claims if assessment is not None else 0
        if mode is VerificationMode.ENFORCE:
            anchored = min(anchored, passage)  # the shown response keeps only anchored passage claims
        return ClaimBasisSummary(passage_claims=passage, anchored_passage_claims=anchored, own_knowledge_claims=own)

    def _sentence_citations(
        self,
        items: list[EvidenceItem],
        passages: list[EvidencePassage],
        response: dict[str, Any] | None,
        traces: list[dict[str, Any]],
        assessment: AnswerAssessment | None,
        mode: VerificationMode,
        full_text: bool,
    ) -> list[Citation]:
        """One citation per resolved sentence run of each shown claim, with the literal quote Atenex copied.

        ``char_start``/``char_end`` are offsets of the quote in the evidence unit's text: direct when the passage was
        the whole text (window mode), otherwise located in the source text like marker citations. Under ``enforce``
        an abstention has no citations and removed claims lose theirs (claim indices follow the shown response).
        """
        if response is None:
            return []
        dropped: set[int] = set()
        if assessment is not None and mode is VerificationMode.ENFORCE:
            if assessment.decision == "abstain":
                return []
            dropped = set(assessment.unanchored_claim_indices)
        anchors = {(c.claim_index, c.citation_index): c.anchor for c in assessment.citations} if assessment else {}
        citations: list[Citation] = []
        for trace in traces:
            if not trace.get("resolved") or "claim_index" not in trace or "start" not in trace:
                continue
            claim_index = int(trace["claim_index"])
            owner = str(trace.get("owner_passage_id", ""))
            if claim_index in dropped or not owner.isdigit() or not 1 <= int(owner) <= len(items):
                continue
            item, passage = items[int(owner) - 1], passages[int(owner) - 1]
            if not item.document_id or not item.citation_candidate or item.source_type == "graph_edge":
                continue
            start, end = int(trace["start"]), int(trace["end"])
            raw = passage.text[start:end]
            quote = raw.strip()
            quote_start = start + len(raw) - len(raw.lstrip())
            source_text = item.metadata.get("source_text")
            char_start: int | None
            char_end: int | None
            if (full_text and isinstance(source_text, str)
                    and source_text[quote_start:quote_start + len(quote)] == quote):
                char_start, char_end = quote_start, quote_start + len(quote)
            else:
                char_start, char_end = self._locate_source_span(str(source_text or item.snippet), quote)
            anchor = anchors.get((claim_index, int(trace.get("output_citation_index", -1))))
            citation = Citation(
                id=new_id(),
                answer_id="",
                document_id=item.document_id,
                page_number=item.page_number,
                node_id=self._extract_node_id(item),
                char_start=char_start,
                char_end=char_end,
                snippet=quote,
                bbox=self._extract_bbox(item),
                heading_path=self._extract_heading_path(item),
                page_asset_path=self._extract_page_asset_path(item),
                quote=quote,
                claim_index=claim_index - sum(1 for index in dropped if index < claim_index),
                sentence_ids=[str(sid) for sid in trace.get("sentence_ids") or []],
                anchor=anchor or ("exact" if quote and quote in passage.text else "absent"),
                source_id=item.source_id,
            )
            if self._citation_is_resolved(citation):
                citations.append(citation)
        return citations

    @staticmethod
    def _verification_from_assessment(assessment: AnswerAssessment) -> VerificationResult:
        """Verdict and issues shown by the UI from the sentence-id verification decision (structural, not semantic):
        answer -> verified (every claim anchored) or partially_verified; qualified -> partially_verified;
        abstain -> unverified with ``insufficient_evidence``. Grounding score = share of anchored claims.

        Contract v3: the score counts only the claims that rest on passages; own-knowledge claims add the issue
        ``own_knowledge_claims`` (never a full ``verified``), and an answer made only of them is ``unverified``
        with ``own_knowledge_only``: it is shown, but nothing in it was checked against the corpus."""
        issues = {V2_REASON_ISSUES.get(reason, reason) for reason in assessment.reasons}
        ratio = float(assessment.anchored_claim_ratio or 0.0)
        if assessment.decision == "abstain":
            verdict = AnswerVerdict.UNVERIFIED
            issues.add("insufficient_evidence")
        elif assessment.own_knowledge_claim_indices and assessment.anchored_claims == 0:
            verdict = AnswerVerdict.UNVERIFIED
        elif assessment.decision == "qualified" or ratio < 1.0:
            verdict = AnswerVerdict.PARTIALLY_VERIFIED
        else:
            verdict = AnswerVerdict.VERIFIED
        return VerificationResult(verdict=verdict, grounding_score=round(ratio, 3), issues=sorted(issues))

    @staticmethod
    def _history_turns(chat_history: list[Any] | None) -> list[tuple[str, str]]:
        turns: list[tuple[str, str]] = []
        for message in chat_history or []:
            if isinstance(message, dict):
                role, content = str(message.get("role", "user")), str(message.get("content", ""))
            else:
                role, content = str(getattr(message, "role", "user")), str(getattr(message, "content", ""))
            turns.append((role, content))
        return turns

    @staticmethod
    def _kept_claim_traces(traces: list[dict[str, Any]], dropped: tuple[int, ...],
                           abstained: bool) -> list[dict[str, Any]]:
        """Citation traces renumbered to the claims kept by the verification policy (none after abstention)."""
        if abstained:
            return []
        removed = set(dropped)
        renumber: dict[int, int] = {}
        for old in sorted({int(t["claim_index"]) for t in traces if "claim_index" in t}):
            if old not in removed:
                renumber[old] = old - sum(1 for d in removed if d < old)
        return [{**t, "claim_index": renumber[int(t["claim_index"])]} for t in traces
                if "claim_index" in t and int(t["claim_index"]) in renumber]

    @staticmethod
    def _parse_json_object(text: str) -> object:
        candidate = text.strip()
        if candidate.startswith("```"):
            candidate = candidate.split("\n", 1)[1] if "\n" in candidate else ""
            candidate = candidate.rsplit("```", 1)[0].strip()
        try:
            return json.loads(candidate)
        except ValueError:
            return None

    @staticmethod
    def _render_sentence_draft(response: dict[str, Any], traces: list[dict[str, Any]], *,
                               label_own_knowledge: bool = False) -> str:
        """Answer, then one line per claim with the ``[n]`` of each cited evidence item, then the insufficiency.

        Contract v3 (``label_own_knowledge``): a claim that cites an official article text also shows its ``[aN]``,
        and a claim declared as own knowledge ends with ``[conocimiento propio]`` instead of markers.
        """
        lines: list[str] = []
        answer = response.get("answer")
        if isinstance(answer, str) and answer.strip():
            lines.append(answer.strip())
        claims = response.get("claims")
        for claim_index, claim in enumerate(claims if isinstance(claims, list) else []):
            text = claim.get("text") if isinstance(claim, dict) else None
            if not isinstance(text, str) or not text.strip():
                continue
            cited = {str(t.get("owner_passage_id", "")) for t in traces
                     if t.get("claim_index") == claim_index and t.get("resolved")}
            owners = sorted(int(owner) for owner in cited if owner.isdigit())
            markers = "".join(f"[{n}]" for n in owners)
            if label_own_knowledge:
                if claim_basis(claim) == BASIS_OWN_KNOWLEDGE:
                    markers = OWN_KNOWLEDGE_MARKER
                else:  # official article texts ([aN]) first, in numeric order, then the ranked evidence items
                    articles = sorted((owner for owner in cited if owner[:1] == "a" and owner[1:].isdigit()),
                                      key=lambda owner: int(owner[1:]))
                    markers = "".join(f"[{alias}]" for alias in articles) + markers
            lines.append(text.strip() + ("" if not markers else " " + markers))
        insufficiency = response.get("insufficiency")
        if isinstance(insufficiency, str) and insufficiency.strip():
            lines.append(insufficiency.strip())
        return "\n".join(lines)

    async def _generate_for_plan(
        self,
        search_result: SearchResult,
        plan_type: str,
        generation_profile: str,
        chat_history: list[Any] | None,
        fallback_prompt: str,
    ) -> StagedGeneration:
        staged_plans = {
            "hierarchical_synthesis",
            "global_synthesis",
            "argument_synthesis",
        }
        groups = self._build_synthesis_groups(search_result.evidence_pack.items)
        if plan_type not in staged_plans or len(groups) < 2:
            result = await self._generate(fallback_prompt, plan_type)
            return StagedGeneration(result=result, prompt=fallback_prompt, stages=[])

        map_outputs: list[tuple[str, str]] = []
        stages: list[dict[str, object]] = []
        prompt_tokens = 0
        completion_tokens = 0
        preview_limit = max(0, int(self._settings.synthesis_trace_preview_chars))

        for group_number, (label, indexed_items) in enumerate(groups, start=1):
            map_prompt = self._build_map_prompt(
                search_result=search_result,
                plan_type=plan_type,
                generation_profile=generation_profile,
                group_label=label,
                indexed_items=indexed_items,
            )
            map_result = await self._generate_with_limits(
                map_prompt,
                max_tokens=max(128, int(self._settings.synthesis_map_max_tokens)),
                temperature=0.1,
            )
            memo = map_result.text.strip()
            map_outputs.append((label, memo))
            prompt_tokens += int(map_result.prompt_tokens or 0)
            completion_tokens += int(map_result.completion_tokens or 0)
            stages.append(
                {
                    "stage": "map",
                    "group": group_number,
                    "label": label,
                    "evidence_indices": [index for index, _item in indexed_items],
                    "document_ids": sorted(
                        {
                            item.document_id
                            for _index, item in indexed_items
                            if item.document_id is not None
                        }
                    ),
                    "prompt_tokens": int(map_result.prompt_tokens or 0),
                    "completion_tokens": int(map_result.completion_tokens or 0),
                    "memo_preview": memo[:preview_limit] if preview_limit else "",
                }
            )

        reduce_prompt = self._build_reduce_prompt(
            search_result=search_result,
            plan_type=plan_type,
            generation_profile=generation_profile,
            chat_history=chat_history,
            map_outputs=map_outputs,
        )
        reduce_result = await self._generate_with_limits(
            reduce_prompt,
            max_tokens=max(256, int(self._settings.synthesis_reduce_max_tokens)),
            temperature=0.2,
        )
        prompt_tokens += int(reduce_result.prompt_tokens or 0)
        completion_tokens += int(reduce_result.completion_tokens or 0)
        stages.append(
            {
                "stage": "reduce",
                "groups": len(map_outputs),
                "prompt_tokens": int(reduce_result.prompt_tokens or 0),
                "completion_tokens": int(reduce_result.completion_tokens or 0),
            }
        )
        return StagedGeneration(
            result=LLMGenerationResult(
                text=reduce_result.text,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
            ),
            prompt=reduce_prompt,
            stages=stages,
        )

    def _build_synthesis_groups(
        self,
        items: list[EvidenceItem],
    ) -> list[tuple[str, list[tuple[int, EvidenceItem]]]]:
        raw_groups: dict[str, list[tuple[int, EvidenceItem]]] = {}
        labels: dict[str, str] = {}
        for index, item in enumerate(items, start=1):
            key = item.document_id or f"{item.source_type}:{item.title or item.source_id}"
            label = item.title or item.document_id or item.source_type
            raw_groups.setdefault(key, []).append((index, item))
            labels.setdefault(key, label)

        grouped = [(labels[key], value) for key, value in raw_groups.items()]
        max_calls = max(1, int(self._settings.synthesis_max_map_calls))
        if len(grouped) <= max_calls:
            return grouped

        # Preserve every selected evidence item while bounding local LLM calls.
        # Groups are distributed deterministically, keeping each document intact.
        buckets: list[list[tuple[str, list[tuple[int, EvidenceItem]]]]] = [
            [] for _ in range(max_calls)
        ]
        bucket_sizes = [0] * max_calls
        for group in grouped:
            target = min(range(max_calls), key=lambda index: bucket_sizes[index])
            buckets[target].append(group)
            bucket_sizes[target] += len(group[1])

        merged: list[tuple[str, list[tuple[int, EvidenceItem]]]] = []
        for bucket in buckets:
            if not bucket:
                continue
            bucket_labels = [label for label, _indexed in bucket]
            label = " | ".join(bucket_labels[:3])
            if len(bucket_labels) > 3:
                label += f" | +{len(bucket_labels) - 3} documentos"
            indexed_items = [pair for _label, pairs in bucket for pair in pairs]
            indexed_items.sort(key=lambda pair: pair[0])
            merged.append((label, indexed_items))
        return merged

    def _build_map_prompt(
        self,
        search_result: SearchResult,
        plan_type: str,
        generation_profile: str,
        group_label: str,
        indexed_items: list[tuple[int, EvidenceItem]],
    ) -> str:
        template = self._load_prompt("hierarchical_synthesis")
        replacements = {
            "{{QUERY}}": search_result.query.text,
            "{{PLAN}}": plan_type,
            "{{GENERATION_PROFILE}}": generation_profile,
            "{{ROUTE_REASON}}": search_result.route_reason,
            "{{LANGUAGE}}": "español" if search_result.query.language.startswith("es") else "English",
            "{{GROUP_LABEL}}": group_label,
            "{{EVIDENCE}}": self._format_indexed_evidence(indexed_items),
            "{{UNCERTAINTY_POLICY}}": (
                "Distingue evidencia explícita, inferencia razonable y ausencia de soporte."
                if search_result.query.language.startswith("es")
                else "Separate explicit evidence, reasonable inference, and missing support."
            ),
            "{{REDUCE_INSTRUCTIONS}}": "",
        }
        for key, value in replacements.items():
            template = template.replace(key, value)
        return template

    def _build_reduce_prompt(
        self,
        search_result: SearchResult,
        plan_type: str,
        generation_profile: str,
        chat_history: list[Any] | None,
        map_outputs: list[tuple[str, str]],
    ) -> str:
        template = self._load_prompt("hierarchical_reduce")
        memo_limit = max(400, int(self._settings.synthesis_trace_preview_chars))
        mapped = "\n\n".join(
            f"### Grupo {index}: {label}\n{memo[:memo_limit]}"
            for index, (label, memo) in enumerate(map_outputs, start=1)
        )
        replacements = {
            "{{QUERY}}": search_result.query.text,
            "{{PLAN}}": plan_type,
            "{{GENERATION_PROFILE}}": generation_profile,
            "{{ROUTE_REASON}}": search_result.route_reason,
            "{{LANGUAGE}}": "español" if search_result.query.language.startswith("es") else "English",
            "{{MAP_OUTPUTS}}": mapped,
            "{{EVIDENCE}}": self._format_evidence(search_result.evidence_pack.items),
        }
        for key, value in replacements.items():
            template = template.replace(key, value)

        if chat_history:
            turns: list[str] = []
            for message in chat_history:
                if isinstance(message, dict):
                    role = str(message.get("role", "user"))
                    content = str(message.get("content", ""))
                else:
                    role = str(getattr(message, "role", "user"))
                    content = str(getattr(message, "content", ""))
                turns.append(f"[{role}]: {content}")
            template = "Conversation history:\n" + "\n".join(turns) + "\n\n" + template
        return template

    @staticmethod
    def _format_indexed_evidence(indexed_items: list[tuple[int, EvidenceItem]]) -> str:
        lines: list[str] = []
        for index, item in indexed_items:
            location = f"doc={item.document_id or 'n/a'}"
            if item.page_number is not None:
                location += f" page={item.page_number}"
            lines.append(
                f"[{index}] {item.source_type} score={item.score:.3f} {location} "
                f"title={item.title or 'n/a'} :: {item.snippet}"
            )
        return "\n".join(lines)

    async def _generate_with_limits(
        self,
        prompt: str,
        max_tokens: int,
        temperature: float,
        *,
        json_schema: dict[str, Any] | None = None,
    ) -> LLMGenerationResult:
        """One answer-generating call. Gateways with reasoning controls (Anthropic) get the answer effort
        (``llm_effort``) and the absolute output cap ``llm_max_output_tokens`` (thinking included): a truncated
        answer is an error, so the cap leaves room for deep thinking; ``max_tokens`` stays the visible-answer
        budget of every other gateway."""
        extra: dict[str, Any] = {"json_schema": json_schema} if json_schema is not None else {}
        if supports_effort(self._generator):
            extra["effort"] = self._settings.llm_effort
        if supports_max_output_tokens(self._generator):
            extra["max_output_tokens"] = int(self._settings.llm_max_output_tokens)
        result = await self._generator.generate(
            prompt,
            max_tokens=max_tokens,
            temperature=temperature,
            stop=["\n[User]", "\n[Assistant]", "\n<END>"],
            **extra,
        )
        if isinstance(result, str):
            result = LLMGenerationResult(
                text=result,
                prompt_tokens=max(1, len(prompt) // 4),
                completion_tokens=max(1, len(result) // 4),
            )
        if result.text.strip():
            return result
        raise ServiceUnavailableError(
            service="llm",
            message="LLM returned empty draft text; non-LLM fallback answers are disabled",
        )

    async def _generate(self, prompt: str, plan_type: str) -> LLMGenerationResult:
        max_tokens = 1024 if plan_type in {"direct_answer", "visual_grounded_synthesis"} else 1536
        temperature = 0.15 if plan_type == "direct_answer" else 0.25
        return await self._generate_with_limits(prompt, max_tokens=max_tokens, temperature=temperature)

    def _build_prompt(
        self,
        search_result: SearchResult,
        plan_type: str,
        generation_profile: str,
        chat_history: list[Any] | None = None,
    ) -> str:
        template = self._load_prompt(plan_type)
        evidence_block = self._format_evidence(search_result.evidence_pack.items)
        reduce_instructions = ""
        uncertainty_policy = (
            "If evidence is weak or contradictory, say so explicitly and prefer uncertainty over invention."
        )
        language_name = "español" if search_result.query.language.startswith("es") else "English"
        if search_result.query.language.startswith("es"):
            uncertainty_policy = (
                "Si la evidencia es débil, indirecta o contradictoria, indícalo expresamente; "
                "prefiere reconocer la incertidumbre antes que completar o traducir ideas."
            )
        replacements = {
            "{{QUERY}}": search_result.query.text,
            "{{NORMALIZED_QUERY}}": search_result.query.normalized_text,
            "{{PLAN}}": plan_type,
            "{{ROUTE_MODE}}": search_result.query.route_mode,
            "{{ROUTE_REASON}}": search_result.route_reason,
            "{{LANGUAGE}}": language_name,
            "{{GENERATION_PROFILE}}": generation_profile,
            "{{EVIDENCE}}": evidence_block,
            "{{GROUP_LABEL}}": "all selected evidence",
            "{{UNCERTAINTY_POLICY}}": uncertainty_policy,
            "{{REDUCE_INSTRUCTIONS}}": reduce_instructions,
        }
        for key, value in replacements.items():
            template = template.replace(key, value)

        if chat_history:
            turns = []
            for msg in chat_history:
                if isinstance(msg, dict):
                    role = msg.get("role", "user")
                    content = msg.get("content", "")
                else:
                    role = getattr(msg, "role", "user")
                    content = getattr(msg, "content", "")
                prefix = "[User]" if role == "user" else "[Assistant]"
                turns.append(f"{prefix}: {content}")
            history_str = "Conversation history:\n" + "\n".join(turns) + "\n\n"
            template = history_str + template

        if search_result.query.language.startswith("es"):
            template += (
                "\n\n### Restricción final de idioma\n"
                "- Escribe toda la respuesta exclusivamente en español.\n"
                "- La evidencia del corpus ya está en español: razona directamente sobre ella; "
                "no redactes primero en inglés ni entregues traducciones.\n"
                "- Conserva literalmente los marcadores de evidencia [n] y no cites una evidencia "
                "que no respalde la afirmación adyacente.\n"
            )

        return template

    def _build_prompt_trace(
        self,
        search_result: SearchResult,
        plan_type: str,
        generation_profile: str,
        prompt: str,
    ) -> dict[str, object]:
        trace: dict[str, object] = {
            "template": PROMPT_FILES.get(plan_type, PROMPT_FILES["direct_answer"]),
            "placeholders": {
                "query": search_result.query.text,
                "normalized_query": search_result.query.normalized_text,
                "route_mode": search_result.query.route_mode,
                "route_reason": search_result.route_reason,
                "plan": plan_type,
                "language": search_result.query.language,
                "generation_profile": generation_profile,
            },
            "evidence_ids": [item.id for item in search_result.evidence_pack.items],
            "llm_backend": self._settings.llm_backend,
            "llm_model": self._settings.llm_model,
            "embedding_contract": self._settings.embedding_contract_fingerprint,
        }
        if self._settings.store_prompts:
            trace["prompt"] = prompt
        return trace

    @staticmethod
    def _serialize_evidence_item(item: EvidenceItem) -> dict[str, object]:
        metadata = {
            key: value
            for key, value in item.metadata.items()
            if key not in {"source_text", "raw_text", "full_text"}
        }
        source_text = item.metadata.get("source_text")
        if isinstance(source_text, str):
            metadata["source_text_chars"] = len(source_text)
        return {
            "id": item.id,
            "query_id": item.query_id,
            "source_type": item.source_type,
            "source_id": item.source_id,
            "score": item.score,
            "rank": item.rank,
            "document_id": item.document_id,
            "page_number": item.page_number,
            "title": item.title,
            "snippet": item.snippet,
            "citation_candidate": item.citation_candidate,
            "metadata": metadata,
        }

    def _load_prompt(self, plan_type: str) -> str:
        prompts_dir = Path(__file__).resolve().parents[4] / "prompts"
        file_name = PROMPT_FILES.get(plan_type, PROMPT_FILES["direct_answer"])
        path = prompts_dir / file_name
        if path.exists():
            return path.read_text(encoding="utf-8")
        return (
            "# Answer Prompt\n\n"
            "Query: {{QUERY}}\n"
            "Plan: {{PLAN}}\n"
            "Evidence:\n{{EVIDENCE}}\n"
            "{{REDUCE_INSTRUCTIONS}}\n"
            "{{UNCERTAINTY_POLICY}}\n"
        )

    def _format_evidence(self, items: list[EvidenceItem]) -> str:
        lines: list[str] = []
        for index, item in enumerate(items, start=1):
            location = f"doc={item.document_id or 'n/a'}"
            if item.page_number is not None:
                location += f" page={item.page_number}"
            lines.append(
                f"[{index}] {item.source_type} rank={item.rank} score={item.score:.3f} {location} :: {item.snippet}"
            )
        return "\n".join(lines) if lines else "[No evidence items available]"

    @staticmethod
    def _compact_snippet(snippet: str, max_chars: int = 220) -> str:
        clean = " ".join(snippet.split())
        clean = re.sub(
            r"(?:^|[;|])\s*(?:title|video\s*id|video\s*url|channel|kind|language)\s*:\s*[^;|]+",
            " ",
            clean,
            flags=re.IGNORECASE,
        )
        clean = re.sub(r"\s+", " ", clean).strip(" .;-")
        if not clean:
            return ""
        if len(clean) <= max_chars:
            return clean
        shortened = clean[:max_chars].rsplit(" ", 1)[0].strip()
        return f"{shortened}..."

    def _bind_citations(self, items: list[EvidenceItem], draft_text: str) -> list[Citation]:
        citations: list[Citation] = []
        referenced_indices = self._extract_citation_indices(draft_text)
        for index in referenced_indices:
            if index < 1 or index > len(items):
                continue
            item = items[index - 1]
            if not self._evidence_is_citable(item):
                continue
            document_id = item.document_id
            if document_id is None:
                continue
            source_text = str(item.metadata.get("source_text") or item.snippet)
            start, end = self._locate_source_span(source_text, item.snippet)
            citation = Citation(
                id=new_id(),
                answer_id="",
                document_id=document_id,
                page_number=item.page_number,
                node_id=self._extract_node_id(item),
                char_start=start,
                char_end=end,
                snippet=item.snippet[:240],
                bbox=self._extract_bbox(item),
                heading_path=self._extract_heading_path(item),
                page_asset_path=self._extract_page_asset_path(item),
            )
            if self._citation_is_resolved(citation):
                citations.append(citation)
        return citations

    def _build_citation_audit(
        self,
        items: list[EvidenceItem],
        answer_text: str,
        citations: list[Citation],
    ) -> dict[str, object]:
        referenced_indices = self._extract_citation_indices(answer_text)
        invalid_indices = [index for index in referenced_indices if index < 1 or index > len(items)]
        valid_indices = [index for index in referenced_indices if 1 <= index <= len(items)]
        uncitable_indices = [
            index for index in valid_indices if not self._evidence_is_citable(items[index - 1])
        ]
        expected_bindings = len(valid_indices) - len(uncitable_indices)
        return {
            "referenced_evidence_indices": referenced_indices,
            "invalid_evidence_indices": invalid_indices,
            "uncitable_evidence_indices": uncitable_indices,
            "expected_bindings": expected_bindings,
            "resolved_bindings": len(citations),
        }

    def _build_claim_support_audit(
        self,
        items: list[EvidenceItem],
        answer_text: str,
    ) -> ClaimSupportAudit:
        claims: list[ClaimSupportRecord] = []
        for claim_number, claim_text in enumerate(self._split_claims(answer_text), start=1):
            claim_tokens = self._support_tokens(CITATION_MARKER_RE.sub(" ", claim_text))
            if len(claim_tokens) < 3:
                continue
            referenced = self._extract_citation_indices(claim_text)
            valid = [index for index in referenced if 1 <= index <= len(items)]
            citable = [
                index
                for index in valid
                if self._evidence_is_citable(items[index - 1])
            ]
            support_by_evidence: dict[str, float] = {}
            for index in citable:
                evidence = items[index - 1]
                evidence_tokens = self._support_tokens(f"{evidence.title} {evidence.snippet}")
                overlap = len(claim_tokens & evidence_tokens)
                recall = overlap / max(len(claim_tokens), 1)
                precision = overlap / max(len(evidence_tokens), 1)
                f1 = 0.0
                if recall + precision > 0:
                    f1 = (2 * recall * precision) / (recall + precision)
                # Claim recall matters more than evidence precision because a source
                # span normally contains context beyond one answer claim.
                support_by_evidence[str(index)] = round((recall * 0.75) + (f1 * 0.25), 3)
            support_score = max(support_by_evidence.values(), default=0.0)
            claims.append(
                {
                    "claim": claim_number,
                    "text": claim_text[:500],
                    "referenced_evidence_indices": referenced,
                    "valid_evidence_indices": valid,
                    "citable_evidence_indices": citable,
                    "support_by_evidence": support_by_evidence,
                    "support_score": round(support_score, 3),
                    "supported": bool(citable and support_score >= 0.18),
                }
            )

        claim_count = len(claims)
        cited_claims = sum(bool(claim["citable_evidence_indices"]) for claim in claims)
        supported_claims = sum(bool(claim["supported"]) for claim in claims)
        mean_support = (
            sum(float(claim["support_score"]) for claim in claims) / claim_count
            if claim_count
            else 0.0
        )
        return {
            "claim_count": claim_count,
            "cited_claims": cited_claims,
            "supported_claims": supported_claims,
            "citation_coverage": round(cited_claims / claim_count, 3) if claim_count else 0.0,
            "support_coverage": round(supported_claims / claim_count, 3) if claim_count else 0.0,
            "mean_lexical_support": round(mean_support, 3),
            "claims": claims,
        }

    @staticmethod
    def _split_claims(answer_text: str) -> list[str]:
        claims: list[str] = []
        for raw_line in answer_text.splitlines():
            line = re.sub(r"^\s*(?:#{1,6}\s+|[-*+]\s+|\d+[.)]\s+)", "", raw_line).strip()
            if not line:
                continue
            claims.extend(segment.strip() for segment in CLAIM_SPLIT_RE.split(line) if segment.strip())
        return claims

    @staticmethod
    def _support_tokens(text: str) -> set[str]:
        return {
            token
            for token in TOKEN_RE.findall(text.lower())
            if len(token) > 2 and token not in SUPPORT_STOPWORDS and not token.isdigit()
        }

    @staticmethod
    def _extract_citation_indices(text: str) -> list[int]:
        indices = {
            int(value.strip())
            for group in CITATION_MARKER_RE.findall(text)
            for value in group.split(",")
        }
        return sorted(indices)

    def _evidence_is_citable(self, item: EvidenceItem) -> bool:
        if not item.citation_candidate or not item.document_id or item.source_type == "graph_edge":
            return False
        source_text = str(item.metadata.get("source_text") or item.snippet)
        start, end = self._locate_source_span(source_text, item.snippet)
        has_text_anchor = start is not None and end is not None
        has_visual_anchor = bool(item.page_number is not None and self._extract_page_asset_path(item))
        return has_text_anchor or has_visual_anchor


    def _finalize_text(
        self,
        draft_text: str,
        citations: list[Citation],
        route_mode: str,
        plan_type: str,
        query_language: str,
    ) -> str:
        text = draft_text.strip()
        if not text:
            if self._settings.strict_mode_enabled:
                raise StrictModeViolationError(
                    message="strict mode cannot finalize an empty answer",
                    code="EMPTY_FINAL_ANSWER",
                )
            if query_language.lower().startswith("es"):
                return "No pude producir una respuesta fundamentada con la evidencia disponible."
            return "I could not produce a grounded answer."

        if query_language.lower().startswith("es"):
            text = re.sub(r"^\s*the evidence supports\s*:\s*", "Evidencia principal: ", text, flags=re.IGNORECASE)
            text = re.sub(
                r"^\s*i could not find grounded evidence for this query\.?\s*$",
                "No encontre evidencia suficiente para esta consulta.",
                text,
                flags=re.IGNORECASE,
            )
            text = re.sub(
                r"^\s*i could not produce a grounded answer\.?\s*$",
                "No pude producir una respuesta fundamentada con la evidencia disponible.",
                text,
                flags=re.IGNORECASE,
            )

        if plan_type == "visual_grounded_synthesis" and route_mode == "visual":
            return text
        return text

    def _enforce_strict_answer(
        self,
        answer_text: str,
        citations: list[Citation],
        verification: VerificationResult,
        route_mode: str,
        *,
        abstained: bool = False,
        claim_basis: ClaimBasisSummary | None = None,
    ) -> None:
        """Strict-mode gate. With contract v3 (``claim_basis``) own-knowledge claims need neither citation nor
        anchor: an answer made only of them passes, and otherwise the checks apply to the claims that rest on
        passages (at least one anchored; ``grounding_score`` is already their anchored share). An anchored quote
        of an official article text counts although it is not a ``Citation`` row."""
        if not self._settings.strict_mode_enabled:
            return
        if not answer_text.strip():
            raise StrictModeViolationError("strict mode requires non-empty answer text", code="EMPTY_ANSWER")
        if abstained:  # an enforced abstention is the verified outcome: it carries no citations by design
            return
        if claim_basis is not None:
            if claim_basis.passage_claims == 0 and claim_basis.own_knowledge_claims > 0:
                return  # declared own knowledge only: nothing claims support from the passages
            if claim_basis.anchored_passage_claims == 0:
                raise StrictModeViolationError("strict mode requires at least one anchored passage claim",
                                               code="MISSING_CITATIONS")
        elif not citations:
            raise StrictModeViolationError("strict mode requires at least one citation", code="MISSING_CITATIONS")
        unresolved = [citation.id for citation in citations if not self._citation_is_resolved(citation)]
        if unresolved:
            raise StrictModeViolationError(
                "strict mode requires citations to resolve to a real span, node, or visual page",
                code="UNRESOLVED_CITATION_BINDING",
            )
        if route_mode == "visual" and self._settings.visual_required:
            has_visual_citation = any(
                citation.page_number is not None and citation.page_asset_path
                for citation in citations
            )
            if not has_visual_citation:
                raise StrictModeViolationError(
                    "strict visual mode requires at least one resolved visual citation with page asset path",
                    code="MISSING_VISUAL_CITATION",
                )
        if verification.grounding_score < float(self._settings.min_grounding_score):
            raise StrictModeViolationError(
                message=(
                    "strict mode requires grounding_score >= "
                    f"{self._settings.min_grounding_score}, got {verification.grounding_score}"
                ),
                code="LOW_GROUNDING_SCORE",
            )

    async def _verify(
        self,
        search_result: SearchResult,
        answer_text: str,
        plan_type: str,
        citations: list[Citation],
        *,
        use_llm: bool = True,
    ) -> VerificationResult:
        issues: list[str] = []
        if not answer_text.strip():
            return VerificationResult(verdict=AnswerVerdict.UNVERIFIED, grounding_score=0.0, issues=["empty_answer"])

        evidence_items = search_result.evidence_pack.items
        contradictions = search_result.evidence_pack.contradictions
        answer_tokens = [token for token in TOKEN_RE.findall(answer_text.lower()) if len(token) > 2]
        evidence_text = " ".join(item.snippet for item in evidence_items).lower()
        overlap = sum(1 for token in answer_tokens if token in evidence_text)
        coverage = overlap / max(len(answer_tokens), 1)
        claim_audit = self._build_claim_support_audit(evidence_items, answer_text)
        claim_count = int(claim_audit["claim_count"])
        cited_claims = int(claim_audit["cited_claims"])
        supported_claims = int(claim_audit["supported_claims"])
        citation_coverage = float(claim_audit["citation_coverage"])
        support_coverage = float(claim_audit["support_coverage"])
        mean_support = float(claim_audit["mean_lexical_support"])
        floor = float(self._settings.grounding_floor)
        grounding_score = min(
            1.0,
            floor
            + (coverage * 0.20)
            + (citation_coverage * 0.35)
            + (support_coverage * 0.25)
            + (mean_support * 0.20),
        )
        unverified_threshold = float(self._settings.min_grounding_score)
        logger.info(
            f"Verification details: overlap={overlap} | answer_tokens={len(answer_tokens)} | "
            f"coverage={coverage:.3f} | cited_claims={cited_claims}/{claim_count} | "
            f"supported_claims={supported_claims}/{claim_count} | mean_support={mean_support:.3f} | "
            f"pre-LLM grounding_score={grounding_score:.3f}"
        )

        if claim_count and cited_claims < claim_count:
            issues.append("uncited_claims")
        if cited_claims and supported_claims < cited_claims:
            issues.append("weak_claim_support")

        citation_audit = self._build_citation_audit(evidence_items, answer_text, citations)
        if citation_audit["invalid_evidence_indices"]:
            issues.append("invalid_citation_markers")
        if citation_audit["uncitable_evidence_indices"]:
            issues.append("uncitable_evidence_references")
        resolved_bindings = citation_audit["resolved_bindings"]
        expected_bindings = citation_audit["expected_bindings"]
        if (
            isinstance(resolved_bindings, int)
            and isinstance(expected_bindings, int)
            and resolved_bindings < expected_bindings
        ):
            issues.append("unresolved_citation_markers")
        expected_language = search_result.query.language.split("-", 1)[0].lower()
        detected_answer_language = QueryRoutingPolicy.detect_language(answer_text)
        if expected_language == "es" and detected_answer_language == "en":
            issues.append("wrong_output_language")

        if not citations:
            issues.append("missing_citations")
        elif any(not self._citation_is_resolved(citation) for citation in citations):
            issues.append("unresolved_citation_binding")
        if contradictions and plan_type != "argument_synthesis":
            issues.append("unresolved_contradiction")
        blocking_issues = {
            "missing_citations",
            "unresolved_citation_binding",
            "unresolved_citation_markers",
            "invalid_citation_markers",
            "wrong_output_language",
        }
        if grounding_score < unverified_threshold or any(issue in blocking_issues for issue in issues):
            verdict = AnswerVerdict.UNVERIFIED
        elif issues and "unresolved_contradiction" in issues:
            verdict = AnswerVerdict.CONFLICTING
        elif grounding_score < 0.7:
            verdict = AnswerVerdict.PARTIALLY_VERIFIED
        else:
            verdict = AnswerVerdict.VERIFIED
        llm_verification = await self._verify_with_llm(search_result, answer_text) if use_llm else None
        if llm_verification is not None:
            issues = sorted(set([*issues, *llm_verification.issues]) - {"none"})
            verdict_rank = {
                AnswerVerdict.UNVERIFIED: 0,
                AnswerVerdict.CONFLICTING: 1,
                AnswerVerdict.PARTIALLY_VERIFIED: 2,
                AnswerVerdict.VERIFIED: 3,
            }
            if verdict_rank[llm_verification.verdict] < verdict_rank[verdict]:
                verdict = llm_verification.verdict
            if llm_verification.grounding_score > 0:
                grounding_score = min(grounding_score, llm_verification.grounding_score)

        if "wrong_output_language" in issues:
            verdict = AnswerVerdict.UNVERIFIED
            grounding_score = min(grounding_score, max(0.0, unverified_threshold - 0.01))
        elif any(issue in issues for issue in {"uncitable_evidence_references", "invalid_citation_markers"}):
            if verdict == AnswerVerdict.VERIFIED:
                verdict = AnswerVerdict.PARTIALLY_VERIFIED
            grounding_score = min(grounding_score, 0.69)
        elif any(issue in issues for issue in {"uncited_claims", "weak_claim_support"}):
            if verdict == AnswerVerdict.VERIFIED:
                verdict = AnswerVerdict.PARTIALLY_VERIFIED
            grounding_score = min(grounding_score, 0.74)
        logger.info(
            f"Verification finished: verdict={verdict} | final grounding_score={grounding_score:.3f} | "
            f"issues={issues} | LLM verification={'none' if llm_verification is None else llm_verification}"
        )
        return VerificationResult(verdict=verdict, grounding_score=round(grounding_score, 3), issues=issues)

    def _build_generator(self, backend: str) -> LLMGateway:
        """The configured gateway (one factory for the whole product: ``gateway_factory.build_llm_gateway``)."""
        settings = self._settings
        if backend != settings.llm_backend:
            settings = settings.model_copy(update={"llm_backend": backend})
        return build_llm_gateway(settings)

    async def _verify_with_llm(self, search_result: SearchResult, answer_text: str) -> VerificationResult | None:
        template = self._load_prompt("verification")
        prompt = (
            template.replace("{{QUERY}}", search_result.query.text)
            .replace("{{ANSWER}}", answer_text)
            .replace("{{EVIDENCE}}", self._format_evidence(search_result.evidence_pack.items))
        )
        prompt += (
            "\nTreat each [n] marker as a reference only to evidence item [n]. "
            "A marker pointing outside the list, to an item without a document, or to a graph edge "
            "cannot verify a documentary claim. Report wrong_output_language when the answer "
            f"is not in {search_result.query.language}.\n"
        )
        try:
            result = await self._generator.generate(prompt, max_tokens=256, temperature=0.0)
        except Exception:
            return None

        text: str
        if isinstance(result, str):
            text = result
        elif hasattr(result, "text"):
            text = result.text
        else:
            return None

        if not text or not text.strip():
            return None

        lowered = text.lower()
        verdict = AnswerVerdict.PARTIALLY_VERIFIED
        if "conflicting" in lowered:
            verdict = AnswerVerdict.CONFLICTING
        elif "unverified" in lowered:
            verdict = AnswerVerdict.UNVERIFIED
        elif "verified" in lowered and "partially" not in lowered:
            verdict = AnswerVerdict.VERIFIED

        score_match = re.search(r"grounding[_\s-]*score\s*:\s*([0-9]*\.?[0-9]+)", lowered)
        grounding_score = float(score_match.group(1)) if score_match else 0.0
        issues_line = next((line for line in text.splitlines() if line.lower().startswith("issues:")), "")
        issues = [part.strip() for part in issues_line.split(":", 1)[1].split(",") if part.strip()] if issues_line else []
        return VerificationResult(verdict=verdict, grounding_score=grounding_score, issues=issues)

    @staticmethod
    def _locate_source_span(source_text: str, snippet: str) -> tuple[int | None, int | None]:
        normalized_source = " ".join(source_text.split())
        normalized_snippet = " ".join(snippet.split())
        if not normalized_source or not normalized_snippet:
            return None, None
        start = normalized_source.lower().find(normalized_snippet.lower())
        if start >= 0:
            return start, start + len(normalized_snippet)
        prefix = normalized_snippet[: min(len(normalized_snippet), 80)]
        start = normalized_source.lower().find(prefix.lower())
        if start >= 0:
            return start, start + len(prefix)
        return None, None

    @staticmethod
    def _citation_is_resolved(citation: Citation) -> bool:
        has_span = citation.char_start is not None and citation.char_end is not None
        has_text_anchor = has_span
        has_visual_anchor = bool(citation.page_number is not None and citation.page_asset_path)
        return bool(citation.document_id and (has_text_anchor or has_visual_anchor))

    @staticmethod
    def _extract_node_id(item: EvidenceItem) -> str | None:
        if item.metadata.get("node_id"):
            return str(item.metadata["node_id"])
        node_ids = item.metadata.get("node_ids")
        if isinstance(node_ids, list) and node_ids:
            return str(node_ids[0])
        return None

    @staticmethod
    def _extract_bbox(item: EvidenceItem) -> dict[str, object] | None:
        bbox = item.metadata.get("bbox")
        return bbox if isinstance(bbox, dict) else None

    @staticmethod
    def _extract_heading_path(item: EvidenceItem) -> list[str]:
        heading_path = item.metadata.get("heading_path")
        if isinstance(heading_path, list):
            return [str(part) for part in heading_path]
        return []

    @staticmethod
    def _extract_page_asset_path(item: EvidenceItem) -> str | None:
        value = item.metadata.get("image_path") or item.metadata.get("page_asset_path")
        return str(value) if value else None


def normalize_citation_answer_ids(answer_id: str, citations: list[Citation]) -> list[Citation]:
    for citation in citations:
        citation.answer_id = answer_id
    return citations
