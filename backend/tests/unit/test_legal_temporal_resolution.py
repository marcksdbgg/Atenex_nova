"""AJ-05: governing event selection and conservative version filtering.

Unknown stays unknown, transitional provisions are retained, and a removal needs
reviewed, authorised, complete-scope metadata. No score or confidence is an input.
"""

import inspect
from dataclasses import replace
from datetime import date

import pytest

from atenex_nova.legal_evidence.application.build_bundle import build_bundle
from atenex_nova.legal_evidence.domain.models import (
    InstrumentVersion,
    LegalPassage,
    LegalRelation,
    TimeWindow,
)
from atenex_nova.legal_evidence.domain.temporal_resolution import (
    ABLATION_ALL_EVENTS,
    ABLATION_NAIVE_FACT,
    CONSERVATIVE,
    EventCandidate,
    VersionApplicability,
    decide_passage,
    documentary_signals,
    editorial_notes,
    parse_iso_day,
    resolve_candidates,
    select_governing_event,
)

START, END = date(2015, 9, 26), date(2023, 11, 23)


def binding(pid="old", start=START, end=END, **changes):
    values = dict(
        passage_id=pid, instrument_id="pe:cpp:957:283", version_id=pid,
        valid_time=TimeWindow(start, end, ("reviewed-interval",)),
        governing_event_kinds=("procedural_act", "decision"), hard_filter_allowed=True,
        scope_complete=True, basis_id="unit:" + pid)
    values.update(changes)
    return VersionApplicability(**values)


def event(when, kind="procedural_act"):
    return select_governing_event(facts={{
        "procedural_act": "procedural_act_date", "decision": "decision_date",
        "fact": "fact_date", "query": "target_legal_date"}[kind]: when.isoformat()})


# --- governing event -------------------------------------------------------

def test_fact_date_is_selected_and_question_events_stay_alternatives():
    hearing = EventCandidate("decision", date(2023, 11, 24), "question.mention:h")
    selection = select_governing_event(fact_date="2023-11-15", extra_events=(hearing,))
    assert selection.status == "selected" and selection.filtering_enabled
    assert (selection.primary.kind, selection.primary.event_date) == ("fact", date(2023, 11, 15))
    assert selection.candidates[1] == hearing
    assert selection.as_dict()["primary"]["basis"] == "case.fact_date"


@pytest.mark.parametrize("fact_date", [None, "", "18/08", "2013-08", "2013", "2023-02-30", 20230815])
def test_missing_or_partial_dates_are_unknown_never_guessed(fact_date):
    selection = select_governing_event(fact_date=fact_date, facts={})
    assert selection.status == "unknown" and selection.primary is None
    assert not selection.filtering_enabled
    assert parse_iso_day(fact_date) is None


def test_question_events_alone_never_become_the_governing_event():
    order = EventCandidate("decision", date(2023, 11, 21), "question.mention:order")
    selection = select_governing_event(fact_date=None, facts={}, extra_events=(order,))
    assert selection.status == "unknown" and selection.candidates == (order,)


def test_case_facts_are_mapped_and_unmapped_dates_are_reported():
    selection = select_governing_event(facts={
        "target_legal_date": "2025-01-15", "source_revision_publication_note": "2025-03-10",
        "hearing_date": "2025-02-01", "huida": True})
    assert selection.status == "selected" and selection.primary.kind == "query"
    assert selection.rejected == (("case.facts.hearing_date", "unmapped_date_key"),)


def test_several_dated_facts_without_fact_date_are_ambiguous():
    selection = select_governing_event(facts={
        "decision_date": "2023-11-24", "procedural_act_date": "2023-11-22"})
    assert selection.status == "ambiguous" and not selection.filtering_enabled
    decision = decide_passage("old", (binding(),), selection)
    assert (decision.status, decision.action) == ("unknown", "keep")
    assert decision.reasons == ("governing_event_ambiguous",)


def test_conflicting_fact_dates_block_selection():
    selection = select_governing_event(fact_date="2023-11-15", facts={"fact_date": "2023-11-16"})
    assert selection.status == "ambiguous"
    assert selection.reason == "conflicting_fact_dates_in_case_inputs"


# --- interval comparisons --------------------------------------------------

