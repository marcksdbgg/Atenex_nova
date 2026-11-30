"""AJ-05 adapters: gold-free case inputs, registry bindings and v2 rendering."""

import json
import os
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
from evaluate_legal_e0_temporal_v2 import compare, covered_units, names_article_or_norm
from legal_temporal_v2 import (
    case_selection,
    manifest_bindings,
    project_case_inputs,
    question_events,
    registry_bindings,
    render_temporal_v2,
    validate_case_inputs,
)
from pack_legal_e0_temporal import render_temporal
from pack_legal_e0_temporal_v2 import CONFIGURATIONS

from atenex_nova.legal_evidence.application.build_bundle import build_bundle
from atenex_nova.legal_evidence.domain.models import InstrumentVersion, LegalPassage
from atenex_nova.legal_evidence.domain.temporal_resolution import (
    ABLATION_ALL_EVENTS,
    ABLATION_NAIVE_FACT,
    CONSERVATIVE,
    resolve_candidates,
)

ROOT = Path(os.environ.get("ATENEX_JURIDICO_ROOT", "/mnt/ssd/Investigación en Derecho/Atenex-juridico"))
needs_corpus = pytest.mark.skipif(
    not (ROOT / "experiments/e0-cpp268-local-inventory-v2/store").exists(),
    reason="legal research artefacts are not available")


def mention(mid, kind, mode, iso, precision="day"):
    return {"id": mid, "type": kind, "assertion_mode": mode, "anchor": {"quote": mid},
            "date": {"literal": iso, "iso_date": iso, "precision": precision, "anchor": None}}


QUERY = {"case_id": "c", "question": "q", "temporal_mentions": [
    mention("m1", "alleged_fact", "stipulated_hypothesis", "2023-11-15"),
    mention("m2", "initial_detention_decision_hearing", "stipulated_hypothesis", "2023-11-24"),
    mention("m3", "publication_reference", "asserted_in_question", "2023-11-22"),
    mention("m4", "appeal_filing", "stipulated_hypothesis", None, "unknown"),
    mention("m5", "appeal_decision", "prospective_hypothesis", "2023-11-24"),
    mention("m6", "detention_order", "disputed_proposition", "2023-11-21"),
]}


def registry():
    def unit(uid, start, end, quote):
        return {"unit_id": uid, "source_sha256": "dl1585", "extraction_sha256": "x",
                "raw_char_start": start, "raw_char_end": end, "quote": quote}

    def group(gid, subject, role, onset=None, observed=None):
        return {"group_id": gid, "fact_id": gid, "subject_unit_id": subject, "temporal_role": role,
                "required_all_of_unit_ids": [subject], "observed_date": observed,
                "formal_onset_candidate": onset, "date_arithmetic": None, "end_date": None,
                "end_status": "unknown", "applicability_to_case": "unknown",
                "hard_filter_allowed": False, "overwrite_valid_time": False}

    return {
        "evidence_units": [unit("ART3", 0, 10, "ARTICULO 3"), unit("FINAL1", 10, 20, "VIGENCIA 1")],
        "identities": [
            {"unit_id": "ART3", "container_instrument": "pe:dl:1585",
             "documentary_role": "quoted", "target_instrument_or_article": "pe:cpp:957:268"},
            {"unit_id": "FINAL1", "container_instrument": "pe:dl:1585",
             "documentary_role": "outer_disposition", "target_instrument_or_article": None}],
        "groups": [group("G-ART3", "ART3", "amendment_commencement_candidate", "2023-11-23"),
                   group("G-FINAL1", "FINAL1", "formal_commencement_rule")]}


def passage(pid, start, text):
    return LegalPassage(pid, "s", "g", InstrumentVersion("v", "unknown", "dl1585"), "x",
                        start, start + len(text), text)


PASSAGES = (passage("anchor", 0, "ARTICULO 3"), passage("window", 5, "ULO 3VIGEN"),
            passage("rule", 10, "VIGENCIA 1"))


def test_case_projection_drops_everything_but_identity_and_dates():
    dataset = {"cases": [{"id": "c", "fact_date": "2023-11-15", "facts": {},
                          "acceptable_answer": "gold", "alternative_complete_evidence_sets": [["u"]]}]}
    cases = project_case_inputs(dataset)
    assert cases == [{"id": "c", "fact_date": "2023-11-15", "facts": {}}]
    document = {"answer_gold": False, "fields": ["id", "fact_date", "facts"], "cases": cases}
    assert validate_case_inputs(document) == {"c": cases[0]}
    for broken in ({**document, "answer_gold": True},
                   {**document, "cases": [{**cases[0], "acceptable_answer": "gold"}]},
                   {**document, "cases": cases * 2},
                   {**document, "cases": [{**cases[0], "facts": ["x"]}]}):
        with pytest.raises(ValueError):
            validate_case_inputs(broken)


