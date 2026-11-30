"""Generic answer verification: citation anchors, numeric guard, discrepancies, abstention policy and wiring."""

from __future__ import annotations

import json
from typing import ClassVar

import pytest

from atenex_nova.application.claim_support_judge import TextGeneratorSupportJudge, parse_support
from atenex_nova.application.evidence_answer import (
    AnswerSettings,
    AnswerWithEvidence,
    EvidenceCorpus,
)
from atenex_nova.application.orchestrators.answer_orchestrator import AnswerOrchestrator
from atenex_nova.application.orchestrators.retrieval_orchestrator import SearchResult
from atenex_nova.application.policies.context_packing_policy import ContextPackingPolicy
from atenex_nova.application.policies.evidence_profiles import GENERIC_ES_PROFILE
from atenex_nova.domain.entities.evidence_item import EvidenceItem
from atenex_nova.domain.entities.query import Query
from atenex_nova.domain.services.answer_verification import (
    DEFAULT_ABSTENTION_MESSAGE,
    VerificationMode,
    VerificationPolicy,
    assess_answer,
    discrepancy_candidates,
    enforce,
)
from atenex_nova.domain.services.claim_quote_guard import guard_claim_against_quote
from atenex_nova.domain.services.evidence_ranking import RetrievalPolicy
from atenex_nova.domain.services.sentence_citation import AnswerContract, EvidencePassage
from atenex_nova.domain.value_objects.identifiers import new_id
from atenex_nova.legal_evidence.application.guard_claim_quote import (
    guard_claim_against_quote as legal_guard,
)
from atenex_nova.shared.config.settings import Settings

PASSAGES = {
    "a": "El recurso de apelación se interpone en el plazo de tres días desde la notificación.",
    "b": "La queja se presenta dentro de cinco días. No procede contra autos firmes.",
    "n": "Los incisos 1 2 y 3 fijan el monto de S/ 1 500 2 000 soles.",
}
REPORT = VerificationPolicy(mode=VerificationMode.REPORT)


def _resp(*claims, insufficiency=None):
    return {"answer": "r", "claims": [{"text": t, "citations": [{"passage_id": p, "quote": q} for p, q in cites]}
                                      for t, cites in claims], "insufficiency": insufficiency}


# --- citation verifier ----------------------------------------------------------------------------------------------


def test_anchor_states_exact_whitespace_absent_unavailable_and_malformed():
    response = {"claims": [{"text": "La apelación se interpone en tres días.", "citations": [
        {"passage_id": "a", "quote": "plazo de tres días"},
        {"passage_id": "a", "quote": "plazo   de\ntres días"},
        {"passage_id": "a", "quote": "plazo de diez días"},
        {"passage_id": "zz", "quote": "plazo"},
        {"quote": "sin passage id"}]}]}
    checks = assess_answer(response, PASSAGES, REPORT).citations
    assert [c.anchor for c in checks] == ["exact", "whitespace_only", "absent", "passage_unavailable", "malformed"]
    assert [c.anchored for c in checks] == [True, True, False, False, False]


def test_digit_regrouping_is_never_an_anchor_g4_policy():
    for quote in ("incisos 12 y 3", "S/ 15 002 000 soles"):
        check = assess_answer(_resp((quote, [("n", quote)])), PASSAGES, REPORT).citations[0]
        assert check.anchor == "all_whitespace_only" and not check.anchored
        assert [w.kind for w in check.warnings] == ["quote_digit_regrouping"] and check.strong_numeric


def test_strong_numeric_only_when_the_number_is_absent_from_the_whole_passage():
    quote = "El recurso de apelación se interpone"
    weak = assess_answer(_resp(("Se interpone en tres días.", [("a", quote)])), PASSAGES, REPORT)
    strong = assess_answer(_resp(("Se interpone en diez días.", [("a", quote)])), PASSAGES, REPORT)
    assert not weak.citations[0].strong_numeric and weak.decision == "answer"
    assert strong.citations[0].strong_numeric and strong.decision == "qualified"
    assert "strong_numeric_warning" in strong.reasons
    blocking = VerificationPolicy(mode=VerificationMode.REPORT, abstain_on_strong_numeric=True)
    assert assess_answer(_resp(("Se interpone en diez días.", [("a", quote)])), PASSAGES, blocking).decision == "abstain"


# --- discrepancies --------------------------------------------------------------------------------------------------


