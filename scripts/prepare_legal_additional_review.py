"""Freeze blind review of additional rankers, retaining every observed output."""

import argparse
import copy
import json
import random
from pathlib import Path

from legal_experiment_core import digest, validate_bundle
from prepare_legal_corpus import atomic_json, sha256
from run_legal_additional_generation import (
    CONFIGS,
    chat_token_count,
    context_mismatch,
    inspect_generation_row,
)
from run_legal_dev_experiment import RESPONSE_INSTRUCTION, render_passages


def prepare(source, replay, output, start, stop, controls):
    from transformers import AutoTokenizer

    if output.exists():
        raise FileExistsError("Use a new batch directory")
    dataset = json.loads((source / "dataset.json").read_text())
    manifest_path = replay / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    if manifest["configurations"] != list(CONFIGS):
        raise ValueError("Unexpected additional ranker factorial")
    if Path(manifest["source_root"]).resolve() != source.resolve():
        raise ValueError("Replay source root differs")
    for name, expected in manifest["frozen_input_sha256"].items():
        if sha256(source / name) != expected:
            raise ValueError("Frozen replay input changed: " + name)
    receipt = manifest["tokenizer"]
    checkpoint = Path(receipt["snapshot_path"])
    if any(sha256(checkpoint / n) != h for n, h in receipt["files"].items()):
        raise ValueError("Generation tokenizer changed")
    tokenizer = AutoTokenizer.from_pretrained(checkpoint, local_files_only=True)
    if not 0 <= start < stop <= len(dataset["cases"]):
        raise ValueError("Invalid contiguous question range")
    passages = {p["id"]: p for p in dataset["passages"]}
    evidence = {e["id"]: e for e in dataset["evidence"]}
    rng = random.Random(27618 + start)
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
        for config in CONFIGS:
            pack = json.loads((source / f"bundles/{config}/{case['id']}.json").read_text())["bundle"]
            validate_bundle(pack, dataset)
            for rep in range(3):
                path = replay / f"responses/{config}/{case['id']}-r{rep}.json"
                response = json.loads(path.read_text())  # Missing jobs fail, never silently skip.
                prompt = RESPONSE_INSTRUCTION + "\n\nPREGUNTA:\n" + case["question"] + "\n\nPASAJES:\n" + render_passages(pack["passages"])
                expected = {"case_id": case["id"], "config_id": config, "repetition": rep, "seed": 418+rep,
                            "bundle_hash": pack["bundle_hash"], "prompt_sha256": digest(prompt),
                            "expected_prompt_tokens": chat_token_count(tokenizer, prompt), "run_hash": digest(manifest)}
                if any(digest(response.get(k)) != digest(v) for k, v in expected.items()):
                    raise ValueError("Response identity differs from frozen job")
                body, citations, problems = inspect_generation_row(response)
                if context_mismatch(response.get("raw_response"), expected["expected_prompt_tokens"], manifest["options"]):
                    problems.append("prompt_token_preflight_mismatch")
                if response["technical_complete"] != (not problems) or response["technical_problems"] != problems:
                    raise ValueError("Saved technical outcome differs from raw output")
                cited = sorted({c["passage_id"] for c in citations})
                rid = add({"question": case["question"], "fact_date": case["fact_date"],
                    "track": "closed_documentary_snapshot", "answerability": case["answerability"],
                    "reference_answer": case["reference_answer"], "required_claims": case["required_claims"],
                    "forbidden_claims": case["forbidden_claims"],
                    "reference_evidence": [evidence[x] for x in dict.fromkeys(
                        x for group in case["required_evidence_sets"] for x in group)],
                    "response": body, "raw_response_text": response["raw_response"].get("response")
                    if isinstance(response.get("raw_response"), dict) else json.dumps(response.get("raw_response"), ensure_ascii=False),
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
    rubric["citation_support_scope"] = (
        "Evaluate semantic support against the whole identified supplied passage, separately from quote fidelity. "
        "Do not give credit to fabricated quotes or unavailable passage IDs. Preserve partial support and each "
        "material condition; correct answer prose without supplied supporting citations cannot pass supported primary.")
    rubric["required_claim_coverage_scope"] = (
        "A required claim can be expressed in answer, claim.text, or an explicit quotation incorporated in the response "
        "if its complete required content is preserved. Do not fill missing response content from unquoted underlying "
        "passage text. This differs from semantic support for an expressed claim, assessed against its full cited passage.")
    rubric["canonical_citation_association"] = (
        "Retain claim-to-citations associations. A valid quote attached to another claim does not repair the "
        "evaluated claim's only invalid quote, even when passage IDs coincide. Whole-passage semantic support remains separate.")
    rubric["documentary_insufficiency"] = (
        "Evaluate documentary assertions in insufficiency against supplied evidence. Distinguish false documentary "
        "claims from false substantive legal rules, and from appropriate limits on external validity or absent facts.")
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
        "configurations": list(CONFIGS),
        "legal_scores_preassigned": False, "held_out_test": False})
    code = output / "code"
    code.mkdir()
    for name in (Path(__file__).name, "legal_experiment_core.py", "prepare_legal_corpus.py",
                 "run_legal_additional_generation.py", "run_legal_dev_experiment.py", "prepare_legal_replay_review.py"):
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