def test_only_stipulated_fully_dated_mapped_mentions_become_alternative_events():
    events = question_events(QUERY)
    assert [(e.kind, e.event_date.isoformat(), e.basis_id) for e in events] == [
        ("fact", "2023-11-15", "question.mention:m1"),
        ("decision", "2023-11-24", "question.mention:m2")]


def test_case_dates_select_and_question_mentions_never_do():
    selected = case_selection({"id": "c", "fact_date": "2023-11-15", "facts": {}}, QUERY)
    assert selected.status == "selected" and selected.primary.basis_id == "case.fact_date"
    assert [(c.kind, c.event_date) for c in selected.candidates] == [
        ("fact", date(2023, 11, 15)), ("decision", date(2023, 11, 24))]
    unknown = case_selection({"id": "c", "fact_date": None, "facts": None}, QUERY)
    assert unknown.status == "unknown" and not unknown.filtering_enabled
    assert len(unknown.candidates) == 2


def test_registry_bindings_keep_scope_role_and_missing_authorisation():
    bindings = registry_bindings(registry(), PASSAGES)
    anchor, = bindings["anchor"]
    assert anchor.valid_time.start == date(2023, 11, 23) and anchor.valid_time.end is None
    assert anchor.valid_time.provenance_ids == ("G-ART3", "ART3")
    assert anchor.scope_complete and not anchor.hard_filter_allowed and not anchor.transitional
    assert (anchor.instrument_id, anchor.governing_event_kinds) == ("pe:cpp:957:268", ())
    assert [(b.basis_id, b.scope_complete, b.transitional, b.has_interval) for b in bindings["window"]] == [
        ("G-ART3", False, False, True), ("G-FINAL1", False, True, False)]
    rule, = bindings["rule"]
    assert rule.transitional and not rule.has_interval and rule.instrument_id == "pe:dl:1585"
    broken = registry()
    broken["groups"][0]["end_date"] = "2024-01-01"
    with pytest.raises(ValueError, match="unknown end dates"):
        registry_bindings(broken, PASSAGES)


def test_reviewed_metadata_without_authorisation_only_flags_and_ablations_measure_the_loss():
    bindings = registry_bindings(registry(), PASSAGES)
    selection = case_selection({"id": "c", "fact_date": "2023-11-15", "facts": {}}, QUERY)
    ids = [p.id for p in PASSAGES]
    conservative = resolve_candidates(ids, bindings, selection, policy=CONSERVATIVE)
    assert conservative.filtered_ids == () and conservative.kept_ids == tuple(ids)
    flagged = {d.passage_id: d.reasons for d in conservative.decisions if d.action == "flag"}
    assert "hard_filter_not_authorised_by_reviewed_metadata" in flagged["anchor"]
    assert "regime_unknown" in flagged["anchor"] and "alternative_event_not_outside" in flagged["anchor"]
    naive = resolve_candidates(ids, bindings, selection, policy=ABLATION_NAIVE_FACT)
    assert naive.filtered_ids == ("anchor",)   # the window holds a transitional rule: retained
    events = resolve_candidates(ids, bindings, selection, policy=ABLATION_ALL_EVENTS)
    assert events.filtered_ids == ()           # the hearing of 24/11 is not outside


def test_rendering_is_byte_identical_to_v1_without_event_and_charged_when_selected():
    unknown = case_selection({"id": "c", "fact_date": None, "facts": {}}, QUERY)
    assert render_temporal_v2(PASSAGES, registry(), QUERY, unknown) == render_temporal(
        PASSAGES, registry(), QUERY)
    selected = case_selection({"id": "c", "fact_date": "2023-11-15", "facts": {}}, QUERY)
    rendered = render_temporal_v2(PASSAGES, registry(), QUERY, selected)
    context = json.loads(rendered.split("CONTEXTO TEMPORAL:\n", 1)[1])
    assert context["question_data"]["governing_event"] == {
        "kind": "fact", "date": "2023-11-15", "basis": "case.fact_date",
        "alternatives": [["decision", "2023-11-24"]]}
    assert context["question_data"]["selected_law"] == "unknown"
    assert context["limits"]["case_applicability"] == "unknown"
    onset = next(row for row in context["documentary_dates"] if row["formal_onset_candidate"])
    assert onset["case_comparison"] == [
        ["fact", "2023-11-15", "before_formal_onset_candidate"],
        ["decision", "2023-11-24", "on_or_after_formal_onset_candidate"]]
    assert len(rendered) > len(render_temporal(PASSAGES, registry(), QUERY))