def test_date_inside_interval_is_compatible_and_kept():
    decision = decide_passage("old", (binding(),), event(date(2020, 6, 10)))
    assert (decision.status, decision.action, decision.reasons) == ("compatible", "keep", ())


@pytest.mark.parametrize("when", [date(2015, 9, 25), date(2023, 11, 23), date(2026, 1, 1)])
def test_date_outside_verified_interval_is_filtered_with_reasons(when):
    decision = decide_passage("old", (binding(),), event(when))
    assert (decision.status, decision.action) == ("outside", "filter")
    assert decision.reasons == ("verified_bound_excludes_governing_date",)
    assert decision.comparisons == (("unit:old", "case.facts.procedural_act_date", "outside"),)


@pytest.mark.parametrize(("when", "status", "action"), [
    (START, "compatible", "keep"),                 # first day: inclusive
    (date(2015, 9, 25), "outside", "filter"),      # day before start
    (date(2023, 11, 22), "compatible", "keep"),    # last day
    (END, "outside", "filter"),                    # end is exclusive (half-open)
])
def test_interval_edges_are_half_open(when, status, action):
    decision = decide_passage("old", (binding(),), event(when))
    assert (decision.status, decision.action) == (status, action)


def test_unknown_event_keeps_everything_with_explicit_flag():
    selection = select_governing_event(fact_date=None, facts={})
    result = resolve_candidates(["old", "new", "free"], {"old": (binding(),),
                                "new": (binding("new", END, None),)}, selection)
    assert result.kept_ids == ("old", "new", "free") and result.filtered_ids == ()
    assert {d.reasons for d in result.decisions} == {("governing_event_unknown",)}
    assert {d.status for d in result.decisions} == {"unknown"}
    assert result.as_dict()["selection"]["status"] == "unknown"


def test_unknown_bounds_stay_unknown_and_are_never_removed():
    open_end = binding("new", END, None)
    after = decide_passage("new", (open_end,), event(date(2030, 1, 1)))
    assert (after.status, after.action, after.reasons) == ("unknown", "flag", ("open_or_mixed_bounds",))
    before = decide_passage("new", (open_end,), event(date(2020, 1, 1)))
    assert (before.status, before.action) == ("outside", "filter")  # verified lower bound
    unproven = binding("x", START, END, valid_time=TimeWindow(START, END, ()))
    for policy in (CONSERVATIVE, ABLATION_NAIVE_FACT, ABLATION_ALL_EVENTS):
        decision = decide_passage("x", (unproven,), event(date(1990, 1, 1)), policy=policy)
        assert (decision.status, decision.action) == ("unknown", "keep")
        assert decision.reasons == ("version_interval_unverified",)
    assert decide_passage("y", (), event(date(1990, 1, 1))).action == "keep"


# --- conditions that turn a removal into a flag ----------------------------

@pytest.mark.parametrize(("changes", "reason"), [
    ({"hard_filter_allowed": False}, "hard_filter_not_authorised_by_reviewed_metadata"),
    ({"scope_complete": False}, "interval_scope_partial_for_passage"),
    ({"governing_event_kinds": ()}, "regime_unknown"),
    ({"governing_event_kinds": ("fact",)}, "event_kind_not_governing_for_regime"),
    ({"transitional": True}, "transitional_or_commencement_provision_retained"),
])
def test_uncertain_regime_scope_or_authorisation_flags_instead_of_dropping(changes, reason):
    decision = decide_passage("old", (binding(**changes),), event(date(2024, 1, 1)))
    assert (decision.status, decision.action) == ("outside", "flag")
    assert decision.reasons[0] == "verified_bound_excludes_governing_date" and reason in decision.reasons


def test_transitional_provisions_are_flagged_under_every_policy():
    transitional = binding(transitional=True)
    heading = "DISPOSICIONES COMPLEMENTARIAS TRANSITORIAS\nÚNICA. Ampliación de los efectos"
    clause = "PRIMERA. Vigencia\nEl Decreto Legislativo entra en vigencia al día siguiente"
    for policy in (CONSERVATIVE, ABLATION_NAIVE_FACT, ABLATION_ALL_EVENTS):
        assert decide_passage("old", (transitional,), event(date(2024, 1, 1)), policy=policy).action == "flag"
        for text in (heading, clause):
            decision = decide_passage("old", (binding(),), event(date(2024, 1, 1)), text=text, policy=policy)
            assert decision.action == "flag"
            assert "transitional_or_commencement_provision_retained" in decision.reasons


