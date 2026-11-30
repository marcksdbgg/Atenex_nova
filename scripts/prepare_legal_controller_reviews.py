"""Prepare blind C response reviews with four fixed depths and all physical failures."""

import argparse
import copy
import json
import random
from pathlib import Path

from compile_legal_temporal_registry import pinned_files
from legal_controller_review_context import validate_for_review
from legal_experiment_core import digest
from prepare_legal_controller_responses import DEPTHS
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_pilot_qwen import code_closure
from run_legal_controller_responses import load_jobs


def check_controls(root, pins):
    for name, pin in pins.items():
        if sha256(root / name) != pin:
            raise ValueError('Reused control input changed')


def prepare(preparation, preparation_pin, replay, catalog, catalog_pin, controls, output, start, stop):
    if output.exists():
        raise FileExistsError("Preserve existing review batch")
    design, jobs = load_jobs(preparation, preparation_pin)
    prepared = json.loads((preparation / 'manifest.json').read_text())
    arms = [f'BGE-DEPTH{depth}' for depth in DEPTHS]
    pinned_files(catalog / "freeze.json", catalog_pin)
    frozen_catalog = json.loads((catalog / "freeze.json").read_text())
    for path, expected in frozen_catalog["source_copies"].items():
        if sha256(Path(path)) != expected:
            raise ValueError("Review source copy changed")
    dataset = json.loads((catalog / "dataset.json").read_text())
    if (sha256(Path(dataset["reference_path"])) != dataset["reference_sha256"]
            or design['inputs'].get(str(Path(dataset['reference_path']).resolve())) != dataset['reference_sha256']):
        raise ValueError("Review reference changed")
    if (dataset["generation_id"], dataset["evidence_snapshot_id"]) != (prepared["generation_id"], prepared["snapshot_id"]):
        raise ValueError("Review/generator inventory differs")
    manifest = json.loads((replay / "manifest.json").read_text())
    if (manifest["preparation_pin"] != preparation_pin
            or Path(manifest["preparation_root"]).resolve() != preparation.resolve()
            or manifest["preparation_manifest_sha256"] != sha256(preparation / "manifest.json")
            or manifest["options"] != prepared["options"] or manifest['generator'] != design['generator']
            or manifest['generator_digest'] != design['generator_digest']
            or manifest['expected_jobs'] != len(jobs)
            or manifest['think'] is not False or manifest['format'] != 'json'):
        raise ValueError("Replay preparation identity differs")
    for name, expected in manifest['code'].items():
        if sha256(replay / 'code' / 'scripts' / name) != expected:
            raise ValueError('Captured generation code changed')
    control_pins = {
        'packet.json': '3d330739d309b43b4b8a33d293a89df02f60bd926281cd535a529c2de0d1d375',
        'coordinator-key.json': '5487facff064c7e477372f392383b0bf16552b66bd17f5c003147b3e44641349',
    }
    check_controls(controls, control_pins)
    cases = {c["id"]: c for c in dataset["cases"]}
    case_ids = sorted({j["case_id"] for j in jobs})
    if len(cases) != len(dataset["cases"]) or not set(case_ids) <= set(cases) or not 0 <= start < stop <= len(case_ids):
        raise ValueError("Reference questions or selected range differ")
    selected = set(case_ids[start:stop])
    passages = {p["id"]: p for p in dataset["passages"]}
    evidence = dataset["evidence"]
    if len(passages) != len(dataset["passages"]) or len({e["id"] for e in evidence}) != len(evidence):
        raise ValueError("Duplicate passage or reference span IDs")
    rng = random.Random(75918+start)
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
        body, citations, problems = validate_for_review(raw, job, digest(manifest), manifest["options"], manifest['generator'])
        supplied = [p["id"] for p in envelope["bundle"]["passages"]]
        for original in envelope["bundle"]["passages"]:
            p = passages[original["id"]]
            if any(p[k] != original[k] for k in ("id", "start", "end", "text")) or (
                    p["source_sha256"] != original["version"]["source_sha256"]
                    or p["extraction_sha256"] != original["extraction_id"]):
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
             "config_id": job["config_id"], "rep": job["repetition"], "action_depth": job["action_depth"], "answerability": case["answerability"]})
        ledger.append({"review_id": rid, "technical_complete": not problems, "problems": problems, "legal_correctness": None})
    control_packet = json.loads((controls / "packet.json").read_text())
    control_key = json.loads((controls / "coordinator-key.json").read_text())
    count = 0
    for row in control_packet["rows"]:
        key = control_key[row["review_id"]]
        if key["kind"] == "control":
            add(copy.deepcopy(row), {**key, "reused_control": True, "source_review_id": row["review_id"]})
            count += 1
    if count != 5 or len(ledger) != len(selected)*len(arms)*3:
        raise ValueError("Incomplete selected factorial or controls")
    rng.shuffle(rows)
    rubric = copy.deepcopy(control_packet["rubric"])
    rubric["controller_scope"] = (
        "Evaluate only the identified supplied originals and stipulated question facts. Full provided_context is included "
        "to check documentary absence claims. Documentary date annotations do not establish legal applicability. "
        "Do not complete unknown temporal limits or select a governing event/law without evidence. "
        "Configuration names are hidden, but context formats may reveal treatment; this is not guaranteed full blinding.")
    atomic_json(output / "packet.json", {"schema_version": 2, "rubric": rubric, "rows": rows})
    atomic_json(output / "coordinator-key.json", keys)
    atomic_json(output / "technical-ledger.json", ledger)
    inputs = [preparation / "freeze.json", replay / "manifest.json", catalog / "freeze.json", catalog / "dataset.json",
              controls / "packet.json", controls / "coordinator-key.json"]
    atomic_json(output / "preparation-manifest.json", {"inputs": {str(p): sha256(p) for p in inputs},
        "question_range_half_open": [start, stop], "observed": len(ledger), "controls": count,
        "packet_sha256": sha256(output / "packet.json"), "code_sha256": sha256(Path(__file__)),
        "legal_scores_preassigned": False, "held_out_test": False})
    closure = code_closure(Path(__file__))
    for test in ('test_prepare_legal_controller_reviews.py', 'test_prepare_legal_controller_responses.py',
                 'test_run_legal_controller_responses.py'):
        closure['tests/' + test] = Path(__file__).parent / 'tests' / test
    for name, path in closure.items():
        target = output / 'code' / 'scripts' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
    atomic_json(output / 'freeze.json', {'files': {
        p.relative_to(output).as_posix(): sha256(p) for p in sorted(output.rglob('*')) if p.is_file()}})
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
