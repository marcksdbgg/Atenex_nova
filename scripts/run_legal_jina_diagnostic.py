"""Pinned Jina v3.5 with bounded listwise windows on frozen candidate pools.

This is an explicitly windowed variant, not a full 100-document joint forward.
It preserves every candidate and uses the published weighted-query aggregation.
"""

import argparse
import importlib
import json
import math
import time
from pathlib import Path

from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256
from run_legal_dev_experiment import now, request

REVISION = "e8a93f33f0b22108f8c2364f8484ce3422552fbc"


def windows(query, documents, tokenizer, formatter, special_tokens, max_tokens, max_documents):
    """Bound the actual serialized prompt; never truncate query or passages."""
    result = []
    current = []
    for document in documents:
        candidate = [*current, document]
        prompt = formatter(query, candidate, special_tokens=special_tokens)
        count = len(tokenizer(prompt)["input_ids"])
        if current and (count > max_tokens or len(candidate) > max_documents):
            result.append(current)
            current = []
            count = len(tokenizer(formatter(query, [document], special_tokens=special_tokens))["input_ids"])
        if count > max_tokens:
            raise ValueError("One complete passage exceeds window budget")
        current.append(document)
    if current:
        result.append(current)
    return result


def execute(root, checkpoint, reverse=False):
    import numpy as np
    import torch
    from transformers import AutoModel, AutoTokenizer

    if request("/api/ps").get("models"):
        raise RuntimeError("Another model is resident; queue this GPU job")
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA required; no fallback")
    if checkpoint.name != REVISION:
        raise ValueError("Expected pinned Hugging Face snapshot")
    torch.set_num_threads(4)
    torch.manual_seed(418)
    dataset = json.loads((root / "dataset.json").read_text())
    config_id = "JINA-REVERSE" if reverse else "JINA"
    config = {"config_id": config_id, "model": "jinaai/jina-reranker-v3.5", "revision": REVISION,
              "dataset_version": dataset["dataset_version"], "split": "development", "variant": "windowed_listwise",
              "max_window_tokens": 4096, "max_documents_per_window": 10, "truncation": False,
              "candidate_order": "reversed_pool" if reverse else "pool", "device": "cuda", "dtype": "float16",
              "attention": "sdpa", "aggregation": "published max-block-weighted mean query embedding then global cosine",
              "code_sha256": sha256(Path(__file__)),
              "checkpoint_files": {p.name: sha256(p) for p in checkpoint.iterdir() if p.is_file()}}
    manifest = root / f"manifest-rank-{config_id}.json"
    if manifest.exists() and json.loads(manifest.read_text()) != config:
        raise ValueError("Changed Jina configuration")
    atomic_json(manifest, config)
    started = time.perf_counter()
    tokenizer = AutoTokenizer.from_pretrained(checkpoint, local_files_only=True)
    model = AutoModel.from_pretrained(checkpoint, trust_remote_code=True, local_files_only=True,
                                      dtype=torch.float16, attn_implementation="sdpa").to("cuda").eval()
    model._tokenizer = tokenizer
    formatter = importlib.import_module(type(model).__module__).format_docs_prompts_func
    atomic_json(root / f"load-{config_id}.json", {"wall_seconds": time.perf_counter() - started, "finished_at": now(),
                                                 "torch": torch.__version__, "device": str(next(model.parameters()).device)})
    passages = {p["id"]: p for p in dataset["passages"]}
    for case in dataset["cases"]:
        pool = json.loads((root / "pools" / f"{case['id']}.json").read_text())
        target = root / "rankings" / config_id / f"{case['id']}.json"
        if target.exists():
            old = json.loads(target.read_text())
            if old["config_hash"] != digest(config) or old["candidate_pool_hash"] != pool["candidate_pool_hash"]:
                raise ValueError("Stale Jina result")
            if old["status"] == "ok":
                continue
        candidates = list(reversed(pool["candidates"])) if reverse else pool["candidates"]
        documents = [passages[c["passage_id"]]["text"] for c in candidates]
        started = time.perf_counter()
        torch.cuda.reset_peak_memory_stats()
        try:
            blocks = windows(case["question"], documents, tokenizer, formatter, model.special_tokens, 4096, 10)
            embeddings, queries, weights, token_counts = [], [], [], []
            with torch.inference_mode():
                for block in blocks:
                    prompt = formatter(case["question"], block, special_tokens=model.special_tokens)
                    token_counts.append(len(tokenizer(prompt)["input_ids"]))
                    outputs = model._compute_single_batch(case["question"], block)
                    embeddings.extend(outputs.doc_embeds[0].float().cpu().numpy())
                    queries.append(outputs.query_embeds[0].float().cpu().numpy())
                    block_scores = outputs.scores.reshape(-1).float().cpu().numpy()
                    weights.append(float(((1 + block_scores) / 2).max()))
                    del outputs
            query = np.average(np.array(queries), axis=0, weights=weights)
            scores = model._calculate_cosine_scores(query, np.array(embeddings))[0].tolist()
            if len(scores) != len(candidates) or not all(math.isfinite(s) for s in scores):
                raise ValueError("Invalid Jina scores")
            order = sorted(range(len(scores)), key=lambda i: (-scores[i], i))
            row = {"status": "ok", "ranking": [{"passage_id": candidates[i]["passage_id"], "score": scores[i]} for i in order],
                   "window_sizes": [len(b) for b in blocks], "window_tokens": token_counts, "window_weights": weights,
                   "input_order": [c["passage_id"] for c in candidates], "truncated_passages": 0}
        except Exception as exc:  # noqa: BLE001 - record and fail, no substitute score
            row = {"status": "failed", "error": f"{type(exc).__name__}: {exc}", "ranking": []}
        torch.cuda.synchronize()
        atomic_json(target, {**row, "case_id": case["id"], "config_id": config_id, "config_hash": digest(config),
                             "candidate_pool_hash": pool["candidate_pool_hash"], "wall_seconds": time.perf_counter() - started,
                             "peak_vram_bytes": torch.cuda.max_memory_allocated(), "finished_at": now(), "cost_usd": None})
        print(case["id"], config_id, row["status"], flush=True)
        if row["status"] != "ok":
            raise RuntimeError(row["error"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    execute(args.root, args.checkpoint, args.reverse)
