"""Audit saved Jeff option orientation, fixed pools and evidence packing offline."""

import argparse
import json
import math
import statistics
from pathlib import Path

from legal_experiment_core import digest, evidence_metrics, validate_bundle
from prepare_legal_corpus import atomic_json, sha256


def audit(root, output):
    if output.exists():
        raise FileExistsError("Preserve earlier audit")
    dataset = json.loads((root / "dataset.json").read_text())
    evidence = {e["id"]: e for e in dataset["evidence"]}
    configs = ("JEFF-OPEN", "JEFF-OPEN-SWAP")
    rows, inputs = [], {"dataset.json": sha256(root / "dataset.json")}
    aggregate = {c: json.loads((root / f"metrics-{c}.json").read_text()) for c in configs}
    for case in dataset["cases"]:
        pool_path = root / "pools" / f"{case['id']}.json"
        pool = json.loads(pool_path.read_text())
        ids = [c["passage_id"] for c in pool["candidates"]]
        assert pool["candidate_pool_hash"] == digest(pool["candidates"])
        configurations = {}
        for config, true_index in zip(configs, (1, 0), strict=True):
            rank_path = root / "rankings" / config / f"{case['id']}.json"
            row = json.loads(rank_path.read_text())
            manifest_path = root / f"manifest-rank-{config}.json"
            manifest = json.loads(manifest_path.read_text())
            assert manifest["true_first"] == (true_index == 0)
            assert row["config_hash"] == digest(manifest)
            assert row["candidate_pool_hash"] == pool["candidate_pool_hash"]
            assert row["status"] == "ok" and row["truncated_passages"] == 0
            assert row["max_input_tokens"] <= manifest["max_input_tokens"]
            assert row["true_index"] == true_index
            probabilities = row["probabilities_in_pool_order"]
            assert len(probabilities) == len(ids)
            for p in probabilities:
                assert len(p) == 2 and all(math.isfinite(v) and 0 <= v <= 1 for v in p)
                assert math.isclose(sum(p), 1, abs_tol=1e-6)
            scores = [p[true_index] for p in probabilities]
            order = sorted(range(len(ids)), key=lambda i: (-scores[i], i))
            assert row["ranking"] == [{"passage_id": ids[i], "score": scores[i]} for i in order]
            bundle_path = root / "bundles" / config / f"{case['id']}.json"
            pack = json.loads(bundle_path.read_text())
            validate_bundle(pack["bundle"], dataset)
            assert pack["candidate_pool_hash"] == pool["candidate_pool_hash"]
            assert pack["packed_tokens"] <= pack["bundle"]["evidence_budget"]
            metric = evidence_metrics(case, pack["bundle"]["passages"], evidence)
            assert metric == pack["after_packing"]
            recorded = next(r for r in aggregate[config]["per_case"] if r["case_id"] == case["id"])
            assert recorded[config] == metric
            configurations[config] = {"ranking": [ids[i] for i in order], "scores_in_pool_order": scores,
                "packed_ids": [p["id"] for p in pack["bundle"]["passages"]], "metrics": metric,
                "wall_seconds": row["wall_seconds"], "peak_vram_bytes": row["peak_vram_bytes"],
                "max_input_tokens": row["max_input_tokens"]}
            for item in (rank_path, manifest_path, pool_path, bundle_path):
                inputs[str(item.relative_to(root))] = sha256(item)
        a, b = [configurations[c] for c in configs]
        aa, bb = set(a["ranking"][:12]), set(b["ranking"][:12])
        rows.append({"case_id": case["id"], "configurations": configurations,
            "top12_jaccard": len(aa & bb) / len(aa | bb),
            "same_packed_set": set(a["packed_ids"]) == set(b["packed_ids"]),
            "mean_absolute_probability_difference": statistics.mean(abs(x-y) for x, y in
                zip(a["scores_in_pool_order"], b["scores_in_pool_order"], strict=True))})
    summary = {}
    for config in configs:
        results = [r["configurations"][config] for r in rows]
        eligible = [r["metrics"] for r in results if r["metrics"]["cc"] is not None]
        mean = {m: statistics.mean(r[m] for r in eligible) for m in ("cc", "cei")}
        assert mean == aggregate[config]["mean"]
        summary[config] = {"mean": mean, "complete_evidence_cases": sum(r["cc"] for r in eligible),
            "answerable_cases": len(eligible), "mean_wall_seconds": statistics.mean(r["wall_seconds"] for r in results),
            "maximum_allocated_vram_bytes": max(r["peak_vram_bytes"] for r in results),
            "maximum_input_tokens": max(r["max_input_tokens"] for r in results)}
        inputs[f"metrics-{config}.json"] = sha256(root / f"metrics-{config}.json")
    result = {"status": "Verified", "cases": len(rows), "same_candidate_set_all": True,
        "score_orientation_verified": True, "truncation_count": 0, "summary": summary,
        "mean_top12_jaccard": statistics.mean(r["top12_jaccard"] for r in rows),
        "changed_packed_sets": sum(not r["same_packed_set"] for r in rows),
        "per_case": rows, "input_sha256": inputs, "code_sha256": sha256(Path(__file__)),
        "limitations": ["Spanish binary relevance diagnostic; not the publisher's benchmark or calibrated legal confidence.",
            "Two option orders were predeclared; no order was selected after viewing results.",
            "Reference PyTorch kernels were used; latency is not an optimized deployment benchmark.",
            "Evidence coverage on known development questions is not generated-answer correctness."]}
    atomic_json(output, result)
    print(json.dumps({k: v for k, v in result.items() if k not in {"per_case", "input_sha256"}}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    audit(args.root, args.output)
