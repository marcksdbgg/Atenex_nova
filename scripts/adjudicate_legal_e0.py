"""Apply explicit E0 coordinator decisions to frozen independent reference packets."""

import argparse
import copy
import json
from pathlib import Path

from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256


def adjudicate(root, decisions_path, output):
    if output.exists():
        raise FileExistsError("Preserve existing dataset versions")
    decisions = json.loads(decisions_path.read_text())
    if decisions["status"] != "Verified":
        raise ValueError("Coordinator decisions must be explicit and final")
    packets, units, aliases = {}, {}, {}
    for rel, expected in decisions["packet_sha256"].items():
        if sha256(root / rel) != expected:
            raise ValueError("Frozen input changed: " + rel)
        packet = json.loads((root / rel).read_text())
        packets[rel] = packet
        for unit in packet["evidence_units"]:
            # Same source interval has one identity even when reviewers name it differently.
            key = "E0-U-" + digest([unit["source_sha256"], unit["extraction_sha256"],
                                    unit["raw_char_start"], unit["raw_char_end"]])[:20]
            canonical = copy.deepcopy(unit)
            canonical["unit_id"] = key
            canonical["document_id"] = "E0-D-" + unit["source_sha256"][:20]
            canonical["annotation_origins"] = []
            if key in units:
                if units[key]["quote"] != unit["quote"]:
                    raise ValueError("Conflicting quotes for the same source interval")
            else:
                units[key] = canonical
            units[key]["annotation_origins"].append({"packet": rel, "original_unit_id": unit["unit_id"],
                                                   "original_document_id": unit["document_id"]})
            alias = (rel, unit["unit_id"])
            if alias in aliases:
                raise ValueError("Duplicate source unit ID")
            aliases[alias] = key
    for rel, expected in decisions["supporting_artifact_sha256"].items():
        if sha256(root / rel) != expected:
            raise ValueError("Supporting audit changed: " + rel)
    authored = {c["case_id"]: (rel, c) for rel, p in packets.items()
                if rel.startswith("author-") for c in p["cases"]}
    if set(authored) != set(decisions["cases"]) or len(authored) != 24:
        raise ValueError("Expected explicit decisions for all24 original cases")
    rows, agreement = [], []
    for cid, decision in decisions["cases"].items():
        rel = decision["base_packet"]
        matches = [c for c in packets[rel]["cases"] if c["case_id"] == cid]
        if len(matches) != 1:
            raise ValueError("Case identity mismatch")
        row = copy.deepcopy(matches[0])
        author_rel, original = authored[cid]
        if row["question"] != original["question"] or row.get("fact_date") != original.get("fact_date"):
            raise ValueError("Blind question or fact date changed")
        agreement.append({"case_id": cid, "author": original["answerability"],
                          "reviewer": row["answerability"], "exact": original["answerability"] == row["answerability"]})
        row.update(copy.deepcopy(decision.get("replace_fields", {})))
        if row["case_id"] != cid or row["question"] != original["question"] or row.get("fact_date") != original.get("fact_date"):
            raise ValueError("Decisions must not rewrite frozen questions")

        def refs(values, packet_rel=rel):
            result = []
            for value in values:
                reference = (packet_rel, value) if isinstance(value, str) else (value["packet"], value["unit_id"])
                result.append(aliases[reference])
            if len(result) != len(set(result)):
                raise ValueError("Duplicate resolved unit reference")
            return result

        for claim in row["required_claims"]:
            claim["evidence_unit_ids"] = refs(claim["evidence_unit_ids"])
        claim_ids = {c["claim_id"] for c in row["required_claims"]}
        if len(claim_ids) != len(row["required_claims"]):
            raise ValueError("Duplicate claims")
        for field in ("alternative_complete_evidence_sets", "abstention_support_sets"):
            for group in row[field]:
                group["unit_ids"] = refs(group["unit_ids"])
                group["claim_evidence_map"] = {
                    key: refs(values) for key, values in group.get("claim_evidence_map", {}).items()}
                if set(group["claim_evidence_map"]) - claim_ids:
                    raise ValueError("Evidence mapping names a removed claim")
                if any(set(values) - set(group["unit_ids"]) for values in group["claim_evidence_map"].values()):
                    raise ValueError("Evidence mapping escapes its alternative")
        row["additional_context_evidence_unit_ids"] = refs(decision.get("additional_context_units", []))
        row.update(review_status="Verified", split="development", human_jurist_review=False,
                   held_out_test=False, adjudicated_gold=False)
        row["adjudication"] = {"status": "Verified", "scope": "automated closed-documentary development reference",
            "author_path": author_rel, "review_path": rel, "rationale": decision["rationale"],
            "decision_sha256": sha256(decisions_path)}
        row["complexity"] = {"certified_inferential_hop_count": None,
            "complete_evidence_set_sizes": [len(x["unit_ids"]) for x in row["alternative_complete_evidence_sets"]],
            "scope": "Unit counts do not certify inferential depth"}
        row["uncertainty"] = "Referencia automatizada de desarrollo; sin certificación de aplicabilidad externa."
        if (row["answerability"] == "answerable") != bool(row["alternative_complete_evidence_sets"]):
            raise ValueError("Answerability contradicts evidence alternatives")
        rows.append(row)
    used = {uid for row in rows for claim in row["required_claims"] for uid in claim["evidence_unit_ids"]}
    used.update(uid for row in rows for field in ("alternative_complete_evidence_sets", "abstention_support_sets")
                for group in row[field] for uid in group["unit_ids"])
    used.update(uid for row in rows for uid in row["additional_context_evidence_unit_ids"])
    result = {"schema_version": 1, "dataset_role": "development", "human_jurist_review": False,
        "held_out_test": False, "reference_origin": "two_agent_reviews_with_coordinator_adjudication",
        "inputs": decisions["packet_sha256"], "supporting_artifacts": decisions["supporting_artifact_sha256"],
        "decisions_path": str(decisions_path), "decisions_sha256": sha256(decisions_path),
        "code_sha256": sha256(Path(__file__)), "evidence_units": [units[k] for k in sorted(used)],
        "cases": rows, "counts": {label: sum(c["answerability"] == label for c in rows)
                                   for label in ("answerable", "insufficient", "ambiguous")},
        "pre_adjudication_agreement": {"n": len(agreement), "exact_answerability": sum(x["exact"] for x in agreement),
                                      "per_case": agreement},
        "independent_case_count": None, "semantic_grouping_complete": False,
        "limitations": ["All24 questions are known development material; same-family automatic reviews may share errors.",
            "Original source publications and frozen compilations do not certify exhaustive historical or current applicability.",
            "New2024 acquisitions remain outside this frozen four-source package.",
            "Absence statements rely on the packet manifest/question, not fabricated normative citations.",
            "No E0 configuration has been scored by this adjudication."]}
    atomic_json(output, result)
    print(json.dumps({"path": str(output), "sha256": sha256(output), "cases": len(rows),
                      "units": len(used), "counts": result["counts"]}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "decisions", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    adjudicate(args.root, args.decisions, args.output)
