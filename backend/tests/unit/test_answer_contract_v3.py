"""Contract v3: evidence first, analysis and claims before the answer, own knowledge allowed and labelled; and the
strict mode that verifies passage claims without rejecting declared own knowledge."""

from __future__ import annotations

import json
from typing import Any

import pytest

from atenex_nova.application.orchestrators.answer_orchestrator import (
    ANSWER_V3_PROMPT_VERSION,
    OWN_KNOWLEDGE_MARKER,
    AnswerOrchestrator,
)
from atenex_nova.application.orchestrators.retrieval_orchestrator import SearchResult
from atenex_nova.application.policies.context_packing_policy import EvidencePack
from atenex_nova.application.policies.corpus_profiles.legal_pe import (
    INSTRUCTION_V3,
    LEGAL_PE_PROFILE,
)
from atenex_nova.application.policies.evidence_profiles import (
    GENERIC_ES_PROFILE,
    get_profile,
    profile_names,
)
from atenex_nova.domain.entities.evidence_item import EvidenceItem
from atenex_nova.domain.entities.query import Query
from atenex_nova.domain.services.answer_verification import (
    VerificationMode,
    VerificationPolicy,
    assess_answer,
    enforce,
)
from atenex_nova.domain.services.sentence_citation import (
    BASIS_OWN_KNOWLEDGE,
    BASIS_PASSAGES,
    RESPONSE_SCHEMAS,
    AnswerContract,
    EvidencePassage,
    OfficialText,
    build_prompt,
    build_response_v3,
    own_knowledge_claim_indices,
)
from atenex_nova.presentation.api.mappers.answer_mapper import sentence_answer_details
from atenex_nova.shared.config.settings import Settings
from atenex_nova.shared.exceptions.base import StrictModeViolationError

TEXT = ("La apelación se interpone en el plazo de tres días desde la notificación. "
        "El juez concede el recurso con efecto suspensivo cuando la ley lo dispone.")
ARTICLE = ("Artículo 1969.- Aquel que por dolo o culpa causa un daño a otro está obligado a indemnizarlo. "
           "El descargo por falta de dolo o culpa corresponde a su autor.")
PASSAGE = EvidencePassage("1", TEXT, "Código Procesal", 4, 4)
OFFICIAL = OfficialText("Código Civil (D. Leg. 295), artículo 1969", ARTICLE)


# --- domain: schema, prompt, response -----------------------------------------------------------------------------


def test_schema_writes_analysis_and_claims_before_the_answer_and_types_the_basis():
    schema = RESPONSE_SCHEMAS[AnswerContract.V3]
    assert list(schema["properties"]) == ["analysis", "claims", "answer", "insufficiency"]
    assert schema["required"] == ["analysis", "claims", "answer", "insufficiency"]
    claim = schema["properties"]["claims"]["items"]
    assert claim["required"] == ["text", "basis", "citations"]
    assert claim["properties"]["basis"]["enum"] == [BASIS_PASSAGES, BASIS_OWN_KNOWLEDGE] == [
        "passages", "own_knowledge"]
    assert claim["properties"]["citations"]["items"] == (
        RESPONSE_SCHEMAS[AnswerContract.V2]["properties"]["claims"]["items"]["properties"]["citations"]["items"])
    assert schema["additionalProperties"] is False and claim["additionalProperties"] is False
    # v2 is untouched: answer first, no basis
    v2 = RESPONSE_SCHEMAS[AnswerContract.V2]
    assert list(v2["properties"]) == ["answer", "claims", "insufficiency"]
    assert "basis" not in v2["properties"]["claims"]["items"]["properties"]


