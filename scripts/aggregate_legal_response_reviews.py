"""Aggregate complete blinded development reviews without treating repeats as cases."""

import argparse
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from adjudicate_legal_additional_reviews import primary
from atenex_nova.domain.services.quote_anchor import resolve_quote
from legal_adjudication_integrity import validate_claim_coverage
from legal_experiment_core import paired_group_bootstrap
from prepare_legal_corpus import atomic_json, sha256


def aggregate(root, output, *, baseline_pin):
    if output.exists():
        raise FileExistsError(output)
    receipt_path = root / "response-review-summary-v1.json"
    if sha256(receipt_path) != baseline_pin:
        raise ValueError("Historical baseline receipt pin mismatch")
    receipt = json.loads(receipt_path.read_text())
    actual_paths = {str(p.relative_to(root)) for p in root.glob("blind-review-batch-*/adjudication-v1.json")}
    if actual_paths != set(receipt["input_hashes"]):
        raise ValueError("Historical baseline adjudication inventory differs")
    for name, expected in receipt["input_hashes"].items():
        path = (root / name).resolve()
        if not path.is_relative_to(root.resolve()) or sha256(path) != expected:
            raise ValueError("Frozen historical baseline adjudication changed")
    dataset = json.loads((root / "dataset.json").read_text())
    cases = {c["id"]: c for c in dataset["cases"]}
    configs = ("H0", "BGE", "QWEN")
    rows, hashes, controls = {}, {}, []
    for path in sorted(root.glob("blind-review-batch-*/adjudication-v1.json")):
        data = json.loads(path.read_text())
        hashes[str(path.relative_to(root))] = sha256(path)
        for name, expected in data["reviewer_inputs"].items():
            if sha256(path.parent / name) != expected:
                raise ValueError("Historical reviewer input changed")
        controls.extend(data["control_checks"])
        for row in data["observed_outputs"]:
            p = row["provenance"]
            validate_claim_coverage(row, len(cases[p["case_id"]]["required_claims"]))
            for field in ("conclusion_correct", "material_error", "all_material_claims_supported", "overall_supported_correct"):
                if type(row[field]) is not bool:
                    raise ValueError("Historical baseline requires explicit boolean judgments")
            if row["overall_supported_correct"] is not primary(row):
                raise ValueError("Historical baseline primary differs from components")
            key = (p["case_id"], p["config_id"], p["rep"])
            if key in rows or sha256(root / p["path"]) != p["sha256"]:
                raise ValueError("Duplicate or changed generated response")
            raw = json.loads((root / p["path"]).read_text())
            pack = json.loads((root / "bundles" / p["config_id"] / (p["case_id"] + ".json")).read_text())
            passages = {x["id"]: x for x in pack["bundle"]["passages"]}
            if raw["bundle_hash"] != pack["bundle"]["bundle_hash"]:
                raise ValueError("Response evidence identity differs")
            flags = []
            for claim in (raw.get("response") or {}).get("claims", []):
                for cite in claim.get("citations", []):
                    source = passages.get(cite.get("passage_id"))
                    matches = resolve_quote(source["text"], cite.get("quote", ""), allow_whitespace=True) if source else ()
                    flags.append(len(matches) == 1)
            row["strict_resolver_sensitivity_primary"] = bool(row["overall_supported_correct"] and all(flags))
            rows[key] = row
    expected = {(cid, config, rep) for cid in cases for config in configs for rep in range(3)}
    if set(rows) != expected or not all(c["pass"] for c in controls):
        raise ValueError("Incomplete factorial response set or failed controls")
    metrics = {}
    for config in configs:
        metrics[config] = {}
        for label in ("answerable", "insufficient", "ambiguous"):
            selected = [r for (cid, cfg, _), r in rows.items() if cfg == config and cases[cid]["answerability"] == label]
            n = len(selected)
            metrics[config][label] = {"outputs": n, "distinct_questions": n // 3,
                "supported_correct": sum(r["overall_supported_correct"] is True for r in selected),
                "supported_correct_rate": statistics.mean(r["overall_supported_correct"] for r in selected) if n else None,
                "conclusion_correct": sum(r["conclusion_correct"] is True for r in selected),
                "material_error": sum(r["material_error"] is True for r in selected),
                "all_material_claims_supported": sum(r["all_material_claims_supported"] is True for r in selected),
                "strict_resolver_sensitivity_supported_correct": sum(r["strict_resolver_sensitivity_primary"] for r in selected)}
    per_question = []
    for cid, case in cases.items():
        row = {"case_id": cid, "group_id": case["group_id"], "answerability": case["answerability"]}
        for config in configs:
            row[config] = {"primary": statistics.mean(rows[cid, config, rep]["overall_supported_correct"] for rep in range(3))}
        per_question.append(row)
    comparison = {b + "-minus-" + a: paired_group_bootstrap(
        [r for r in per_question if r["answerability"] == "answerable"], a, b, "primary")
        for a, b in (("H0", "BGE"), ("H0", "QWEN"), ("BGE", "QWEN"))}
    result = {"status": "Verified", "scope": "Complete known dev28 response diagnostic; automated references",
              "response_count": len(rows), "distinct_questions": len(cases), "repetitions": 3,
              "control_count": len(controls), "controls_passed": sum(c["pass"] for c in controls),
              "input_hashes": hashes, "historical_receipt_sha256": baseline_pin, "dataset_sha256": sha256(root / "dataset.json"),
              "code_sha256": sha256(Path(__file__)), "metrics_by_answerability": metrics,
              "per_question_means": per_question, "exploratory_paired_group_bootstrap": comparison,
              "human_review": False, "held_out_test": False, "complete_project": False,
              "limitations": ["Repeats averaged within each question before resampling existing normative groups.",
                  "Group labels are the frozen development grouping, not proven independent sampling units.",
                  "Bootstrap intervals are exploratory, not preregistered confirmatory tests or evidence of equivalence.",
                  "Core conclusion correctness can coexist with materially false reasons; use the components together.",
                  "Nonanswerable outcomes remain separate; abstention alone does not satisfy the full reference.",
                  "Automated same-family reviews may share errors;20 controls do not calibrate external legal expertise."]}
    atomic_json(output, result)
    print(json.dumps({"metrics": metrics, "exploratory_comparison": comparison}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--baseline-pin", required=True)
    args = parser.parse_args()
    aggregate(args.root, args.output, baseline_pin=args.baseline_pin)