def test_discrepancy_candidate_between_sources_with_disjoint_deadlines_only():
    cited = [("a", "plazo de tres días desde la notificación"), ("b", "dentro de cinco días")]
    found = discrepancy_candidates(0, cited)
    assert [(d.category, d.passages, d.values) for d in found] == [("deadline", ("a", "b"), (("3",), ("5",)))]
    assert discrepancy_candidates(0, [("a", "tres días"), ("b", "3 días")]) == []  # same value, two forms
    assert discrepancy_candidates(0, [("a", "tres días"), ("a", "cinco días")]) == []  # one passage
    response = _resp(("Plazos distintos.", [("a", "plazo de tres días"), ("b", "dentro de cinco días")]))
    assessment = assess_answer(response, PASSAGES, REPORT)
    assert assessment.decision == "qualified" and "numeric_discrepancy_candidate" in assessment.reasons


# --- abstention policy ----------------------------------------------------------------------------------------------


def test_policy_decisions():
    good = ("La apelación se interpone en tres días.", [("a", "plazo de tres días")])
    bad = ("Otra afirmación.", [("a", "texto inventado")])
    assert assess_answer(None, PASSAGES, REPORT).reasons == ("unparsed_response",)
    assert assess_answer(_resp(good), PASSAGES, REPORT).decision == "answer"
    none = assess_answer(_resp(bad, insufficiency="Falta la fecha."), PASSAGES, REPORT)
    assert none.decision == "abstain" and none.reasons == ("declared_insufficiency_without_anchored_claims",)
    pure = assess_answer({"answer": "No consta.", "claims": [], "insufficiency": "Falta X."}, PASSAGES, REPORT)
    assert pure.decision == "abstain" and pure.claims == 0
    assert assess_answer(_resp(bad), PASSAGES, REPORT).reasons == ("no_anchored_claims",)
    low = assess_answer(_resp(good, bad, bad), PASSAGES, REPORT)
    assert low.decision == "abstain" and low.reasons == ("anchored_claim_ratio_below_minimum",)
    half = assess_answer(_resp(good, bad), PASSAGES, REPORT)
    assert half.decision == "qualified" and half.unanchored_claim_indices == (1,)
    lenient = VerificationPolicy(mode=VerificationMode.REPORT, min_anchored_claim_ratio=0)
    assert assess_answer(_resp(good, bad, bad), PASSAGES, lenient).decision == "qualified"
    hedged = assess_answer(_resp(good, insufficiency="Falta un hecho."), PASSAGES, REPORT)
    assert hedged.decision == "qualified" and hedged.reasons == ("insufficiency_declared",)
    assert hedged.to_dict()["anchored_claim_ratio"] == 1.0


def test_semantic_judgements_only_count_when_enabled():
    response = _resp(("La apelación se interpone en tres días.", [("a", "plazo de tres días")]))
    judged = {(0, 0): "none"}
    assert assess_answer(response, PASSAGES, REPORT, judged).decision == "answer"
    on = VerificationPolicy(mode=VerificationMode.REPORT, use_semantic_support=True)
    result = assess_answer(response, PASSAGES, on, judged)
    assert result.decision == "abstain" and result.semantically_unsupported_claims == 1
    assert assess_answer(response, PASSAGES, on, {(0, 0): "partial"}).decision == "answer"


def test_enforce_abstains_or_drops_unanchored_claims_without_rewriting():
    enforce_policy = VerificationPolicy(mode=VerificationMode.ENFORCE)
    good = ("La apelación se interpone en tres días.", [("a", "plazo de tres días")])
    bad = ("Otra afirmación.", [("a", "texto inventado")])
    response = _resp(good, bad)
    shown = enforce(response, assess_answer(response, PASSAGES, enforce_policy), enforce_policy)
    assert shown["claims"] == [response["claims"][0]] and shown["verification_decision"] == "qualified"
    abstained = _resp(bad, insufficiency="Falta la fecha del hecho.")
    shown = enforce(abstained, assess_answer(abstained, PASSAGES, enforce_policy), enforce_policy)
    assert shown == {"answer": DEFAULT_ABSTENTION_MESSAGE, "claims": [], "insufficiency": "Falta la fecha del hecho.",
                     "verification_decision": "abstain"}


