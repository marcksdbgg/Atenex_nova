"""Execute pinned E0 baseline profiles with raw output preservation and resume."""

import argparse
import json
import time
from pathlib import Path

from compile_legal_temporal_registry import pinned_files
from legal_experiment_core import citation_metrics, digest
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_e0_baseline_generation import (
    tokenizers,
    validate_envelope,
    validated_arms,
)
from run_legal_additional_generation import context_mismatch, inspect_generation_row
from run_legal_dev_experiment import (
    GENERATOR,
    GENERATOR_DIGEST,
    assert_model,
    now,
    request,
)


def validate_row(row, job, run_hash, options):
    expected = {k: job[k] for k in ("case_id", "config_id", "repetition", "seed", "bundle_hash", "prompt_sha256", "expected_prompt_tokens")}
    expected["run_hash"] = run_hash
    if any(digest(row.get(k)) != digest(v) for k, v in expected.items()):
        raise ValueError("Saved E0 output belongs to another job")
    _, _, problems = inspect_generation_row(row)
    if context_mismatch(row.get("raw_response"), job["expected_prompt_tokens"], options):
        raise ValueError("Saved E0 context discrepancy cannot be skipped on resume")
    raw = row.get("raw_response")
    complete = bool(isinstance(raw, dict) and raw.get("done") is True and raw.get("done_reason") == "stop")
    if (row.get("complete_generation") is not complete
            or row.get("technical_complete") is not (not problems)
            or row.get("technical_problems") != problems):
        raise ValueError("Saved E0 technical outcome differs from raw service evidence")


def load_jobs(preparation, pin):
    pinned_files(preparation / "freeze.json", pin)
    manifest = json.loads((preparation / "manifest.json").read_text())
    arms = validated_arms(manifest["configurations"])
    jobs = json.loads((preparation / "jobs.json").read_text())
    if (digest(jobs) != manifest["jobs_sha256_canonical"] or len(jobs) != manifest["expected_jobs"]
            or manifest["generator"] != GENERATOR
            or manifest["generator_digest"] != GENERATOR_DIGEST
            or manifest["options"] != {"num_ctx": 8192, "num_predict": 768, "temperature": .2}
            or manifest["think"] is not False or manifest["format"] != "json"):
        raise ValueError("Frozen E0 generation protocol differs")
    for path, expected in manifest["inputs"].items():
        if sha256(Path(path)) != expected:
            raise ValueError("Frozen E0 preparation input changed")
    keys = {(j["case_id"], j["config_id"], j["repetition"]) for j in jobs}
    cases = {j["case_id"] for j in jobs}
    if (len(keys) != len(jobs) or len(cases) != manifest["expected_questions"]
            or keys != {(c, a, r) for c in cases for a in arms for r in range(3)}):
        raise ValueError("Missing, duplicated or unexpected E0 job")
    generator_tokenizer, evidence_tokenizer = tokenizers(manifest["tokenizer"])
    envelopes, bundle_freezes = {}, {}
    for job in jobs:
        path = Path(job["bundle_path"])
        freeze_path = path.parent.parent / "freeze-v1.json"
        if str(freeze_path) not in bundle_freezes:
            source_pin = manifest["inputs"].get(str(freeze_path))
            if source_pin is None:
                raise ValueError("E0 bundle freeze missing from preparation inputs")
            bundle_freezes[str(freeze_path)] = pinned_files(freeze_path, source_pin)
        relative = path.relative_to(freeze_path.parent).as_posix()
        if bundle_freezes[str(freeze_path)]["files"].get(relative) != job["bundle_envelope_sha256"]:
            raise ValueError("E0 job envelope missing from frozen membership")
        if (job["prompt_sha256"] != digest(job["prompt"]) or job["seed"] != 418+job["repetition"]
                or type(job["repetition"]) is not int or type(job["seed"]) is not int
                or type(job["expected_prompt_tokens"]) is not int
                or sha256(path) != job["bundle_envelope_sha256"]
                or manifest["inputs"].get(str(path)) != job["bundle_envelope_sha256"]):
            raise ValueError("E0 prompt or evidence job changed")
        if str(path) not in envelopes:
            row = json.loads(path.read_text())
            prompt, tokens, count = validate_envelope(
                row, path.stem, path.parent.name, generator_tokenizer, evidence_tokenizer)
            envelopes[str(path)] = (row, prompt, tokens, count)
        row, prompt, tokens, count = envelopes[str(path)]
        if (row["query"]["id"] != job["case_id"] or row["arm"] != job["config_id"]
                or row["bundle_hash"] != job["bundle_hash"] or job["prompt"] != prompt
                or job["expected_prompt_tokens"] != tokens or type(job["evidence_tokens"]) is not int
                or job["evidence_tokens"] != count
                or (row["bundle"]["snapshot_id"], row["bundle"]["generation_id"]) !=
                   (manifest["snapshot_id"], manifest["generation_id"])):
            raise ValueError("E0 job differs from reconstructed envelope and tokenizer")
    if manifest["max_expected_prompt_tokens"] != max(j["expected_prompt_tokens"] for j in jobs):
        raise ValueError("E0 aggregate prompt count differs")
    return manifest, jobs


