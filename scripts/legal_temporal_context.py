"""Expose documentary temporal metadata only when its proof is in the evidence pack.

This module does not infer legal validity, select a governing event or discard law.
Its caller must first authenticate the reviewed metadata and source inventory.
"""


def interval_matches(unit, passages):
    """Exact-source intersections, preserving the original unit's coordinates."""
    matches = []
    for p in passages:
        if (p.version.source_sha256, p.extraction_id) != (
                unit["source_sha256"], unit["extraction_sha256"]):
            continue
        start, end = max(p.start, unit["raw_char_start"]), min(p.end, unit["raw_char_end"])
        if start < end:
            if p.text[start-p.start:end-p.start] != unit["quote"][start-unit["raw_char_start"]:end-unit["raw_char_start"]]:
                raise ValueError("Temporal proof text differs from packed source interval")
            matches.append({"passage_id": p.id, "start": start, "end": end})
    return sorted(matches, key=lambda r: (r["start"], r["end"], r["passage_id"]))


def complete_unit(unit, matches):
    cursor = unit["raw_char_start"]
    for match in matches:
        if match["start"] > cursor:
            return False
        cursor = max(cursor, match["end"])
    return cursor >= unit["raw_char_end"]


def choose_unit_cover(unit, passages):
    """Deterministic interval cover from existing passages, without new text.

    Prefer a complete containing passage with the least surrounding text. If no
    single passage contains the unit, cover left to right by greatest interval
    reach, then least passage length and ID. This is not a token-optimal cover.
    Return None for any uncovered character; never substitute another extraction.
    """
    by_id = {p.id: p for p in passages}
    if len(by_id) != len(passages):
        raise ValueError("Duplicate passage identity in temporal proof inventory")
    matches = interval_matches(unit, passages)
    containing = [m for m in matches if m["start"] == unit["raw_char_start"]
                  and m["end"] == unit["raw_char_end"]]
    if containing:
        best = min(containing, key=lambda m: (len(by_id[m["passage_id"]].text), m["passage_id"]))
        return [best["passage_id"]]
    selected, cursor = [], unit["raw_char_start"]
    while cursor < unit["raw_char_end"]:
        eligible = [m for m in matches if m["start"] <= cursor < m["end"]]
        if not eligible:
            return None
        best = min(eligible, key=lambda m: (-m["end"], len(by_id[m["passage_id"]].text), m["passage_id"]))
        selected.append(best["passage_id"])
        cursor = best["end"]
    return selected


def temporal_context(metadata, passages):
    """Return proof-backed facts and a separate diagnostic of unavailable support.

    Diagnostics are for evaluation, never free context for the generator. The
    caller must include serialized visible facts in its evidence token budget.
    Only subject intersections actually packed are exposed, not entire versions.
    """
    units = {u["unit_id"]: u for u in metadata["evidence_units"]}
    if len(units) != len(metadata["evidence_units"]):
        raise ValueError("Duplicate temporal evidence unit")
    matches = {uid: interval_matches(unit, passages) for uid, unit in units.items()}
    complete = {uid for uid, unit in units.items() if complete_unit(unit, matches[uid])}
    visible, diagnostic = [], []
    for fact in metadata["facts"]:
        subjects = []
        for subject in fact["subject_bindings"]:
            uid = subject["unit_id"]
            if matches[uid]:
                subjects.append({"unit_id": uid, "source_sha256": units[uid]["source_sha256"],
                                 "extraction_sha256": units[uid]["extraction_sha256"],
                                 "packed_intersections": matches[uid]})
        if not subjects:
            continue
        required = set(fact["evidence_unit_ids"]) | set(fact["support_only_unit_ids"])
        missing = sorted(required - complete)
        if missing:
            diagnostic.append({"fact_id": fact["fact_id"], "kind": "temporal_proof_not_packed",
                               "missing_unit_ids": missing})
            continue
        if (fact["hard_filter_allowed"] is not False or fact["overwrite_valid_time"] is not False
                or fact["applicability_to_case"] != "unknown" or fact["end_date"] is not None
                or fact["end_status"] != "unknown"):
            raise ValueError("Unsupported activation in documentary temporal metadata")
        visible.append({
            "fact_id": fact["fact_id"], "temporal_role": fact["temporal_role"],
            "assertion": fact["assertion"], "observed_date": fact["observed_date"],
            "formal_onset_candidate": fact["formal_onset_candidate"],
            "date_arithmetic": fact["date_arithmetic"], "end_status": "unknown",
            "applicability_to_case": "unknown", "subject_intersections": subjects,
            "proof": [{"unit_id": uid, "packed_intersections": matches[uid]} for uid in sorted(required)],
            "scope_limit": fact["scope_limit"],
        })
    return visible, diagnostic


def reviewed_temporal_context(registry, passages):
    """Project only documentary dates/roles from an authenticated scoped registry.

    The caller authenticates the registry receipt. Complete content AND identity
    proof is mandatory. Assertion prose, material outcomes and missing-proof
    diagnostics never enter this projection. Unknown endpoints remain unknown.
    """
    units = {u["unit_id"]: u for u in registry["evidence_units"]}
    if len(units) != len(registry["evidence_units"]):
        raise ValueError("Duplicate temporal registry unit")
    matches = {uid: interval_matches(unit, passages) for uid, unit in units.items()}
    complete = {uid for uid, unit in units.items() if complete_unit(unit, matches[uid])}
    identities = {i["unit_id"]: i for i in registry["identities"]}
    visible, diagnostics = [], []
    for group in registry["groups"]:
        subject = group["subject_unit_id"]
        if not matches[subject]:
            continue
        identity = identities.get(subject)
        required = group["required_all_of_unit_ids"]
        if not required or len(required) != len(set(required)):
            raise ValueError("Invalid complete temporal proof set")
        missing_identity = [uid for uid in set(required) | {subject} if uid not in identities]
        if missing_identity:
            diagnostics.append({"group_id": group["group_id"], "kind": "temporal_identity_missing",
                                "unit_ids": sorted(missing_identity)})
            continue
        missing = sorted(set(required) - complete)
        if missing:
            diagnostics.append({"group_id": group["group_id"], "kind": "temporal_proof_not_packed",
                                "unit_ids": missing})
            continue
        if group["hard_filter_allowed"] is not False or group["applicability_to_case"] != "unknown":
            raise ValueError("Unsupported legal activation in temporal registry")
        visible.append({
            "id": group["fact_id"], "subject": subject,
            "identity": {k: identity[k] for k in (
                "container_instrument", "documentary_role", "target_instrument_or_article")},
            "role": group["temporal_role"], "observed_date": group["observed_date"],
            "formal_onset_candidate": group["formal_onset_candidate"],
            "date_arithmetic": group["date_arithmetic"],
            "subject_intersections": [[m["passage_id"], m["start"], m["end"]] for m in matches[subject]],
            "proof": {uid: [[m["passage_id"], m["start"], m["end"]] for m in matches[uid]] for uid in required},
        })
    return visible, diagnostics


def question_temporal_projection(case):
    """Keep question wording and modality, without annotator legal interpretations.

    This is annotated question data, not accepted fact truth. Its entire serialized
    form must be charged to the same evidence budget as the documentary projection.
    """
    mentions = []
    for row in case["temporal_mentions"]:
        value = {k: row[k] for k in ("type", "assertion_mode", "anchor")}
        for key in ("date", "duration", "date_components", "range_end"):
            if key in row:
                value[key] = row[key]
        mentions.append(value)
    return {"mentions": mentions, "truth_status": "as_worded_in_question",
            "governing_event": "unknown", "selected_law": "unknown"}
