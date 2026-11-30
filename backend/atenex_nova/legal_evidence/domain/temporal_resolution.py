"""Conservative temporal resolution over verified version metadata (AJ-05).

The module compares explicit calendar dates only. It never reads a ranking score,
a model confidence or any generated text. Three outcomes exist for one passage:

* ``keep``: nothing verified contradicts its use (including every unknown);
* ``flag``: a verified bound excludes the governing date, but the exclusion is
  not authorised (regime uncertain, partial scope, transitional provision, hard
  filter not allowed by the reviewed metadata, another candidate event fits);
* ``filter``: the version cannot apply at the governing date according to
  reviewed, authorised, complete-scope metadata. A filtered passage is always
  reported with its reasons; it is never silently dropped.

Calendar compatibility is not legal applicability: favourability, transitional
regimes and effects of judgments need reviewed rules that this module does not have.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

from atenex_nova.legal_evidence.domain.models import TemporalEventKind, TimeWindow

_ISO_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_UNKNOWN_WINDOW = TimeWindow()

# Case ``facts`` keys accepted as dated events. Any other ``*_date`` key is reported
# as rejected instead of being guessed.
FACT_KEY_KINDS: Mapping[str, TemporalEventKind] = {
    "fact_date": "fact",
    "procedural_act_date": "procedural_act",
    "decision_date": "decision",
    "notification_date": "notification",
    "execution_start_date": "execution_start",
    "last_review_hearing_date": "last_review_hearing",
    "deadline_start_date": "deadline_start",
    "target_legal_date": "query",
}

SelectionStatus = Literal["selected", "ambiguous", "unknown"]
PassageStatus = Literal["compatible", "outside", "unknown"]
Action = Literal["keep", "flag", "filter"]


def parse_iso_day(value: Any) -> date | None:
    """Accept a ``date`` or a full ``YYYY-MM-DD`` string; partial dates stay unknown."""
    if isinstance(value, date):
        return value
    if isinstance(value, str) and _ISO_DAY.match(value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            return None
    return None


@dataclass(frozen=True)
class EventCandidate:
    kind: TemporalEventKind
    event_date: date
    basis_id: str

    def __post_init__(self) -> None:
        if self.kind == "unknown" or not self.basis_id.strip():
            raise ValueError("A dated event candidate needs a kind and a basis")


@dataclass(frozen=True)
class GoverningEventSelection:
    """The event of a case used for calendar comparisons, or an explicit unknown."""

    status: SelectionStatus
    primary: EventCandidate | None
    candidates: tuple[EventCandidate, ...]
    rejected: tuple[tuple[str, str], ...]
    reason: str

    @property
    def filtering_enabled(self) -> bool:
        return self.status == "selected" and self.primary is not None

    def as_dict(self) -> dict[str, Any]:
        def row(candidate: EventCandidate) -> dict[str, str]:
            return {"kind": candidate.kind, "date": candidate.event_date.isoformat(),
                    "basis": candidate.basis_id}
        return {"status": self.status, "reason": self.reason,
                "primary": row(self.primary) if self.primary else None,
                "candidates": [row(c) for c in self.candidates],
                "rejected": [list(r) for r in self.rejected]}


def select_governing_event(
    *, fact_date: Any = None, facts: Mapping[str, Any] | None = None,
    extra_events: Sequence[EventCandidate] = (),
) -> GoverningEventSelection:
    """Select the governing event from case inputs only.

    ``fact_date`` (kind ``fact``) is the primary event when it is a full date.
    Dated ``facts`` entries and ``extra_events`` (for example stipulated procedural
    acts annotated in the question) are kept as alternative candidates: a passage
    is never filtered while one accepted candidate still fits. Without a full
    ``fact_date`` a single dated fact is selected; several are ``ambiguous``; none
    is ``unknown``. Neither of the last two enables filtering.
    """
    rejected: list[tuple[str, str]] = []
    candidates: list[EventCandidate] = []
    declared = parse_iso_day(fact_date)
    if fact_date is not None and declared is None:
        rejected.append(("case.fact_date", "not_a_full_iso_date"))
    if declared is not None:
        candidates.append(EventCandidate("fact", declared, "case.fact_date"))
    for key in sorted(facts or {}):
        value = (facts or {})[key]
        kind = FACT_KEY_KINDS.get(key)
        if kind is None:
            if key.endswith("_date"):
                rejected.append((f"case.facts.{key}", "unmapped_date_key"))
            continue
        parsed = parse_iso_day(value)
        if parsed is None:
            rejected.append((f"case.facts.{key}", "not_a_full_iso_date"))
            continue
        candidates.append(EventCandidate(kind, parsed, f"case.facts.{key}"))
    case_candidates = tuple(candidates)
    candidates.extend(extra_events)
    unique = tuple(dict.fromkeys(candidates))
    fact_dates = {c.event_date for c in case_candidates if c.kind == "fact"}
    if len(fact_dates) > 1:
        return GoverningEventSelection("ambiguous", None, unique, tuple(rejected),
                                       "conflicting_fact_dates_in_case_inputs")
    if declared is not None:
        return GoverningEventSelection("selected", unique[0], unique, tuple(rejected),
                                       "case_fact_date")
    if len(case_candidates) == 1:
        return GoverningEventSelection("selected", case_candidates[0], unique, tuple(rejected),
                                       "single_dated_case_fact")
    if len(case_candidates) > 1:
        return GoverningEventSelection("ambiguous", None, unique, tuple(rejected),
                                       "several_dated_case_facts_without_fact_date")
    return GoverningEventSelection("unknown", None, unique, tuple(rejected),
                                   "no_dated_case_input")


@dataclass(frozen=True)
class VersionApplicability:
    """Reviewed temporal metadata bound to (part of) one passage.

    ``valid_time`` counts only with provenance IDs. ``governing_event_kinds`` is the
    reviewed regime (which kind of event the interval is compared with); empty
    means unknown. ``edition_date`` is an editorial snapshot label: evidence of
    when a text was recorded, never a validity bound.
    """

    passage_id: str
    instrument_id: str = "unknown"
    version_id: str = "unknown"
    valid_time: TimeWindow = _UNKNOWN_WINDOW
    governing_event_kinds: tuple[TemporalEventKind, ...] = ()
    hard_filter_allowed: bool = False
    scope_complete: bool = False
    transitional: bool = False
    edition_date: date | None = None
    superseded_edition: bool = False
    basis_id: str = ""

    @property
    def has_interval(self) -> bool:
        return bool(self.valid_time.provenance_ids) and (
            self.valid_time.start is not None or self.valid_time.end is not None)


@dataclass(frozen=True)
class TemporalPolicy:
    """Conditions for turning a verified ``outside`` into a removal.

    The default is the only recommended policy. Relaxed policies exist to measure
    what an unauthorised filter would lose; transitional provisions and passages
    without a verified interval are retained under every policy.
    """

    id: str = "conservative-v2"
    require_authorization: bool = True
    require_regime: bool = True
    require_complete_scope: bool = True
    require_all_candidates_outside: bool = True


CONSERVATIVE = TemporalPolicy()
ABLATION_NAIVE_FACT = TemporalPolicy("ablation-naive-fact-date", False, False, False, False)
ABLATION_ALL_EVENTS = TemporalPolicy("ablation-all-candidate-events", False, False, False, True)

# Unverified text signals. They may only add flags or block a removal.
_SIGNALS = (
    ("transitional_heading", re.compile(
        r"DISPOSICI[OÓ]N(?:ES)?\s+(?:COMPLEMENTARIAS?\s+)?TRANSITORIAS?", re.IGNORECASE)),
    ("commencement_clause", re.compile(
        r"entra(?:r[áa])?n?\s+en\s+vigencia|vigencia\s+del\s+(?:presente\s+)?(?:decreto|c[oó]digo|ley)"
        r"|adel[aá]ntase\s+la\s+vigencia|vacatio", re.IGNORECASE)),
    ("derogation_note", re.compile(r"\(\*+\)\s*[A-Za-zÁÉÍÓÚáéíóúñ ]{0,40}?derogad[oa]", re.IGNORECASE)),
    ("amendment_note", re.compile(
        r"\(\*+\)\s*[A-Za-zÁÉÍÓÚáéíóúñ ]{0,40}?(?:modificad[oa]|incorporad[oa]|sustituid[oa])",
        re.IGNORECASE)),
)
PROTECTIVE_SIGNALS = frozenset({"transitional_heading", "commencement_clause"})

_MONTHS = {name: number for number, name in enumerate(
    ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
     "septiembre", "octubre", "noviembre", "diciembre"), start=1)}
_MONTHS["setiembre"] = 9
_NOTE = re.compile(
    r"\(\*+\)\s*(?P<unit>art[ií]culo|numeral|literal|p[aá]rrafo|ep[ií]grafe|inciso)\s*"
    r"(?P<action>modificad[oa]|incorporad[oa]|derogad[oa]|sustituid[oa])\s*por\s*"
    r"(?P<source>.{0,220}?)publicad[oa]\s*el\s*(?P<day>\d{1,2})\s*de\s*(?P<month>[a-zñ]+)\s*de\s*(?P<year>\d{4})",
    re.IGNORECASE | re.DOTALL)


def documentary_signals(text: str) -> tuple[str, ...]:
    """Unreviewed signals read from the passage text (headings and ``(*)`` notes)."""
    return tuple(name for name, pattern in _SIGNALS if pattern.search(text))


def editorial_notes(text: str) -> tuple[dict[str, Any], ...]:
    """Parse ``(*) Artículo modificado por … publicada el D de M de AAAA`` notes.

    The date is the publication date of the amending norm as printed by the editor.
    It is not a commencement date and its scope (article, numeral, literal) is the
    unit preceding the note, which this parser does not delimit.
    """
    notes = []
    for match in _NOTE.finditer(text):
        month = _MONTHS.get(match["month"].lower())
        if month is None:
            continue
        try:
            published = date(int(match["year"]), month, int(match["day"]))
        except ValueError:
            continue
        notes.append({
            "unit": match["unit"].lower(), "action": match["action"].lower(),
            "amending_source": " ".join(match["source"].split()).rstrip(", "),
            "published": published.isoformat(), "start": match.start(), "end": match.end(),
        })
    return tuple(notes)


@dataclass(frozen=True)
class TemporalDecision:
    passage_id: str
    status: PassageStatus
    action: Action
    reasons: tuple[str, ...]
    event_kind: str
    event_date: date | None
    comparisons: tuple[tuple[str, str, str], ...] = ()  # (binding basis, event basis, result)

    def as_dict(self) -> dict[str, Any]:
        return {"passage_id": self.passage_id, "status": self.status, "action": self.action,
                "reasons": list(self.reasons), "event_kind": self.event_kind,
                "event_date": self.event_date.isoformat() if self.event_date else None,
                "comparisons": [list(c) for c in self.comparisons]}


def decide_passage(
    passage_id: str, bindings: Sequence[VersionApplicability],
    selection: GoverningEventSelection, *, text: str = "",
    policy: TemporalPolicy = CONSERVATIVE,
) -> TemporalDecision:
    """Compare one passage with the governing event; unknown always stays ``keep``."""
    if any(b.passage_id != passage_id for b in bindings):
        raise ValueError("Temporal binding belongs to another passage")
    primary = selection.primary if selection.filtering_enabled else None
    if primary is None:
        return TemporalDecision(passage_id, "unknown", "keep",
                                ("governing_event_" + selection.status,), "unknown", None)
    reasons: list[str] = []
    signals = documentary_signals(text) if text else ()
    reasons.extend("text_signal_" + s for s in signals)
    for binding in bindings:
        if binding.edition_date is not None and primary.event_date > binding.edition_date:
            reasons.append("event_after_edition_snapshot")
        if binding.superseded_edition:
            reasons.append("superseded_edition")
    dated = [b for b in bindings if b.has_interval]
    if not dated:
        reasons.append("version_interval_unverified")
        action: Action = "flag" if len(reasons) > 1 else "keep"
        return TemporalDecision(passage_id, "unknown", action, tuple(dict.fromkeys(reasons)),
                                primary.kind, primary.event_date)
    comparisons: list[tuple[str, str, str]] = []
    results = []
    for binding in dated:
        result = binding.valid_time.assess(primary.event_date)
        results.append(result)
        comparisons.append((binding.basis_id, primary.basis_id, result))
    if all(r == "outside" for r in results):
        status: PassageStatus = "outside"
    elif all(r == "compatible" for r in results):
        status = "compatible"
    else:
        status = "unknown"
        reasons.append("open_or_mixed_bounds")
    if status != "outside":
        action = "flag" if reasons else "keep"
        return TemporalDecision(passage_id, status, action, tuple(dict.fromkeys(reasons)),
                                primary.kind, primary.event_date, tuple(comparisons))
    blockers: list[str] = []
    if any(b.transitional for b in bindings) or PROTECTIVE_SIGNALS & set(signals):
        blockers.append("transitional_or_commencement_provision_retained")
    if policy.require_authorization and not all(b.hard_filter_allowed for b in dated):
        blockers.append("hard_filter_not_authorised_by_reviewed_metadata")
    if policy.require_complete_scope and not any(b.scope_complete for b in dated):
        blockers.append("interval_scope_partial_for_passage")
    if policy.require_regime:
        if any(not b.governing_event_kinds for b in dated):
            blockers.append("regime_unknown")
        elif any(primary.kind not in b.governing_event_kinds for b in dated):
            blockers.append("event_kind_not_governing_for_regime")
    if policy.require_all_candidates_outside:
        for candidate in selection.candidates:
            if candidate == primary:
                continue
            accepted = [b for b in dated
                        if not b.governing_event_kinds or candidate.kind in b.governing_event_kinds]
            for binding in accepted:
                result = binding.valid_time.assess(candidate.event_date)
                comparisons.append((binding.basis_id, candidate.basis_id, result))
                if result != "outside":
                    blockers.append("alternative_event_not_outside")
    reasons.append("verified_bound_excludes_governing_date")
    if blockers:
        reasons.extend(blockers)
        return TemporalDecision(passage_id, "outside", "flag", tuple(dict.fromkeys(reasons)),
                                primary.kind, primary.event_date, tuple(comparisons))
    return TemporalDecision(passage_id, "outside", "filter", tuple(dict.fromkeys(reasons)),
                            primary.kind, primary.event_date, tuple(comparisons))


@dataclass(frozen=True)
class TemporalResolution:
    selection: GoverningEventSelection
    policy_id: str
    decisions: tuple[TemporalDecision, ...]
    kept_ids: tuple[str, ...]
    filtered_ids: tuple[str, ...]
    issues: tuple[tuple[str, str, str], ...]  # (kind, instrument or passage, detail)

    def as_dict(self) -> dict[str, Any]:
        return {"selection": self.selection.as_dict(), "policy": self.policy_id,
                "kept_ids": list(self.kept_ids), "filtered_ids": list(self.filtered_ids),
                "decisions": [d.as_dict() for d in self.decisions if d.action != "keep" or d.reasons
                              != ("governing_event_" + self.selection.status,)],
                "issues": [list(i) for i in self.issues]}


def resolve_candidates(
    candidates: Iterable[str], bindings: Mapping[str, Sequence[VersionApplicability]],
    selection: GoverningEventSelection, *, texts: Mapping[str, str] | None = None,
    policy: TemporalPolicy = CONSERVATIVE,
) -> TemporalResolution:
    """Resolve admissible versions in candidate order, without reordering survivors.

    Issues expose (a) an instrument whose every bound candidate version was removed
    and (b) several distinct versions of one instrument compatible at the same date.
    """
    ordered = list(dict.fromkeys(candidates))
    decisions = [decide_passage(pid, tuple(bindings.get(pid, ())), selection,
                                text=(texts or {}).get(pid, ""), policy=policy) for pid in ordered]
    by_id = {d.passage_id: d for d in decisions}
    issues: list[tuple[str, str, str]] = []
    versions: dict[str, dict[str, set[str]]] = {}
    for pid in ordered:
        for binding in bindings.get(pid, ()):
            if binding.instrument_id != "unknown" and binding.has_interval:
                slot = versions.setdefault(binding.instrument_id, {})
                slot.setdefault(binding.version_id, set()).add(by_id[pid].action + ":" + by_id[pid].status)
    for instrument in sorted(versions):
        states = versions[instrument]
        if all(all(s.startswith("filter:") for s in values) for values in states.values()):
            issues.append(("no_admissible_version_among_candidates", instrument,
                           ",".join(sorted(states))))
        compatible = sorted(v for v, values in states.items() if "keep:compatible" in values
                            or "flag:compatible" in values)
        if len(compatible) > 1:
            issues.append(("multiple_compatible_versions", instrument, ",".join(compatible)))
    return TemporalResolution(
        selection, policy.id, tuple(decisions),
        tuple(d.passage_id for d in decisions if d.action != "filter"),
        tuple(d.passage_id for d in decisions if d.action == "filter"), tuple(issues))
