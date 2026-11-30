"""Generate from additional frozen dev28 rankers with the original G1 protocol.

Only question and supplied passage text enter prompts. No legal scores are assigned.
"""

import argparse
import json
import math
import time
from collections.abc import Mapping
from pathlib import Path

from legal_experiment_core import citation_metrics, digest, make_bundle, validate_bundle
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_replay_review import inspect_response
from run_legal_dev_experiment import (
    CANONICAL,
    GENERATOR,
    GENERATOR_DIGEST,
    RESPONSE_INSTRUCTION,
    assert_model,
    now,
    render_passages,
    request,
)

CONFIGS = ("JINA", "LAYA-ZS", "JEFF-OPEN")
TOKENIZER_REV = "b968826d9c46dd6066d109eabc6255188de91218"


def chat_token_count(tokenizer, prompt):
    encoded = tokenizer.apply_chat_template(
        [{"role": "user", "content": prompt}], tokenize=True,
        add_generation_prompt=True, enable_thinking=False)
    ids = encoded.get("input_ids") if isinstance(encoded, Mapping) else encoded
    if not isinstance(ids, list) or not ids or any(type(i) is not int or i < 0 for i in ids):
        raise ValueError("Expected one nonempty flat sequence of token IDs")
    return len(ids)


def prepare_jobs(source, tokenizer, configs=CONFIGS, packing_tokenizer=None):
    if packing_tokenizer is None:
        from transformers import AutoTokenizer
        packing_tokenizer = AutoTokenizer.from_pretrained(
            CANONICAL["model"], revision=CANONICAL["revision"], local_files_only=True)
    dataset = json.loads((source / "dataset.json").read_text())
    packing = json.loads((source / "manifest-pack.json").read_text())
    if packing["config"] != {"budget": 4096, "canonical_tokenizer": CANONICAL,
            "policy": "greedy skip nonfitting complete chunks; no truncation", "sensitivity_top_k": 12}:
        raise ValueError("Original evidence packing policy differs")
    passages = {p["id"]: p for p in dataset["passages"]}
    generator_manifest = json.loads((source / "manifest-generate.json").read_text())
    original = generator_manifest["config"]
    if (original["prompt"] != RESPONSE_INSTRUCTION or original["think"] is not False
            or original["format"] != "json" or original["repetitions"] != 3
            or original["seeds"] != [418, 419, 420]
            or original["model"]["digest"] != GENERATOR_DIGEST
            or original["options"] != {"num_ctx": 8192, "num_predict": 768, "temperature": .2}):
        raise ValueError("Original generator protocol differs")
    inputs = {str(source / name): sha256(source / name)
              for name in ("dataset.json", "manifest-generate.json", "manifest-pack.json")}
    jobs, prepared = [], {}
    for case in dataset["cases"]:
        pool_path = source / "pools" / (case["id"] + ".json")
        pool = json.loads(pool_path.read_text())
        if pool["candidate_pool_hash"] != digest(pool["candidates"]):
            raise ValueError("Candidate pool digest changed")
        inputs[str(pool_path)] = sha256(pool_path)
        for config in configs:
            ranking_path = source / "rankings" / config / (case["id"] + ".json")
            rank_manifest_path = source / ("manifest-rank-" + config + ".json")
            bundle_path = source / "bundles" / config / (case["id"] + ".json")
            ranking = json.loads(ranking_path.read_text())
            rank_manifest = json.loads(rank_manifest_path.read_text())
            report = json.loads(bundle_path.read_text())
            pack = report["bundle"]
            validate_bundle(pack, dataset)
            ids = [p["passage_id"] for p in ranking["ranking"]]
            if (ranking["status"] != "ok" or ranking["case_id"] != case["id"]
                    or ranking["config_id"] != config
                    or ranking.get("config_hash", ranking.get("run_hash")) != digest(rank_manifest)
                    or ranking["candidate_pool_hash"] != pool["candidate_pool_hash"]
                    or report["candidate_pool_hash"] != pool["candidate_pool_hash"]
                    or len(ids) != len(set(ids)) or set(ids) != {p["passage_id"] for p in pool["candidates"]}
                    or any(not math.isfinite(p["score"]) for p in ranking["ranking"])
                    or pack["query_id"] != case["id"] or pack["question"] != case["question"]
                    or pack["retrieval_config"] != config):
                raise ValueError("Ranking, pool, question or bundle identity differs")
            selected = []
            for pid in ids:
                proposed = selected + [passages[pid]]
                if len(packing_tokenizer.encode(render_passages(proposed), add_special_tokens=False)) <= 4096:
                    selected = proposed
            replay = make_bundle(dataset, case, selected, config, 4096, CANONICAL)
            packed_tokens = len(packing_tokenizer.encode(render_passages(selected), add_special_tokens=False))
            if digest(replay) != digest(pack) or report["packed_tokens"] != packed_tokens:
                raise ValueError("Bundle differs from replay of frozen greedy packing")
            prompt = RESPONSE_INSTRUCTION + "\n\nPREGUNTA:\n" + case["question"] + "\n\nPASAJES:\n" + render_passages(pack["passages"])
            expected_tokens = chat_token_count(tokenizer, prompt)
            if expected_tokens + 512 + original["options"]["num_predict"] > original["options"]["num_ctx"]:
                raise ValueError("Prompt cannot fit original context with template allowance")
            prepared[(case["id"], config)] = (pack, prompt, expected_tokens)
            for path in (ranking_path, rank_manifest_path, bundle_path):
                inputs[str(path)] = sha256(path)
    for index, case in enumerate(dataset["cases"]):
        for rep in range(3):
            rotation = (index + rep) % len(configs)
            for config in configs[rotation:] + configs[:rotation]:
                pack, prompt, expected_tokens = prepared[(case["id"], config)]
                jobs.append({"case_id": case["id"], "config_id": config, "repetition": rep,
                             "seed": 418 + rep, "bundle": pack, "prompt": prompt,
                             "expected_prompt_tokens": expected_tokens})
    return jobs, inputs, original, dataset["dataset_version"]