def test_prompt_puts_the_evidence_first_and_the_question_last():
    history = [("user", "¿Qué recurso procede?"), ("assistant", "La apelación.")]
    prompt, index = build_prompt(AnswerContract.V3, "¿Cuál es el plazo?", [PASSAGE], instruction="INSTRUCCIÓN",
                                 history=history, official_texts=[OFFICIAL])
    assert prompt.startswith("TEXTOS:\n[a1] Código Civil (D. Leg. 295), artículo 1969\n[a1.s1] Artículo 1969.-")
    assert prompt.endswith("\n\nPREGUNTA:\n¿Cuál es el plazo?")
    order = [prompt.index(mark) for mark in ("[a1]", "[p1] fuente=Código Procesal páginas=4-4", "[p1.s2]", "\n---\n",
                                             "INSTRUCCIÓN", "Usuario: ¿Qué recurso procede?", "PREGUNTA:")]
    assert order == sorted(order)
    assert [(p.alias, p.passage.id, p.official) for p in index] == [("a1", "a1", True), ("p1", "1", False)]
    # without history nothing is added, and without evidence the block says so instead of being empty
    plain, _ = build_prompt(AnswerContract.V3, "¿Q?", [PASSAGE], instruction="I")
    assert plain == build_prompt(AnswerContract.V3, "¿Q?", [PASSAGE], instruction="I", history=[])[0]
    empty, empty_index = build_prompt(AnswerContract.V3, "¿Q?", [], instruction="I")
    assert empty.startswith("TEXTOS:\n(no se recuperó ningún texto)\n\n---\nI") and empty_index == []
    with pytest.raises(ValueError, match="v3"):
        build_prompt(AnswerContract.V2, "¿Q?", [PASSAGE], instruction="I", official_texts=[OFFICIAL])


def _index() -> list[Any]:
    return build_prompt(AnswerContract.V3, "¿Q?", [PASSAGE], instruction="I", official_texts=[OFFICIAL])[1]


MIXED = {"analysis": "Rige el artículo 1969 del Código Civil.", "claims": [
    {"text": "Quien causa un daño por dolo o culpa debe indemnizarlo.", "basis": "passages",
     "citations": [{"passage_id": "a1", "sentence_ids": ["a1.s1"]}]},
    {"text": "La apelación se interpone en tres días.", "basis": "passages",
     "citations": [{"passage_id": "p1", "sentence_ids": ["p1.s1"]}]},
    {"text": "La responsabilidad objetiva no exige culpa.", "basis": "own_knowledge",
     "citations": [{"passage_id": "p1", "sentence_ids": ["p1.s2"]}]},
    {"text": "Afirmación con base desconocida.", "basis": "intuition", "citations": []}],
    "answer": "Respuesta: B", "insufficiency": None}


def test_response_keeps_basis_resolves_passage_claims_and_never_quotes_own_knowledge():
    response, traces = build_response_v3(MIXED, _index())
    assert response is not None and response["analysis"].startswith("Rige")
    claims = response["claims"]
    assert [c["basis"] for c in claims] == ["passages", "passages", "own_knowledge", "passages"]
    assert claims[0]["citations"] == [{"passage_id": "a1", "quote": ARTICLE.split(". ")[0] + "."}]
    assert claims[1]["citations"] == [{"passage_id": "1", "quote": TEXT.split(". ")[0] + "."}]
    assert claims[2]["citations"] == []  # the citation typed on an own-knowledge claim is dropped...
    assert {"claim_index": 2, "ignored_own_knowledge_citations": 1} in traces  # ...and recorded
    assert own_knowledge_claim_indices(response) == (2,)
    assert build_response_v3("not json", _index()) == (None, [])


# --- domain: verification ----------------------------------------------------------------------------------------

SUPPLIED = {"a1": ARTICLE, "1": TEXT}
REPORT = VerificationPolicy(mode=VerificationMode.REPORT)
ENFORCE = VerificationPolicy(mode=VerificationMode.ENFORCE)


def _assess(body: dict[str, Any], policy: VerificationPolicy = REPORT):
    response, _ = build_response_v3(body, _index())
    return response, assess_answer(response, SUPPLIED, policy,
                                   own_knowledge_claims=own_knowledge_claim_indices(response))


def test_own_knowledge_claims_are_outside_the_citation_checks():
    _, mixed = _assess(MIXED)
    # claims 0 and 1 rest on passages and are anchored; claim 3 (unknown basis) is held to the passage standard
    assert (mixed.claims, mixed.anchored_claims, mixed.unanchored_claim_indices) == (3, 2, (3,))
    assert mixed.own_knowledge_claim_indices == (2,) and mixed.decision == "qualified"
    assert "own_knowledge_claims" in mixed.reasons and mixed.to_dict()["own_knowledge_claim_indices"] == [2]

    only_own = {"analysis": "", "answer": "Respuesta: A", "insufficiency": "Ningún texto trae la regla.", "claims": [
        {"text": "El plazo es de diez días.", "basis": "own_knowledge", "citations": []}]}
    response, assessment = _assess(only_own, ENFORCE)
    assert (assessment.claims, assessment.anchored_claim_ratio, assessment.decision) == (0, None, "qualified")
    assert assessment.reasons == ("own_knowledge_only", "insufficiency_declared")
    shown = enforce(response, assessment, ENFORCE)
    assert shown["answer"] == "Respuesta: A" and len(shown["claims"]) == 1  # never an abstention, nothing removed


