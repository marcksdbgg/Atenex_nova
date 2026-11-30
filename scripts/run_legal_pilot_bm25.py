"""Full-source BM25 diagnostic for normalized, known pilot development cases."""

import argparse
import hashlib
import json
import statistics
import subprocess
import time
from pathlib import Path

from build_legal_dev_experiment import QWEN_REV
from legal_experiment_core import covered, digest
from prepare_legal_corpus import atomic_json, sha256
from run_public_legal_bm25 import BM25


def coverage(case, selected, units):
    if case["answerability"] != "answerable":
        return {"cei": None, "cc": None}
    alternatives = case["alternative_complete_evidence_sets"]
    if not alternatives or any(not group for group in alternatives):
        raise ValueError("Answerable case lacks complete evidence alternatives")
    scores = []
    for group in alternatives:
        matches = []
        for uid in group:
            spans = units[uid]["spans"]
            if not spans:
                raise ValueError("Empty evidence unit")
            # Every span in one unit is required; it is not a choice of alternatives.
            matches.append(all(covered({**span, "version_id": span["source_sha256"]}, selected) for span in spans))
        scores.append(sum(matches) / len(matches))
    return {"cei": max(scores), "cc": int(max(scores) == 1)}


def render(passages):
    return "\n\n".join(f"[{p['id']}] {p['document_id']} páginas {p['page_start']}-{p['page_end']}\n{p['text']}"
                       for p in passages)


