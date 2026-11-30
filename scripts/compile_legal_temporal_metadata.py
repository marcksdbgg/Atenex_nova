"""Compile reviewed documentary facts without assigning legal validity or case scope."""

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from atenex_nova.legal_evidence.infrastructure.file_generation_store import (
    FileGenerationStore,
)
from atenex_nova.legal_evidence.infrastructure.json_inventory import (
    load_active_inventory,
)
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256


def scoped_matches(unit, passages):
    """Return only actual overlap with the subject, never the whole PDF/version."""
    result = []
    for passage in passages:
        if (passage.version.source_sha256, passage.extraction_id) != (
                unit["source_sha256"], unit["extraction_sha256"]):
            continue
        start, end = max(passage.start, unit["raw_char_start"]), min(passage.end, unit["raw_char_end"])
        if start >= end:
            continue
        if passage.text[start-passage.start:end-passage.start] != unit["quote"][start-unit["raw_char_start"]:end-unit["raw_char_start"]]:
            raise ValueError("Subject overlap bytes differ from inventory")
        result.append({"passage_id": passage.id, "matched_subject_raw_char_start": start,
                       "matched_subject_raw_char_end": end,
                       "passage_contains_entire_unit": passage.start <= unit["raw_char_start"] and passage.end >= unit["raw_char_end"]})
    if not result:
        raise ValueError("Documentary subject has no inventory overlap")
    return sorted(result, key=lambda x: x["passage_id"])


def verify_review_receipt(proposal_path, review_path, bindings_path, freeze_path, expected_freeze_sha256):
    """The caller pins the independent receipt; input files cannot approve themselves."""
    if freeze_path is None or not expected_freeze_sha256 or sha256(freeze_path) != expected_freeze_sha256:
        raise ValueError("Independent review freeze is absent or differs from the pinned receipt")
    freeze = json.loads(freeze_path.read_text())
    review = json.loads(review_path.read_text())
    if (freeze["status"] != "Verified" or sha256(review_path) != freeze["review_sha256"]
            or sha256(bindings_path) != freeze["subject_bindings_sha256"]
            or review["subject_bindings_sha256"] != sha256(bindings_path)
            or review["proposal_sha256"] != sha256(proposal_path)):
        raise ValueError("Proposal, review or subject bindings differ from independent receipt")


def verify_candidate_date(fact, judgment, fact_map):
    onset = judgment["diagnostic_candidate_onset"]
    arithmetic = judgment["date_arithmetic"]
    if onset != fact["proposed_formal_onset"]["date"] or arithmetic != fact["relative_rule"]:
        raise ValueError("Candidate onset or arithmetic differs between proposal and review")
    if onset is None:
        return
    # Only the two reviewed calendar operations are supported in this bounded
    # documentary compiler. This checks arithmetic, not legal applicability.
    publications = [f for f in fact_map.values() if f["temporal_role"] == "publication"
                    and set(f["evidence_unit_ids"]) <= set(fact["evidence_unit_ids"])]
    if len(publications) != 1:
        raise ValueError("Candidate onset requires exactly one supported publication date")
    base = date.fromisoformat(publications[0]["date"])
    days = 1
    if isinstance(arithmetic, dict) and "operation" in arithmetic:
        if (arithmetic["operation"] != "date + timedelta(days=120)"
                or arithmetic["base_date"] != base.isoformat()
                or arithmetic["publication_day_counted"] is not False
                or arithmetic["computed_date"] != onset):
            raise ValueError("Unsupported or inconsistent calendar arithmetic")
        days = 120
    if (base + timedelta(days=days)).isoformat() != onset:
        raise ValueError("Candidate onset fails documentary calendar calculation")