def context_mismatch(raw, expected_tokens, options):
    count = raw.get("prompt_eval_count") if isinstance(raw, dict) else None
    return (type(count) is not int or count <= 0 or abs(count-expected_tokens) > 512
            or count + options["num_predict"] > options["num_ctx"])


def inspect_generation_row(row):
    raw = row.get("raw_response")
    safe = row if isinstance(raw, dict) else {**row, "raw_response": None}
    body, citations, problems = inspect_response(safe)
    if raw is not None and not isinstance(raw, dict):
        problems.append("service_response_not_object")
    return body, citations, problems


def validate_saved(row, job, run_hash, options=None):
    options = options or {"num_ctx": 8192, "num_predict": 768}
    if any(row.get(key) != value for key, value in {
        "run_hash": run_hash, "case_id": job["case_id"], "config_id": job["config_id"],
        "repetition": job["repetition"], "seed": job["seed"],
        "bundle_hash": job["bundle"]["bundle_hash"], "prompt_sha256": digest(job["prompt"]),
    }.items()):
        raise ValueError("Existing response belongs to another frozen job")
    inspect_generation_row(row)
    if (row.get("expected_prompt_tokens") != job["expected_prompt_tokens"]
            or context_mismatch(row.get("raw_response"), job["expected_prompt_tokens"], options)):
        raise ValueError("Saved context discrepancy requires a new reviewed run; cannot resume past it")


