"""Question-only E0 BM25/dense/RRF rankings over the same frozen MULTI windows.

No reference labels, generation or evidence-quality evaluation enter this stage.
Embeddings use an exact local manifest, with resumable batches and no truncation.
"""

import argparse
import json
import math
import time
from pathlib import Path

from compile_legal_temporal_registry import pinned_files
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_e0_candidates import validate_queries
from run_legal_dev_experiment import now, request
from run_public_legal_bm25 import BM25

ARMS = ("E0-BM25", "E0-DENSE", "E0-HYBRID")


def normalized(vectors, count, dimension=768):
    if not isinstance(vectors, list) or len(vectors) != count:
        raise ValueError("Embedding count differs")
    result = []
    for vector in vectors:
        if (not isinstance(vector, list) or len(vector) != dimension
                or any(type(x) not in (int, float) or not math.isfinite(x) for x in vector)):
            raise ValueError("Invalid embedding dimension or value")
        norm = math.sqrt(sum(x * x for x in vector))
        if not math.isfinite(norm) or norm == 0:
            raise ValueError("Invalid embedding norm")
        result.append([x / norm for x in vector])
    return result


def orders(lexical, dense):
    if len(lexical) != len(dense) or not lexical:
        raise ValueError("Score dimensions differ")
    if any(not math.isfinite(x) for x in lexical + dense):
        raise ValueError("Non-finite ranking score")
    ranks = [sorted(range(len(s)), key=lambda i: (-s[i], i)) for s in (lexical, dense)]
    rrf = [0.0] * len(lexical)
    for rank in ranks:
        for position, i in enumerate(rank, 1):
            rrf[i] += 1 / (60 + position)
    return {ARMS[0]: (ranks[0], lexical), ARMS[1]: (ranks[1], dense),
            ARMS[2]: (sorted(range(len(rrf)), key=lambda i: (-rrf[i], i)), rrf)}


def verify_model(preflight):
    for name, expected in preflight["files"].items():
        if sha256(Path(name)) != expected:
            raise ValueError("Pinned embedding file changed")
    shown = request("/api/show", {"model": preflight["model"]})
    if shown != preflight["show"] or request("/api/version") != preflight["api_version"]:
        raise ValueError("Embedding runtime identity changed")


def cached_embed(path, texts, run_hash, preflight, ownership=None):
    identity = {"run_hash": run_hash, "input_sha256": digest(texts),
                "model_digest": preflight["model_digest"]}
    if path.exists():
        data = json.loads(path.read_text())
        if (any(data.get(k) != v for k, v in identity.items())
                or data.get("vectors_sha256") != digest(data.get("vectors"))
                or data.get("truncate") is not False):
            raise ValueError("Embedding cache identity or content changed")
        normalized(data["vectors"], len(texts))
        return data["vectors"]
    if ownership is not None:
        resident = request("/api/ps").get("models", [])
        if resident and not (ownership["acquired"] and all(
                m.get("digest") == preflight["model_digest"] for m in resident)):
            raise RuntimeError("Existing resident model: queue embedding without eviction")
        ownership["acquired"] = True
    started = time.perf_counter()
    result = request("/api/embed", {"model": preflight["model"], "input": texts,
                                    "truncate": False, "keep_alive": "5m"})
    vectors = result.get("embeddings")
    normalized(vectors, len(texts))
    loaded = request("/api/ps")
    if not any(m.get("digest") == preflight["model_digest"] for m in loaded["models"]):
        raise ValueError("Loaded embedding digest differs from exact manifest")
    atomic_json(path, {**identity, "vectors": vectors, "vectors_sha256": digest(vectors),
        "wall_seconds": time.perf_counter() - started, "finished_at": now(),
        "response_metadata": {k: v for k, v in result.items() if k != "embeddings"},
        "loaded_models": loaded, "truncate": False, "cost_usd": None})
    return vectors


