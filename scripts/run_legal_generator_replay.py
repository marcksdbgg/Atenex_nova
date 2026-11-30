"""Replay exactly frozen dev28 prompts and bundles with a second local generator."""

import argparse
import json
import time
from pathlib import Path

from legal_experiment_core import citation_metrics, digest, validate_bundle
from prepare_legal_corpus import atomic_json, sha256
from run_legal_dev_experiment import (
    RESPONSE_INSTRUCTION,
    assert_model,
    now,
    render_passages,
    request,
)

MODEL = "gemma4:12b-it-qat"
MODEL_DIGEST = "38044be4f923e5a55264ed7df4eaac2676651a905f735197c504045140c02bd3"


def replay(source, output, limit=0):
    dataset = json.loads((source / "dataset.json").read_text())
    model = assert_model(MODEL, MODEL_DIGEST)
    options = {"num_ctx": 16384, "num_predict": 768, "temperature": 0.2}
    jobs = []
    input_hashes = {"dataset.json": sha256(source / "dataset.json"),
                    "manifest-generate.json": sha256(source / "manifest-generate.json")}
    for index, case in enumerate(dataset["cases"]):
        for rep in range(3):
            configs = ["H0", "BGE", "QWEN"]
            rotation = (index + rep) % 3
            for config in configs[rotation:] + configs[:rotation]:
                bundle_path = source / "bundles" / config / f"{case['id']}.json"
                first_path = source / "responses" / config / f"{case['id']}-r{rep}.json"
                bundle = json.loads(bundle_path.read_text())["bundle"]
                first = json.loads(first_path.read_text())
                validate_bundle(bundle, dataset)
                prompt = RESPONSE_INSTRUCTION + "\n\nPREGUNTA:\n" + case["question"] + "\n\nPASAJES:\n" + render_passages(bundle["passages"])
                if digest(prompt) != first["prompt_sha256"] or first["bundle_hash"] != bundle["bundle_hash"]:
                    raise ValueError("Replay prompt or bundle differs from first generator")
                # Byte-fallback upper bound plus a recorded template allowance;
                # this is not an exact tokenizer measurement or a cost claim.
                if len(prompt.encode("utf-8")) + 512 + options["num_predict"] > options["num_ctx"]:
                    raise ValueError("Prompt exceeds conservative replay context guard")
                for path in (bundle_path, first_path):
                    input_hashes[str(path.relative_to(source))] = sha256(path)
                jobs.append((case, config, rep, bundle, prompt))
    code_dir = Path(__file__).parent
    config = {"model": model, "options": options, "think": False, "format": "json", "seeds": [418, 419, 420],
              "timeout_seconds": 180, "order": "same cyclic case/repetition/configuration order as G1",
              "prompt": RESPONSE_INSTRUCTION, "frozen_input_sha256": input_hashes,
              "code": {name: sha256(code_dir / name) for name in [Path(__file__).name, "run_legal_dev_experiment.py",
                        "legal_experiment_core.py", "prepare_legal_corpus.py", "audit_research_corpus.py",
                        "reconcile_legal_catalog.py", "build_legal_dev_experiment.py"]},
              "track": "G-REPLAY development diagnostic", "source_root": str(source),
              "dataset_version": dataset["dataset_version"], "held_out": False,
              "context_difference": "G1 num_ctx8192; G2 num_ctx16384 to allow conservative UTF8 byte guard. Evidence bytes/output token cap unchanged; memory/latency not context-matched.",
              "token_preflight": "UTF8 bytes plus512 template allowance; exact prompt token count reported by server after inference"}
    manifest_path = output / "manifest.json"
    if manifest_path.exists() and json.loads(manifest_path.read_text()) != config:
        raise ValueError("Replay identity changed; use another output directory")
    atomic_json(manifest_path, config)
    run_hash = digest(config)
    count = 0
    try:
        for case, ranker, rep, bundle, prompt in jobs:
            path = output / "responses" / ranker / f"{case['id']}-r{rep}.json"
            if path.exists():
                prior = json.loads(path.read_text())
                if prior["run_hash"] != run_hash or prior["bundle_hash"] != bundle["bundle_hash"]:
                    raise ValueError("Stale replay response")
                continue
            assert_model(MODEL, MODEL_DIGEST)
            resident = request("/api/ps").get("models", [])
            if any(item.get("name", item.get("model")) != MODEL for item in resident):
                raise RuntimeError("Another model became resident; do not evict another task")
            started, raw = time.perf_counter(), None
            try:
                raw = request("/api/generate", {"model": MODEL, "prompt": prompt, "stream": False,
                    "think": False, "format": "json", "keep_alive": "5m", "options": {**options, "seed": 418 + rep}})
                body = json.loads(raw.get("response", ""))
                if not isinstance(body, dict) or not isinstance(body.get("answer"), str) or not isinstance(body.get("claims"), list):
                    raise TypeError("Invalid structured response schema")
                citations = [cite for claim in body["claims"] for cite in claim.get("citations", [])]
                result = {"status": "ok", "response": body, "citation_metrics": citation_metrics(citations, bundle["passages"])}
            except Exception as exc:  # noqa: BLE001 - failures remain in the denominator
                result = {"status": "failed", "error": f"{type(exc).__name__}: {exc}"}
            atomic_json(path, {**result, "raw_response": raw, "run_hash": run_hash, "case_id": case["id"],
                "config_id": ranker, "generator_id": MODEL, "repetition": rep, "seed": 418 + rep,
                "bundle_hash": bundle["bundle_hash"], "prompt_sha256": digest(prompt),
                "prompt_utf8_bytes": len(prompt.encode()), "wall_seconds": time.perf_counter() - started,
                "cache_state": "resident" if resident else "cold_load", "finished_at": now(), "cost_usd": None,
                "complete_generation": raw is not None and raw.get("done_reason") == "stop",
                "legal_correctness": None, "primary_success": None})
            print(case["id"], ranker, rep, result["status"], flush=True)
            count += 1
            if limit and count >= limit:
                break
    finally:
        # Unload only this experiment's selected model, never other residents.
        request("/api/generate", {"model": MODEL, "keep_alive": 0})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    replay(args.source, args.output, args.limit)
