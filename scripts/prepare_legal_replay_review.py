"""Freeze blind replay review batches, retaining malformed and truncated outputs."""

import argparse
import copy
import json
import random
from pathlib import Path

from legal_experiment_core import digest, validate_bundle
from prepare_legal_corpus import atomic_json, sha256


def inspect_response(row):
    """Validate the requested structure without repairing or judging legal content."""
    problems = []
    if row.get("status") != "ok":
        problems.append("runner_failure")
    raw = row.get("raw_response") or {}
    if row.get("complete_generation") is not True or raw.get("done_reason") != "stop":
        problems.append("generation_not_complete")
    try:
        body = json.loads(raw.get("response", ""))
    except (ValueError, TypeError):
        body = None
        problems.append("invalid_json")
    citations = []
    if not isinstance(body, dict):
        problems.append("response_not_object")
    else:
        if not isinstance(body.get("answer"), str) or not body["answer"].strip():
            problems.append("missing_answer")
        if "insufficiency" not in body or not (body["insufficiency"] is None or isinstance(body["insufficiency"], str)):
            problems.append("invalid_insufficiency")
        if not isinstance(body.get("claims"), list):
            problems.append("claims_not_list")
        else:
            for index, claim in enumerate(body["claims"]):
                if not isinstance(claim, dict) or not isinstance(claim.get("text"), str):
                    problems.append(f"claim_{index}_invalid")
                    continue
                if not isinstance(claim.get("citations"), list):
                    problems.append(f"claim_{index}_citations_not_list")
                    continue
                for number, citation in enumerate(claim["citations"]):
                    if (not isinstance(citation, dict) or not isinstance(citation.get("passage_id"), str)
                            or not isinstance(citation.get("quote"), str)):
                        problems.append(f"claim_{index}_citation_{number}_invalid")
                    else:
                        citations.append(citation)
        if row.get("status") == "ok" and body != row.get("response"):
            raise ValueError("Stored response differs from raw JSON")
    return body, citations, problems


