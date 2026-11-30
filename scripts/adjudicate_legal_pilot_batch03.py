"""Freeze source-backed coordinator decisions for the third pilot development batch."""

import argparse
import copy
import datetime
import json
from pathlib import Path

from prepare_legal_corpus import atomic_json, sha256

EXPECTED = {
    "author-a/cases.json": "5e251b0c4ee69947494046f724e79add6f533637681010f2de89b81f1fd48082",
    "author-b/cases.json": "12c8789f68b76a249ca177f02d41d6030931e1ad4eabc3d2f9e30d89c1926cb7",
    "reviewer-a-of-b/annotations.json": "4115da1c687c6ed4f618dc4be896954973c517fbfd7b057f828896ceabd2959d",
    "reviewer-b-of-a/annotations.json": "cdf5915720b0ddf4792e25c8377a41a7e88f9977074ec2a96f83752055609f89",
}


def adjudicate(root):
    output = root / "adjudicated-development-v1.json"
    if output.exists():
        raise FileExistsError("Preserve frozen adjudication")
    packets = {}
    for name, expected in EXPECTED.items():
        if sha256(root / name) != expected:
            raise ValueError("Frozen input changed: " + name)
        packets[name] = json.loads((root / name).read_text())
    decisions = json.loads((root / "coordinator-decisions.json").read_text())
    if decisions["status"] != "Verified":
        raise ValueError("Coordinator decisions are not final")
    inputs = dict(EXPECTED)
    for reviewer, letter in (("reviewer-a-of-b", "a"), ("reviewer-b-of-a", "b")):
        name = f"coordinator-review-audit-{letter}.json"
        audit = json.loads((root / name).read_text())
        if audit["errors"] or audit["packet_sha256"] != EXPECTED[f"{reviewer}/annotations.json"]:
            raise ValueError("Missing verified original-source audit")
        inputs[name] = sha256(root / name)
    inputs["coordinator-decisions.json"] = sha256(root / "coordinator-decisions.json")
    cases, units, agreements = [], [], []
    for author, reviewer in (("a", "reviewer-b-of-a"), ("b", "reviewer-a-of-b")):
        authored = packets[f"author-{author}/cases.json"]
        reviewed = packets[f"{reviewer}/annotations.json"]
        original = {c["case_id"]: c for c in authored["cases"]}
        if len(original) != 40 or set(original) != {c["case_id"] for c in reviewed["cases"]}:
            raise ValueError("Case identity mismatch")
        units.extend(copy.deepcopy(reviewed["evidence_units"]))
        for candidate in reviewed["cases"]:
            row = copy.deepcopy(candidate)
            source = original[row["case_id"]]
            if row["question"] != source["question"]:
                raise ValueError("Question changed")
            agreements.append({"case_id": row["case_id"], "author": source["answerability"],
                "reviewer": row["answerability"], "exact": source["answerability"] == row["answerability"]})
            row.update(split="development", review_status="Verified",
                reference_origin="two_agent_reviews_with_coordinator_adjudication", human_jurist_review=False,
                adjudicated_gold=False)
            row["adjudication"] = {"status": "Verified", "scope": "automated closed-documentary development reference",
                "rationale": decisions["decisions"].get(row["case_id"],
                    "Conclusión y condiciones concordantes tras contraste; conservar referencia independiente y anclas verificadas. No se infiere aplicabilidad externa."),
                "author_path": f"author-{author}/cases.json", "review_path": f"{reviewer}/annotations.json"}
            if "uncertainty" in row:
                row["original_reviewer_uncertainty"] = row.pop("uncertainty")
            row["uncertainty"] = "Referencia automatizada de desarrollo adjudicada; sin certificación humana ni de aplicabilidad jurídica externa."
            row.setdefault("complexity", {})["certified_inferential_hop_count"] = None
            if row["case_id"] == "PE-P03-A-023":
                optional = "PE-P03-A-023-RB-C03"
                row["required_claims"] = [c for c in row["required_claims"] if c["claim_id"] != optional]
                row["additional_context_evidence_unit_ids"] = ["S378_2"]
                for group in row["alternative_complete_evidence_sets"]:
                    group["unit_ids"].remove("S378_2")
                    group["indispensable_roles"].pop("S378_2")
                    group["claim_evidence_map"].pop(optional)
                row["complexity"]["indispensable_units_for_complete_answer"] = 4
            if row["case_id"] == "PE-P03-A-029":
                row["additional_context_evidence_unit_ids"] = ["S437"]
            cases.append(row)
    if len({u["unit_id"] for u in units}) != len(units):
        raise ValueError("Duplicate final evidence units")
    result = {"schema_version": 1, "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "dataset_role": "development", "reference_origin": "two_agent_reviews_with_coordinator_adjudication",
        "human_jurist_review": False, "held_out_test": False, "batch_complete": True,
        "inputs": inputs, "code_sha256": sha256(Path(__file__)), "evidence_units": units, "cases": cases,
        "counts": {label: sum(c["answerability"] == label for c in cases)
                   for label in ("answerable", "insufficient", "ambiguous")},
        "pre_adjudication_agreement": {"n": len(agreements), "exact_answerability": sum(r["exact"] for r in agreements),
                                      "per_case": agreements},
        "independent_case_count": None, "semantic_grouping_complete": False,
        "limitations": ["Both reviewers use the same model family; agreement is not accuracy or human expertise.",
            "Known development material; no held-out test created.",
            "Unit counts and operative-rule groups do not certify deductive hop counts.",
            "Full pilot completion and cross-batch grouping are recorded separately."]}
    atomic_json(output, result)
    print(json.dumps({"sha256": sha256(output), "cases": len(cases), "units": len(units),
                      "counts": result["counts"], "exact_answerability_agreement": sum(r["exact"] for r in agreements)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    adjudicate(parser.parse_args().root)
