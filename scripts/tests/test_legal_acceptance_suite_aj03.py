"""AJ-03 consolidated acceptance suite (plan §8 exit criterion and §11 step 3).

One explicit test per acceptance case, exercising the real runner, evidence
assessor, citation verifier and aggregation functions with synthetic fixtures.
Fixtures are integrity probes, never adjudicated legal gold. Only the external
generation service and the frozen job loader are replaced in the timeout case.

Tests marked ``xfail(strict=True)`` are *expected gaps*: they assert the
behaviour the plan asks for and that the current code does not implement. They
must be reported as gaps, never as passes; a strict xfail turns red as soon as
the gap is closed, so the marker cannot silently outlive the defect.
"""

import copy
import json
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
import run_legal_rank_responses as runner
from adjudicate_legal_controller_reviews import primary as review_primary
from aggregate_legal_additional_reviews import OUTCOMES, summarize
from aggregate_legal_neural_response_reviews import mean_known
from atenex_nova.domain.services.quote_anchor import resolve_quote
from atenex_nova.legal_evidence.application.assess_evidence import assess_evidence
from atenex_nova.legal_evidence.application.build_bundle import build_bundle
from atenex_nova.legal_evidence.application.guard_claim_quote import (
    guard_claim_against_quote,
    guard_response,
)
from atenex_nova.legal_evidence.application.verify_response_citations import (
    verify_response_citations,
)
from atenex_nova.legal_evidence.domain.assessment import EvidencePlan
from atenex_nova.legal_evidence.domain.models import (
    InstrumentVersion,
    LegalPassage,
    TemporalReference,
    TimeWindow,
)
from atenex_nova.legal_evidence.domain.response import (
    DraftCitation,
    ResponseClaim,
    ResponseDraft,
)
from audit_legal_response_reviews_v2 import policy_statuses, whitespace_candidates
from evaluate_legal_evidence import evaluate
from legal_adjudication_integrity import validate_citation_credit
from legal_experiment_core import (
    citation_metrics,
    cost_per_correct,
    covered,
    digest,
    evidence_metrics,
    make_bundle,
    paired_group_bootstrap,
    validate_bundle,
)
from legal_neural_response_review_context import (
    primary as neural_primary,
)
from legal_neural_response_review_context import (
    unobserved_problems,
    validate_unobserved_judgment,
)
from prepare_legal_corpus import atomic_json
from prepare_legal_replay_review import inspect_response

SNAPSHOT, GENERATION = "legal-fixture-snapshot", "generation-1"
TEXT = {
    "a": "No procede la variación de la medida. El plazo para apelar es de 15 días hábiles.",
    "b": "La reparación civil asciende a S/ 10,000.00 soles.",
    "c": "Regla especial: la medida se revisa de oficio cada seis meses.",
    "d": "Excepción: no se revisa de oficio si existe sentencia firme.",
    "x": "Disposición sobre costas procesales sin relación con la consulta.",
}
ALTERNATIVES = (("a", "b"), ("c", "d"))
UNKNOWN_WINDOW = TimeWindow()


# --- fixtures for the three layers under test -------------------------------------------------

def structural_dataset(alternatives=ALTERNATIVES):
    """Input contract of scripts/evaluate_legal_evidence.py (identifier-level runner)."""
    return {"snapshot_id": SNAPSHOT,
            "cases": [{"id": "q", "required_evidence_sets": [list(group) for group in alternatives]}],
            "evidence": [{"id": key, "quote": quote} for key, quote in TEXT.items()]}


def structural_run(retrieved, packed=None, citations=None, snapshot=SNAPSHOT):
    packed = list(retrieved) if packed is None else list(packed)
    if citations is None:
        citations = [{"evidence_id": key, "quote": TEXT[key]} for key in packed]
    return {"case_id": "q", "snapshot_id": snapshot, "retrieved_evidence_ids": list(retrieved),
            "evidence_ids": packed, "citations": citations}


def structural_score(run, dataset=None):
    return evaluate(dataset or structural_dataset(), [run])["per_case"][0]


def span_unit(name):
    """Span/identity contract of legal_experiment_core (CEI/CC of plan §7.8)."""
    start = 100 * "abcdx".index(name)
    return {"id": name, "document_id": "CPP", "source_sha256": "sha-v2024", "extraction_sha256": "ext-1",
            "version_id": "v2024", "start": start, "end": start + len(TEXT[name]), "text": TEXT[name]}


UNITS = {name: span_unit(name) for name in TEXT}
CASE = {"id": "q", "question": "¿Procede variar la medida?", "answerability": "answerable",
        "required_evidence_sets": [list(group) for group in ALTERNATIVES]}


def cei_cc(delivered, case=CASE):
    return evidence_metrics(case, delivered, UNITS)


def legal_passage(name, *, version="v2024", sha="sha-v2024", snapshot=SNAPSHOT, generation=GENERATION,
                  valid_time=UNKNOWN_WINDOW):
    text = TEXT[name]
    return LegalPassage(name, snapshot, generation, InstrumentVersion(version, "CPP", sha, valid_time=valid_time),
                        "ext-1", 0, len(text), text)