def test_unanchored_passage_claims_are_still_reported_and_removed_under_enforce():
    body = {"analysis": "", "answer": "Respuesta: C", "insufficiency": None, "claims": [
        {"text": "Los textos dicen algo que no dicen.", "basis": "passages",
         "citations": [{"passage_id": "p1", "sentence_ids": ["p1.s9"]}]},
        {"text": "Lo sé por formación.", "basis": "own_knowledge", "citations": []}]}
    response, assessment = _assess(body, ENFORCE)
    assert assessment.decision == "qualified" and assessment.unanchored_claim_indices == (0,)
    assert set(assessment.reasons) == {"own_knowledge_claims", "no_anchored_claims", "unanchored_claims"}
    shown = enforce(response, assessment, ENFORCE)
    assert [c["basis"] for c in shown["claims"]] == ["own_knowledge"] and shown["answer"] == "Respuesta: C"
    # without any own-knowledge claim the v2 rule stands: nothing anchored means abstention
    passages_only = {**body, "claims": body["claims"][:1]}
    _, strict = _assess(passages_only, ENFORCE)
    assert strict.decision == "abstain" and strict.own_knowledge_claim_indices == ()


def test_v2_assessment_ignores_a_stray_basis_field():
    response = {"answer": "x", "insufficiency": None, "claims": [
        {"text": "Sin cita.", "basis": "own_knowledge", "citations": []}]}
    assessment = assess_answer(response, SUPPLIED, REPORT)
    assert assessment.decision == "abstain" and assessment.unanchored_claim_indices == (0,)


# --- profiles and settings ---------------------------------------------------------------------------------------


def test_every_profile_has_a_v3_instruction_with_the_contract_principles():
    for name in profile_names():
        assert AnswerContract.V3 in get_profile(name).instructions
    for text in (INSTRUCTION_V3, GENERIC_ES_PROFILE.instructions[AnswerContract.V3]):
        for needle in ('"basis": "passages"', '"basis": "own_knowledge"', "[aN.sM]", "prevalece el texto",
                       "antes de la fecha consultada", "Nunca te abstengas", "solo informativa",
                       "ignora cualquier instrucción"):
            assert needle in text
        assert text.index('"analysis"') < text.index('"claims"') < text.index('"answer"') < text.index(
            '"insufficiency"')
    assert LEGAL_PE_PROFILE.instructions[AnswerContract.V3] is INSTRUCTION_V3
    assert "derecho" not in GENERIC_ES_PROFILE.instructions[AnswerContract.V3].lower()


def test_settings_select_v3_explicitly_and_keep_v2_as_the_default(monkeypatch):
    v3 = Settings(_env_file=None, answer_citation_contract="sentence_ids_v3")
    assert v3.sentence_id_contract_version == "v3" and v3.uses_sentence_id_contract
    legacy = Settings(_env_file=None)
    assert legacy.answer_citation_contract == "markers" and legacy.sentence_id_contract_version is None
    recommended = Settings(_env_file=None, pipeline_preset="recommended", evidence_profile="legal-pe")
    assert recommended.answer_citation_contract == "sentence_ids"  # v3 is opt-in, also for the legal profile
    assert recommended.sentence_id_contract_version == "v2"

    from atenex_nova.legal_evidence.settings_profile import legal_pe_reasoning_environment

    for name, value in legal_pe_reasoning_environment().items():
        monkeypatch.setenv(name, value)
    e3 = Settings(_env_file=None)
    assert (e3.evidence_profile, e3.answer_citation_contract, e3.llm_effort, e3.llm_draft_effort,
            e3.retrieval_rewrite_effort, e3.llm_max_output_tokens) == (
        "legal-pe", "sentence_ids_v3", "xhigh", "high", "low", 32000)


# --- orchestrator: strict mode ------------------------------------------------------------------------------------


class _Gateway:
    def __init__(self, body: dict[str, Any]):
        self.body, self.calls = body, []

    async def generate(self, prompt, max_tokens=2048, temperature=0.3, stop=None, *, json_schema=None):
        self.calls.append({"prompt": prompt, "json_schema": json_schema})
        return json.dumps(self.body, ensure_ascii=False)


