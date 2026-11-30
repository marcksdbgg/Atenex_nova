"""Aggregate additional ranker reviews with full factorial and immutable identities."""

import argparse
import json
import statistics
from pathlib import Path

from adjudicate_legal_additional_reviews import primary
from legal_adjudication_integrity import (
    validate_citation_credit,
    validate_claim_coverage,
    validate_strict_sensitivity,
    verify_adjudication_freeze,
)
from legal_experiment_core import digest, paired_group_bootstrap
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_replay_review import inspect_response
from run_legal_dev_experiment import RESPONSE_INSTRUCTION, render_passages

CONFIGS = ("JINA", "LAYA-ZS", "JEFF-OPEN")
OUTCOMES = ("overall_supported_correct", "conclusion_correct", "material_error",
            "all_material_claims_supported", "technical_complete", "deployment_success",
            "strict_resolver_sensitivity_primary")


def summarize(rows):
    return {"outputs": len(rows), "distinct_questions": len({r["provenance"]["case_id"] for r in rows}),
            "outcomes": {field: {"true": sum(r[field] is True for r in rows),
                                 "false": sum(r[field] is False for r in rows),
                                 "unknown": sum(r[field] is None for r in rows),
                                 "true_fraction_of_all_outputs":
                                 sum(r[field] is True for r in rows) / len(rows) if rows else None}
                         for field in OUTCOMES}}


