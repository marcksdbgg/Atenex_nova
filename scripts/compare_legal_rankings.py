"""Apply the frozen dev28 packing policy to an additional model without replacing baselines."""

import argparse
import json
from pathlib import Path

from build_legal_dev_experiment import QWEN_REV
from legal_experiment_core import (
    digest,
    evidence_metrics,
    make_bundle,
    paired_group_bootstrap,
    validate_bundle,
)
from prepare_legal_corpus import atomic_json, sha256
from run_legal_dev_experiment import CANONICAL, render_passages


def compare(root, config):
    from transformers import AutoTokenizer

    dataset = json.loads((root / "dataset.json").read_text())
    ps = {p["id"]: p for p in dataset["passages"]}
    evidence = {e["id"]: e for e in dataset["evidence"]}
    base_manifest = json.loads((root / "manifest-pack.json").read_text())
    budget = base_manifest["config"]["budget"]
    tokenizer = AutoTokenizer.from_pretrained(CANONICAL["model"], revision=QWEN_REV, local_files_only=True)
    rows = []
    for case in dataset["cases"]:
        pool = json.loads((root / "pools" / f"{case['id']}.json").read_text())
        ranking = json.loads((root / "rankings" / config / f"{case['id']}.json").read_text())
        if ranking["status"] != "ok" or ranking["candidate_pool_hash"] != pool["candidate_pool_hash"]:
            raise ValueError("Different or failed candidate pool")
        candidates = ranking["ranking"]
        expected_ids = [c["passage_id"] for c in pool["candidates"]]
        actual_ids = [c["passage_id"] for c in candidates]
        if len(actual_ids) != len(set(actual_ids)) or set(actual_ids) != set(expected_ids):
            raise ValueError("Ranker omitted, duplicated or added a candidate")
        selected, sensitivity = [], []
        for idx, candidate in enumerate(candidates):
            p = ps[candidate["passage_id"]]
            proposed = selected + [p]
            if len(tokenizer.encode(render_passages(proposed), add_special_tokens=False)) <= budget:
                selected = proposed
            if idx < 12:
                proposed = sensitivity + [p]
                if len(tokenizer.encode(render_passages(proposed), add_special_tokens=False)) <= budget:
                    sensitivity = proposed
        bundle = make_bundle(dataset, case, selected, config, budget, CANONICAL)
        validate_bundle(bundle, dataset)
        report = {"bundle": bundle, "candidate_pool_hash": pool["candidate_pool_hash"],
                  "packed_tokens": len(tokenizer.encode(render_passages(selected), add_special_tokens=False)),
                  "before_packing": evidence_metrics(case, [ps[c["passage_id"]] for c in candidates], evidence),
                  "after_packing": evidence_metrics(case, selected, evidence),
                  "top12_under_same_budget": evidence_metrics(case, sensitivity, evidence)}
        target = root / "bundles" / config / f"{case['id']}.json"
        if target.exists() and json.loads(target.read_text()) != report:
            raise ValueError("Different existing bundle")
        atomic_json(target, report)
        row = {"case_id": case["id"], "group_id": case["group_id"], config: report["after_packing"]}
        for baseline in ("H0", "BGE", "QWEN"):
            row[baseline] = json.loads((root / "bundles" / baseline / f"{case['id']}.json").read_text())["after_packing"]
        rows.append(row)
    metrics = {"config": config, "dataset_version": dataset["dataset_version"], "split": "development",
               "reference_origin": "agent_reviewed", "per_case": rows,
               "code_sha256": sha256(Path(__file__)), "packing_manifest_sha256": digest(base_manifest),
               "comparison": {baseline: {m: paired_group_bootstrap(rows, baseline, config, m) for m in ("cei", "cc")}
                              for baseline in ("H0", "BGE", "QWEN")},
               "mean": {m: sum(r[config][m] for r in rows if r[config][m] is not None) /
                        sum(r[config][m] is not None for r in rows) for m in ("cei", "cc")},
               "legal_correctness": None, "primary_success": None, "generation_evaluated": False}
    target = root / f"metrics-{config}.json"
    if target.exists() and json.loads(target.read_text()) != metrics:
        raise ValueError("Refusing to rewrite historical metrics; use the frozen executed code or a new run")
    atomic_json(target, metrics)
    print(json.dumps({k: v for k, v in metrics.items() if k != "per_case"}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--config", required=True, choices=["LAYA-ZS", "JINA", "JINA-REVERSE", "JEFF-OPEN", "JEFF-OPEN-SWAP"])
    args = parser.parse_args()
    compare(args.root, args.config)