def pack(candidates, inventory=None, **kwargs):
    inventory = inventory or {name: legal_passage(name) for name in TEXT}
    return build_bundle(query_id="q", snapshot_id=SNAPSHOT, generation_id=GENERATION,
                        candidates=list(candidates), inventory=inventory, relations=[],
                        count_tokens=lambda passages: 10 * len(passages), tokenizer_id="fixture",
                        token_budget=1000, **kwargs), inventory


def assess(candidates, *, alternatives=ALTERNATIVES, plan_changes=None, inventory=None, **bundle_kwargs):
    bundle, inventory = pack(candidates, inventory, **bundle_kwargs)
    plan = EvidencePlan("q", SNAPSHOT, GENERATION, "review-v1", tuple(frozenset(chain) for chain in alternatives))
    plan = replace(plan, **(plan_changes or {}))
    return assess_evidence(plan=plan, bundle=bundle, inventory=inventory, retrieved_ids=frozenset(candidates))


def gap_kinds(assessment):
    return {gap.kind for chain in assessment.chains for gap in chain.gaps}


def draft_for(bundle, claim_text, passage_id, quote):
    claim = ResponseClaim("c1", claim_text, (DraftCitation(passage_id, quote),))
    return ResponseDraft("q", bundle.content_hash, claim_text, (claim,))


def review_row(case_id="q", **changes):
    row = {"provenance": {"case_id": case_id}, "conclusion_correct": True, "material_error": False,
           "all_material_claims_supported": True, "required_claims_covered": 1, "required_claims_total": 1,
           "overall_supported_correct": True, "technical_complete": True, "technical_problems": [],
           "deployment_success": True, "strict_resolver_sensitivity_primary": True,
           "citations": [], "material_errors": []}
    return {**row, **changes}


@pytest.fixture
def generation_runtime(tmp_path, monkeypatch):
    """The real R response runner with only its service transport and job loader replaced."""
    prepared = tmp_path / "prepared"
    atomic_json(prepared / "manifest.json", {"fixture": True})
    bundle = prepared / "bundle.json"
    atomic_json(bundle, {"bundle": {"passages": []}})
    jobs = [{"case_id": "q", "config_id": f"BGE-FT-s{seed}-e8",
             "rank_config": {"arm": "BGE-FT", "training_seed": seed, "epoch": 8}, "rank_pin": "rp",
             "pack_pin": "pp", "role": "tuning_validation", "repetition": 0, "seed": 418, "bundle_hash": "b",
             "prompt": "question", "prompt_sha256": digest("question"), "expected_prompt_tokens": 286,
             "bundle_path": str(bundle)} for seed in (418, 419)]
    monkeypatch.setattr(runner, "load_jobs", lambda *a: ({"jobs_digest": digest(jobs)}, jobs))
    monkeypatch.setattr(runner, "assert_model", lambda *a: None)
    state = {"calls": []}

    def request(endpoint, body=None):
        if endpoint == "/api/ps":
            return {"models": []}
        state["calls"].append(body)
        if body.get("keep_alive") == 0:
            return {}
        raise TimeoutError("timed out")

    monkeypatch.setattr(runner, "request", request)
    return prepared, tmp_path / "run", state


# --- 1. alternative complete evidence sets: A+B or C+D --------------------------------------------

@pytest.mark.parametrize("delivered,index", [("ab", 0), ("cd", 1)])
def test_alternative_sets_ab_or_cd_each_complete_without_union(delivered, index):
    assert cei_cc([UNITS[k] for k in delivered]) == {"cei": 1, "cc": 1}
    row = structural_score(structural_run(delivered))
    assert row["best_alternative_recall"] == 1
    assert row["complete_set_retrieved"] is row["complete_set_packed"] is row["complete_set_cited"] is True
    assert row["structural_evidence_pass"] is True
    result = assess(delivered)
    assert result.status == "covered_by_plan" and result.covered_alternative_indices == (index,)
    # The other chain is reported as lost, yet it cannot turn a complete chain into a failure.
    assert gap_kinds(result) == {"retrieval_miss"}


# --- 2. partial evidence: CEI partial, CC false ---------------------------------------------------

def test_partial_evidence_gives_partial_cei_and_no_complete_chain():
    # One member of each alternative is half of the best chain, never a union that completes one.
    assert cei_cc([UNITS["a"], UNITS["c"]]) == {"cei": .5, "cc": 0}
    assert cei_cc([UNITS["a"]]) == {"cei": .5, "cc": 0}
    row = structural_score(structural_run("ac"))
    assert row["best_alternative_recall"] == .5
    assert row["complete_set_retrieved"] is row["complete_set_packed"] is row["complete_set_cited"] is False
    assert row["structural_evidence_pass"] is False
    result = assess("ac")
    assert result.status == "incomplete" and result.covered_alternative_indices == ()
    assert gap_kinds(result) == {"retrieval_miss"}


def test_partial_span_overlap_is_not_credit_and_packing_loss_is_located():
    truncated = {**UNITS["b"], "end": UNITS["b"]["end"] - 1}
    assert covered(UNITS["b"], [truncated]) is False
    assert cei_cc([UNITS["a"], truncated]) == {"cei": .5, "cc": 0}
    # Retrieved A+B but only A reached the generator: complete before packing, incomplete after.
    row = structural_score(structural_run("ab", packed="a"))
    assert row["complete_set_retrieved"] is True
    assert row["complete_set_packed"] is row["complete_set_cited"] is False
    assert row["structural_evidence_pass"] is False