def prepare(source, replay, output, start, stop, controls):
    if output.exists():
        raise FileExistsError("Use a new batch directory")
    dataset = json.loads((source / "dataset.json").read_text())
    manifest_path = replay / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    if Path(manifest["source_root"]).resolve() != source.resolve():
        raise ValueError("Replay source root differs")
    for name, expected in manifest["frozen_input_sha256"].items():
        if sha256(source / name) != expected:
            raise ValueError("Frozen replay input changed: " + name)
    if not 0 <= start < stop <= len(dataset["cases"]):
        raise ValueError("Invalid contiguous question range")
    passages = {p["id"]: p for p in dataset["passages"]}
    evidence = {e["id"]: e for e in dataset["evidence"]}
    rng = random.Random(18618 + start)
    rows, keys, technical = [], {}, []

    def add(row, provenance):
        rid = "R-" + "".join(rng.choices("0123456789abcdef", k=16))
        if rid in keys:
            raise ValueError("Review ID collision")
        row["review_id"] = rid
        rows.append(row)
        keys[rid] = provenance
        return rid

    for case in dataset["cases"][start:stop]:
        for config in ("H0", "BGE", "QWEN"):
            pack = json.loads((source / f"bundles/{config}/{case['id']}.json").read_text())["bundle"]
            validate_bundle(pack, dataset)
            for rep in range(3):
                path = replay / f"responses/{config}/{case['id']}-r{rep}.json"
                response = json.loads(path.read_text())  # Missing jobs fail, never silently skip.
                first = json.loads((source / path.relative_to(replay)).read_text())
                if (response.get("run_hash") != digest(manifest)
                        or response.get("case_id") != case["id"] or response.get("config_id") != config
                        or response.get("repetition") != rep or response.get("bundle_hash") != pack["bundle_hash"]
                        or response.get("prompt_sha256") != first["prompt_sha256"]):
                    raise ValueError("Replay identity differs")
                body, citations, problems = inspect_response(response)
                cited = sorted({c["passage_id"] for c in citations})
                rid = add({"question": case["question"], "fact_date": case["fact_date"],
                    "track": "closed_documentary_snapshot", "answerability": case["answerability"],
                    "reference_answer": case["reference_answer"], "required_claims": case["required_claims"],
                    "forbidden_claims": case["forbidden_claims"],
                    "reference_evidence": [evidence[x] for x in dict.fromkeys(
                        x for group in case["required_evidence_sets"] for x in group)],
                    "response": body, "raw_response_text": (response.get("raw_response") or {}).get("response"),
                    "technical_problems": problems, "provided_passage_ids": [p["id"] for p in pack["passages"]],
                    "cited_passages": {p: passages[p] for p in cited if p in passages}},
                    {"kind": "observed", "path": str(path), "sha256": sha256(path),
                     "case_id": case["id"], "config_id": config, "rep": rep,
                     "answerability": case["answerability"]})
                technical.append({"review_id": rid, "technical_complete": not problems,
                                  "problems": problems, "legal_correctness": None})

    control_packet_path = controls / "packet.json"
    control_key_path = controls / "coordinator-key.json"
    control_packet = json.loads(control_packet_path.read_text())
    control_key = json.loads(control_key_path.read_text())
    reused_controls = 0
    for row in control_packet["rows"]:
        provenance = control_key[row["review_id"]]
        if provenance["kind"] == "control":
            item = copy.deepcopy(row)
            item["raw_response_text"] = json.dumps(item["response"], ensure_ascii=False)
            item["technical_problems"] = []
            add(item, {**provenance, "reused_control": True, "source_review_id": row["review_id"]})
            reused_controls += 1
    if not reused_controls:
        raise ValueError("Expected separately identified frozen controls")
    rng.shuffle(rows)
    rubric = copy.deepcopy(control_packet["rubric"])
    rubric["technical_failures"] = (
        "Keep every observed output. Do not repair JSON or invent omitted content. Evaluate readable legal content "
        "separately where possible; use unknown when it cannot be assessed. Technical failure does not establish a "
        "false legal proposition. Deployment success requires technical completion AND supported correct content. "
        "Do not count a truncated response as a complete generation even if its JSON parses.")
    atomic_json(output / "packet.json", {"schema_version": 2, "rubric": rubric, "rows": rows})
    atomic_json(output / "coordinator-key.json", keys)
    atomic_json(output / "technical-ledger.json", technical)
    atomic_json(output / "preparation-manifest.json", {
        "dataset_sha256": sha256(source / "dataset.json"), "replay_manifest_sha256": sha256(manifest_path),
        "question_range_half_open": [start, stop], "observed": len(technical), "controls": reused_controls,
        "technical_complete": sum(r["technical_complete"] for r in technical),
        "controls_reused_not_new_independent_calibration": True,
        "control_packet_sha256": sha256(control_packet_path), "control_key_sha256": sha256(control_key_path),
        "packet_sha256": sha256(output / "packet.json"), "key_sha256": sha256(output / "coordinator-key.json"),
        "technical_ledger_sha256": sha256(output / "technical-ledger.json"), "code_sha256": sha256(Path(__file__)),
        "legal_scores_preassigned": False, "held_out_test": False})
    code = output / "code"
    code.mkdir()
    for name in (Path(__file__).name, "legal_experiment_core.py", "prepare_legal_corpus.py"):
        (code / name).write_bytes((Path(__file__).parent / name).read_bytes())
    print(json.dumps({"output": str(output), "observed": len(technical), "controls": reused_controls}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "replay", "output", "controls"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("start", "stop"):
        parser.add_argument("--" + name, type=int, required=True)
    args = parser.parse_args()
    prepare(args.source, args.replay, args.output, args.start, args.stop, args.controls)