def execute(rank_root, rank_pin, preflight_path, preflight_pin, output, max_batches=None):
    frozen = pinned_files(rank_root / "freeze-ranking-v1.json", rank_pin)['files']
    dataset_path = rank_root / "MULTI/dataset.json"
    if frozen.get('MULTI/dataset.json') != sha256(dataset_path):
        raise ValueError('Candidate dataset absent from pinned frozen membership')
    if sha256(preflight_path) != preflight_pin:
        raise ValueError("Embedding preflight changed")
    preflight = json.loads(preflight_path.read_text())
    dataset = json.loads(dataset_path.read_text())
    validate_queries(dataset["cases"])
    if dataset["dataset_version"] != "e0-candidates-" + digest({
            k: v for k, v in dataset.items() if k != "dataset_version"}):
        raise ValueError("Dataset identity changed")
    passages = dataset["passages"]
    if len({p["id"] for p in passages}) != len(passages) or not passages:
        raise ValueError("Duplicate or empty passage inventory")
    if max_batches is not None and (type(max_batches) is not int or max_batches < 1):
        raise ValueError("Invalid batch limit")
    verify_model(preflight)
    code_names = [Path(__file__).name, "prepare_legal_e0_candidates.py", "run_public_legal_bm25.py",
                  "compile_legal_temporal_registry.py", "legal_experiment_core.py",
                  "prepare_legal_corpus.py", "run_legal_dev_experiment.py"]
    manifest = {"status": "Implemented", "scope": "Question-only full MULTI retrieval diagnostic",
        "rank_root": str(rank_root.resolve()), "rank_freeze_sha256": rank_pin,
        "dataset_sha256": sha256(dataset_path), "preflight_path": str(preflight_path.resolve()),
        "preflight_sha256": preflight_pin, "embedding_model": preflight["model"],
        "embedding_digest": preflight["model_digest"], "dimension": 768,
        "document_prefix": "title: {document_id} | text: ",
        "query_prefix": "task: search result | query: ", "truncate": False,
        "batch_size": 8, "normalization": "float64 cosine", "rrf_k": 60,
        "bm25": {"k1": 1.5, "b": .75, "tokens": "sorted unique unicode lowercase words"},
        "ties": "original flat source/offset order", "limit": 100,
        "rrf_candidate_depth": "full corpus independently in each retriever",
        "arms": list(ARMS), "questions": len(dataset["cases"]), "passages": len(passages),
        "source_corpus": "MULTI frozen whole-file windows; no reviewed-anchor injection",
        "gold_read_by_ranker": False, "held_out": False,
        "code": {n: sha256(Path(__file__).parent / n) for n in code_names}}
    manifest_path = output / "manifest.json"
    if manifest_path.exists() and json.loads(manifest_path.read_text()) != manifest:
        raise ValueError("Run identity changed; use a new output directory")
    if not manifest_path.exists():
        atomic_json(manifest_path, manifest)
    run_hash = digest(manifest)
    atomic_json(output / "dataset.json", dataset)
    ownership = {"acquired": False}
    try:
        vectors = []
        for batch_index, start in enumerate(range(0, len(passages), 8)):
            if max_batches is not None and batch_index >= max_batches:
                print(json.dumps({"status": "partial", "completed_batches": batch_index}), flush=True)
                return
            batch = passages[start:start + 8]
            vectors.extend(cached_embed(output / "embeddings" / f"documents-{batch_index:03d}.json",
                [f"title: {p['document_id']} | text: {p['text']}" for p in batch], run_hash, preflight, ownership))
            print("documents", min(start + 8, len(passages)), len(passages), flush=True)
        matrix = normalized(vectors, len(passages))
        index = BM25([p["text"] for p in passages])
        for query in dataset["cases"]:
            started = time.perf_counter()
            vec = cached_embed(output / "embeddings" / (query["id"] + ".json"),
                ["task: search result | query: " + query["question"]], run_hash, preflight, ownership)
            q = normalized(vec, 1)[0]
            dense = [sum(x * y for x, y in zip(doc, q, strict=True)) for doc in matrix]
            lexical = index.scores(query["question"])
            for arm, (order, scores) in orders(lexical, dense).items():
                prediction = {"run_hash": run_hash, "case_id": query["id"], "config_id": arm,
                    "ranking": [{"passage_id": passages[i]["id"], "score": scores[i],
                        "bm25": lexical[i], "dense": dense[i]} for i in order[:100]]}
                path = output / "rankings" / arm / (query["id"] + ".json")
                if path.exists():
                    old = json.loads(path.read_text())
                    if any(old[k] != v for k, v in prediction.items()):
                        raise ValueError("Existing ranking differs from recomputation")
                else:
                    atomic_json(path, {**prediction, "wall_seconds_shared_three_arms": time.perf_counter() - started,
                        "cache_state": "documents available; query possibly resumed", "finished_at": now()})
            print("query", query["id"], flush=True)
        verify_model(preflight)
        files = [manifest_path, output / "dataset.json", *sorted((output / "embeddings").glob('*.json')),
                 *sorted((output / "rankings").glob('*/*.json'))]
        atomic_json(output / "completion.json", {"status": "Verified", "run_hash": run_hash,
            "rankings": len(dataset["cases"]) * len(ARMS), "references_read": False,
            "generation_executed": False, "quality_evaluated": False,
            "files": {str(p.relative_to(output)): sha256(p) for p in files}})
    finally:
        # Unload only the exact model owned by this run; other models/services stay live.
        if ownership["acquired"]:
            resident = request("/api/ps").get("models", [])
            if resident and all(m.get("digest") == preflight["model_digest"] for m in resident):
                request("/api/embed", {"model": preflight["model"], "input": "", "keep_alive": 0})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("rank-root", "preflight", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("rank-pin", "preflight-pin"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--max-batches", type=int)
    args = parser.parse_args()
    execute(args.rank_root, args.rank_pin, args.preflight, args.preflight_pin, args.output, args.max_batches)
