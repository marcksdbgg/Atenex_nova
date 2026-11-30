"""Execute caller-pinned separate E0 oracle/no-source controls with raw output preservation and resume."""

import argparse
import json
import time
from pathlib import Path

from compile_legal_temporal_registry import pinned_files
from legal_experiment_core import citation_metrics, digest
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_e0_controls import ARMS, render
from run_legal_additional_generation import context_mismatch, inspect_generation_row
from run_legal_dev_experiment import (
    GENERATOR,
    GENERATOR_DIGEST,
    RESPONSE_INSTRUCTION,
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
    jobs = json.loads((preparation / "jobs.json").read_text())
    if (digest(jobs) != manifest["jobs_sha256_canonical"] or len(jobs) != manifest["expected_jobs"]
            or manifest["configurations"] != list(ARMS) or manifest["generator"] != GENERATOR
            or manifest["generator_digest"] != GENERATOR_DIGEST
            or manifest["options"] != {"num_ctx": 8192, "num_predict": 768, "temperature": .2}
            or manifest["think"] is not False or manifest["format"] != "json"):
        raise ValueError("Frozen E0 generation protocol differs")
    for path, expected in manifest["inputs"].items():
        if sha256(Path(path)) != expected:
            raise ValueError("Frozen E0 preparation input changed")
    catalog = json.loads((preparation / 'source-catalog.json').read_text())
    passages = {p['id']: p for p in catalog['passages']}
    cases_by_id = {c['id']: c for c in catalog['cases']}
    if len(passages) != len(catalog['passages']) or len(cases_by_id) != len(catalog['cases']):
        raise ValueError('Duplicate control catalog identity')
    keys = {(j["case_id"], j["config_id"], j["repetition"]) for j in jobs}
    cases = {j["case_id"] for j in jobs}
    if (len(keys) != len(jobs) or len(cases) != manifest["expected_questions"]
            or keys != {(c, a, r) for c in cases for a in ARMS for r in range(3)}):
        raise ValueError("Missing, duplicated or unexpected E0 job")
    for job in jobs:
        if (job["prompt_sha256"] != digest(job["prompt"]) or job["seed"] != 418+job["repetition"]
                or type(job["repetition"]) is not int or type(job["expected_prompt_tokens"]) is not int
                or not 0 < job["expected_prompt_tokens"] <= 8192 - 512 - 768
                or sha256(Path(job["bundle_path"])) != job["bundle_envelope_sha256"]):
            raise ValueError("E0 prompt or evidence job changed")
        envelope = json.loads(Path(job["bundle_path"]).read_text())
        if (job['bundle_hash'] != digest(envelope)
                or envelope['config_id'] != job['config_id']
                or envelope['query']['id'] != job['case_id']
                or envelope['evidence_rendered'] != render(envelope['passages'])
                or job['prompt'] != RESPONSE_INSTRUCTION + '\n\nPREGUNTA:\n' + envelope['query']['question'] + '\n\nPASAJES:\n' + envelope['evidence_rendered']
                or envelope['token_budget'] != 3000 or not 0 <= envelope['used_tokens'] <= 3000):
            raise ValueError('Control envelope or prompt differs')
        if (envelope['query']['question'] != cases_by_id[job['case_id']]['question']
                or envelope['snapshot_id'] != catalog['inventory_snapshot']
                or envelope['generation_id'] != catalog['inventory_generation']
                or any(p != passages.get(p['id']) for p in envelope['passages'])):
            raise ValueError('Control evidence differs from authenticated catalog')
        if job['config_id'] == 'E0-NO-SOURCE' and (envelope['passages'] or envelope['selected_reference_units'] or envelope['used_tokens'] != 0):
            raise ValueError('No-source control contains evidence')
    return manifest, jobs


def execute(preparation, pin, output, inspect_only=False, limit=0):
    prepared, jobs = load_jobs(preparation, pin)
    if limit < 0:
        raise ValueError("Limit cannot be negative")
    names = [Path(__file__).name, "prepare_legal_e0_controls.py", "prepare_legal_e0_generation.py", "run_legal_e0_generation.py", "run_legal_additional_generation.py",
             "run_legal_dev_experiment.py", "prepare_legal_replay_review.py", "compile_legal_temporal_registry.py",
             "legal_experiment_core.py", "prepare_legal_corpus.py", "build_legal_dev_experiment.py",
             "audit_research_corpus.py", "reconcile_legal_catalog.py"]
    manifest = {"status": "Planned", "scope": "E0 oracle/no-source documentary control diagnostic",
        "preparation_root": str(preparation), "preparation_freeze_sha256": pin,
        "preparation_manifest_sha256": sha256(preparation / "manifest.json"),
        "configurations": list(ARMS), "generator": GENERATOR, "generator_digest": GENERATOR_DIGEST,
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
            bundle = json.loads(Path(job["bundle_path"]).read_text())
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