# --- 3. duplicate passages are not double-counted -------------------------------------------------

def test_duplicate_passages_are_not_double_counted():
    assert cei_cc([UNITS["a"]] * 10) == {"cei": .5, "cc": 0}
    overlapping = [UNITS["a"], {**UNITS["a"], "id": "a-copy"}, {**UNITS["a"], "start": UNITS["a"]["start"] + 3}]
    assert cei_cc(overlapping) == {"cei": .5, "cc": 0}
    for field in ("retrieved_evidence_ids", "evidence_ids"):
        run = structural_run("ab")
        run[field].append("a")
        with pytest.raises(ValueError, match="Duplicate evidence"):
            structural_score(run)
    # Citing the same evidence twice is two valid anchors but still one evidence unit.
    twice = [{"evidence_id": "a", "quote": TEXT["a"]}] * 2
    row = structural_score(structural_run("ab", citations=twice))
    assert row["citation_text_validity"] == 1 and row["complete_set_cited"] is False
    dataset = {"snapshot_id": SNAPSHOT, "dataset_version": "d", "generation_id": GENERATION,
               "passages": [UNITS["a"]]}
    with pytest.raises(ValueError, match="Duplicate passages"):
        make_bundle(dataset, CASE, [UNITS["a"], UNITS["a"]], "H0", 100, "fixture")
    bundle, _ = pack("aab")
    assert [p.id for p in bundle.passages] == ["a", "b"] and bundle.used_tokens == 20
    with pytest.raises(ValueError, match="Duplicate passage IDs"):
        replace(bundle, passages=(*bundle.passages, bundle.passages[0]))


# --- 4. wrong document version / hash is rejected --------------------------------------------------

@pytest.mark.parametrize("field", ["version_id", "source_sha256", "extraction_sha256", "document_id"])
def test_wrong_version_or_hash_gets_no_evidence_credit(field):
    wrong = {**UNITS["b"], field: "other"}
    assert covered(UNITS["b"], [wrong]) is False
    assert cei_cc([UNITS["a"], wrong]) == {"cei": .5, "cc": 0}
    # An evidence unit whose own identity is unknown can never be matched either.
    assert covered({**UNITS["b"], field: None}, [{**UNITS["b"], field: None}]) is False


def test_wrong_version_or_hash_is_rejected_by_bundle_and_citation_contracts():
    dataset = {"snapshot_id": SNAPSHOT, "dataset_version": "d", "generation_id": GENERATION,
               "passages": [UNITS["a"]]}
    bundle = make_bundle(dataset, CASE, [UNITS["a"]], "H0", 100, "fixture")
    validate_bundle(bundle, dataset)
    stale = copy.deepcopy(bundle)
    stale["passages"][0]["version_id"] = "v2010"
    with pytest.raises(ValueError, match="hash mismatch"):
        validate_bundle(stale, dataset)
    resealed = {k: v for k, v in stale.items() if k != "bundle_hash"}
    with pytest.raises(ValueError, match="not identical to frozen dataset"):
        validate_bundle({**resealed, "bundle_hash": digest(resealed)}, dataset)

    current, inventory = pack("ab")
    old = {**inventory, "a": legal_passage("a", version="v2010", sha="sha-v2010")}
    plan = EvidencePlan("q", SNAPSHOT, GENERATION, "review-v1", (frozenset("ab"),))
    with pytest.raises(ValueError, match="differs from the generation inventory"):
        assess_evidence(plan=plan, bundle=current, inventory=old, retrieved_ids=frozenset("ab"))
    # Same passage id and same text in another version: a draft bound to one cannot be verified on the other.
    other, _ = pack("ab", old)
    assert other.content_hash != current.content_hash
    draft = draft_for(current, "No procede la variación.", "a", "No procede la variación de la medida.")
    location = verify_response_citations(draft, current).claims[0].citations[0].locations[0]
    assert (location.version_id, location.source_sha256) == ("v2024", "sha-v2024")
    with pytest.raises(ValueError, match="another query or evidence bundle"):
        verify_response_citations(draft, other)


def test_version_not_in_force_at_the_event_date_blocks_the_temporal_track():
    repealed = TimeWindow(date(2010, 1, 1), date(2020, 1, 1), provenance_ids=("gazette",))
    inventory = {**{name: legal_passage(name) for name in TEXT}, "a": legal_passage("a", valid_time=repealed)}
    reference = TemporalReference("a", "fact", date(2024, 5, 1), selection_basis_ids=("basis",))
    result = assess("ab", inventory=inventory, plan_changes={"check_temporal_scope": True},
                    temporal_references=[reference])
    assert result.status == "incomplete" and "valid_time_outside" in gap_kinds(result)
    assert assess("ab", inventory=inventory, temporal_references=[reference]).status == "covered_by_plan"