def test_fact_date_does_not_remove_procedural_text_when_the_act_fits():
    """Facts before the reform, hearing after it: the reformed text is retained."""
    reform = binding("new", END, None, hard_filter_allowed=True)
    hearing = EventCandidate("decision", date(2023, 11, 24), "question.mention:hearing")
    selection = select_governing_event(fact_date="2023-11-15", extra_events=(hearing,))
    conservative = decide_passage("new", (reform,), selection)
    assert conservative.action == "flag"
    assert {"event_kind_not_governing_for_regime", "alternative_event_not_outside"} <= set(conservative.reasons)
    assert decide_passage("new", (reform,), selection, policy=ABLATION_ALL_EVENTS).action == "flag"
    assert decide_passage("new", (reform,), selection, policy=ABLATION_NAIVE_FACT).action == "filter"


def test_relaxed_policies_are_distinct_and_named_as_ablations():
    assert CONSERVATIVE.id == "conservative-v2"
    assert all(policy.id.startswith("ablation-") for policy in (ABLATION_NAIVE_FACT, ABLATION_ALL_EVENTS))
    assert CONSERVATIVE.require_authorization and CONSERVATIVE.require_regime
    assert CONSERVATIVE.require_complete_scope and CONSERVATIVE.require_all_candidates_outside


def test_partial_scope_with_mixed_bindings_is_not_outside():
    inside = binding("w", START, END, basis_id="unit:a", scope_complete=False)
    outside = binding("w", date(2024, 3, 21), None, basis_id="unit:b", scope_complete=False)
    decision = decide_passage("w", (inside, outside), event(date(2020, 1, 1)), policy=ABLATION_NAIVE_FACT)
    assert (decision.status, decision.action) == ("unknown", "flag")


def test_binding_for_another_passage_is_rejected():
    with pytest.raises(ValueError, match="another passage"):
        decide_passage("w", (binding("old"),), event(date(2020, 1, 1)))


# --- several versions of one norm (historical editions) --------------------

def editions():
    return {
        "v2004": (binding("v2004", date(2006, 7, 1), START),),
        "v2015": (binding("v2015", START, END),),
        "v2023": (binding("v2023", END, date(2024, 10, 11)),),
        "v2024": (binding("v2024", date(2024, 10, 11), None),),
    }


@pytest.mark.parametrize(("when", "kept"), [
    (date(2010, 1, 1), ("v2004",)),
    (date(2015, 9, 25), ("v2004",)),
    (START, ("v2015",)),
    (date(2023, 11, 22), ("v2015",)),
    (END, ("v2023",)),
    (date(2024, 10, 10), ("v2023",)),
    (date(2025, 1, 1), ("v2024",)),   # open end: unknown, retained and flagged
])
def test_exactly_the_edition_whose_interval_contains_the_date_survives(when, kept):
    order = ["v2024", "v2004", "v2023", "v2015"]
    result = resolve_candidates(order, editions(), event(when))
    assert result.kept_ids == kept
    assert set(result.filtered_ids) == set(order) - set(kept)
    assert [d.passage_id for d in result.decisions] == order  # order preserved, nothing reranked
    assert all(d.reasons for d in result.decisions if d.action == "filter")
    if when >= date(2024, 10, 11):
        assert result.decisions[0].status == "unknown" and result.decisions[0].action == "flag"


def test_date_before_every_edition_reports_missing_admissible_version():
    result = resolve_candidates(list(editions()), editions(), event(date(2000, 1, 1)))
    assert result.kept_ids == ()
    assert result.issues == (("no_admissible_version_among_candidates", "pe:cpp:957:283",
                              "v2004,v2015,v2023,v2024"),)


def test_overlapping_verified_versions_are_kept_and_reported():
    overlap = {"a": (binding("a", START, END),), "b": (binding("b", date(2020, 1, 1), END),)}
    result = resolve_candidates(["a", "b"], overlap, event(date(2021, 1, 1)))
    assert result.kept_ids == ("a", "b")
    assert result.issues == (("multiple_compatible_versions", "pe:cpp:957:283", "a,b"),)