def test_manifest_edition_labels_are_flags_not_bounds():
    manifest = {"documents": [
        {"document_id": "MINJUS-CRPA-2018", "source_sha256": "old",
         "edition_status": "superseded_edition_of_norm_in_force",
         "applicability_period": {"text_version_date": "2019-06"}},
        {"document_id": "EP-70003", "source_sha256": "cpp",
         "applicability_period": {"text_version_date": "2026-07-21"}}]}
    passages = [{"id": "a", "source_sha256": "old"}, {"id": "b", "source_sha256": "cpp"},
                {"id": "c", "source_sha256": "absent"}]
    bindings = manifest_bindings(manifest, passages, lambda p: p["source_sha256"])
    assert set(bindings) == {"a", "b"}
    assert bindings["a"][0].superseded_edition and bindings["a"][0].edition_date is None
    assert bindings["b"][0].edition_date == date(2026, 7, 21)
    assert not any(b.has_interval for rows in bindings.values() for b in rows)


def test_sealed_configuration_ids_keep_v1_treatment():
    assert CONFIGURATIONS["E0-TIME"] == {"base": "E0-MULTI", "expand": False, "temporal": "v1",
                                         "relations": "frozen", "replays": "temporal"}
    assert CONFIGURATIONS["E0-FULL"]["temporal"] == "v1" and CONFIGURATIONS["E0-FULL"]["relations"] == "frozen"
    assert CONFIGURATIONS["E0-LINKS"]["relations"] == "frozen"
    v2 = {arm for arm, config in CONFIGURATIONS.items() if config.get("temporal") == "v2"
          or config["relations"] == "resolved"}
    assert all("-v2" in arm for arm in v2) and "E0-TIME-v2" in v2
    assert CONFIGURATIONS["E0-TIME-v2"]["policy"] is CONSERVATIVE
    assert CONFIGURATIONS["E0-FULL-v2"]["policy"] is CONSERVATIVE


@pytest.mark.parametrize(("question", "expected"), [
    ("¿Qué exige el artículo 268 del CPP?", True), ("Según 156.2, ¿debe probarse la norma?", True),
    ("Compara el art 3 del DL 1585", True), ("Bajo el numeral 3, ¿qué plazo rige?", True),
    ("¿Mi apelación ya es extemporánea hoy?", False),
    ("Una persona de 24 años recibe seis años de prisión", False),
])
def test_article_or_norm_number_detection(question, expected):
    assert names_article_or_norm(question) is expected


def test_unit_level_losses_and_gains_are_reported_per_pair():
    units = {"u1": {"spans": [{"document_id": "d", "source_sha256": "s", "extraction_sha256": "x",
                               "start": 0, "end": 10}]},
             "u2": {"spans": [{"document_id": "d", "source_sha256": "s", "extraction_sha256": "x",
                               "start": 20, "end": 30}]}}
    case = {"alternative_complete_evidence_sets": [["u1", "u2"]]}
    selected = [{"document_id": "d", "source_sha256": "s", "extraction_sha256": "x",
                 "version_id": "s", "start": 0, "end": 12}]
    assert covered_units(case, selected, units) == ["u1"]

    def row(covered_ids, cei, removed=(), packed=("p",)):
        return {"case_id": "c", "answerability": "answerable", "has_fact_date": True,
                "covered_unit_ids": list(covered_ids), "packed_passage_ids": list(packed),
                "packed_coverage": {"cei": cei, "cc": int(cei == 1)},
                "required_units_removed_by_filter": list(removed), "governing_event_selected": True,
                "removed_candidates": len(removed), "flagged_candidates": 0}

    result = compare([row(["u1", "u2"], 1.0)], [row(["u1"], 0.5, removed=["u2"], packed=("q",))])
    assert result["units_lost_from_pack"] == [["c", "u2"]] and result["units_gained_in_pack"] == []
    assert result["required_units_removed_by_filter"] == [["c", "u2"]]
    assert result["changed_answerable_cases"] == [
        {"case_id": "c", "has_fact_date": True, "cei": [1.0, 0.5], "cc": [1, 0]}]
    assert result["identical_packs"] == 0


# --- corpus-backed checks (skipped when the research artefacts are absent) ---

@pytest.fixture(scope="module")
def corpus():
    from resolve_legal_e0_relation_targets import build

    from atenex_nova.legal_evidence.infrastructure.file_generation_store import FileGenerationStore
    from atenex_nova.legal_evidence.infrastructure.json_inventory import load_active_inventory
    published = load_active_inventory(FileGenerationStore(
        ROOT / "experiments/e0-cpp268-local-inventory-v2/store"))
    resolutions = build(
        ROOT / "experiments/e0-cpp268-local-inventory-v2",
        ROOT / "extractions/extract-82cb63e4a7d20bbd72b925f71c846b111cb0f93aeaa52c6e2d4dd2bcc0eed928",
        ROOT / "inventory/coverage-manifest-v3.json")
    registry_document = json.loads((ROOT / "experiments/e0-temporal-registry-v1/registry.json").read_text())
    return published, resolutions, registry_document