# Gap G1 closed 2026-11-13 (aj03-aj07-closure-v2): a citation that names a version or source hash must name the
# dataset's own; citations without identity fields keep identifier-level scoring (declared in the limitations).
def test_gap_identifier_level_runner_rejects_citation_of_another_version():
    dataset = structural_dataset()
    for item in dataset["evidence"]:
        item.update(version_id="v2024", source_sha256="sha-v2024")
    citations = [{"evidence_id": key, "quote": TEXT[key], "version_id": "v2010", "source_sha256": "sha-v2010"}
                 for key in "ab"]
    row = structural_score(structural_run("ab", citations=citations), dataset)
    assert row["invalid_citations"] and row["structural_evidence_pass"] is False
    same = [{"evidence_id": key, "quote": TEXT[key], "version_id": "v2024", "source_sha256": "sha-v2024"}
            for key in "ab"]
    row = structural_score(structural_run("ab", citations=same), dataset)
    assert row["invalid_citations"] == [] and row["structural_evidence_pass"] is True
    one_field = [{"evidence_id": "a", "quote": TEXT["a"], "source_sha256": "sha-v2010"}]
    assert structural_score(structural_run("ab", citations=one_field), dataset)["invalid_citations"] == ["a"]


def test_identifier_level_runner_declares_its_missing_hash_binding():
    report = evaluate(structural_dataset(), [structural_run("ab")])
    assert "Citation offsets and original-source hashes require dataset preflight" in report["limitations"]


# --- 5. empty retrieved set ------------------------------------------------------------------------

def test_empty_retrieved_set_scores_zero_evidence_and_unknown_citation_precision():
    assert cei_cc([]) == {"cei": 0, "cc": 0}
    row = structural_score(structural_run([]))
    assert row["reciprocal_rank"] == 0 and row["best_alternative_recall"] == 0
    assert row["complete_set_retrieved"] is row["complete_set_packed"] is row["complete_set_cited"] is False
    assert row["structural_evidence_pass"] is False
    # No citation emitted: precision is unknown, never a perfect score.
    assert row["citation_text_validity"] is None
    assert citation_metrics([], [])["anchor_precision"] is None
    result = assess([])
    assert result.status == "incomplete" and gap_kinds(result) == {"retrieval_miss"}
    bundle, _ = pack([])
    assert bundle.passages == () and bundle.used_tokens == 0
    empty = ResponseDraft("q", bundle.content_hash, "No hay evidencia suficiente.", (), "Sin pasajes recuperados")
    assert verify_response_citations(empty, bundle).listed_claims_have_unique_anchors is None
    # A citation emitted against an empty bundle is outside the supplied evidence.
    draft = draft_for(bundle, "No procede.", "a", "No procede la variación de la medida.")
    check = verify_response_citations(draft, bundle)
    assert check.claims[0].citations[0].status == "outside_bundle"
    assert check.listed_claims_have_unique_anchors is False


# --- 6. unanswerable question handling -------------------------------------------------------------

@pytest.mark.parametrize("answerability", ["insufficient", "ambiguous"])
def test_unanswerable_question_has_null_cei_cc_not_zero(answerability):
    case = {**CASE, "answerability": answerability, "required_evidence_sets": []}
    assert cei_cc([UNITS["a"]], case) == {"cei": None, "cc": None}
    assert cei_cc([], case) == {"cei": None, "cc": None}
    with pytest.raises(ValueError, match="Non-answerable"):
        cei_cc([], {**CASE, "answerability": answerability})
    with pytest.raises(ValueError, match="Answerable cases require"):
        cei_cc([], {**CASE, "required_evidence_sets": []})


def test_unanswerable_question_is_never_certified_or_failed_by_structure():
    row = structural_score(structural_run("x", citations=[]), structural_dataset(alternatives=()))
    assert row["best_alternative_recall"] is None
    assert row["complete_set_retrieved"] is row["complete_set_packed"] is row["complete_set_cited"] is None
    assert row["legal_correctness"] is row["primary_success"] is None
    # Without reviewed requirements the assessor answers "unknown": neither sufficient nor insufficient.
    assert assess("x", alternatives=()).status == "unknown"
    bundle, _ = pack("x")
    abstention = ResponseDraft("q", bundle.content_hash, "No se puede responder.", (), "Falta la fecha del hecho")
    assert abstention.content_hash != replace(abstention, insufficiency=None).content_hash
    check = verify_response_citations(abstention, bundle)
    assert check.listed_claims_have_unique_anchors is None and check.legal_correctness == "not_evaluated"


# Defect D1 (fixed 2026-11-11): score_case used to emit reciprocal_rank=0 and structural_evidence_pass=False
# for a non-answerable case; both are now null (plan §7.8).
def test_gap_identifier_level_runner_keeps_unanswerable_rank_and_pass_null():
    row = structural_score(structural_run("x", citations=[]), structural_dataset(alternatives=()))
    assert row["reciprocal_rank"] is None and row["structural_evidence_pass"] is None


# Gap G2 closed 2026-11-13 (aj03-aj07-closure-v2): the runner reads the response's insufficiency statement.
def test_gap_identifier_level_runner_measures_insufficiency_detection():
    run = {**structural_run("x", citations=[]), "insufficiency": "Falta la fecha del hecho"}
    row = structural_score(run, structural_dataset(alternatives=()))
    assert row["insufficiency_declared"] is True and row["insufficiency_detected"] is True
    missed = structural_score({**run, "insufficiency": "  "}, structural_dataset(alternatives=()))
    assert missed["insufficiency_declared"] is False and missed["insufficiency_detected"] is False
    hedge = structural_score({**structural_run("ab"), "insufficiency": "Falta un hecho"})
    assert hedge["insufficiency_declared"] is True and hedge["insufficiency_detected"] is None
    absent = structural_score(structural_run("ab"))
    assert absent["insufficiency_declared"] is None and absent["insufficiency_detected"] is None