def test_superseded_edition_without_interval_is_flagged_not_removed():
    old_edition = VersionApplicability(
        "hist", instrument_id="pe:crpa", version_id="2019-06", edition_date=date(2019, 6, 30),
        superseded_edition=True, basis_id="manifest:MINJUS-CRPA-2018")
    decision = decide_passage("hist", (old_edition,), event(date(2025, 3, 1), "fact"))
    assert (decision.status, decision.action) == ("unknown", "flag")
    assert decision.reasons == ("event_after_edition_snapshot", "superseded_edition",
                                "version_interval_unverified")
    earlier = decide_passage("hist", (replace(old_edition, superseded_edition=False),),
                             event(date(2018, 1, 1), "fact"))
    assert (earlier.action, earlier.reasons) == ("keep", ("version_interval_unverified",))


# --- text signals ----------------------------------------------------------

def test_editorial_notes_are_parsed_as_publication_dates_only():
    text = ("recurrida.” (*) Artículo modificado por el artículo 2\ndel Decreto Legislativo N° 1307, "
            "publicado el 30 de\ndiciembre de 2016.\n“c) ...” (*)\nliteral modificado por el artículo 3 "
            "de la Ley N°\n32182, publicada el 11 de diciembre de 2024.\n(*) Numeral incorporado por "
            "el artículo 3 de la Ley\nN° 32026, publicada el 16 de mayo de 2024.")
    notes = editorial_notes(text)
    assert [(n["unit"], n["action"], n["published"]) for n in notes] == [
        ("artículo", "modificado", "2016-12-30"), ("literal", "modificado", "2024-12-11"),
        ("numeral", "incorporado", "2024-05-16")]
    assert notes[0]["amending_source"] == "el artículo 2 del Decreto Legislativo N° 1307"
    assert "amendment_note" in documentary_signals(text)
    assert editorial_notes("(*) Artículo modificado por la Ley 1, publicada el 31 de febrero de 2020") == ()
    assert documentary_signals("Artículo 278.- Apelación") == ()


def test_amendment_note_alone_does_not_block_an_authorised_filter():
    text = "texto (*) Artículo modificado por el artículo 3 del Decreto Legislativo 1585"
    decision = decide_passage("old", (binding(),), event(date(2024, 1, 1)), text=text)
    assert decision.action == "filter" and "text_signal_amendment_note" in decision.reasons


def test_no_score_or_confidence_parameter_exists():
    for function in (decide_passage, resolve_candidates, select_governing_event):
        names = set(inspect.signature(function).parameters)
        assert not names & {"score", "scores", "confidence", "probability", "rank", "model"}


# --- bundle integration ----------------------------------------------------

def passage(pid):
    return LegalPassage(pid, "s", "g", InstrumentVersion("v-" + pid, "law", "sha"), "x", 0, 5, "Texto")


def test_bundle_default_is_unchanged_and_excluded_versions_are_reported():
    inventory = {pid: passage(pid) for pid in ("root", "old", "new")}
    edges = (LegalRelation("r1", "root", "old", "refers_to", "root", "Texto", True),
             LegalRelation("r2", "root", "new", "refers_to", "root", "Texto", True))
    arguments = dict(query_id="q", snapshot_id="s", generation_id="g", candidates=["root", "old"],
                     inventory=inventory, relations=edges, count_tokens=lambda ps: len(ps),
                     tokenizer_id="t", token_budget=10)
    plain = build_bundle(**arguments)
    assert [p.id for p in plain.passages] == ["root", "old", "new"]
    assert plain.content_hash == build_bundle(**arguments, temporally_excluded=()).content_hash
    filtered = build_bundle(**arguments, temporally_excluded={"old"})
    assert [p.id for p in filtered.passages] == ["root", "new"]
    reported = {(i.kind, i.source_id, i.target_id) for i in filtered.issues}
    assert ("temporal_version_filtered", "root", "old") in reported
    assert ("temporal_version_filtered", "old", "old") in reported   # as a root candidate too
    assert ("dependency_not_packed", "root", "old") in reported      # the gap stays visible