def aggregate(source, replay, output):
    if output.exists():
        raise FileExistsError("Preserve previous aggregate")
    dataset = json.loads((source / "dataset.json").read_text())
    manifest = json.loads((replay / "manifest.json").read_text())
    if manifest["configurations"] != list(CONFIGS):
        raise ValueError("Unexpected additional factorial")
    if Path(manifest["source_root"]).resolve() != source.resolve():
        raise ValueError("Replay source mismatch")
    for name, expected in manifest["frozen_input_sha256"].items():
        if sha256(source / name) != expected:
            raise ValueError("Frozen replay input changed: " + name)
    cases = {c["id"]: c for c in dataset["cases"]}
    expected_keys = {(cid, config, rep) for cid in cases for config in CONFIGS for rep in range(3)}
    rows, controls, hashes, raw_hashes = {}, [], {}, {}
    freeze_hashes = {}
    for path in sorted(replay.glob("blind-review-batch-*/adjudication-v1.json")):
        freeze_hashes[str(path.parent.relative_to(replay))] = verify_adjudication_freeze(path)
        adjudicated = json.loads(path.read_text())
        hashes[str(path.relative_to(replay))] = sha256(path)
        for name, expected in adjudicated["expected_inputs"].items():
            if sha256(path.parent / name) != expected:
                raise ValueError("Adjudication input changed: " + name)
        if sha256(path.parent / "coordinator-decisions-v1.json") != adjudicated["decisions_sha256"]:
            raise ValueError("Adjudication decisions changed")
        controls.extend(adjudicated["control_checks"])
        for row in adjudicated["observed_outputs"]:
            origin = row["provenance"]
            key = (origin["case_id"], origin["config_id"], origin["rep"])
            if key not in expected_keys or key in rows:
                raise ValueError("Duplicate or unexpected replay output")
            response_path = replay / "responses" / origin["config_id"] / f"{origin['case_id']}-r{origin['rep']}.json"
            if Path(origin["path"]).resolve() != response_path.resolve() or sha256(response_path) != origin["sha256"]:
                raise ValueError("Replay response provenance changed")
            raw = json.loads(response_path.read_text())
            pack = json.loads((source / "bundles" / origin["config_id"] / (origin["case_id"] + ".json")).read_text())["bundle"]
            case = cases[origin["case_id"]]
            prompt = RESPONSE_INSTRUCTION + "\n\nPREGUNTA:\n" + case["question"] + "\n\nPASAJES:\n" + render_passages(pack["passages"])
            identity = {"case_id": origin["case_id"], "config_id": origin["config_id"], "repetition": origin["rep"],
                        "seed": 418 + origin["rep"], "bundle_hash": pack["bundle_hash"], "prompt_sha256": digest(prompt)}
            if any(digest(raw.get(k)) != digest(v) for k, v in identity.items()):
                raise ValueError("Observed output does not match exact frozen job")
            _, _, problems = inspect_response(raw)
            if (raw["run_hash"] != digest(manifest) or raw["prompt_sha256"] != digest(prompt)
                    or raw["bundle_hash"] != pack["bundle_hash"]
                    or row["technical_complete"] != (not problems) or row["technical_problems"] != problems):
                raise ValueError("Replay identity or technical outcome differs")
            if (row["overall_supported_correct"] is not primary(row)
                    or row["deployment_success"] is not (False if problems else row["overall_supported_correct"])):
                raise ValueError("Deployment outcome conflates technical and legal results")
            if origin["answerability"] != cases[origin["case_id"]]["answerability"]:
                raise ValueError("Answerability changed")
            validate_claim_coverage(row, len(case["required_claims"]))
            validate_citation_credit(row)
            validate_strict_sensitivity(row)
            for field in OUTCOMES:
                if row[field] is not None and type(row[field]) is not bool:
                    raise ValueError("Outcome must be bool or unknown")
            rows[key] = row
            raw_hashes[str(response_path.relative_to(replay))] = origin["sha256"]
    if set(rows) != expected_keys or not controls or not all(c["pass"] for c in controls):
        raise ValueError("Incomplete factorial review or missing/failed controls")
    metrics = {config: {label: summarize([r for (cid, cfg, _), r in rows.items()
                                        if cfg == config and cases[cid]["answerability"] == label])
                        for label in ("answerable", "insufficient", "ambiguous")} for config in CONFIGS}
    question_means = []
    for cid, case in cases.items():
        item = {"case_id": cid, "group_id": case["group_id"], "answerability": case["answerability"]}
        for config in CONFIGS:
            values = [rows[cid, config, rep]["deployment_success"] for rep in range(3)]
            item[config] = {"primary": statistics.mean(values) if None not in values else None}
        question_means.append(item)
    comparisons = {}
    for left, right in (("JINA", "LAYA-ZS"), ("JINA", "JEFF-OPEN"), ("LAYA-ZS", "JEFF-OPEN")):
        selected = [r for r in question_means if r["answerability"] == "answerable"]
        comparisons[right + "-minus-" + left] = (
            {"status": "not_computed", "reason": "Unresolved legal judgments; no silent imputation or case removal"}
            if any(r[c]["primary"] is None for r in selected for c in (left, right))
            else paired_group_bootstrap(selected, left, right, "primary"))
    result = {"status": "Verified", "scope": "Complete known development additional-ranker diagnostic",
        "outputs": len(rows), "distinct_questions": len(cases), "repetitions": 3,
        "controls_reused_excluded": len(controls), "controls_passed": sum(c["pass"] for c in controls),
        "dataset_sha256": sha256(source / "dataset.json"), "manifest_sha256": sha256(replay / "manifest.json"),
        "adjudication_hashes": hashes, "adjudication_freeze_hashes": freeze_hashes, "response_hashes": raw_hashes,
        "integrity_code_sha256": sha256(Path(__file__).with_name("legal_adjudication_integrity.py")),
        "code_sha256": sha256(Path(__file__)), "metrics_by_answerability": metrics,
        "per_question_deployment_means": question_means, "exploratory_paired_group_bootstrap": comparisons,
        "complete_project": False, "held_out_test": False, "human_review": False,
        "limitations": ["Technical failures remain in the full denominator. Unknown legal judgments remain explicit.",
            "Bootstrap uses deployment success, averaging repetitions within questions before grouped resampling.",
            "Existing development groups are not proven independent sampling units; intervals are exploratory.",
            "Controls were reused, not new independent calibration. Automated reviewers share a model family.",
            "G1 generator protocol and evidence policy reused; later execution does not control latency or memory scheduling.",
            "No comparison to G1 baseline outcomes or global superiority is established by this within-run aggregate."]}
    atomic_json(output, result)
    print(json.dumps({"outputs": len(rows), "sha256": sha256(output), "comparisons": comparisons}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "replay", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    aggregate(args.source, args.replay, args.output)
