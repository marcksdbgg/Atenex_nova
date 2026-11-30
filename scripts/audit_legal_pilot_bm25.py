"""Independently recompute pilot rankings and interval coverage from saved artifacts."""

import argparse
import collections
import hashlib
import json
import math
import re
import statistics
import subprocess
from pathlib import Path

from prepare_legal_corpus import atomic_json, sha256


def span_covered(span, passages):
    remaining = [(span["start"], span["end"])]
    for p in passages:
        if any(p[k] != span[k] for k in ("source_sha256", "extraction_sha256", "document_id")):
            continue
        new = []
        for start, end in remaining:
            if p["end"] <= start or p["start"] >= end:
                new.append((start, end))
            else:
                if start < p["start"]:
                    new.append((start, p["start"]))
                if p["end"] < end:
                    new.append((p["end"], end))
        remaining = new
    return not remaining


def audit(dataset_path, run):
    dataset = json.loads(dataset_path.read_text())
    manifest = json.loads((run / "manifest.json").read_text())
    assert sha256(dataset_path) == manifest["dataset_sha256"]
    passages = json.loads((run / "passages.json").read_text())
    lookup = {p["id"]: p for p in passages}
    assert len(lookup) == len(passages)
    source_text = {}
    for source in dataset["sources"]:
        assert sha256(Path(source["source_path"])) == source["source_sha256"]
        raw = subprocess.run(["pdftotext", "-raw", source["source_path"], "-"],
                             capture_output=True, check=True, timeout=60).stdout
        assert hashlib.sha256(raw).hexdigest() == source["extraction_sha256"]
        source_text[source["source_sha256"]] = raw.decode()
    for p in passages:
        assert p["text"] == source_text[p["source_sha256"]][p["start"]:p["end"]]
        assert p["version_id"] == p["source_sha256"]
    counts = [collections.Counter(re.findall(r"\w+", p["text"].lower())) for p in passages]
    lengths = [sum(c.values()) for c in counts]
    average = statistics.mean(lengths)
    dfs = collections.Counter(term for c in counts for term in c)
    units = {u["id"]: u for u in dataset["evidence_units"]}
    observed = {stage: [] for stage in ("before_packing", "after_packing")}
    identities = []
    for case in dataset["cases"]:
        path = run / "cases" / (case["id"] + ".json")
        row = json.loads(path.read_text())
        identities.append(sha256(path))
        terms = sorted(set(re.findall(r"\w+", case["question"].lower())))
        scores = [sum(math.log(1 + (len(passages) - dfs[t] + .5) / (dfs[t] + .5))
                      * c[t] * 2.5 / (c[t] + 1.5 * (.25 + .75 * length / average))
                      for t in terms if c[t]) for c, length in zip(counts, lengths)]
        ranking = sorted(range(len(passages)), key=lambda i: (-scores[i], i))[:100]
        assert [lookup[r["passage_id"]] for r in row["ranking"]] == [passages[i] for i in ranking]
        assert all(abs(scores[i] - r["score"]) < 1e-10 for i, r in zip(ranking, row["ranking"]))
        ranked_ids = [r["passage_id"] for r in row["ranking"]]
        assert len(row["packed_ids"]) == len(set(row["packed_ids"]))
        assert row["packed_ids"] == [pid for pid in ranked_ids if pid in row["packed_ids"]]
        assert row["packed_tokens"] <= manifest["token_budget"]
        for stage, ids in (("before_packing", ranked_ids), ("after_packing", row["packed_ids"])):
            if case["answerability"] != "answerable":
                assert row[stage] == {"cei": None, "cc": None}
                continue
            selected = [lookup[pid] for pid in ids]
            fractions = [sum(all(span_covered(s, selected) for s in units[uid]["spans"])
                             for uid in group) / len(group)
                         for group in case["alternative_complete_evidence_sets"]]
            result = {"cei": max(fractions), "cc": int(1 in fractions)}
            assert result == row[stage]
            observed[stage].append(result)
    metrics = json.loads((run / "metrics.json").read_text())
    assert len(list((run / "cases").glob("*.json"))) == len(dataset["cases"]) == metrics["cases"]
    for stage, rows in observed.items():
        assert len(rows) == metrics["answerable_cases"]
        assert sum(r["cc"] for r in rows) == metrics["complete_evidence_counts"][stage]
        for key in ("cei", "cc"):
            assert statistics.mean(r[key] for r in rows) == metrics["means"][stage][key]
    output = {"status": "Verified", "cases": len(dataset["cases"]), "passages": len(passages),
              "dataset_sha256": sha256(dataset_path), "manifest_sha256": sha256(run / "manifest.json"),
              "metrics_sha256": sha256(run / "metrics.json"), "code_sha256": sha256(Path(__file__)),
              "case_file_hashes": identities,
              "checks": ["Original hashes and fresh raw extraction", "All passage text slices",
                         "Independent BM25 scores and top100 order", "Packed subset and rank order",
                         "Independent subtractive interval coverage including conjunctive units",
                         "All per-case and aggregate coverage values"],
              "not_rechecked": ["Tokenizer count and greedy packing choices; only stored budget bound checked"],
              "semantic_correctness": None}
    target = run / "independent-audit-v1.json"
    if target.exists():
        raise FileExistsError(target)
    atomic_json(target, output)
    print(json.dumps({k: v for k, v in output.items() if k != "case_file_hashes"}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    audit(args.dataset, args.run)