def test_policy_from_environment_and_validation():
    assert VerificationPolicy.from_environment({}).mode is VerificationMode.OFF
    policy = VerificationPolicy.from_environment({"ATENEX_ANSWER_VERIFICATION": "Enforce",
                                                  "ATENEX_ANSWER_MIN_ANCHORED_RATIO": "0.75",
                                                  "ATENEX_ANSWER_ABSTAIN_ON_STRONG_NUMERIC": "true"})
    assert (policy.mode, policy.min_anchored_claim_ratio, policy.abstain_on_strong_numeric) == (
        VerificationMode.ENFORCE, 0.75, True)
    with pytest.raises(ValueError):
        VerificationPolicy(min_anchored_claim_ratio=1.5)
    with pytest.raises(ValueError):
        VerificationPolicy.from_environment({"ATENEX_ANSWER_VERIFICATION": "maybe"})


@pytest.mark.parametrize("claim,quote,source", [
    ("El plazo es de 3 días.", "plazo de tres días", "a"),
    ("El plazo es de diez días.", "plazo de tres días", "a"),
    ("Procede contra autos firmes.", "No procede contra autos firmes.", "b"),
    ("No procede la queja.", "La queja se presenta dentro de cinco días.", "b"),
    ("incisos 12 y 3", "incisos 12 y 3", "n"),
    ("Monto S/ 1 500.", "S/ 1 500", "n"),
    ("Artículo VII", "texto ausente", "a"),
])
def test_generic_guard_matches_the_legal_guard(claim, quote, source):
    generic, legal = guard_claim_against_quote(claim, quote, PASSAGES[source]), legal_guard(claim, quote, PASSAGES[source])
    assert generic.quote_anchor == legal.quote_anchor
    assert [(w.kind, w.token, w.category, w.in_passage) for w in generic.warnings] == [
        (w.kind, w.token, w.category, w.in_passage) for w in legal.warnings]


# --- semantic judge port --------------------------------------------------------------------------------------------


class _JudgeGen:
    def __init__(self, reply):
        self.reply, self.prompts = reply, []

    def generate(self, prompt, *, json_output):
        assert json_output
        self.prompts.append(prompt)
        return self.reply


def test_support_judge_parses_and_only_judges_anchored_citations():
    assert parse_support('{"support": "partial"}') == "partial"
    assert parse_support("no json") == "unknown" and parse_support('{"support": "maybe"}') == "unknown"
    generator = _JudgeGen('{"support": "full"}')
    response = _resp(("Tres días.", [("a", "plazo de tres días"), ("a", "inventado"), ("x", "plazo")]))
    judged = TextGeneratorSupportJudge(generator).judge_response(response, PASSAGES)
    assert judged == {(0, 0): "full"} and len(generator.prompts) == 1
    assert "plazo de tres días" in generator.prompts[0] and "Tres días." in generator.prompts[0]


# --- wiring: generic use case ---------------------------------------------------------------------------------------


class _Gen:
    def generate(self, prompt, *, json_output):
        return json.dumps({"answer": "Sí.", "insufficiency": None, "claims": [
            {"text": "Primera oración.", "citations": [{"passage_id": "p1", "sentence_ids": ["p1.s1"]}]},
            {"text": "Id inexistente.", "citations": [{"passage_id": "p1", "sentence_ids": ["p1.s9"]}]}]})


class _Scorer:
    def scores(self, query):
        return [1.0, 0.5]


class _Reranker:
    def scores(self, question, ids):
        return [1.0 for _ in ids]


class _Packer:
    texts: ClassVar[dict[str, str]] = {"a": "Primera oración suficientemente larga del pasaje A.",
                                       "b": "Texto B bastante largo también aquí."}

    def pack(self, question, ordered):
        return [EvidencePassage(p, self.texts[p], "0" * 64, 1, 1) for p in ordered]


def _use_case(mode, judge=None, semantic=False):
    corpus = EvidenceCorpus(("a", "b"), _Packer.texts, {"a": "x", "b": "x"})
    return AnswerWithEvidence(GENERIC_ES_PROFILE, corpus, _Scorer(), _Scorer(), _Reranker(), _Gen(), _Packer(),
                              AnswerSettings(RetrievalPolicy.H0, AnswerContract.V2),
                              verification=VerificationPolicy(mode=mode, use_semantic_support=semantic),
                              support_judge=judge)


