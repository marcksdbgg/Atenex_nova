"""Independently audit frozen experiment artifacts and report incomplete coverage."""

import argparse
import json
from collections import Counter
from pathlib import Path

from legal_experiment_core import digest, evidence_metrics, validate_bundle
from prepare_legal_corpus import atomic_json, sha256


def audit(root):
    dataset = json.loads((root / "dataset.json").read_text())
    expected = "dev28-" + digest({k: v for k, v in dataset.items() if k != "dataset_version"})
    if dataset["dataset_version"] != expected:
        raise ValueError("Dataset content does not match its identifier")
    if dataset["generation_id"] != "gen-" + digest(dataset["passages"]):
        raise ValueError("Generation content mismatch")
    passages = {p["id"]: p for p in dataset["passages"]}
    evidence = {e["id"]: e for e in dataset["evidence"]}
    if len(passages) != len(dataset["passages"]):
        raise ValueError("Duplicate passage IDs")
    for p in passages.values():
        if p["end"] - p["start"] != len(p["text"]):
            raise ValueError("Passage length differs from source offsets")
    manifests = {}
    for path in root.glob("manifest-*.json"):
        manifest = json.loads(path.read_text())
        for filename, h in manifest.get("code", {}).items():
            if sha256(root / "code" / filename) != h:
                raise ValueError("Frozen code mismatch " + filename)
        manifests[path.name] = sha256(path)
    failures = []
    response_counts, response_failures, truncated_responses = Counter(), Counter(), Counter()
    for case in dataset["cases"]:
        pool = json.loads((root / "pools" / f"{case['id']}.json").read_text())
        if pool["candidate_pool_hash"] != digest(pool["candidates"]):
            raise ValueError("Candidate pool hash mismatch")
        candidate_ids = [c["passage_id"] for c in pool["candidates"]]
        if len(candidate_ids) != len(set(candidate_ids)) or not set(candidate_ids) <= passages.keys():
            raise ValueError("Duplicate or unknown pool passages")
        for config in ("H0", "BGE", "QWEN", "LAYA-ZS"):
            if config != "H0":
                path = root / "rankings" / config / f"{case['id']}.json"
                if not path.exists():
                    failures.append({"case_id": case["id"], "config": config, "reason": "missing ranking"})
                    continue
                ranking = json.loads(path.read_text())
                ids = [c["passage_id"] for c in ranking["ranking"]]
                if ranking["candidate_pool_hash"] != pool["candidate_pool_hash"] or sorted(ids) != sorted(candidate_ids):
                    raise ValueError("Ranking used a different candidate pool")
                if ranking["status"] != "ok":
                    failures.append({"case_id": case["id"], "config": config, "reason": "failed ranking"})
            bundle_path = root / "bundles" / config / f"{case['id']}.json"
            if not bundle_path.exists():
                if config != "LAYA-ZS":
                    failures.append({"case_id": case["id"], "config": config, "reason": "missing bundle"})
                continue
            report = json.loads(bundle_path.read_text())
            bundle = report["bundle"]
            validate_bundle(bundle, dataset)
            if report["candidate_pool_hash"] != pool["candidate_pool_hash"]:
                raise ValueError("Bundle used a different pool")
            if report["after_packing"] != evidence_metrics(case, bundle["passages"], evidence):
                raise ValueError("Recorded metrics cannot be reproduced")
            for response_path in (root / "responses" / config).glob(f"{case['id']}-r*.json"):
                response = json.loads(response_path.read_text())
                if response["bundle_hash"] != bundle["bundle_hash"]:
                    raise ValueError("Response generated from another bundle")
                response_counts[config] += 1
                response_failures[config] += response["status"] != "ok"
                raw = response.get("raw_response") or {}
                truncated_responses[config] += raw.get("done_reason") == "length"
    return {"schema_version": 1, "dataset_version": dataset["dataset_version"],
            "dataset_hash_verified": True, "frozen_code_verified": True,
            "same_candidate_pool_verified": not failures, "bundle_metrics_reproduced": not failures,
            "manifests": manifests, "structural_missing_or_failed": failures,
            "expected_responses_per_main_config": 84, "response_counts": dict(response_counts),
            "response_failures": dict(response_failures), "length_limited_responses": dict(truncated_responses),
            "legal_correctness_verified": False, "external_applicability_verified": False,
            "status": "Verified" if not failures else "Planned"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.root)
    atomic_json(args.output, result)
    print(json.dumps(result, indent=2))