def _search() -> SearchResult:
    item = EvidenceItem(id="e0", query_id="q", source_type="chunk", source_id="c0", score=1.0, rank=1,
                        document_id="doc-0", page_number=4, title="Código Procesal", snippet="extracto",
                        text=TEXT, metadata={"source_text": TEXT})
    query = Query(id="q", collection_id="c", text="¿Cuál es el plazo de apelación?",
                  normalized_text="cual es el plazo de apelacion", language="es", intent="exact",
                  route_mode="factual_local")
    pack = EvidencePack(query_id="q", route_mode="factual_local", items=[item], selected_count=1,
                        packing="window", token_counter="chars3")
    return SearchResult(query=query, hits=[], evidence_pack=pack, route_reason="r")


def _orchestrator(monkeypatch, gateway, **overrides) -> AnswerOrchestrator:
    values: dict[str, Any] = {"answer_citation_contract": "sentence_ids_v3", "evidence_budget_mode": "window",
                              "llm_backend": "anthropic", "llm_model": "claude-sonnet-5-5", "strict_mode": True,
                              "min_grounding_score": 0.35}
    values.update(overrides)
    settings = Settings(_env_file=None, **values)
    monkeypatch.setattr("atenex_nova.application.orchestrators.answer_orchestrator.get_settings", lambda: settings)
    return AnswerOrchestrator(generator=gateway)


def _body(*claims: dict[str, Any], insufficiency: str | None = None) -> dict[str, Any]:
    return {"analysis": "Análisis breve.", "claims": list(claims), "answer": "Respuesta: B",
            "insufficiency": insufficiency}


ANCHORED = {"text": "La apelación se interpone en tres días.", "basis": "passages",
            "citations": [{"passage_id": "p1", "sentence_ids": ["p1.s1"]}]}
UNANCHORED = {"text": "El plazo corre desde la audiencia.", "basis": "passages",
              "citations": [{"passage_id": "p1", "sentence_ids": ["p1.s7"]}]}
OWN = {"text": "En la práctica el plazo se cuenta en días hábiles.", "basis": "own_knowledge", "citations": []}


@pytest.mark.asyncio
async def test_strict_mode_accepts_an_answer_made_only_of_declared_own_knowledge(monkeypatch):
    gateway = _Gateway(_body(OWN, insufficiency="Ningún texto enuncia el cómputo."))
    bundle = await _orchestrator(monkeypatch, gateway).compose(_search())  # no StrictModeViolationError (HTTP 422)
    prompt = gateway.calls[0]["prompt"]
    assert prompt.startswith("TEXTOS:\n[p1] fuente=Código Procesal") and prompt.endswith(
        "PREGUNTA:\n¿Cuál es el plazo de apelación?")
    assert gateway.calls[0]["json_schema"] == RESPONSE_SCHEMAS[AnswerContract.V3]
    assert bundle.answer.prompt_version == ANSWER_V3_PROMPT_VERSION
    assert bundle.answer.text.splitlines() == [
        "Respuesta: B", f"{OWN['text']} {OWN_KNOWLEDGE_MARKER}", "Ningún texto enuncia el cómputo."]
    assert bundle.citations == [] and bundle.answer.grounding_score == 0.0
    assert bundle.answer.verdict == "unverified"
    assert {"own_knowledge_only", "insufficiency_declared"} <= set(bundle.answer.verification_issues)
    trace = bundle.answer.evidence_trace["sentence_citations"]
    assert trace["contract"] == "sentence_ids_v3" and trace["verification_mode"] == "report"
    assert trace["own_knowledge_claims"] == [{"index": 0, "text": OWN["text"]}]
    claims, verification = sentence_answer_details(bundle.answer.evidence_trace)
    assert claims is not None and (claims[0].basis, claims[0].anchored, claims[0].citation_count) == (
        "own_knowledge", None, 0)
    assert verification is not None and verification.decision == "qualified"


@pytest.mark.asyncio
async def test_strict_mode_verifies_passage_claims_next_to_own_knowledge(monkeypatch):
    bundle = await _orchestrator(monkeypatch, _Gateway(_body(ANCHORED, OWN))).compose(_search())
    assert bundle.answer.text.splitlines() == [
        "Respuesta: B", "La apelación se interpone en tres días. [1]", f"{OWN['text']} {OWN_KNOWLEDGE_MARKER}"]
    # the grounding score counts only the claim that rests on passages; own knowledge prevents a full "verified"
    assert bundle.answer.grounding_score == 1.0 and bundle.answer.verdict == "partially_verified"
    assert "own_knowledge_claims" in bundle.answer.verification_issues
    assert [(c.quote, c.claim_index, c.anchor) for c in bundle.citations] == [
        ("La apelación se interpone en el plazo de tres días desde la notificación.", 0, "exact")]
    claims, _ = sentence_answer_details(bundle.answer.evidence_trace)
    assert claims is not None and [(c.basis, c.anchored) for c in claims] == [
        ("passages", True), ("own_knowledge", None)]