# --- 7. fabricated citation (quote not in passage) -------------------------------------------------

@pytest.mark.parametrize("citation", [
    {"evidence_id": "a", "quote": "La medida se varía automáticamente a los 30 días."},  # invented text
    {"evidence_id": "inventado", "quote": TEXT["a"]},                                    # invented source
    {"evidence_id": "a", "quote": TEXT["b"]},                                            # real text, wrong source
    {"evidence_id": "x", "quote": TEXT["x"]},                                            # real but not supplied
    {"evidence_id": "a", "quote": "   "},                                                # blank quote
])
def test_fabricated_citation_is_rejected(citation):
    good = {"evidence_id": "b", "quote": TEXT["b"]}
    row = structural_score(structural_run("ab", citations=[citation, good]))
    assert row["invalid_citations"] == [citation["evidence_id"]]
    assert row["citation_text_validity"] == .5 and row["structural_evidence_pass"] is False
    passages = [{"id": key, "text": TEXT[key]} for key in "ab"]
    metrics = citation_metrics([{"passage_id": citation["evidence_id"], "quote": citation["quote"]},
                                {"passage_id": "b", "quote": TEXT["b"]}], passages)
    assert metrics["anchor_precision"] == .5 and metrics["invalid_citation_indices"] == [0]
    bundle, _ = pack("ab")
    check = verify_response_citations(
        draft_for(bundle, "Afirmación.", citation["evidence_id"], citation["quote"]), bundle, allow_whitespace=True)
    assert check.claims[0].citations[0].status in {"invalid_quote", "outside_bundle"}
    assert check.claims[0].citations[0].locations == ()
    assert check.listed_claims_have_unique_anchors is False


def test_review_contract_gives_no_credit_to_an_invalid_anchor():
    cite = {"anchor_status": "invalid", "support": "full"}
    with pytest.raises(ValueError, match="cannot receive citation credit"):
        validate_citation_credit({"citations": [cite]})
    validate_citation_credit({"citations": [{**cite, "support": "none"}]})


# --- 8/9. inverted negation, changed deadline and changed amount -----------------------------------

ALTERED_QUOTES = [
    ("a", "Procede la variación de la medida.", "negation removed"),
    ("a", "Sí procede la variación de la medida.", "negation inverted"),
    ("d", "Excepción: se revisa de oficio si existe sentencia firme.", "negation removed"),
    ("a", "El plazo para apelar es de 10 días hábiles.", "deadline changed"),
    ("a", "El plazo para apelar es de 15 días naturales.", "deadline unit changed"),
    ("a", "El plazo para apelar es de 15 dias hábiles.", "accent changed"),
    ("b", "La reparación civil asciende a S/ 1,000.00 soles.", "amount changed"),
    ("b", "La reparación civil asciende a S/ 10.000,00 soles.", "amount punctuation changed"),
    ("b", "La reparación civil asciende a US$ 10,000.00 soles.", "currency changed"),
]


@pytest.mark.parametrize("source,quote,fault", ALTERED_QUOTES, ids=[f"{s}-{f}" for s, _, f in ALTERED_QUOTES])
def test_quote_with_inverted_negation_changed_deadline_or_amount_is_rejected(source, quote, fault):
    assert resolve_quote(TEXT[source], quote, allow_whitespace=True) == ()
    row = structural_score(structural_run("abcd", citations=[{"evidence_id": source, "quote": quote}]))
    assert row["invalid_citations"] == [source] and row["citation_text_validity"] == 0
    assert row["structural_evidence_pass"] is False
    passages = [{"id": key, "text": TEXT[key]} for key in "abcd"]
    assert citation_metrics([{"passage_id": source, "quote": quote}], passages)["anchor_precision"] == 0
    bundle, _ = pack("abcd")
    check = verify_response_citations(draft_for(bundle, quote, source, quote), bundle, allow_whitespace=True)
    assert check.claims[0].citations[0].status == "invalid_quote"
    # The reviewers' all-whitespace policy cannot repair it either: no candidate, only "invalid".
    assert whitespace_candidates(TEXT[source], quote) == 0
    assert policy_statuses("invalid", 0) == {"invalid"}


INVERTED_CLAIMS = [
    ("a", "No procede la variación de la medida.", "Sí procede la variación de la medida.", "negation"),
    ("a", "El plazo para apelar es de 15 días hábiles.", "El plazo para apelar es de 30 días hábiles.",
     "deadline"),
    ("b", "La reparación civil asciende a S/ 10,000.00 soles.", "La reparación civil asciende a S/ 90,000.00.",
     "amount"),
]