def execute(preparation, pin, output, inspect_only=False, limit=0):
    prepared, jobs = load_jobs(preparation, pin)
    if limit < 0:
        raise ValueError("Limit cannot be negative")
    names = [Path(__file__).name, "prepare_legal_e0_baseline_generation.py", "run_legal_additional_generation.py",
             "run_legal_dev_experiment.py", "prepare_legal_replay_review.py", "compile_legal_temporal_registry.py",
             "legal_experiment_core.py", "prepare_legal_corpus.py", "build_legal_dev_experiment.py",
             "audit_research_corpus.py", "reconcile_legal_catalog.py"]
    manifest = {"status": "Planned", "scope": "E0 baseline documentary response diagnostic",
        "preparation_root": str(preparation), "preparation_freeze_sha256": pin,
        "preparation_manifest_sha256": sha256(preparation / "manifest.json"),
        "configurations": prepared["configurations"], "generator": GENERATOR, "generator_digest": GENERATOR_DIGEST,
        "options": prepared["options"], "think": False, "format": "json", "expected_jobs": len(jobs),
        "code": {n: sha256(Path(__file__).with_name(n)) for n in names}, "held_out": False,
        "legal_correctness": None, "primary_success": None}
    target = output / "manifest.json"
    if target.exists() and json.loads(target.read_text()) != manifest:
        raise ValueError("E0 run identity changed; use a new output directory")
    atomic_json(target, manifest)
    for name in names:
        path = output / "code" / name
        if path.exists() and sha256(path) != manifest["code"][name]:
            raise ValueError("Frozen E0 runner changed")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(Path(__file__).with_name(name).read_bytes())
    run_hash = digest(manifest)
    if inspect_only:
        print(json.dumps({"expected_jobs": len(jobs), "run_hash": run_hash, "inference_executed": False}))
        return
    if request("/api/ps").get("models"):
        raise RuntimeError("Existing resident model: queue E0 without eviction")
    executed, owns_model = 0, False
    try:
        for job in jobs:
            path = output / "responses" / job["config_id"] / f"{job['case_id']}-r{job['repetition']}.json"
            if path.exists():
                validate_row(json.loads(path.read_text()), job, run_hash, manifest["options"])
                continue
            resident = request("/api/ps").get("models", [])
            if any(m.get("name", m.get("model")) != GENERATOR for m in resident):
                raise RuntimeError("Another model became resident; stop E0")
            assert_model(GENERATOR, GENERATOR_DIGEST)
            raw, body, error = None, None, None
            start = time.perf_counter()
            try:
                owns_model = True
                raw = request("/api/generate", {"model": GENERATOR, "prompt": job["prompt"], "stream": False,
                    "think": False, "format": "json", "keep_alive": "5m", "options": {**manifest["options"], "seed": job["seed"]}})
                if not isinstance(raw, dict):
                    raise TypeError("Service response is not an object")
                body = json.loads(raw.get("response", ""))
                if not isinstance(body, dict) or not isinstance(body.get("answer"), str) or not isinstance(body.get("claims"), list):
                    raise TypeError("Invalid structured response schema")
            except Exception as exc:  # noqa: BLE001 - preserve failed outputs
                body, error = None, f"{type(exc).__name__}: {exc}"
            row = {k: job[k] for k in ("case_id", "config_id", "repetition", "seed", "bundle_hash", "prompt_sha256", "expected_prompt_tokens")}
            row.update(status="ok" if error is None else "failed", error=error, response=body, raw_response=raw,
                complete_generation=bool(isinstance(raw, dict) and raw.get("done") is True and raw.get("done_reason") == "stop"),
                run_hash=run_hash, generator_id=GENERATOR, wall_seconds=time.perf_counter()-start,
                finished_at=now(), cache_state="resident" if resident else "cold_load", cost_usd=None,
                legal_correctness=None, primary_success=None)
            _, citations, problems = inspect_generation_row(row)
            if context_mismatch(raw, job["expected_prompt_tokens"], manifest["options"]):
                problems.append("prompt_token_preflight_mismatch")
            bundle = json.loads(Path(job["bundle_path"]).read_text())["bundle"]
            row.update(technical_complete=not problems, technical_problems=problems,
                       citation_metrics=citation_metrics(citations, bundle["passages"]))
            atomic_json(path, row)
            executed += 1
            print(job["case_id"], job["config_id"], job["repetition"], row["status"], problems, flush=True)
            if "prompt_token_preflight_mismatch" in problems:
                raise RuntimeError("Preserved E0 context mismatch; stop before next job")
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
            validate_row(json.loads(path.read_text()), job, run_hash, manifest["options"])
            hashes[str(path.relative_to(output))] = sha256(path)
    completion = output / f"completion-{len(hashes):03d}.json"
    if completion.exists():
        prior = json.loads(completion.read_text())
        if prior["response_hashes"] != hashes or prior["manifest_sha256"] != sha256(target):
            raise ValueError("Prior E0 completion receipt differs; preserve history")
        return
    atomic_json(completion, {"status": "Verified" if len(hashes) == len(jobs) else "Planned",
        "manifest_sha256": sha256(target), "expected_jobs": len(jobs), "saved_jobs": len(hashes),
        "response_hashes": hashes, "new_jobs_this_invocation": executed, "recorded_at": now(), "legal_review_complete": False})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("preparation", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--pin", required=True)
    parser.add_argument("--inspect-only", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    execute(args.preparation, args.pin, args.output, args.inspect_only, args.limit)