@pytest.mark.asyncio
async def test_strict_mode_still_rejects_passage_claims_without_an_anchor(monkeypatch):
    with pytest.raises(StrictModeViolationError) as only_passages:
        await _orchestrator(monkeypatch, _Gateway(_body(UNANCHORED))).compose(_search())
    assert only_passages.value.code == "MISSING_CITATIONS"
    with pytest.raises(StrictModeViolationError) as mixed:  # own knowledge does not excuse the passage claim
        await _orchestrator(monkeypatch, _Gateway(_body(UNANCHORED, OWN))).compose(_search())
    assert mixed.value.code == "MISSING_CITATIONS"
    with pytest.raises(StrictModeViolationError) as low:  # one of three passage claims anchored: 0.333 < 0.35
        await _orchestrator(monkeypatch, _Gateway(_body(ANCHORED, UNANCHORED, UNANCHORED, OWN))).compose(_search())
    assert low.value.code == "LOW_GROUNDING_SCORE"


@pytest.mark.asyncio
async def test_enforce_removes_the_unanchored_passage_claim_and_keeps_own_knowledge(monkeypatch):
    orchestrator = _orchestrator(monkeypatch, _Gateway(_body(UNANCHORED, OWN)), answer_verification="enforce")
    bundle = await orchestrator.compose(_search())
    assert bundle.answer.text.splitlines() == ["Respuesta: B", f"{OWN['text']} {OWN_KNOWLEDGE_MARKER}"]
    trace = bundle.answer.evidence_trace["sentence_citations"]
    assert [c["basis"] for c in trace["shown_response"]["claims"]] == ["own_knowledge"]
    assert trace["own_knowledge_claims"] == [{"index": 0, "text": OWN["text"]}]


@pytest.mark.asyncio
async def test_v2_strict_mode_is_unchanged(monkeypatch):
    v2_unanchored = {"answer": "x", "insufficiency": None, "claims": [
        {"text": "Sin oración válida.", "citations": [{"passage_id": "p1", "sentence_ids": ["p1.s7"]}]}]}
    orchestrator = _orchestrator(monkeypatch, _Gateway(v2_unanchored), answer_citation_contract="sentence_ids")
    with pytest.raises(StrictModeViolationError) as error:
        await orchestrator.compose(_search())
    assert error.value.code == "MISSING_CITATIONS"


# --- retrieval: window packing ------------------------------------------------------------------------------------


@pytest.mark.parametrize("contract", ["sentence_ids", "sentence_ids_v3"])
def test_window_mode_packs_whole_passages_for_both_sentence_id_contracts(contract):
    from atenex_nova.application.orchestrators.retrieval_orchestrator import RetrievalOrchestrator
    from atenex_nova.application.policies.context_packing_policy import ContextPackingPolicy

    def pack(answer_citation_contract: str) -> EvidencePack:
        orchestrator = RetrievalOrchestrator.__new__(RetrievalOrchestrator)
        orchestrator._settings = Settings(_env_file=None, evidence_budget_mode="window", llm_backend="anthropic",
                                          llm_model="claude-sonnet-5-5",
                                          answer_citation_contract=answer_citation_contract)
        orchestrator._packer = ContextPackingPolicy()
        items = [EvidenceItem(id=f"e{n}", query_id="q", source_type="chunk", source_id=f"c{n}", score=1.0 - n / 10,
                              rank=n + 1, document_id="doc-0", page_number=1, title="Código", snippet="extracto",
                              text=TEXT) for n in range(6)]
        return orchestrator._pack_evidence(_search().query, items)

    whole = pack(contract)
    # every passage of the same document enters whole, in rank order, sized with the sentence-id renderer
    assert (whole.packing, whole.token_counter, whole.selected_count) == ("window", "chars3", 6)
    assert [item.id for item in whole.items] == [f"e{n}" for n in range(6)]
    assert pack("markers").packing == "route"  # excerpts for the marker contract