def compile_metadata(proposal_path, review_path, bindings_path, inventory_root, output,
                     *, review_freeze_path=None, review_freeze_sha256=None):
    if output.exists():
        raise FileExistsError("Preserve previous metadata version")
    verify_review_receipt(proposal_path, review_path, bindings_path,
                          review_freeze_path, review_freeze_sha256)
    proposal, review, bindings = (json.loads(p.read_text()) for p in (proposal_path, review_path, bindings_path))
    if review["status"] != "Verified" or bindings["status"] != "Verified" or review["proposal_sha256"] != sha256(proposal_path):
        raise ValueError("Independent review absent or bound to another proposal")
    inventory = load_active_inventory(FileGenerationStore(inventory_root / "store"))
    if (bindings["snapshot_id"], bindings["generation_id"]) != (inventory.reference.snapshot_id, inventory.reference.id):
        raise ValueError("Subject bindings belong to another inventory")
    source_hashes = {p.version.source_sha256 for p in inventory.passages}
    allowed = review["original_four_diagnostic_fact_ids"]
    if not allowed or len(set(allowed)) != len(allowed) or set(allowed) != set(bindings["fact_ids"]):
        raise ValueError("Reviewed original-source fact set differs")
    fact_map = {f["fact_id"]: f for f in proposal["temporal_facts"]}
    judgments = {f["fact_id"]: f for f in review["fact_assessments"]}
    binding_map = {f["fact_id"]: f for f in bindings["facts"]}
    units = {u["unit_id"]: u for u in proposal["evidence_units"]}
    raw_sources, verified_units, compiled = {}, {}, []

    def check_unit(uid):
        unit = units[uid]
        source_id = unit["source_sha256"]
        if source_id not in source_hashes:
            raise ValueError("New source cannot enter original-source metadata")
        if uid in verified_units:
            return unit
        if source_id not in raw_sources:
            path = Path(unit["source_path"])
            if sha256(path) != source_id:
                raise ValueError("Original source hash changed")
            raw = subprocess.run(["pdftotext", "-raw", str(path), "-"], check=True,
                                 capture_output=True, timeout=60).stdout
            raw_sources[source_id] = (hashlib.sha256(raw).hexdigest(), raw.decode())
        extraction_hash, text = raw_sources[source_id]
        start, end = unit["raw_char_start"], unit["raw_char_end"]
        if (type(start) is not int or type(end) is not int or not 0 <= start < end <= len(text)
                or extraction_hash != unit["extraction_sha256"] or text[start:end] != unit["quote"]):
            raise ValueError("Documentary evidence interval changed")
        if (unit["physical_pdf_page_start"], unit["physical_pdf_page_end"]) != (
                text[:start].count("\f") + 1, text[:end-1].count("\f") + 1):
            raise ValueError("Documentary evidence physical pages differ")
        verified_units[uid] = {key: unit[key] for key in (
            "unit_id", "source_path", "source_sha256", "extraction_sha256", "raw_char_start",
            "raw_char_end", "quote", "physical_pdf_page_start", "physical_pdf_page_end")}
        return unit

    for fid in allowed:
        fact, judgment, binding = fact_map[fid], judgments[fid], binding_map[fid]
        verify_candidate_date(fact, judgment, fact_map)
        if (judgment["source_scope_category"] != "original_four_only"
                or judgment["material_disagreement_found"] or judgment["hard_filter_allowed"]
                or judgment["candidate_onset_is_legal_valid_time_assignment"]
                or judgment["end_status"] != "unknown" or judgment["end_date"] is not None
                or judgment["end_null_is_infinity"]
                or binding["permit_hard_legal_filter"] or binding["overwrite_valid_time"]):
            raise ValueError("Fact requires unsupported legal activation or unresolved review")
        for uid in fact["evidence_unit_ids"]:
            check_unit(uid)
        subjects = []
        for location in binding["subject_locations"]:
            unit = check_unit(location["unit_id"])
            if any(location[k] != unit[k] for k in ("source_sha256", "extraction_sha256", "raw_char_start", "raw_char_end", "quote")):
                raise ValueError("Reviewed subject differs from original anchor")
            actual = scoped_matches(unit, inventory.passages)
            expected = sorted(({k: row[k] for k in actual[0]} for row in location["matching_typed_passages"]),
                              key=lambda x: x["passage_id"])
            if actual != expected:
                raise ValueError("Reviewed subject-to-passage mapping changed")
            subjects.append({"unit_id": unit["unit_id"], "passage_bindings": actual})
        if {s["unit_id"] for s in subjects} != set(binding["subject_unit_ids"]):
            raise ValueError("Subject coverage differs")
        compiled.append({"fact_id": fid, "temporal_role": fact["temporal_role"],
            "assertion": judgment["independent_acceptable_assertion"], "observed_date": fact.get("date"),
            "formal_onset_candidate": judgment["diagnostic_candidate_onset"],
            "date_arithmetic": judgment["date_arithmetic"], "end_status": "unknown", "end_date": None,
            "subject_bindings": subjects, "evidence_unit_ids": fact["evidence_unit_ids"],
            "support_only_unit_ids": binding["support_only_unit_ids"], "scope_limit": binding["scope_limit"],
            "applicability_to_case": "unknown", "hard_filter_allowed": False, "overwrite_valid_time": False})
    result = {"schema_version": 1, "status": "Verified", "scope": "Documentary metadata sidecar; no legal applicability selection",
        "snapshot_id": inventory.reference.snapshot_id, "inventory_generation_id": inventory.reference.id,
        "inputs": {str(p): sha256(p) for p in (proposal_path, review_path, bindings_path, review_freeze_path)},
        "independent_review_freeze_sha256": review_freeze_sha256,
        "code_sha256": sha256(Path(__file__)), "facts": compiled, "evidence_units": list(verified_units.values()),
        "source_count": len(raw_sources), "fact_count": len(compiled), "query_inputs_read": False,
        "inventory_modified": False, "metadata_part_of_inventory_generation": False,
        "consumer_requirements": ["Preserve fact source scope and explicit unknown applicability.",
            "Do not turn a candidate onset, editorial/publication date or missing end into a legal validity interval.",
            "Subject overlap identifies only its exact subspan; no date propagation to other text in the passage.",
            "If used in a generated response, required support evidence must be budgeted and supplied; metadata is not a substitute citation.",
            "Case event selection requires separately reviewed question inputs, not answer gold."]}
    result["metadata_id"] = "temporal-documentary-" + digest(result)
    atomic_json(output, result)
    print(json.dumps({"metadata_id": result["metadata_id"], "facts": len(compiled), "evidence_units": len(verified_units)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("proposal", "review", "bindings", "inventory-root", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--review-freeze", type=Path, required=True)
    parser.add_argument("--review-freeze-sha256", required=True)
    args = parser.parse_args()
    compile_metadata(args.proposal, args.review, args.bindings, args.inventory_root, args.output,
                     review_freeze_path=args.review_freeze, review_freeze_sha256=args.review_freeze_sha256)