@needs_corpus
def test_fifteen_relations_six_unknown_three_resolved_with_quoted_spans(corpus):
    published, document, _ = corpus
    assert len(published.relations) == 15
    assert document["previously_unresolved"] == [
        "A-N01", "A-N02", "A-R02-268", "A-R02-283", "A-R02-284", "A-R04"]
    assert document["counts"] == {"resolved": 3, "located_outside_generation": 2, "unresolved": 1}
    status = {r["relation_id"]: r["status"] for r in document["resolutions"]}
    assert status == {"A-N01": "resolved", "A-R04": "resolved", "A-R02-268": "resolved",
                      "A-R02-283": "located_outside_generation",
                      "A-R02-284": "located_outside_generation", "A-N02": "unresolved"}
    inventory = {p.id: p for p in published.passages}
    for row in document["resolutions"]:
        assert row["reason"].strip()
        if row["status"] != "resolved":
            assert row["target_id"] is None and row["to_resolve"].strip()
            continue
        target = inventory[row["target_id"]]
        span = row["target_document"]
        assert target.start <= span["start"] < span["end"] <= target.end
        assert target.text[span["start"] - target.start:span["end"] - target.start] == row["target_quote"]
        assert all(e["quote"].strip() and e["start"] < e["end"] for e in row["supporting_evidence"])
    by_id = {r["relation_id"]: r for r in document["resolutions"]}
    assert "superior a cuatro" in by_id["A-R02-268"]["target_quote"]
    assert any(e.get("alnum_equal_to_target") for e in by_id["A-R02-268"]["supporting_evidence"])
    assert by_id["A-N01"]["target_quote"].startswith("Artículo 278.- Apelación")
    assert "audiencia" in by_id["A-R04"]["target_quote"]


@needs_corpus
def test_resolved_relations_extend_real_expansion_without_hiding_the_unresolved(corpus):
    from resolve_legal_e0_relation_targets import to_resolutions

    from atenex_nova.legal_evidence.application.resolve_relation_targets import (
        apply_relation_resolutions,
    )
    published, document, _ = corpus
    inventory = {p.id: p for p in published.passages}
    report = apply_relation_resolutions(published.relations, to_resolutions(document["resolutions"]), inventory)
    assert sum(r.target_id is None for r in report.relations) == 3
    arguments = {"query_id": "q", "snapshot_id": published.reference.snapshot_id,
                 "generation_id": published.reference.id, "inventory": inventory,
                 "candidates": ["anchor-259bb0e20720b92c4f3c", "anchor-1705879946e2885488ec"],
                 "count_tokens": len, "tokenizer_id": "t", "token_budget": 50}
    before = {p.id for p in build_bundle(relations=published.relations, **arguments).passages}
    after_bundle = build_bundle(relations=report.relations, **arguments)
    after = {p.id for p in after_bundle.passages}
    assert after - before == {"anchor-e43735b71b1e98e45b6d", "p-2496455a07e1724d173c"}
    literals = {i.detail for i in after_bundle.issues if i.kind == "unresolved_reference"}
    assert literals == {"CPP artículo284, formulación anterior no identificada"}


@needs_corpus
def test_real_registry_authorises_no_hard_filter(corpus):
    published, _, registry_document = corpus
    bindings = registry_bindings(registry_document, published.passages)
    rows = [b for values in bindings.values() for b in values]
    assert rows and not any(b.hard_filter_allowed for b in rows)
    assert not any(b.governing_event_kinds for b in rows)
    assert all(b.valid_time.end is None for b in rows)
    onsets = {b.valid_time.start for b in rows if b.has_interval}
    assert onsets == {date(2013, 8, 20), date(2023, 11, 23), date(2024, 3, 21)}
    selection = case_selection({"id": "PE-E0-A-006", "fact_date": "2023-11-15", "facts": {}},
                               {"temporal_mentions": []})
    ids = sorted(bindings)
    texts = {p.id: p.text for p in published.passages}
    assert resolve_candidates(ids, bindings, selection, texts=texts).filtered_ids == ()
    naive = resolve_candidates(ids, bindings, selection, texts=texts, policy=ABLATION_NAIVE_FACT)
    assert "anchor-87b1219676bdb5d2bd4b" in naive.filtered_ids   # DL 1585, CPP 268.b
    assert "anchor-d8dbce1ae5d13565a3d0" not in naive.filtered_ids  # final primera: vigencia
