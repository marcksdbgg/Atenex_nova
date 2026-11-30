"""Freeze five-arm E0 generation jobs from authenticated evidence envelopes.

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

ARMS = ("E0-CURRENT", "E0-MULTI", "E0-TIME", "E0-LINKS", "E0-FULL")


def prepare(structural_root, structural_pin, temporal_root, temporal_pin, tokenizer_receipt, output):
    from transformers import AutoTokenizer

    if output.exists():
        raise FileExistsError("Preserve frozen E0 generation preparation")
    for root, pin in ((structural_root, structural_pin), (temporal_root, temporal_pin)):
        pinned_files(root / "freeze-v1.json", pin)
    receipt = json.loads(tokenizer_receipt.read_text())
    if receipt["model"] != "Qwen/Qwen3-8B" or receipt["revision"] != TOKENIZER_REV:
        raise ValueError("Wrong generation tokenizer")
    checkpoint = Path(receipt["snapshot_path"])
    if any(sha256(checkpoint / n) != h for n, h in receipt["files"].items()):
        raise ValueError("Generation tokenizer changed")
    generator_tokenizer = AutoTokenizer.from_pretrained(checkpoint, local_files_only=True)
    evidence_tokenizer = AutoTokenizer.from_pretrained("Qwen/Qwen3-Reranker-0.6B", revision=QWEN_REV, local_files_only=True)
    inputs = {str(p): sha256(p) for p in (structural_root / "freeze-v1.json", temporal_root / "freeze-v1.json", tokenizer_receipt)}
    prepared, question_sets = {}, {}
    snapshot, generation = None, None
    for arm in ARMS:
        root = temporal_root if arm in ("E0-TIME", "E0-FULL") else structural_root
        question_sets[arm] = {}
        for path in sorted((root / arm).glob("*.json")):
            row = json.loads(path.read_text())
            bundle = row["bundle"]
            query = row["query"]
            if set(query) != {"id", "question"} or query["id"] != path.stem or row["arm"] != arm:
                raise ValueError("Unexpected E0 question/envelope identity")
            if digest(bundle) != row["bundle_hash"] or bundle["query_id"] != query["id"]:
                raise ValueError("Bundle identity differs")
            if snapshot is None:
                snapshot, generation = bundle["snapshot_id"], bundle["generation_id"]
            if (bundle["snapshot_id"], bundle["generation_id"]) != (snapshot, generation):
                raise ValueError("Mixed E0 inventory generation")
            count = len(evidence_tokenizer.encode(row["evidence_rendered"], add_special_tokens=False))
            if bundle["token_budget"] != 3000 or bundle["used_tokens"] != count or count > 3000:
                raise ValueError("Shared evidence budget changed")
            prompt = RESPONSE_INSTRUCTION + "\n\nPREGUNTA:\n" + query["question"] + "\n\nPASAJES:\n" + row["evidence_rendered"]
            prompt_tokens = chat_token_count(generator_tokenizer, prompt)
            if prompt_tokens + 512 + 768 > 8192:
                raise ValueError("E0 prompt exceeds fixed generator context")
            question_sets[arm][query["id"]] = query["question"]
            prepared[query["id"], arm] = {"case_id": query["id"], "config_id": arm,
                "bundle_path": str(path), "bundle_envelope_sha256": sha256(path), "bundle_hash": row["bundle_hash"],
                "prompt": prompt, "prompt_sha256": digest(prompt), "expected_prompt_tokens": prompt_tokens,
                "evidence_tokens": count}
            inputs[str(path)] = sha256(path)
    if not question_sets[ARMS[0]] or any(q != question_sets[ARMS[0]] for q in question_sets.values()):
        raise ValueError("Five arms do not contain identical questions")
    jobs = []
    for index, case_id in enumerate(sorted(question_sets[ARMS[0]])):
        for rep in range(3):
            rotation = (index + rep) % len(ARMS)
            for arm in ARMS[rotation:] + ARMS[:rotation]:
                jobs.append({**prepared[case_id, arm], "repetition": rep, "seed": 418+rep})
    manifest = {"status": "Planned", "scope": "Five-arm E0 frozen generation jobs, inference not executed",
        "configurations": list(ARMS), "snapshot_id": snapshot, "generation_id": generation,
        "inputs": inputs, "generator": GENERATOR, "generator_digest": GENERATOR_DIGEST,
        "options": {"num_ctx": 8192, "num_predict": 768, "temperature": .2}, "think": False, "format": "json",
        "prompt": RESPONSE_INSTRUCTION, "tokenizer": receipt, "repetitions": 3, "seeds": [418, 419, 420],
        "order": "case/repetition with cyclic rotation of five arms", "expected_jobs": len(jobs),
        "expected_questions": len(question_sets[ARMS[0]]), "jobs_sha256_canonical": digest(jobs),
        "max_expected_prompt_tokens": max(j["expected_prompt_tokens"] for j in jobs),
        "code": {n: sha256(Path(__file__).with_name(n)) for n in (
            Path(__file__).name, "run_legal_additional_generation.py", "run_legal_dev_experiment.py",
            "compile_legal_temporal_registry.py", "legal_experiment_core.py", "prepare_legal_corpus.py")},
        "held_out": False, "reference_answers_read": False, "generation_executed": False,
        "limits": ["Known development source and question annotations", "TIME/FULL is documentary support treatment with unknown applicability",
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
    for name in ("structural-root", "temporal-root", "tokenizer-receipt", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("structural-pin", "temporal-pin"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    prepare(args.structural_root, args.structural_pin, args.temporal_root, args.temporal_pin, args.tokenizer_receipt, args.output)
