"""Fixed lexical retrieval diagnostic on the unmodified Legal RAG Bench release.

Uses only question and corpus text to rank. Published answer/reference fields are
accessed after ranking for retrieval evaluation. This is not end-to-end replication.
"""

import argparse
import json
import math
import re
import subprocess
import time
from collections import Counter, defaultdict
from pathlib import Path

from prepare_legal_corpus import atomic_json, sha256

REVISION = "db0b31dc6d195ce9916897e1ac5e4e6209736c8a"


class BM25:
    def __init__(self, texts):
        self.postings = defaultdict(list)
        self.lengths = []
        for index, text in enumerate(texts):
            counts = Counter(re.findall(r"\w+", text.lower()))
            self.lengths.append(sum(counts.values()))
            for term, frequency in counts.items():
                self.postings[term].append((index, frequency))
        self.n = len(self.lengths)
        self.average_length = sum(self.lengths) / max(1, self.n)

    def scores(self, query):
        result = [0.0] * self.n
        for term in sorted(set(re.findall(r"\w+", query.lower()))):
            posting = self.postings.get(term, [])
            idf = math.log(1 + (self.n - len(posting) + .5) / (len(posting) + .5))
            for index, frequency in posting:
                denominator = frequency + 1.5 * (.25 + .75 * self.lengths[index] / (self.average_length or 1))
                result[index] += idf * frequency * 2.5 / denominator
        return result


def execute(dataset, output, upstream):
    if output.exists():
        raise FileExistsError("Use a new run directory; preserve prior results")
    metadata = json.loads((dataset / "metadata.json").read_text())
    if metadata["sha"] != REVISION:
        raise ValueError("Unexpected dataset release")
    corpus = [json.loads(line) for line in (dataset / "corpus.jsonl").read_text().splitlines()]
    queries = [json.loads(line) for line in (dataset / "qa.jsonl").read_text().splitlines()]
    ids = [row["id"] for row in corpus]
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate corpus IDs")
    commit = subprocess.run(["git", "-C", str(upstream), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
    config = {"dataset": "isaacus/legal-rag-bench", "revision": REVISION, "split": "test", "run_type": "retrieval_only_diagnostic",
              "upstream_evaluation_commit": commit, "ranker": "BM25", "k1": 1.5, "b": .75,
              "tokens": "Unicode word regex, lowercase; no stemming or stopwords", "indexed_field": "text",
              "footnotes": "not concatenated, matching upstream corpus text field", "cutoffs": [1, 5, 10, 20, 100],
              "ties": "original corpus order", "hyperparameter_tuning_on_test": False, "corpus_count": len(corpus),
              "query_count": len(queries), "code_sha256": sha256(Path(__file__)),
              "input_sha256": {name: sha256(dataset / name) for name in ("corpus.jsonl", "qa.jsonl", "README.md")},
              "generation_or_judge": None, "upstream_end_to_end_replicated": False}
    atomic_json(output / "manifest.json", config)
    started = time.perf_counter()
    index = BM25([row["text"] for row in corpus])
    index_seconds = time.perf_counter() - started
    rows = []
    for row in queries:
        started = time.perf_counter()
        scores = index.scores(row["question"])
        ordered = sorted(range(len(ids)), key=lambda i: (-scores[i], i))
        ranking = [{"id": ids[i], "score": scores[i]} for i in ordered[:100]]
        # Reference is read only after prediction; no answer text reaches retrieval.
        target = row["relevant_passage_id"]
        if target not in ids:
            raise ValueError("Reference passage absent from fixed corpus")
        position = next(i + 1 for i, j in enumerate(ordered) if ids[j] == target)
        rows.append({"question_id": row["id"], "ranking": ranking, "relevant_passage_id": target,
                     "reference_rank": position, "reciprocal_rank": 1 / position,
                     "hit": {str(k): position <= k for k in config["cutoffs"]},
                     "wall_seconds": time.perf_counter() - started})
    atomic_json(output / "results.json", rows)
    metrics = {"status": "Verified", "scope": "retrieval diagnostic only", "query_count": len(rows),
               "corpus_count": len(corpus), "mrr": sum(r["reciprocal_rank"] for r in rows) / len(rows),
               "hit_at": {str(k): sum(r["hit"][str(k)] for r in rows) / len(rows) for k in config["cutoffs"]},
               "index_seconds": index_seconds, "retrieval_seconds": sum(r["wall_seconds"] for r in rows),
               "legal_correctness": None, "grounded_answer_rate": None, "cost_usd": None,
               "limitations": ["Public test may occur in model training; this lexical baseline has no learned weights.",
                               "Single lexical baseline; no superiority claim or full upstream generator/judge replication."]}
    atomic_json(output / "metrics.json", metrics)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("dataset", "output", "upstream"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    execute(args.dataset, args.output, args.upstream)