def test_use_case_verification_off_report_and_enforce():
    off = _use_case(VerificationMode.OFF)("¿?")
    assert off.assessment is None and off.model_response is None and len(off.response["claims"]) == 2
    report = _use_case(VerificationMode.REPORT)("¿?")
    assert report.assessment["decision"] == "qualified" and report.assessment["unanchored_claim_indices"] == [1]
    assert len(report.response["claims"]) == 2 and report.model_response is None
    enforced = _use_case(VerificationMode.ENFORCE)("¿?")
    assert [c["text"] for c in enforced.response["claims"]] == ["Primera oración."]
    assert len(enforced.model_response["claims"]) == 2
    judged = _use_case(VerificationMode.ENFORCE, TextGeneratorSupportJudge(_JudgeGen('{"support": "none"}')),
                       semantic=True)("¿?")
    assert judged.assessment["decision"] == "abstain" and judged.response["claims"] == []


# --- wiring: documentary orchestrator (sentence-id contract) ------------------------------------------------------


class _SentenceGateway:
    async def generate(self, prompt, max_tokens=2048, temperature=0.3, stop=None):
        if "VERDICT:" in prompt and "GROUNDING_SCORE:" in prompt:
            return "VERDICT: verified\nGROUNDING_SCORE: 0.9\nISSUES: none"
        body = {"answer": "El plazo es de tres días.", "insufficiency": None, "claims": [
            {"text": "Afirmación con id inexistente.", "citations": [{"passage_id": "p1", "sentence_ids": ["p1.s9"]}]},
            {"text": "La apelación se interpone en tres días.", "citations": [
                {"passage_id": "p2", "sentence_ids": ["p2.s1"]}, {"passage_id": "p1", "sentence_ids": ["p1.s1"]}]}]}
        return json.dumps(body, ensure_ascii=False)


async def _compose(monkeypatch, mode):
    settings = Settings(_env_file=None, answer_citation_contract="sentence_ids", answer_verification=mode)
    monkeypatch.setattr("atenex_nova.application.orchestrators.answer_orchestrator.get_settings", lambda: settings)
    query = Query(id=new_id(), collection_id="c", text="¿Plazo de apelación?", normalized_text="plazo apelacion",
                  language="es", intent="exact", route_mode="factual_local")
    snippets = ["Otro tema sin relación con la consulta del usuario aquí.",
                "La apelación se interpone en el plazo de tres días desde la notificación."]
    items = [EvidenceItem(id=new_id(), query_id=query.id, source_type="chunk", source_id=f"c{i}",
                          score=1.0 - i / 10, rank=i + 1, document_id=f"doc-{i}", title=f"T{i}", snippet=s)
             for i, s in enumerate(snippets)]
    pack = ContextPackingPolicy().build(query.id, query.route_mode, items, token_budget=600)
    orchestrator = AnswerOrchestrator(generator=_SentenceGateway())
    return await orchestrator.compose(SearchResult(query=query, hits=[], evidence_pack=pack, route_reason="r"))


@pytest.mark.asyncio
async def test_orchestrator_verification_report_and_enforce(monkeypatch):
    off = await _compose(monkeypatch, "off")
    assert "verification" not in off.answer.evidence_trace["sentence_citations"]
    report = await _compose(monkeypatch, "report")
    trace = report.answer.evidence_trace["sentence_citations"]
    assert trace["verification"]["decision"] == "qualified" and trace["verification"]["unanchored_claim_indices"] == [0]
    assert "Afirmación con id inexistente." in report.draft_text and "shown_response" not in trace
    enforced = await _compose(monkeypatch, "enforce")
    trace = enforced.answer.evidence_trace["sentence_citations"]
    assert "Afirmación con id inexistente." not in enforced.draft_text
    assert [c["text"] for c in trace["shown_response"]["claims"]] == ["La apelación se interpone en tres días."]
    last = enforced.draft_text.splitlines()[-1]
    assert last.startswith("La apelación se interpone en tres días.") and "[" in last  # markers kept, renumbered


def test_kept_claim_traces_renumber_and_clear_on_abstention():
    traces = [{"claim_index": 0, "x": 1}, {"claim_index": 1, "x": 2}, {"claim_index": 2, "x": 3}, {"w": 0}]
    assert AnswerOrchestrator._kept_claim_traces(traces, (1,), False) == [
        {"claim_index": 0, "x": 1}, {"claim_index": 1, "x": 3}]
    assert AnswerOrchestrator._kept_claim_traces(traces, (), True) == []