@pytest.mark.parametrize("source,quote,claim,fault", INVERTED_CLAIMS, ids=[c[3] for c in INVERTED_CLAIMS])
def test_real_quote_never_certifies_a_claim_that_contradicts_it(source, quote, claim, fault):
    """Automatic layer: anchors only. It must stay explicitly unevaluated, never a pass."""
    bundle, _ = pack("ab")
    check = verify_response_citations(draft_for(bundle, claim, source, quote), bundle)
    assert check.claims[0].citations[0].status == "exact"
    assert check.claims[0].semantic_support == "not_evaluated"
    assert check.legal_correctness == check.prose_claim_coverage == "not_evaluated"
    metrics = citation_metrics([{"passage_id": source, "quote": quote}], [{"id": source, "text": TEXT[source]}])
    assert metrics["anchor_precision"] == 1 and metrics["claim_support_precision"] is None
    row = structural_score(structural_run("ab"))
    assert row["structural_evidence_pass"] is True
    assert row["claim_support"] is row["legal_correctness"] is row["primary_success"] is None
    # Review layer: once a reviewer records the material error, valid anchors cannot rescue the outcome.
    assert review_primary(review_row(material_error=True)) is False
    assert review_primary(review_row(conclusion_correct=False)) is False
    assert review_primary(review_row(all_material_claims_supported=False)) is False


# Gap G3, partly closed 2026-11-11 (AJ-06): the deterministic guard flags these three literal cases because
# a number or a listed polarity marker differs between claim and quote. A flag is a review warning, never a
# support or correctness judgement, so ``semantic_support`` stays "not_evaluated".
@pytest.mark.parametrize("source,quote,claim,fault", INVERTED_CLAIMS, ids=[c[3] for c in INVERTED_CLAIMS])
def test_guard_flags_contradicting_claim_with_real_quote_when_a_number_or_marker_differs(source, quote, claim, fault):
    bundle, _ = pack("ab")
    draft = draft_for(bundle, claim, source, quote)
    report = guard_response(draft, bundle)
    expected = {"negation": "polarity_marker_only_in_quote"}.get(fault, "claim_number_absent_from_quote")
    assert [w.kind for _, _, w in report.warnings] == [expected] and report.needs_review is True
    assert report.checks[0].result.quote_anchor == "exact"
    assert report.judgement == "not_a_correctness_judgement" and report.absence_of_warnings_is_support is False
    assert report.semantic_support == report.legal_correctness == "not_evaluated"
    assert verify_response_citations(draft, bundle).claims[0].semantic_support == "not_evaluated"
    # The literal claim raises nothing, which is still not an approval.
    assert guard_response(draft_for(bundle, quote, source, quote), bundle).warnings == ()


SEMANTIC_ONLY_CLAIMS = [
    ("c", "la medida se revisa de oficio cada seis meses",
     "La medida queda exenta de revisión de oficio durante seis meses.", "antonym without a listed marker"),
    ("a", "El plazo para apelar es de 15 días hábiles.", "El plazo para apelar es de 15 días naturales.",
     "deadline unit changed"),
    ("a", "El plazo para apelar es de 15 días hábiles.", "El fiscal dispone de 15 días hábiles para apelar.",
     "subject added"),
]


@pytest.mark.xfail(strict=True, reason=(
    "GAP (G3 residual): a claim that contradicts or extends its literal quote without changing a number or a "
    "listed polarity marker (antonym, changed unit, added subject) raises no automatic warning. The guard is "
    "surface-only; semantic support stays with the double review."))
@pytest.mark.parametrize("source,quote,claim,fault", SEMANTIC_ONLY_CLAIMS, ids=[c[3] for c in SEMANTIC_ONLY_CLAIMS])
def test_gap_guard_detects_semantic_change_without_a_number_or_marker_difference(source, quote, claim, fault):
    assert guard_claim_against_quote(claim, quote, TEXT[source]).warnings != ()


def test_strict_resolver_rejects_regrouped_digits_in_amounts_and_numerals():
    text = "Los incisos 1 2 y 3 fijan S/ 1 500 2 000 soles."
    for quote in ("incisos 12 y 3", "S/ 15 002 000 soles"):
        assert resolve_quote(text, quote, allow_whitespace=True) == ()
    assert len(resolve_quote(text, "incisos 1  2 y 3", allow_whitespace=True)) == 1


@pytest.mark.parametrize("quote,groups", [("incisos 12 y 3", "12 3"), ("S/ 15 002 000 soles", "15 002 000")])
def test_guard_flags_regrouped_digits_that_the_all_whitespace_policy_admits(quote, groups):
    text = "Los incisos 1 2 y 3 fijan S/ 1 500 2 000 soles."
    assert policy_statuses("invalid", whitespace_candidates(text, quote)) != {"invalid"}  # policy unchanged (G4)
    result = guard_claim_against_quote(quote, quote, text)
    assert result.quote_anchor == "all_whitespace_only"
    assert [(w.kind, w.token) for w in result.warnings] == [("quote_digit_regrouping", groups)]


@pytest.mark.xfail(strict=True, reason=(
    "GAP (G4, still open in the policy): the reviewers' all-whitespace policy "
    "(audit_legal_response_reviews_v2.policy_statuses) admits 'whitespace_only' for a quote that regroups "
    "digits across numbers ('1 2' -> '12', '1 500 2 000' -> '15 002 000'). The audit flags it as a "
    "resegmentation difference for the coordinator instead of rejecting it. The AJ-06 guard raises "
    "quote_digit_regrouping for it (test above) but the frozen audit policy itself was not changed."))
