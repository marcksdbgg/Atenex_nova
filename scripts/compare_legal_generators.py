"""Compare complete frozen development reviews across generator settings."""

import argparse
import contextlib
import io
import json
import math
import tempfile
from pathlib import Path

from legal_experiment_core import paired_group_bootstrap
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_replay_review import inspect_response


def g1_technical_problems(row):
    """G1 predates complete_generation; derive it from retained server metadata."""
    adapted = dict(row)
    if "complete_generation" not in adapted:
        raw = row.get("raw_response") or {}
        adapted["complete_generation"] = raw.get("done") is True and raw.get("done_reason") == "stop"
    return inspect_response(adapted)[2]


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
        rows.append({"case_id": cid, "group_id": a["group_id"], "answerability": a["answerability"],
                     "G1": {c: a[c]["primary"] for c in ("H0", "BGE", "QWEN")},
                     "G2": {c: b[c]["primary"] for c in ("H0", "BGE", "QWEN")}})
    return rows


def comparisons(rows):
    result = {}
    for config in ("H0", "BGE", "QWEN"):
        selected = [r for r in rows if r["answerability"] == "answerable"]
        result[config] = ({"status": "not_computed", "reason": "Unresolved judgment; no removal or imputation"}
            if any(r[g][config] is None for r in selected for g in ("G1", "G2"))
            else paired_group_bootstrap(selected, "G1", "G2", config))
    return result


def bootstrap_equal(left, right):
    """Allow only float rounding from Python's version-dependent sum algorithm."""
    if type(left) is not type(right):
        return False
    if isinstance(left, float):
        return math.isclose(left, right, rel_tol=0, abs_tol=1e-15)
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(bootstrap_equal(left[k], right[k]) for k in left)
    if isinstance(left, list):
        return len(left) == len(right) and all(bootstrap_equal(a, b) for a, b in zip(left, right))
    return left == right


def assert_derived_summary(supplied, recomputed, fields):
    for field in fields:
        equal = (bootstrap_equal(supplied.get(field), recomputed[field])
                 if field == "exploratory_paired_group_bootstrap"
                 else supplied.get(field) == recomputed[field])
        if not equal:
            raise ValueError("Aggregate derived field differs from frozen adjudications: " + field)


def verify_derived_summaries(source, replay, first, second, *, baseline_pin):
    # Hashes authenticate inputs, not the arithmetic claimed by a summary.
    # Recompute through the aggregators before consuming means or component totals.
    from aggregate_legal_replay_reviews import aggregate as aggregate_g2
    from aggregate_legal_response_reviews import aggregate as aggregate_g1

    with tempfile.TemporaryDirectory(prefix="atenex-generator-aggregate-") as directory:
        left, right = Path(directory) / "g1.json", Path(directory) / "g2.json"
        with contextlib.redirect_stdout(io.StringIO()):
            aggregate_g1(source, left, baseline_pin=baseline_pin)
            aggregate_g2(source, replay, right)
        shared = ("distinct_questions", "repetitions", "metrics_by_answerability",
                  "exploratory_paired_group_bootstrap")
        assert_derived_summary(first, json.loads(left.read_text()), shared + (
            "response_count", "control_count", "controls_passed", "input_hashes", "per_question_means"))
        assert_derived_summary(second, json.loads(right.read_text()), shared + (
            "outputs", "controls_reused_excluded", "controls_passed", "adjudication_hashes",
            "response_hashes", "per_question_deployment_means"))


def compare(source, replay, first_path, second_path, output, *, baseline_pin):
    if output.exists():
        raise FileExistsError("Preserve prior comparison")
    if sha256(source / "response-review-summary-v1.json") != baseline_pin:
        raise ValueError("Historical baseline receipt pin mismatch")
    first, second = (json.loads(p.read_text()) for p in (first_path, second_path))
    dataset_hash = sha256(source / "dataset.json")
    if first["dataset_sha256"] != dataset_hash or second["dataset_sha256"] != dataset_hash:
        raise ValueError("Different datasets")
    manifest = json.loads((replay / "manifest.json").read_text())
    if second["manifest_sha256"] != sha256(replay / "manifest.json"):
        raise ValueError("Replay manifest changed")
    for name, expected in manifest["frozen_input_sha256"].items():
        if sha256(source / name) != expected:
            raise ValueError("Replay input changed")
    for root, summary, key in ((source, first, "input_hashes"), (replay, second, "adjudication_hashes")):
        for name, expected in summary[key].items():
            if sha256(root / name) != expected:
                raise ValueError("Adjudication changed")
    raw_count = 0
    for name, expected in second["response_hashes"].items():
        if sha256(replay / name) != expected:
            raise ValueError("Replay output changed")
        # G1's summary reports legal success. It is the same deployment endpoint
        # only after verifying that every G1 output is technically complete.
        if g1_technical_problems(json.loads((source / name).read_text())):
            raise ValueError("G1 technical failure requires an explicit deployment reaggregation")
        raw_count += 1
    if (first["response_count"], second["outputs"], raw_count) != (252, 252, 252):
        raise ValueError("Expected complete development factorial")
    verify_derived_summaries(source, replay, first, second, baseline_pin=baseline_pin)
    rows = paired_rows(first["per_question_means"], second["per_question_deployment_means"])
    result = {"status": "Verified", "scope": "Exploratory paired comparison of two generator settings on known dev28",
        "endpoint": "Technically complete, correct, complete required claims, no material error, all material claims supported",
        "question_count": len(rows), "outputs_per_generator": raw_count, "repetitions_averaged_within_question": 3,
        "G1_technical_compatibility": "G1 has no complete_generation field; derive only from retained raw done=true AND done_reason=stop, then validate the same response schema. Original files unchanged.",
        "aggregate_derivations_recomputed": True,
        "historical_baseline_receipt_sha256": baseline_pin,
        "aggregate_comparison_policy": "Exact derived means, metrics, counts and identities; bootstrap floats allow absolute1e-15 rounding only across Python sum implementations.",
        "inputs": {str(first_path): sha256(first_path), str(second_path): sha256(second_path)},
        "code_sha256": sha256(Path(__file__)), "dataset_sha256": dataset_hash,
        "paired_question_means": rows, "exploratory_G2_minus_G1_by_configuration": comparisons(rows),
        "metrics_G1": first["metrics_by_answerability"], "metrics_G2": second["metrics_by_answerability"],
        "human_review": False, "held_out_test": False, "causal_model_only_effect": False,
        "limitations": ["Identical prompt/evidence bytes and output cap; G1 context8192 versus G2context16384.",
            "Generator family, tokenization and context allocation differ; this does not isolate a model-only effect.",
            "Repetitions averaged within28known development questions,26answerable; existing groups not proven independent.",
            "Same-family automated reviewers, known references and reused controls; no human certification.",
            "Exploratory intervals, not preregistered confirmatory tests; no universal superiority or equivalence claim.",
            "Insufficient cases are retained separately in metrics, excluded from answerable bootstrap.",
            "No matched latency or memory comparison; interrupted G2 run recovered with prior outputs preserved."]}
    atomic_json(output, result)
    print(json.dumps(result["exploratory_G2_minus_G1_by_configuration"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "replay", "first", "second", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--baseline-pin", required=True)
    args = parser.parse_args()
    compare(args.source, args.replay, args.first, args.second, args.output, baseline_pin=args.baseline_pin)
