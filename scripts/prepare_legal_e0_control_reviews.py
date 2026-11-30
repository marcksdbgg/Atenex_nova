"""Prepare separately labelled blind E0 control response review, retaining full supplied context and failures."""

import argparse
import copy
import json
import random
from pathlib import Path

from compile_legal_temporal_registry import pinned_files
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256
from run_legal_additional_generation import inspect_generation_row
from run_legal_e0_controls import load_jobs, validate_row


def prepare(preparation, preparation_pin, replay, catalog, catalog_pin, controls, output, start, stop):
    if output.exists():
        raise FileExistsError("Preserve existing review batch")
    prepared, jobs = load_jobs(preparation, preparation_pin)
    pinned_files(catalog / "freeze.json", catalog_pin)
    frozen_catalog = json.loads((catalog / "freeze.json").read_text())
    for path, expected in frozen_catalog["source_copies"].items():
        if sha256(Path(path)) != expected:
            raise ValueError("Review source copy changed")
    parent_dataset = json.loads((catalog / "dataset.json").read_text())
    dataset = json.loads((preparation / 'source-catalog.json').read_text())
    if (dataset['parent_catalog_sha256'] != sha256(catalog / 'dataset.json')
            or any(dataset[k] != parent_dataset[k] for k in ('cases', 'evidence', 'sources',
                'reference_path', 'reference_sha256', 'inventory_snapshot', 'inventory_generation'))):
        raise ValueError('Control reference catalog differs from parent')
    if sha256(Path(dataset["reference_path"])) != dataset["reference_sha256"]:
        raise ValueError("Review reference changed")
    if (dataset["inventory_generation"], dataset["inventory_snapshot"]) != (parent_dataset["inventory_generation"], parent_dataset["inventory_snapshot"]):
        raise ValueError("Review/generator inventory differs")
    manifest = json.loads((replay / "manifest.json").read_text())
    if (manifest["preparation_freeze_sha256"] != preparation_pin
            or Path(manifest["preparation_root"]).resolve() != preparation.resolve()
            or manifest["preparation_manifest_sha256"] != sha256(preparation / "manifest.json")
            or manifest["options"] != prepared["options"]):
        raise ValueError("Replay preparation identity differs")
    cases = {c["id"]: c for c in dataset["cases"]}
    case_ids = sorted({j["case_id"] for j in jobs})
    if len(cases) != len(dataset["cases"]) or set(cases) != set(case_ids) or not 0 <= start < stop <= len(case_ids):
        raise ValueError("Reference questions or selected range differ")
    selected = set(case_ids[start:stop])
    passages = {p["id"]: p for p in dataset["passages"]}
    evidence = dataset["evidence"]
    if len(passages) != len(dataset["passages"]) or len({e["id"] for e in evidence}) != len(evidence):
        raise ValueError("Duplicate passage or reference span IDs")
    rng = random.Random(54618+start)
    rows, keys, ledger = [], {}, []

    def add(row, provenance):
        rid = "R-" + "".join(rng.choices("0123456789abcdef", k=16))
        if rid in keys:
            raise ValueError("Review ID collision")
        row["review_id"] = rid
        rows.append(row)
        keys[rid] = provenance
        return rid

    for job in jobs:
        if job["case_id"] not in selected:
            continue
        case = cases[job["case_id"]]
        envelope = json.loads(Path(job["bundle_path"]).read_text())
        if envelope["query"] != {"id": case["id"], "question": case["question"]}:
            raise ValueError("Reference question differs from generated question")
        path = replay / "responses" / job["config_id"] / f"{case['id']}-r{job['repetition']}.json"
        raw = json.loads(path.read_text())
        validate_row(raw, job, digest(manifest), manifest["options"])
        body, citations, problems = inspect_generation_row(raw)
        supplied = [p["id"] for p in envelope["passages"]]
        for original in envelope["passages"]:
            p = passages[original["id"]]
            if p != original:
                raise ValueError("Review passage differs from supplied passage")
        units = {u for c in case["required_claims"] for u in c["evidence_unit_ids"]}
        for name in ("alternative_complete_evidence_sets", "abstention_support_sets"):
            units.update(u for group in case[name] for u in group)
        units.update(case["additional_context_evidence_unit_ids"])
        units.update(case["declared_evidence_unit_ids"])
        cited = {c["passage_id"] for c in citations}
        rid = add({"question": case["question"], "fact_date": case["fact_date"],
            "track": "closed_documentary_snapshot", "answerability": case["answerability"],
            "reference_answer": case["acceptable_answer"],
            "required_claims": [c["text"] for c in case["required_claims"]], "forbidden_claims": case["forbidden_claims"],
            "reference_evidence": [p for p in evidence if p["unit_id"] in units],
            "response": body, "raw_response_text": raw["raw_response"].get("response")
            if isinstance(raw.get("raw_response"), dict) else json.dumps(raw.get("raw_response")),
            "technical_problems": problems, "provided_passage_ids": supplied,
            "cited_passages": {pid: passages[pid] for pid in sorted(cited) if pid in passages},
            "provided_passages": {pid: passages[pid] for pid in supplied},
            "provided_context": envelope["evidence_rendered"]},
            {"kind": "observed", "path": str(path), "sha256": sha256(path), "case_id": case["id"],
             "config_id": job["config_id"], "rep": job["repetition"], "answerability": case["answerability"]})
        ledger.append({"review_id": rid, "technical_complete": not problems, "problems": problems, "legal_correctness": None})
    control_packet = json.loads((controls / "packet.json").read_text())
    control_key = json.loads((controls / "coordinator-key.json").read_text())
    count = 0
    for row in control_packet["rows"]:
        key = control_key[row["review_id"]]
        if key["kind"] == "control":
            add(copy.deepcopy(row), {**key, "reused_control": True, "source_review_id": row["review_id"]})
            count += 1
    if count != 5 or len(ledger) != len(selected)*6:
        raise ValueError("Incomplete selected factorial or controls")
    rng.shuffle(rows)
    rubric = copy.deepcopy(control_packet["rubric"])
    rubric["e0_scope"] = (
        "Evaluate only the identified supplied originals and stipulated question facts. Full provided_context is included "
        "to check documentary absence claims. Documentary date annotations do not establish legal applicability. "
        "Do not complete unknown temporal limits or select a governing event/law without evidence. "
        "Configuration names are hidden, but empty versus oracle contexts reveal treatment; this is not guaranteed full blinding. Known development controls are separate from the five-arm experiment.")
    atomic_json(output / "packet.json", {"schema_version": 2, "rubric": rubric, "rows": rows})
    atomic_json(output / "coordinator-key.json", keys)
    atomic_json(output / "technical-ledger.json", ledger)
    inputs = [preparation / "source-catalog.json", preparation / "freeze.json", replay / "manifest.json", catalog / "freeze.json", catalog / "dataset.json",
              controls / "packet.json", controls / "coordinator-key.json"]
    atomic_json(output / "preparation-manifest.json", {"inputs": {str(p): sha256(p) for p in inputs},
        "question_range_half_open": [start, stop], "observed": len(ledger), "controls": count,
        "packet_sha256": sha256(output / "packet.json"), "code_sha256": sha256(Path(__file__)),
        "legal_scores_preassigned": False, "held_out_test": False})
    (output / Path(__file__).name).write_bytes(Path(__file__).read_bytes())
    print(json.dumps({"observed": len(ledger), "controls": count, "packet_sha256": sha256(output / "packet.json")}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("preparation", "replay", "catalog", "controls", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("preparation-pin", "catalog-pin"):
        parser.add_argument("--" + name, required=True)
    for name in ("start", "stop"):
        parser.add_argument("--" + name, type=int, required=True)
    args = parser.parse_args()
    prepare(args.preparation, args.preparation_pin, args.replay, args.catalog, args.catalog_pin,
            args.controls, args.output, args.start, args.stop)
