"""Compile scoped documentary proof groups from caller-pinned independent review.

Original metadata remains immutable. This registry keeps full assertions for
internal traceability; the generator uses only a separate temporal projection.
"""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256


def pinned_files(freeze_path, expected):
    if sha256(freeze_path) != expected:
        raise ValueError("Independent receipt differs from caller pin")
    freeze = json.loads(freeze_path.read_text())
    for name, checksum in freeze["files"].items():
        path = (freeze_path.parent / name).resolve()
        if not path.is_relative_to(freeze_path.parent.resolve()) or sha256(path) != checksum:
            raise ValueError("Frozen review file differs")
    return freeze


def verify_source_units(units):
    raw_sources = {}
    seen = set()
    for unit in units:
        if unit["unit_id"] in seen:
            raise ValueError("Duplicate source proof unit")
        seen.add(unit["unit_id"])
        source = unit["source_sha256"]
        if source not in raw_sources:
            path = Path(unit["source_path"])
            if sha256(path) != source:
                raise ValueError("Original proof source changed")
            raw = subprocess.run(["pdftotext", "-raw", str(path), "-"], capture_output=True,
                                 check=True, timeout=60).stdout
            raw_sources[source] = (hashlib.sha256(raw).hexdigest(), raw.decode())
        extraction, text = raw_sources[source]
        start, end = unit["raw_char_start"], unit["raw_char_end"]
        if (type(start) is not int or type(end) is not int or not 0 <= start < end <= len(text)
                or extraction != unit["extraction_sha256"] or text[start:end] != unit["quote"]
                or unit["physical_pdf_page_start"] != text[:start].count("\f") + 1
                or unit["physical_pdf_page_end"] != text[:end-1].count("\f") + 1):
            raise ValueError("Source proof coordinates or extraction changed")
    return len(raw_sources)


def compile_groups(proposal, review, metadata):
    """Require agreement on original scope and every new complete content set."""
    facts = {f["fact_id"]: f for f in metadata["facts"]}
    judgments = {g["group_id"]: g for g in review["groups"]}
    if len(judgments) != len(review["groups"]):
        raise ValueError("Duplicate group judgment")
    if set(judgments) != {g["group_id"] for g in proposal["subject_groups"]}:
        raise ValueError("Subject group review incomplete")
    result = []
    for group in proposal["subject_groups"]:
        original = facts[group["original_fact_id"]]
        judgment = judgments[group["group_id"]]
        required = list(dict.fromkeys(original["evidence_unit_ids"] + original["support_only_unit_ids"]))
        if (set(required) != set(group["original_required_all_of_unit_ids"])
                or group["original_required_all_of_unit_ids"] != judgment["original_required_all_of_unit_ids"]
                or judgment["subject_unit_id"] != group["subject_unit_id"]
                or judgment["original_fact_id"] != group["original_fact_id"]
                or judgment["original_assertion_preserved"] is not True
                or judgment["substantive_support_error_found"] is not False
                or group["subject_unit_id"] not in {s["unit_id"] for s in original["subject_bindings"]}):
            raise ValueError("Original scope or independent subject review differs")
        new = group["proposed_new_fact"]
        selected = new or original
        onset = selected["formal_onset_candidate"]
        if new:
            if (judgment["decision"] != "supported_new_scoped_assertion_given_authenticated_identity"
                    or new["proposal_id"] != judgment["new_proposal_id"]
                    or new["subject_unit_id"] != group["subject_unit_id"]
                    or new["not_a_replacement_for_original"] is not True
                    or len(new["minimal_complete_evidence_sets"]) != 1):
                raise ValueError("New scoped assertion lacks matching bounded review")
            required = new["minimal_complete_evidence_sets"][0]["unit_ids"]
            if new["minimal_complete_evidence_sets"][0]["all_units_complete"] is not True:
                raise ValueError("Partial proof cannot replace complete units")
            if onset is not None and onset != original["formal_onset_candidate"]:
                raise ValueError("New assertion invents a candidate date")
        elif judgment["decision"] != "retain_original_no_waiver" or judgment["new_proposal_id"] is not None:
            raise ValueError("Original group review differs")
        expected_sets = [{"unit_ids": required, "and_within_set": True}]
        if judgment["content_complete_evidence_sets"] != expected_sets:
            raise ValueError("Independent complete proof set differs")
        if (selected["hard_filter_allowed"] is not False or selected["overwrite_valid_time"] is not False
                or selected["applicability_to_case"] != "unknown" or selected["end_date"] is not None
                or selected["end_status"] != "unknown"):
            raise ValueError("Unsupported legal activation")
        result.append({"group_id": group["group_id"], "fact_id": new["proposal_id"] if new else original["fact_id"],
            "original_fact_id": original["fact_id"], "original_required_all_of_unit_ids": group["original_required_all_of_unit_ids"],
            "subject_unit_id": group["subject_unit_id"], "assertion": selected["assertion"],
            "required_all_of_unit_ids": required, "temporal_role": original["temporal_role"],
            "observed_date": selected["observed_date"], "formal_onset_candidate": onset,
            "date_arithmetic": original["date_arithmetic"] if onset is not None else None,
            "end_date": None, "end_status": "unknown", "applicability_to_case": "unknown",
            "hard_filter_allowed": False, "overwrite_valid_time": False})
    return result