def execute(source, output, tokenizer_receipt, prepare_only=False, limit=0):
    from transformers import AutoTokenizer

    receipt = json.loads(tokenizer_receipt.read_text())
    checkpoint = Path(receipt["snapshot_path"])
    if receipt["model"] != "Qwen/Qwen3-8B" or receipt["revision"] != TOKENIZER_REV:
        raise ValueError("Unexpected generation tokenizer")
    for name, expected in receipt["files"].items():
        if sha256(checkpoint / name) != expected:
            raise ValueError("Generation tokenizer artifact changed")
    tokenizer = AutoTokenizer.from_pretrained(checkpoint, local_files_only=True)
    jobs, inputs, original, dataset_version = prepare_jobs(source, tokenizer)
    inputs[str(tokenizer_receipt)] = sha256(tokenizer_receipt)
    code_names = [Path(__file__).name, "prepare_legal_replay_review.py", "run_legal_dev_experiment.py",
                  "legal_experiment_core.py", "prepare_legal_corpus.py", "audit_research_corpus.py",
                  "reconcile_legal_catalog.py", "build_legal_dev_experiment.py"]
    manifest = {"status": "Planned", "scope": "Additional ranker response diagnostic on known dev28",
        "source_root": str(source), "dataset_version": dataset_version, "configurations": list(CONFIGS),
        "frozen_input_sha256": inputs, "generator": GENERATOR, "generator_digest": GENERATOR_DIGEST,
        "prompt": RESPONSE_INSTRUCTION, "options": original["options"], "think": False, "format": "json",
        "seeds": [418, 419, 420], "repetitions": 3, "expected_jobs": len(jobs), "timeout_seconds": 180,
        "order": "case/repetition with cyclic rotation JINA,LAYA-ZS,JEFF-OPEN",
        "code": {name: sha256(Path(__file__).with_name(name)) for name in code_names},
        "tokenizer": receipt, "token_preflight": "Official pinned Qwen3-8B chat template plus512token allowance; server token count audited after each call",
        "max_expected_prompt_tokens": max(j["expected_prompt_tokens"] for j in jobs),
        "comparability": "Same G1 generator, prompt, seeds, context, output cap, temperature and frozen4096evidence policy. Runs occur later; latency/hardware scheduling not controlled.",
        "held_out": False, "legal_correctness": None, "primary_success": None}
    target = output / "manifest.json"
    if target.exists() and json.loads(target.read_text()) != manifest:
        raise ValueError("Changed run identity; use a new output directory")
    atomic_json(target, manifest)
    for name in code_names:
        path = output / "code" / name
        if path.exists() and sha256(path) != manifest["code"][name]:
            raise ValueError("Frozen runner code differs")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(Path(__file__).with_name(name).read_bytes())
    run_hash = digest(manifest)
    if prepare_only:
        print(json.dumps({"jobs": len(jobs), "max_expected_prompt_tokens": manifest["max_expected_prompt_tokens"], "run_hash": run_hash}), flush=True)
        return
    if request("/api/ps").get("models"):
        raise RuntimeError("A model is already resident; queue without evicting another task")
    assert_model(GENERATOR, GENERATOR_DIGEST)
    executed, owns_model = 0, False
    try:
        for job in jobs:
            path = output / "responses" / job["config_id"] / f"{job['case_id']}-r{job['repetition']}.json"
            if path.exists():
                validate_saved(json.loads(path.read_text()), job, run_hash)
                continue
            resident = request("/api/ps").get("models", [])
            if any(m.get("name", m.get("model")) != GENERATOR for m in resident):
                raise RuntimeError("Another model became resident; queue remaining jobs")
            assert_model(GENERATOR, GENERATOR_DIGEST)
            start, raw, error = time.perf_counter(), None, None
            try:
                owns_model = True
                raw = request("/api/generate", {"model": GENERATOR, "prompt": job["prompt"], "stream": False,
                    "think": False, "format": "json", "keep_alive": "5m",
                    "options": {**original["options"], "seed": job["seed"]}})
                if not isinstance(raw, dict):
                    raise TypeError("Service response must be an object")
                body = json.loads(raw.get("response", ""))
                if not isinstance(body, dict) or not isinstance(body.get("answer"), str) or not isinstance(body.get("claims"), list):
                    raise TypeError("Invalid structured response schema")
            except Exception as exc:  # noqa: BLE001 - keep every failure in the denominator
                body, error = None, f"{type(exc).__name__}: {exc}"
            row = {"status": "ok" if error is None else "failed", "error": error, "response": body,
                "raw_response": raw, "complete_generation": bool(isinstance(raw, dict) and raw.get("done") is True and raw.get("done_reason") == "stop"),
                "run_hash": run_hash, "case_id": job["case_id"], "config_id": job["config_id"],
                "repetition": job["repetition"], "seed": job["seed"], "generator_id": GENERATOR,
                "bundle_hash": job["bundle"]["bundle_hash"], "prompt_sha256": digest(job["prompt"]),
                "expected_prompt_tokens": job["expected_prompt_tokens"], "wall_seconds": time.perf_counter()-start,
                "finished_at": now(), "cache_state": "resident" if resident else "cold_load", "cost_usd": None,
                "legal_correctness": None, "primary_success": None}
            _, citations, problems = inspect_generation_row(row)
            if context_mismatch(raw, job["expected_prompt_tokens"], original["options"]):
                problems.append("prompt_token_preflight_mismatch")
            row.update(technical_complete=not problems, technical_problems=problems,
                       citation_metrics=citation_metrics(citations, job["bundle"]["passages"]))
            atomic_json(path, row)
            print(job["case_id"], job["config_id"], job["repetition"], row["status"], problems, flush=True)
            executed += 1
            if "prompt_token_preflight_mismatch" in problems:
                raise RuntimeError("Saved context discrepancy; stop before continuing")
            if limit and executed >= limit:
                break
    finally:
        if owns_model:
            resident = request("/api/ps").get("models", [])
            if resident and all(m.get("name", m.get("model")) == GENERATOR for m in resident):
                request("/api/generate", {"model": GENERATOR, "keep_alive": 0})
    hashes = {}
    for job in jobs:
        path = output / "responses" / job["config_id"] / f"{job['case_id']}-r{job['repetition']}.json"
        if path.exists():
            validate_saved(json.loads(path.read_text()), job, run_hash)
            hashes[str(path.relative_to(output))] = sha256(path)
    atomic_json(output / f"completion-{len(hashes):03d}.json", {
        "status": "Verified" if len(hashes) == len(jobs) else "Planned", "manifest_sha256": sha256(target),
        "expected_jobs": len(jobs), "saved_jobs": len(hashes), "response_hashes": hashes,
        "new_jobs_this_invocation": executed, "recorded_at": now(), "legal_review_complete": False})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "output", "tokenizer-receipt"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    execute(args.source, args.output, args.tokenizer_receipt, args.prepare_only, args.limit)
