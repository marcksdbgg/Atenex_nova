"""Freeze E0 baseline generation profiles from authenticated evidence envelopes.

Preparation only: no generator call, no reference answers, no applicable-law claim.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from build_legal_dev_experiment import QWEN_REV
from compile_legal_temporal_registry import pinned_files
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256
from run_legal_additional_generation import TOKENIZER_REV, chat_token_count
from run_legal_dev_experiment import GENERATOR, GENERATOR_DIGEST, RESPONSE_INSTRUCTION

ARMS = ("E0-BM25", "E0-DENSE", "E0-HYBRID")
STRONG_ARMS = ("E0-HYBRID-BGE",)


def validated_arms(configurations):
    if configurations not in (list(ARMS), list(STRONG_ARMS)):
        raise ValueError("Expected complete three-baseline or single strong-baseline profile")
    return tuple(configurations)


def tokenizers(receipt):
    from transformers import AutoTokenizer

    if receipt["model"] != "Qwen/Qwen3-8B" or receipt["revision"] != TOKENIZER_REV:
        raise ValueError("Wrong generation tokenizer")
    checkpoint = Path(receipt["snapshot_path"])
    if any(sha256(checkpoint / n) != h for n, h in receipt["files"].items()):
        raise ValueError("Generation tokenizer changed")
    generator_tokenizer = AutoTokenizer.from_pretrained(checkpoint, local_files_only=True)
    evidence_tokenizer = AutoTokenizer.from_pretrained("Qwen/Qwen3-Reranker-0.6B", revision=QWEN_REV, local_files_only=True)
    return generator_tokenizer, evidence_tokenizer


def validate_envelope(row, case_id, arm, generator_tokenizer, evidence_tokenizer):
    bundle, query = row["bundle"], row["query"]
    if (set(query) != {"id", "question"} or query["id"] != case_id or row["arm"] != arm
            or digest(bundle) != row["bundle_hash"] or bundle["query_id"] != case_id):
        raise ValueError("Unexpected E0 question/envelope identity")
    passages = bundle["passages"]
    if len({p["id"] for p in passages}) != len(passages):
        raise ValueError("Duplicate E0 packed passage")
    rendered = "\n\n".join(f"[{p['id']}] fuente={p['version']['source_sha256']} páginas={p['page_start']}-{p['page_end']}\n{p['text']}"
                             for p in passages)
    if rendered != row["evidence_rendered"]:
        raise ValueError("E0 rendered evidence differs from bundle passages")
    count = len(evidence_tokenizer.encode(rendered, add_special_tokens=False))
    if (type(bundle["used_tokens"]) is not int or type(bundle["token_budget"]) is not int
            or bundle["token_budget"] != 3000 or bundle["used_tokens"] != count or count > 3000):
        raise ValueError("Shared evidence budget changed")
    prompt = RESPONSE_INSTRUCTION + "\n\nPREGUNTA:\n" + query["question"] + "\n\nPASAJES:\n" + rendered
    prompt_tokens = chat_token_count(generator_tokenizer, prompt)
    if not 0 < prompt_tokens <= 8192 - 512 - 768:
        raise ValueError("E0 prompt exceeds fixed generator context")
    return prompt, prompt_tokens, count


def prepare(bundle_root, bundle_pin, tokenizer_receipt, output, arms=ARMS):
    arms = validated_arms(list(arms))
    if output.exists():
        raise FileExistsError("Preserve frozen E0 generation preparation")
    freeze = pinned_files(bundle_root / "freeze-v1.json", bundle_pin)
    envelope_paths = {}
    for arm in arms:
        paths = sorted((bundle_root / arm).glob("*.json"))
        frozen_names = {name for name in freeze["files"]
                        if Path(name).parent.as_posix() == arm and Path(name).suffix == ".json"}
        if not paths or {path.relative_to(bundle_root).as_posix() for path in paths} != frozen_names:
            raise ValueError("Selected E0 envelopes differ from frozen membership")
        envelope_paths[arm] = paths
    receipt = json.loads(tokenizer_receipt.read_text())
    generator_tokenizer, evidence_tokenizer = tokenizers(receipt)
    inputs = {str(p): sha256(p) for p in (bundle_root / "freeze-v1.json", tokenizer_receipt)}
    prepared, question_sets = {}, {}
    snapshot, generation = None, None
    for arm in arms:
        question_sets[arm] = {}
        for path in envelope_paths[arm]:
            if sha256(path) != freeze["files"][path.relative_to(bundle_root).as_posix()]:
                raise ValueError("Frozen E0 envelope changed before preparation")
            row = json.loads(path.read_text())
            bundle = row["bundle"]
            query = row["query"]
            prompt, prompt_tokens, count = validate_envelope(
                row, path.stem, arm, generator_tokenizer, evidence_tokenizer)
            if snapshot is None:
                snapshot, generation = bundle["snapshot_id"], bundle["generation_id"]
            if (bundle["snapshot_id"], bundle["generation_id"]) != (snapshot, generation):
                raise ValueError("Mixed E0 inventory generation")
            question_sets[arm][query["id"]] = query["question"]
            prepared[query["id"], arm] = {"case_id": query["id"], "config_id": arm,
                "bundle_path": str(path), "bundle_envelope_sha256": sha256(path), "bundle_hash": row["bundle_hash"],
                "prompt": prompt, "prompt_sha256": digest(prompt), "expected_prompt_tokens": prompt_tokens,
                "evidence_tokens": count}
            inputs[str(path)] = sha256(path)
    if not question_sets[arms[0]] or any(q != question_sets[arms[0]] for q in question_sets.values()):
        raise ValueError("Selected baseline arms do not contain identical questions")
    jobs = []
    for index, case_id in enumerate(sorted(question_sets[arms[0]])):
        for rep in range(3):
            rotation = (index + rep) % len(arms)
            for arm in arms[rotation:] + arms[:rotation]:
                jobs.append({**prepared[case_id, arm], "repetition": rep, "seed": 418+rep})
    manifest = {"status": "Planned", "scope": "E0 frozen baseline generation jobs, inference not executed",
        "configurations": list(arms), "snapshot_id": snapshot, "generation_id": generation,
        "inputs": inputs, "generator": GENERATOR, "generator_digest": GENERATOR_DIGEST,
        "options": {"num_ctx": 8192, "num_predict": 768, "temperature": .2}, "think": False, "format": "json",
        "prompt": RESPONSE_INSTRUCTION, "tokenizer": receipt, "repetitions": 3, "seeds": [418, 419, 420],
        "order": "case/repetition with cyclic rotation of selected baseline arms", "expected_jobs": len(jobs),
        "expected_questions": len(question_sets[arms[0]]), "jobs_sha256_canonical": digest(jobs),
        "max_expected_prompt_tokens": max(j["expected_prompt_tokens"] for j in jobs),
        "code": {n: sha256(Path(__file__).with_name(n)) for n in (
            Path(__file__).name, "run_legal_additional_generation.py", "run_legal_dev_experiment.py",
            "compile_legal_temporal_registry.py", "legal_experiment_core.py", "prepare_legal_corpus.py")},
        "held_out": False, "reference_answers_read": False, "generation_executed": False,
        "limits": ["Known development source and question annotations", "BM25/dense/hybrid use the same full MULTI source corpus",
                   "No selected governing event/law or hard legal filter", "No answer quality score from this preparation"]}
    atomic_json(output / "manifest.json", manifest)
    atomic_json(output / "jobs.json", jobs)
    for name in manifest["code"]:
        path = output / "code" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(Path(__file__).with_name(name).read_bytes())
    atomic_json(output / "freeze.json", {"status": "Verified", "files": {
        str(p.relative_to(output)): sha256(p) for p in sorted(output.rglob("*")) if p.is_file()}})
    print(json.dumps({"jobs": len(jobs), "max_expected_prompt_tokens": manifest["max_expected_prompt_tokens"],
                      "manifest_sha256": sha256(output / "manifest.json")}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("bundle-root", "tokenizer-receipt", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("bundle-pin",):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--profile", choices=("baselines", "strong"), default="baselines")
    args = parser.parse_args()
    prepare(args.bundle_root, args.bundle_pin, args.tokenizer_receipt, args.output,
            STRONG_ARMS if args.profile == "strong" else ARMS)
