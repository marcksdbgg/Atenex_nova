"""Compare six frozen development rankers under the common Qwen generation protocol."""

import argparse
import contextlib
import io
import json
import tempfile
from pathlib import Path

from aggregate_legal_additional_reviews import aggregate as aggregate_additional
from aggregate_legal_response_reviews import aggregate as aggregate_baseline
from compare_legal_generators import g1_technical_problems
from legal_experiment_core import digest, paired_group_bootstrap
from prepare_legal_corpus import atomic_json, sha256
from run_legal_dev_experiment import (
    GENERATOR,
    GENERATOR_DIGEST,
    RESPONSE_INSTRUCTION,
    render_passages,
)

BASELINES = ("H0", "BGE", "QWEN")
ADDITIONAL = ("JINA", "LAYA-ZS", "JEFF-OPEN")


def paired_rows(first, second):
    left = {r["case_id"]: r for r in first}
    right = {r["case_id"]: r for r in second}
    if len(left) != len(first) or len(right) != len(second) or left.keys() != right.keys():
        raise ValueError("Duplicate or unmatched question identities")
    rows = []
    for cid, a in left.items():
        b = right[cid]
        if (a["group_id"], a["answerability"]) != (b["group_id"], b["answerability"]):
            raise ValueError("Question group or answerability changed")
        row = {k: a[k] for k in ("case_id", "group_id", "answerability")}
        for configs, source in ((BASELINES, a), (ADDITIONAL, b)):
            for config in configs:
                value = source[config]["primary"]
                if value is not None and (type(value) not in (int, float) or not 0 <= value <= 1):
                    raise ValueError("Invalid question outcome mean")
                row[config] = {"primary": value}
        rows.append(row)
    return rows


def comparisons(rows):
    selected = [r for r in rows if r["answerability"] == "answerable"]
    return {right + "-minus-" + left:
        ({"status": "not_computed", "reason": "Unknown judgments or no answerable cases; no removal/imputation"}
         if not selected or any(r[c]["primary"] is None for r in selected for c in (left, right))
         else paired_group_bootstrap(selected, left, right, "primary"))
        for left in BASELINES for right in ADDITIONAL}


def verify_baseline_protocol(source, replay_manifest, cases):
    manifest = json.loads((source / "manifest-generate.json").read_text())
    config = manifest["config"]
    if (replay_manifest["generator"] != GENERATOR or replay_manifest["generator_digest"] != GENERATOR_DIGEST
            or replay_manifest["prompt"] != RESPONSE_INSTRUCTION
            or replay_manifest["options"] != {"num_ctx": 8192, "num_predict": 768, "temperature": .2}
            or replay_manifest["think"] is not False or replay_manifest["format"] != "json"
            or replay_manifest["seeds"] != [418, 419, 420] or replay_manifest["repetitions"] != 3
            or config["model"]["name"] != GENERATOR or config["model"]["digest"] != GENERATOR_DIGEST
            or config["prompt"] != RESPONSE_INSTRUCTION or config["options"] != replay_manifest["options"]
            or config["think"] is not False or config["format"] != "json"
            or config["seeds"] != [418, 419, 420] or config["repetitions"] != 3):
        raise ValueError("Baseline generator protocol differs")
    hashes = {}
    for case in cases:
        for arm in BASELINES:
            bundle = json.loads((source / "bundles" / arm / (case["id"] + ".json")).read_text())["bundle"]
            prompt = RESPONSE_INSTRUCTION + "\n\nPREGUNTA:\n" + case["question"] + "\n\nPASAJES:\n" + render_passages(bundle["passages"])
            for rep in range(3):
                path = source / "responses" / arm / f"{case['id']}-r{rep}.json"
                row = json.loads(path.read_text())
                expected = {"case_id": case["id"], "config_id": arm, "repetition": rep, "seed": 418+rep,
                            "bundle_hash": bundle["bundle_hash"], "prompt_sha256": digest(prompt), "run_hash": digest(manifest)}
                if any(digest(row.get(k)) != digest(v) for k, v in expected.items()):
                    raise ValueError("Baseline job identity changed")
                if g1_technical_problems(row):
                    raise ValueError("Baseline technical failure requires deployment reaggregation")
                hashes[str(path.relative_to(source))] = sha256(path)
    return hashes


def compare(source, replay, output, *, baseline_pin):
    if output.exists():
        raise FileExistsError("Preserve prior comparison")
    manifest = json.loads((replay / "manifest.json").read_text())
    dataset = json.loads((source / "dataset.json").read_text())
    # Recompute arithmetic and verify underlying adjudications; do not trust a supplied summary.
    with tempfile.TemporaryDirectory(prefix="atenex-ranker-compare-") as directory:
        left, right = Path(directory) / "baseline.json", Path(directory) / "additional.json"
        with contextlib.redirect_stdout(io.StringIO()):
            aggregate_baseline(source, left, baseline_pin=baseline_pin)
            aggregate_additional(source, replay, right)
        first, second = (json.loads(p.read_text()) for p in (left, right))
    if (first["distinct_questions"], second["distinct_questions"], first["response_count"], second["outputs"]) != (28, 28, 252, 252):
        raise ValueError("Expected complete dev28 factorials")
    hashes = verify_baseline_protocol(source, manifest, dataset["cases"])
    rows = paired_rows(first["per_question_means"], second["per_question_deployment_means"])
    result = {"status": "Verified", "scope": "Exploratory six-ranker known-development comparison",
        "endpoint": "Technically complete, correct, all required claims, no material error, all material claims supported",
        "outputs": 504, "distinct_questions": 28, "repetitions_averaged_within_question": 3,
        "dataset_sha256": sha256(source / "dataset.json"), "code_sha256": sha256(Path(__file__)),
        "manifest_hashes": {str(source / "manifest-generate.json"): sha256(source / "manifest-generate.json"),
                            str(replay / "manifest.json"): sha256(replay / "manifest.json")},
        "baseline_raw_hashes": hashes, "recomputed_baseline": first, "recomputed_additional": second,
        "paired_question_means": rows, "exploratory_additional_minus_baseline": comparisons(rows),
        "held_out_test": False, "human_review": False, "complete_project": False,
        "limitations": ["Same generator, seeds, prompt instruction, context and output limits; evidence selection differs.",
            "Known development cases, same-family automated review and reused controls; no human certification.",
            "Nine exploratory comparisons with no confirmatory multiplicity claim; intervals do not establish equivalence.",
            "Existing groups are not proven independent; repetitions are averaged within each question.",
            "Separate execution times and workload; no matched latency or memory comparison.",
            "Nonanswerable cases remain separate; no universal superiority conclusion."]}
    atomic_json(output, result)
    print(json.dumps(result["exploratory_additional_minus_baseline"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "replay", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--baseline-pin", required=True)
    args = parser.parse_args()
    compare(args.source, args.replay, args.output, baseline_pin=args.baseline_pin)