def compile_registry(proposal_path, metadata_path, review_freeze, review_pin,
                     identity_path, identity_freeze, identity_pin, output):
    if output.exists():
        raise FileExistsError("Use a new registry version")
    freeze = pinned_files(review_freeze, review_pin)
    identity_receipt = pinned_files(identity_freeze, identity_pin)
    if identity_receipt["files"].get(str(identity_path.relative_to(identity_freeze.parent))) != sha256(identity_path):
        raise ValueError("Identity receipt is not in independently pinned files")
    review_path = review_freeze.parent / "review.json"
    review = json.loads(review_path.read_text())
    proposal, metadata = (json.loads(p.read_text()) for p in (proposal_path, metadata_path))
    if (freeze["review_sha256"] != sha256(review_path)
            or review["metadata"]["proposal_sha256"] != sha256(proposal_path)
            or proposal["metadata"]["inputs"].get(str(metadata_path)) != sha256(metadata_path)):
        raise ValueError("Review/proposal/original metadata cross-binding differs")
    # Additional identity evidence is read from the pinned receipt's directory.
    identities = json.loads(identity_path.read_text())
    if (identities["schema_version"] != "documentary-unit-membership-v2"
            or identities["inputs"]["original_B_freeze_sha256"] != review_pin
            or identities["inputs"]["metadata_sha256"] != sha256(metadata_path)
            or identities["inputs"]["proposal_sha256"] != sha256(proposal_path)):
        raise ValueError("Membership receipt cross-binding differs")
    evidence_path = identity_path.parent / "evidence-units-v2.json"
    if identity_receipt["files"].get(str(evidence_path.relative_to(identity_freeze.parent))) != sha256(evidence_path):
        raise ValueError("Identity evidence not included in pinned receipt")
    evidence = json.loads(evidence_path.read_text())["evidence_units"]
    source_count = verify_source_units(evidence)
    units = {u["unit_id"]: u for u in evidence}
    for original in proposal["evidence_units"]:
        current = units[original["unit_id"]]
        if any(current[k] != original[k] for k in (
                "source_sha256", "extraction_sha256", "raw_char_start", "raw_char_end", "quote")):
            raise ValueError("Original source proof changed in identity receipt")
    if (identities["snapshot_id"], identities["inventory_generation_id"]) != (
            metadata["snapshot_id"], metadata["inventory_generation_id"]):
        raise ValueError("Identity receipt belongs to another inventory")
    blocks = {b["block_id"]: b for b in identities["blocks"]}
    for identity in identities["bindings"]:
        unit = units[identity["unit_id"]]
        if any(identity[k] != unit[k] for k in (
                "source_sha256", "extraction_sha256", "raw_char_start", "raw_char_end")):
            raise ValueError("Identity has wrong exact source coordinates")
        if identity["identity_is_documentary_not_applicability"] is not True:
            raise ValueError("Identity cannot certify applicability")
        if identity["quote"] != unit["quote"] or not identity["membership_evidence_unit_ids"]:
            raise ValueError("Membership evidence is absent or differs")
        for uid in identity["membership_evidence_unit_ids"]:
            evidence_unit = units[uid]
            if any(evidence_unit[k] != unit[k] for k in ("source_sha256", "extraction_sha256")):
                raise ValueError("Membership evidence belongs to another source/extraction")
        path = identity["membership_path_block_ids"]
        standalone = (identity["documentary_role"] == "issue_header" or (
            identity["documentary_role"] == "editorial_label"
            and identity["title_identity_unit_id"] == identity["unit_id"]
            and identity["membership_relation"] == "self_contained_editorial_title_and_edition_observation_only"))
        if not path and not standalone:
            raise ValueError("Non-header unit has no reviewed membership path")
        if len(path) != len(set(path)):
            raise ValueError("Cyclic membership path")
        for index, block_id in enumerate(path):
            block = blocks[block_id]
            if (any(block[k] != unit[k] for k in ("source_sha256", "extraction_sha256"))
                    or block["membership_review_status"] != "Verified"
                    or not block["raw_char_start"] <= unit["raw_char_start"] < unit["raw_char_end"] <= block["raw_char_end"]
                    or block["parent_block_id"] != (path[index+1] if index+1 < len(path) else None)
                    or not block["boundary_evidence_unit_ids"]
                    or not set(block["boundary_evidence_unit_ids"]) <= set(units)):
                raise ValueError("Invalid reviewed block membership chain")
    groups = compile_groups(proposal, review, metadata)
    bound = {u["unit_id"] for u in identities["bindings"]}
    if any(not (set(g["required_all_of_unit_ids"]) | {g["subject_unit_id"]}) <= bound for g in groups):
        raise ValueError("Not every content/subject unit has authenticated identity")
    result = {"status": "Verified", "scope": "Reviewed documentary registry; no case law selection",
        "snapshot_id": metadata["snapshot_id"], "inventory_generation_id": metadata["inventory_generation_id"],
        "inputs": {str(p): sha256(p) for p in (proposal_path, metadata_path, review_freeze, identity_path, identity_freeze)},
        "review_freeze_sha256": review_pin, "identity_freeze_sha256": identity_pin,
        "source_count": source_count, "code_sha256": sha256(Path(__file__)),
        "evidence_units": evidence, "identities": identities["bindings"], "membership_blocks": identities["blocks"], "groups": groups,
        "original_facts_preserved": metadata["facts"], "generator_projection_only": True,
        "held_out": False, "human_review": False, "query_or_gold_inputs_read": False}
    result["registry_id"] = "temporal-registry-" + digest(result)
    atomic_json(output, result)
    print(json.dumps({"registry_id": result["registry_id"], "groups": len(groups), "source_count": source_count}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("proposal", "metadata", "review-freeze", "identity", "identity-freeze", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--review-pin", required=True)
    parser.add_argument("--identity-pin", required=True)
    args = parser.parse_args()
    compile_registry(args.proposal, args.metadata, args.review_freeze, args.review_pin,
                     args.identity, args.identity_freeze, args.identity_pin, args.output)