@pytest.mark.parametrize("quote", ["incisos 12 y 3", "S/ 15 002 000 soles"])
def test_gap_all_whitespace_review_policy_rejects_regrouped_digits(quote):
    text = "Los incisos 1 2 y 3 fijan S/ 1 500 2 000 soles."
    assert policy_statuses("invalid", whitespace_candidates(text, quote)) == {"invalid"}


# --- 10. different snapshot id is rejected ---------------------------------------------------------

def test_different_snapshot_is_rejected_at_every_layer():
    with pytest.raises(ValueError, match="snapshot differs"):
        structural_score(structural_run("ab", snapshot="legal-other-snapshot"))
    dataset = {"snapshot_id": SNAPSHOT, "dataset_version": "d", "generation_id": GENERATION,
               "passages": [UNITS["a"]]}
    bundle = make_bundle(dataset, CASE, [UNITS["a"]], "H0", 100, "fixture")
    for field in ("snapshot_id", "generation_id"):
        with pytest.raises(ValueError, match="Mixed snapshot or generation"):
            validate_bundle(bundle, {**dataset, field: "other"})
    for field in ("snapshot_id", "generation_id"):
        with pytest.raises(ValueError, match="identities differ"):
            assess("ab", plan_changes={field: "other"})
    foreign = {**{name: legal_passage(name) for name in TEXT}, "b": legal_passage("b", snapshot="legal-other-snapshot")}
    with pytest.raises(ValueError, match="Mixed snapshot or generation"):
        pack("ab", foreign)
    packed, inventory = pack("ab")
    with pytest.raises(ValueError, match="Mixed evidence generations"):
        replace(packed, passages=(*packed.passages, legal_passage("c", snapshot="legal-other-snapshot")))
    plan = EvidencePlan("q", SNAPSHOT, GENERATION, "review-v1", (frozenset("ab"),))
    with pytest.raises(ValueError, match="Inventory identity or generation differs"):
        assess_evidence(plan=plan, bundle=packed, inventory={**inventory, "x": foreign["b"]},
                        retrieved_ids=frozenset("ab"))


# --- 11. timeout is a technical failure, not a legal error -----------------------------------------

def test_timeout_is_recorded_as_technical_failure_not_legal_error(generation_runtime):
    prepared, output, state = generation_runtime
    with pytest.raises(RuntimeError, match="stop before further generation"):
        runner.execute(prepared, "pin", output)
    path = output / "responses/BGE-FT-s418-e8/q-r0.json"
    row = json.loads(path.read_text())
    assert row["status"] == "failed" and row["error"] == "TimeoutError: timed out"
    assert row["response"] is None and row["raw_response"] is None and row["complete_generation"] is False
    assert row["technical_complete"] is False and "runner_failure" in row["technical_problems"]
    # The legal outcome stays unknown and no cost is invented for the failed request.
    assert row["legal_correctness"] is None and row["primary_success"] is None and row["cost_usd"] is None
    assert row["citation_metrics"]["anchor_precision"] is None
    assert type(row["wall_seconds"]) is float and row["wall_seconds"] >= 0
    assert inspect_response(row)[2][:2] == ["runner_failure", "generation_not_complete"]
    # The physical attempt stays in the denominator and is never silently repeated.
    attempts = [json.loads(line) for line in (output / "attempts.jsonl").read_text().splitlines()]
    assert [a["job"]["config_id"] for a in attempts] == ["BGE-FT-s418-e8"]
    with pytest.raises(ValueError, match="cannot be skipped"):
        runner.execute(prepared, "pin", output)
    assert len([c for c in state["calls"] if c.get("keep_alive") != 0]) == 1
    assert not list(output.glob("completion-*.json")) and not (output / "freeze.json").exists()


@pytest.mark.parametrize("problems", [["interrupted_response_unobserved"],
                                      ["interrupted_transport_response_unobserved"],
                                      ["user_stop_response_unobserved"]])
def test_unobserved_response_keeps_legal_judgment_unknown_in_review(problems):
    assert unobserved_problems(problems)
    unknown = review_row(conclusion_correct=None, material_error=None, all_material_claims_supported=None,
                         overall_supported_correct=None, required_claims_covered=0, technical_complete=False,
                         technical_problems=problems, deployment_success=False)
    assert neural_primary(unknown) is None
    for field, invented in (("material_error", True), ("conclusion_correct", False),
                            ("overall_supported_correct", False)):
        with pytest.raises(ValueError, match="must retain unknown legal judgments"):
            validate_unobserved_judgment({**unknown, field: invented})
    # Aggregation: a technical failure and an unknown legal outcome, not a legal error.
    outcomes = summarize([unknown])["outcomes"]
    assert outcomes["technical_complete"] == {"true": 0, "false": 1, "unknown": 0,
                                              "true_fraction_of_all_outputs": 0}
    assert (outcomes["overall_supported_correct"]["false"], outcomes["overall_supported_correct"]["unknown"]) == (0, 1)
    assert (outcomes["material_error"]["true"], outcomes["material_error"]["unknown"]) == (0, 1)
    assert outcomes["deployment_success"]["false"] == 1


