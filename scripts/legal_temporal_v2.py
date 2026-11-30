"""Adapters between reviewed E0 artefacts and the conservative temporal module.

Nothing here decides applicability. The reviewed registry supplies formal onset
candidates with their own ``hard_filter_allowed`` flag (false everywhere in registry
v1) and no end date or regime, so the recommended policy can only flag on this corpus.
"""

import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from legal_temporal_context import (
    interval_matches,
    question_temporal_projection,
    reviewed_temporal_context,
)
from pack_legal_e0_structural import render
from pack_legal_e0_temporal import LIMITS, render_temporal

from atenex_nova.legal_evidence.domain.models import TimeWindow
from atenex_nova.legal_evidence.domain.temporal_resolution import (
    EventCandidate,
    VersionApplicability,
    parse_iso_day,
    select_governing_event,
)

ONSET_ROLES = frozenset({"formal_commencement_candidate", "amendment_commencement_candidate",
                         "exception_to_commencement"})
TRANSITIONAL_ROLES = frozenset({
    "formal_commencement_rule", "operational_application_condition",
    "cohort_and_operational_condition", "temporal_applicability_rule",
    "conditional_retroactivity_and_interpretation", "territorial_interpretive_condition"})
# Stipulated, fully dated question mentions that may serve as alternative events.
MENTION_KINDS = {
    "alleged_fact": "fact", "initial_detention_decision_hearing": "decision",
    "initial_judicial_action": "procedural_act", "detention_order": "decision",
    "procedural_decision": "decision", "appeal_filing": "procedural_act",
    "prosecutor_appeal": "procedural_act", "completed_order": "decision",
    "cessation_granted": "decision",
}
LIMITS_V2 = {**LIMITS, "governing_event": "Case-input date used for calendar comparison only; "
                                          "regime, favorability and applicability are not decided."}
CASE_INPUT_FIELDS = ("id", "fact_date", "facts")


def project_case_inputs(dataset):
    """Keep only identity and case-supplied dates; never answers or evidence labels."""
    return [{key: case[key] for key in CASE_INPUT_FIELDS} for case in dataset["cases"]]


def validate_case_inputs(document):
    if document.get("answer_gold") is not False or document.get("fields") != list(CASE_INPUT_FIELDS):
        raise ValueError("Case temporal inputs must be a gold-free projection")
    cases = {}
    for case in document["cases"]:
        if set(case) != set(CASE_INPUT_FIELDS) or case["id"] in cases:
            raise ValueError("Unexpected field or duplicate in case temporal inputs")
        if case["facts"] is not None and not isinstance(case["facts"], dict):
            raise ValueError("Case facts must be a mapping")
        cases[case["id"]] = case
    return cases


def question_events(query_input):
    events = []
    for mention in query_input["temporal_mentions"]:
        kind = MENTION_KINDS.get(mention["type"])
        stamp = mention.get("date") or {}
        when = parse_iso_day(stamp.get("iso_date"))
        if (kind is None or when is None or stamp.get("precision") != "day"
                or mention["assertion_mode"] != "stipulated_hypothesis"):
            continue
        events.append(EventCandidate(kind, when, "question.mention:" + mention["id"]))
    return tuple(events)


def case_selection(case_input, query_input):
    """Case dates select the event; question mentions only add alternatives."""
    declared = parse_iso_day(case_input["fact_date"])
    extra = tuple(e for e in question_events(query_input)
                  if not (e.kind == "fact" and e.event_date == declared))
    return select_governing_event(fact_date=case_input["fact_date"], facts=case_input["facts"] or {},
                                  extra_events=extra)


def registry_bindings(registry, passages):
    """Bind reviewed subject intervals to every passage that intersects them."""
    units = {u["unit_id"]: u for u in registry["evidence_units"]}
    identities = {i["unit_id"]: i for i in registry["identities"]}
    bindings = {}
    for group in registry["groups"]:
        subject = units[group["subject_unit_id"]]
        identity = identities.get(group["subject_unit_id"], {})
        onset = parse_iso_day(group["formal_onset_candidate"])
        if group["end_date"] is not None or group["end_status"] != "unknown":
            raise ValueError("Registry v1 adapter expects unknown end dates")
        window = TimeWindow()
        if group["temporal_role"] in ONSET_ROLES and onset is not None:
            window = TimeWindow(onset, None, (group["group_id"], *group["required_all_of_unit_ids"]))
        edition = (parse_iso_day(group["observed_date"])
                   if group["temporal_role"] == "editorial_snapshot_label" else None)
        for match in interval_matches(subject, passages):
            passage = next(p for p in passages if p.id == match["passage_id"])
            bindings.setdefault(passage.id, []).append(VersionApplicability(
                passage_id=passage.id,
                instrument_id=identity.get("target_instrument_or_article")
                or identity.get("container_instrument") or "unknown",
                version_id=subject["source_sha256"][:12] + ":" + group["subject_unit_id"],
                valid_time=window, governing_event_kinds=(),
                hard_filter_allowed=group["hard_filter_allowed"] is True,
                scope_complete=subject["raw_char_start"] <= passage.start
                and passage.end <= subject["raw_char_end"],
                transitional=group["temporal_role"] in TRANSITIONAL_ROLES,
                edition_date=edition, basis_id=group["group_id"]))
    return {pid: tuple(rows) for pid, rows in bindings.items()}


def manifest_bindings(manifest, passages, source_of):
    """Edition labels from the coverage manifest: flags only, never validity bounds."""
    documents = {d["source_sha256"]: d for d in manifest["documents"]}
    bindings = {}
    for passage in passages:
        document = documents.get(source_of(passage))
        if document is None:
            continue
        bindings[passage_id(passage)] = (VersionApplicability(
            passage_id=passage_id(passage), instrument_id=document["document_id"],
            version_id=str(document["applicability_period"]["text_version_date"]),
            edition_date=parse_iso_day(document["applicability_period"]["text_version_date"]),
            superseded_edition=document.get("edition_status") == "superseded_edition_of_norm_in_force",
            basis_id="manifest-v3:" + document["document_id"]),)
    return bindings


def passage_id(passage):
    return passage["id"] if isinstance(passage, dict) else passage.id


def compare_onset(onset, selection):
    rows = []
    for candidate in selection.candidates:
        relation = "before_formal_onset_candidate" if candidate.event_date < date.fromisoformat(onset) \
            else "on_or_after_formal_onset_candidate"
        rows.append([candidate.kind, candidate.event_date.isoformat(), relation])
    return rows


def render_temporal_v2(passages, registry, query_input, selection):
    """Same serialization as v1 when no event is selected; otherwise add comparisons.

    Every added character is charged to the shared evidence budget. Comparisons are
    exposed only for groups whose complete proof is packed, like the v1 projection.
    """
    if not selection.filtering_enabled:
        return render_temporal(passages, registry, query_input)
    visible, _ = reviewed_temporal_context(registry, passages)
    for row in visible:
        if row["formal_onset_candidate"] is not None:
            row["case_comparison"] = compare_onset(row["formal_onset_candidate"], selection)
    primary = selection.primary
    question = {**question_temporal_projection(query_input),
                "governing_event": {"kind": primary.kind, "date": primary.event_date.isoformat(),
                                    "basis": primary.basis_id,
                                    "alternatives": [[c.kind, c.event_date.isoformat()]
                                                     for c in selection.candidates[1:]]}}
    context = {"limits": LIMITS_V2, "question_data": question, "documentary_dates": visible}
    return render(passages) + "\n\nCONTEXTO TEMPORAL:\n" + json.dumps(
        context, ensure_ascii=False, separators=(",", ":"))