def execute(dataset_path, output, budget=3000):
    from transformers import AutoTokenizer

    if output.exists():
        raise FileExistsError("Use a new run; preserve previous evidence")
    dataset = json.loads(dataset_path.read_text())
    if dataset["dataset_role"] != "development" or dataset["held_out_test"]:
        raise ValueError("This runner is for known development material only")
    expected_version = "pilot-development-" + digest({k: v for k, v in dataset.items() if k != "dataset_version"})
    if dataset["dataset_version"] != expected_version:
        raise ValueError("Dataset identity changed")
    tokenizer = AutoTokenizer.from_pretrained("Qwen/Qwen3-Reranker-0.6B", revision=QWEN_REV, local_files_only=True)
    passages = []
    doc_ids = {}
    for unit in dataset["evidence_units"]:
        for span in unit["spans"]:
            doc_ids.setdefault(span["source_sha256"], set()).add(span["document_id"])
    for source in dataset["sources"]:
        if sha256(Path(source["source_path"])) != source["source_sha256"]:
            raise ValueError("Original source changed")
        raw = subprocess.run(["pdftotext", "-raw", source["source_path"], "-"], check=True,
                             capture_output=True, timeout=60).stdout
        if hashlib.sha256(raw).hexdigest() != source["extraction_sha256"]:
            raise ValueError("Original extraction changed")
        text = raw.decode("utf-8")
        if len(doc_ids[source["source_sha256"]]) != 1:
            raise ValueError("Source document identifier is ambiguous")
        doc_id = next(iter(doc_ids[source["source_sha256"]]))
        for start in range(0, len(text), 1000):
            end = min(start + 1200, len(text))
            if not text[start:end].strip():
                continue
            p = {"document_id": doc_id, "source_sha256": source["source_sha256"],
                "extraction_sha256": source["extraction_sha256"], "version_id": source["source_sha256"],
                "start": start, "end": end, "text": text[start:end],
                "page_start": text[:start].count("\f") + 1, "page_end": text[:end-1].count("\f") + 1}
            p["id"] = "p-" + digest(p)[:20]
            passages.append(p)
    units = {u["id"]: u for u in dataset["evidence_units"]}
    for case in dataset["cases"]:
        if case["answerability"] == "answerable" and coverage(case, passages, units)["cc"] != 1:
            raise ValueError("Full source corpus does not cover adjudicated evidence")
    manifest = {"dataset_version": dataset["dataset_version"], "dataset_sha256": sha256(dataset_path),
        "split": "development", "sources": dataset["sources"], "ranker": "BM25", "k1": 1.5, "b": .75,
        "tokenization": "Unicode word regex, lowercase, unique query terms; no stemming or stopwords",
        "segmentation": {"characters": 1200, "overlap": 200, "selection": "entire original source files"},
        "candidate_limit": 100, "packing": "greedy rank order over top100; whole passages only",
        "token_budget": budget, "tokenizer": "Qwen/Qwen3-Reranker-0.6B", "revision": QWEN_REV,
        "ties": "original source and offset order", "query_fields": ["question"],
        "code": {name: sha256(Path(__file__).parent / name) for name in
                 [Path(__file__).name, "run_public_legal_bm25.py", "legal_experiment_core.py",
                  "build_legal_dev_experiment.py", "prepare_legal_corpus.py", "audit_research_corpus.py", "reconcile_legal_catalog.py"]},
        "generation": None, "semantic_quality": None}
    atomic_json(output / "manifest.json", manifest)
    atomic_json(output / "passages.json", passages)
    started = time.perf_counter()
    index = BM25([p["text"] for p in passages])
    index_seconds = time.perf_counter() - started
    rows = []
    for case in dataset["cases"]:
        started = time.perf_counter()
        scores = index.scores(case["question"])
        ranking = sorted(range(len(passages)), key=lambda i: (-scores[i], i))[:100]
        retrieval_seconds = time.perf_counter() - started
        selected = []
        started = time.perf_counter()
        for i in ranking:
            proposed = selected + [passages[i]]
            if len(tokenizer.encode(render(proposed), add_special_tokens=False)) <= budget:
                selected = proposed
        packing_seconds = time.perf_counter() - started
        row = {"case_id": case["id"], "answerability": case["answerability"],
            "ranking": [{"passage_id": passages[i]["id"], "score": scores[i]} for i in ranking],
            "packed_ids": [p["id"] for p in selected],
            "packed_tokens": len(tokenizer.encode(render(selected), add_special_tokens=False)),
            "before_packing": coverage(case, [passages[i] for i in ranking], units),
            "after_packing": coverage(case, selected, units),
            "retrieval_seconds": retrieval_seconds, "packing_seconds": packing_seconds}
        atomic_json(output / "cases" / f"{case['id']}.json", row)
        rows.append(row)
    answerable = [r for r in rows if r["answerability"] == "answerable"]
    metrics = {"status": "Verified", "scope": "Known pilot development; BM25 evidence coverage only",
        "cases": len(rows), "answerable_cases": len(answerable), "excluded_nonanswerable_cases": len(rows)-len(answerable),
        "source_count": len(dataset["sources"]), "passage_count": len(passages),
        "means": {stage: {m: statistics.mean(r[stage][m] for r in answerable) for m in ("cei", "cc")}
                  for stage in ("before_packing", "after_packing")},
        "complete_evidence_counts": {stage: sum(r[stage]["cc"] for r in answerable) for stage in ("before_packing", "after_packing")},
        "index_seconds": index_seconds, "retrieval_seconds": sum(r["retrieval_seconds"] for r in rows),
        "packing_seconds": sum(r["packing_seconds"] for r in rows), "legal_correctness": None,
        "limitations": ["Sources were selected during known pilot authoring, not a held-out corpus.",
            "All source text is indexed, including pages without full fidelity review; only reference spans are adjudicated.",
            "CEI weights complete annotated units equally; long conjunctive units can be difficult to cover.",
            "No inference of correctness, quality of abstention, or general superiority.",
            "Different segmentation and corpus scope from dev28; their scores are not a controlled paired comparison."]}
    atomic_json(output / "metrics.json", metrics)
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--budget", type=int, default=3000)
    args = parser.parse_args()
    if args.budget < 1:
        parser.error("budget must be positive")
    execute(args.dataset, args.output, args.budget)
