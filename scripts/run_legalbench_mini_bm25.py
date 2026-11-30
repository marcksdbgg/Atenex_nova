"""LegalBench-RAG lexical diagnostic using the pinned authors' scorer.

The acquired mirror is internally validated; upstream archive equivalence remains
unverified because its download link was temporarily disabled. No gold rewording.
"""

import argparse
import json
import random
import subprocess
import sys
import time
from pathlib import Path

from prepare_legal_corpus import atomic_json, sha256
from run_public_legal_bm25 import BM25


def execute(dataset, upstream, output, full=False):
    if output.exists():
        raise FileExistsError("Preserve existing run")
    validation_path = dataset.parent / "legalbenchrag-mirror-validation.json"
    validation = json.loads(validation_path.read_text())
    if validation["anchor_errors"] or validation["revision"] != "2b9c248bc8179ef0908fd6ba01d50b156facd48b":
        raise ValueError("Unexpected or invalid mirror")
    for item in validation["files"]:
        if sha256(dataset / item["path"]) != item["sha256"]:
            raise ValueError("Changed mirror file")
    sys.path.insert(0, str(upstream))
    from legalbenchrag.benchmark_types import QAGroundTruth, RetrievedSnippet
    from legalbenchrag.run_benchmark import QAResult

    subsets = ["privacy_qa", "contractnli", "maud", "cuad"]
    tests, paths = [], set()
    for name in subsets:
        queries = json.loads((dataset / "benchmarks" / f"{name}.json").read_text())["tests"]
        if not full and len(queries) > 194:
            # Same per-path random seed and stable order as authors' benchmark.py.
            queries = sorted(queries, key=lambda q: random.Random(q["snippets"][0]["file_path"]).random())[:194]
        for q in queries:
            tests.append({**q, "tags": [name]})
            paths.update(s["file_path"] for s in q["snippets"])
    aliases = validation["unique_nfc_path_aliases"]
    if full:
        # Include every corpus document, even if it is never referenced by a query.
        # The alias maps canonical benchmark identity to the mirror's filesystem.
        reverse_aliases = {value: key for key, value in aliases.items()}
        paths = {reverse_aliases.get(p.relative_to(dataset / "corpus").as_posix(),
                                     p.relative_to(dataset / "corpus").as_posix())
                 for p in (dataset / "corpus").rglob("*.txt")}
    documents = {name: (dataset / "corpus" / aliases.get(name, name)).read_text(encoding="utf-8") for name in sorted(paths)}
    chunks = []
    for name, text in documents.items():
        for start in range(0, len(text), 1024):
            end = min(start + 1024, len(text))
            chunks.append({"file_path": name, "span": [start, end], "text": text[start:end]})
    commit = subprocess.run(["git", "-C", str(upstream), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
    config = {"suite": "LegalBench-RAG-full" if full else "LegalBench-RAG-mini", "run_type": "lexical diagnostic on public mirror",
              "mirror_revision": validation["revision"], "upstream_archive_equivalence_verified": False,
              "upstream_code_commit": commit, "scorer_sha256": sha256(upstream / "legalbenchrag/run_benchmark.py"),
              "selection": "all queries and all corpus documents" if full else "authors' MAX_TESTS_PER_BENCHMARK=194, SORT_BY_DOCUMENT=True", "subset_weights": .25,
              "document_count": len(documents), "query_count": len(tests), "chunk_count": len(chunks),
              "chunk_characters": 1024, "overlap": 0, "top_k": 5, "bm25": {"k1": 1.5, "b": .75},
              "ties": "sorted file path then character start", "tuning_on_test": False,
              "nfc_path_aliases": aliases, "validation_sha256": sha256(validation_path),
              "code_sha256": {p: sha256(Path(__file__).parent / p) for p in (Path(__file__).name, "run_public_legal_bm25.py")}}
    atomic_json(output / "manifest.json", config)
    atomic_json(output / "selected-queries.json", [{"query": q["query"], "tags": q["tags"]} for q in tests])
    started = time.perf_counter()
    index = BM25([c["text"] for c in chunks])
    index_seconds = time.perf_counter() - started
    rows = []
    for qi, query in enumerate(tests):
        started = time.perf_counter()
        scores = index.scores(query["query"])
        order = sorted(range(len(chunks)), key=lambda i: (-scores[i], i))[:5]
        retrieved = [RetrievedSnippet(file_path=chunks[i]["file_path"], span=tuple(chunks[i]["span"]), score=scores[i]) for i in order]
        result = QAResult(qa_gt=QAGroundTruth.model_validate(query), retrieved_snippets=retrieved)
        rows.append({"query_index": qi, "subset": query["tags"][0], "precision": result.precision, "recall": result.recall,
                     "retrieved": [{"file_path": chunks[i]["file_path"], "span": chunks[i]["span"], "score": scores[i]} for i in order],
                     "wall_seconds": time.perf_counter() - started})
        if (qi + 1) % 500 == 0:
            print(f"retrieved {qi + 1}/{len(tests)}", flush=True)
    per_subset = {name: {metric: sum(r[metric] for r in rows if r["subset"] == name) /
                        sum(r["subset"] == name for r in rows) for metric in ("precision", "recall")} for name in subsets}
    metrics = {"status": "Verified", "scope": config["run_type"], "per_subset": per_subset,
               "macro": {metric: sum(s[metric] for s in per_subset.values()) / 4 for metric in ("precision", "recall")},
               "query_count": len(rows), "document_count": len(documents), "index_seconds": index_seconds,
               "retrieval_seconds": sum(r["wall_seconds"] for r in rows), "legal_correctness": None,
               "limitations": ["Authors' scorer used unchanged; this is our BM25 configuration, not a reproduction of their embedding systems.",
                               "Fixed character chunking is our baseline, not an upstream embedding configuration." if full else "Mini selection reduces corpus to referenced documents; cannot infer full-corpus performance.",
                               "Mirror hashes and all spans verified, but unavailable upstream archive prevents byte-equivalence confirmation."]}
    atomic_json(output / "results.json", rows)
    atomic_json(output / "metrics.json", metrics)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("dataset", "upstream", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    execute(args.dataset, args.upstream, args.output, full=args.full)
