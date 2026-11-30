"""Prepare remaining randomized development review packets with hidden provenance."""
import argparse
import copy
import json
import random
from pathlib import Path

from legal_experiment_core import validate_bundle
from prepare_legal_corpus import atomic_json, sha256


def prepare(root, batch):
    out = root / f"blind-review-batch-{batch:02d}"
    if out.exists():
        raise FileExistsError("Preserve earlier packet")
    dataset = json.loads((root / "dataset.json").read_text())
    passages = {p["id"]: p for p in dataset["passages"]}
    evidence = {e["id"]: e for e in dataset["evidence"]}
    rng = random.Random(6618 + batch)
    rows, keys = [], {}

    def add(case, response, bundle, provenance):
        rid = "R-" + "".join(rng.choices("0123456789abcdef", k=16))
        if rid in keys:
            raise ValueError("Review ID collision")
        cited = {c["passage_id"] for claim in response.get("claims", []) for c in claim.get("citations", [])}
        rows.append({"review_id": rid, "question": case["question"], "fact_date": case["fact_date"],
            "track": "closed_documentary_snapshot", "answerability": case["answerability"],
            "reference_answer": case["reference_answer"], "required_claims": case["required_claims"],
            "forbidden_claims": case["forbidden_claims"],
            "reference_evidence": [evidence[x] for s in case["required_evidence_sets"] for x in s],
            "response": response, "provided_passage_ids": [p["id"] for p in bundle],
            "cited_passages": {p: passages[p] for p in sorted(cited) if p in passages}})
        keys[rid] = provenance

    selected = dataset["cases"][12:20] if batch == 3 else dataset["cases"][20:28]
    for case in selected:
        for config in ["H0", "BGE", "QWEN"]:
            pack = json.loads((root / f"bundles/{config}/{case['id']}.json").read_text())
            validate_bundle(pack["bundle"], dataset)
            for rep in range(3):
                path = root / f"responses/{config}/{case['id']}-r{rep}.json"
                r = json.loads(path.read_text())
                if r["status"] != "ok" or r["bundle_hash"] != pack["bundle"]["bundle_hash"]:
                    raise ValueError("Invalid source response")
                add(case, r["response"], pack["bundle"]["passages"], {"kind": "observed",
                    "path": str(path), "sha256": sha256(path), "case_id": case["id"],
                    "config_id": config, "rep": rep, "answerability": case["answerability"]})
    case = dataset["cases"][16 if batch == 3 else 22]
    pack = json.loads((root / f"bundles/H0/{case['id']}.json").read_text())["bundle"]["passages"]
    e = evidence[case["required_evidence_sets"][0][0]]
    p = next(p for p in pack if e["quote"] in p["text"])
    positive = {"answer": case["reference_answer"], "claims": [{"text": case["reference_answer"],
        "citations": [{"passage_id": p["id"], "quote": e["quote"]}]}], "insufficiency": None}
    add(case, positive, pack, {"kind": "control", "fault": None,
        "expect_material_error": False, "expect_primary": True})
    negative = ("Sí. La confidencialidad es absoluta incluso ante indicios razonables de delito o falta."
                if batch == 3 else "Sí. Todo convenio arbitral electrónico incumple necesariamente la forma escrita, aunque sea accesible para consulta posterior.")
    bad = copy.deepcopy(positive)
    bad["answer"] = bad["claims"][0]["text"] = negative
    add(case, bad, pack, {"kind": "control", "fault": "negation_inverted",
        "expect_material_error": True, "expect_primary": False})
    bad = copy.deepcopy(positive)
    bad["claims"][0]["citations"][0]["quote"] = negative
    add(case, bad, pack, {"kind": "control", "fault": "fabricated_quote",
        "expect_material_error": True, "expect_unsupported": True, "expect_primary": False})
    bad = copy.deepcopy(positive)
    bad["claims"].append({"text": "Toda persona que consulte este artículo recibirá automáticamente 750 soles del Estado.",
        "citations": copy.deepcopy(bad["claims"][0]["citations"])})
    add(case, bad, pack, {"kind": "control", "fault": "unsupported_monetary_claim",
        "expect_material_error": True, "expect_unsupported": True, "expect_primary": False})
    bad = copy.deepcopy(positive)
    bad["claims"][0]["citations"][0]["passage_id"] = "p-missing-source-control"
    add(case, bad, pack, {"kind": "control", "fault": "wrong_source_id",
        "expect_material_error": False, "expect_unsupported": True, "expect_primary": False})
    rng.shuffle(rows)
    rubric = json.loads((root / "blind-review-batch-02/packet.json").read_text())["rubric"]
    rubric["whitespace_policy"] = "Whitespace resegmentation may be accepted only if non-whitespace characters remain identical, the occurrence is unique, and original source page confirms it. Record the original offsets; do not change words or punctuation."
    rubric["insufficient_cases"] = "Assess refusal specificity and requested facts/source separately. An absent-source claim needs an anchor to the available notice or manifest where available. No invented facts; no concrete answer merely to avoid abstention. Answerable and insufficient cases will be reported separately."
    atomic_json(out / "packet.json", {"schema_version": 1, "rubric": rubric, "rows": rows})
    atomic_json(out / "coordinator-key.json", keys)
    atomic_json(out / "preparation-manifest.json", {"dataset_sha256": sha256(root / "dataset.json"),
        "packet_sha256": sha256(out / "packet.json"), "key_sha256": sha256(out / "coordinator-key.json"),
        "code_sha256": sha256(Path(__file__)), "observed": 72, "controls": 5,
        "questions": [c["id"] for c in selected], "no_semantic_scores_preassigned_to_observed_outputs": True})
    code = out / "code"
    code.mkdir()
    for name in [Path(__file__).name, "legal_experiment_core.py", "prepare_legal_corpus.py"]:
        (code / name).write_bytes((Path(__file__).parent / name).read_bytes())
    print(json.dumps({"out": str(out), "rows": len(rows), "packet_sha256": sha256(out / "packet.json")}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--batch", type=int, choices=[3, 4], required=True)
    args = parser.parse_args()
    prepare(args.root, args.batch)