def test_timeout_is_not_mislabelled_as_prompt_token_mismatch(generation_runtime):
    # Fixed 2026-11-12 (D2): an unobserved request is labelled as such and still stops the run.
    prepared, output, _ = generation_runtime
    with pytest.raises(RuntimeError, match="context discrepancy"):
        runner.execute(prepared, "pin", output)
    row = json.loads((output / "responses/BGE-FT-s418-e8/q-r0.json").read_text())
    assert "prompt_token_preflight_mismatch" not in row["technical_problems"]
    assert "prompt_context_unobservable" in row["technical_problems"]


# --- 12. zero hits ---------------------------------------------------------------------------------

def test_zero_retrieval_hits_score_zero_and_stay_in_the_denominator():
    assert cei_cc([UNITS["x"]]) == {"cei": 0, "cc": 0}
    row = structural_score(structural_run("x"))
    assert row["reciprocal_rank"] == 0 and row["best_alternative_recall"] == 0
    assert row["complete_set_retrieved"] is False and row["structural_evidence_pass"] is False
    # The distractor's own quote is a valid anchor: anchor validity is not evidence sufficiency.
    assert row["citation_text_validity"] == 1 and row["invalid_citations"] == []
    result = assess("x")
    assert result.status == "incomplete" and result.covered_alternative_indices == ()


def test_zero_correct_answers_do_not_produce_a_zero_cost_or_a_perfect_score():
    assert cost_per_correct(10, 0) is None
    assert cost_per_correct(0, 0) is None
    rows = [review_row(f"q{i}", conclusion_correct=False, overall_supported_correct=False,
                       deployment_success=False, strict_resolver_sensitivity_primary=False) for i in range(3)]
    primary = summarize(rows)["outcomes"]["overall_supported_correct"]
    assert primary == {"true": 0, "false": 3, "unknown": 0, "true_fraction_of_all_outputs": 0}
    assert summarize([])["outcomes"]["overall_supported_correct"]["true_fraction_of_all_outputs"] is None
    pairs = [{"group_id": f"g{i}", "a": {"cc": 0}, "b": {"cc": 0}} for i in range(3)]
    result = paired_group_bootstrap(pairs, "a", "b", "cc", repetitions=50)
    assert result["difference"] == 0 and result["ci95"] == [0, 0] and result["confirmatory"] is False


# --- 13. null correctness is never aggregated as 0 or 1 --------------------------------------------

def test_structural_runner_never_turns_missing_correctness_into_a_score():
    report = evaluate(structural_dataset(), [structural_run("ab")])
    assert report["primary_metric"] is None and report["legal_quality_status"] == "Planned"
    assert report["evaluation_kind"] == "structural_evidence_only"
    row = report["per_case"][0]
    assert row["structural_evidence_pass"] is True
    assert row["legal_correctness"] is row["primary_success"] is row["claim_support"] is None
    metrics = citation_metrics([{"passage_id": "a", "quote": TEXT["a"]}], [{"id": "a", "text": TEXT["a"]}])
    assert metrics["claim_support_precision"] is metrics["material_claim_coverage"] is None
    assert metrics["strict_applicability_correct_rate"] is None
    assert cost_per_correct(None, 3) is None


def test_null_review_judgment_is_neither_success_nor_failure():
    assert review_primary(review_row()) is True
    for field in ("conclusion_correct", "material_error", "all_material_claims_supported"):
        assert review_primary(review_row(**{field: None})) is None
    # A known failure still fails even when another component is unknown.
    assert review_primary(review_row(conclusion_correct=None, material_error=True)) is False
    rows = [review_row("q1"), review_row("q2", overall_supported_correct=False),
            review_row("q3", overall_supported_correct=None), review_row("q4", overall_supported_correct=None)]
    outcome = summarize(rows)["outcomes"]["overall_supported_correct"]
    assert (outcome["true"], outcome["false"], outcome["unknown"]) == (1, 1, 2)
    assert outcome["true"] + outcome["false"] + outcome["unknown"] == len(rows)
    # The only ratio reported is an explicit lower bound over all outputs; the unknown count is
    # published next to it, so the upper bound (unknowns as successes) is never claimed.
    lower, upper = outcome["true"] / len(rows), (outcome["true"] + outcome["unknown"]) / len(rows)
    assert outcome["true_fraction_of_all_outputs"] == lower < upper
    assert set(summarize(rows)["outcomes"]) == set(OUTCOMES)


def test_null_outcomes_are_not_imputed_in_means_or_paired_differences():
    assert mean_known([1, None, 0]) is None
    assert mean_known([]) is None
    assert mean_known([1, 0]) == .5
    pairs = [{"group_id": "g1", "a": {"ok": 0}, "b": {"ok": 1}},
             {"group_id": "g2", "a": {"ok": None}, "b": {"ok": 1}},
             {"group_id": "g3", "a": {"ok": 1}, "b": {"ok": None}}]
    result = paired_group_bootstrap(pairs, "a", "b", "ok", repetitions=50)
    # Imputing null as 0 would give (1 + 1 - 1) / 3; imputing it as 1 would give (1 + 0 + 0) / 3.
    assert result["difference"] == 1 and (result["groups"], result["cases"]) == (1, 1)
    unknown = [{"group_id": "g", "a": {"ok": None}, "b": {"ok": None}}]
    assert paired_group_bootstrap(unknown, "a", "b", "ok") == {
        "difference": None, "ci95": None, "groups": 0, "cases": 0}
