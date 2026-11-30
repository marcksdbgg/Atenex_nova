"""Pure contracts for local legal experiments; no lexical correctness judge."""

import hashlib
import json
import math
import random


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def covered(unit, passages):
    """Require full interval coverage from the exact source AND extraction/version."""
    identity = ("document_id", "source_sha256", "extraction_sha256", "version_id")
    intervals = sorted((p["start"], p["end"]) for p in passages
                       if all(p.get(k) == unit.get(k) and unit.get(k) is not None
                              for k in identity))
    cursor = unit["start"]
    for start, end in intervals:
        if start > cursor:
            break
        cursor = max(cursor, end)
        if cursor >= unit["end"]:
            return True
    return False


def evidence_metrics(case, passages, evidence):
    alternatives = case["required_evidence_sets"]
    if case["answerability"] != "answerable":
        if alternatives:
            raise ValueError("Non-answerable cases cannot have sufficient evidence sets")
        return {"cei": None, "cc": None}
    if not alternatives or any(not s or len(s) != len(set(s)) for s in alternatives):
        raise ValueError("Answerable cases require nonempty, duplicate-free alternatives")
    scores = []
    for group in alternatives:
        units = [evidence[eid] for eid in group]
        weights = [u.get("weight", 1) for u in units]
        if any(not math.isfinite(w) or w <= 0 for w in weights):
            raise ValueError("Evidence weights must be finite and positive")
        scores.append(sum(w * covered(u, passages) for u, w in zip(units, weights)) / sum(weights))
    return {"cei": max(scores), "cc": int(any(s == 1 for s in scores))}


def make_bundle(dataset, case, passages, config, budget, tokenizer_id):
    ids = [p["id"] for p in passages]
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate passages in bundle")
    bundle = {"schema_version": 1, "query_id": case["id"], "question": case["question"],
              "snapshot_id": dataset["snapshot_id"], "dataset_version": dataset["dataset_version"],
              "generation_id": dataset["generation_id"], "fact_date": case.get("fact_date"),
              "retrieval_config": config, "passages": passages, "evidence_budget": budget,
              "canonical_tokenizer": tokenizer_id, "issues": [], "relations": [],
              "track": "closed_documentary_snapshot", "applicability": "unknown"}
    return {**bundle, "bundle_hash": digest(bundle)}


def validate_bundle(bundle, dataset):
    if bundle["snapshot_id"] != dataset["snapshot_id"] or bundle["generation_id"] != dataset["generation_id"]:
        raise ValueError("Mixed snapshot or generation")
    if bundle["bundle_hash"] != digest({k: v for k, v in bundle.items() if k != "bundle_hash"}):
        raise ValueError("Bundle content hash mismatch")
    known = {p["id"]: p for p in dataset["passages"]}
    for passage in bundle["passages"]:
        if passage != known.get(passage["id"]):
            raise ValueError("Passage not identical to frozen dataset")


def citation_metrics(citations, passages):
    known = {p["id"]: p for p in passages}
    validity = []
    for citation in citations:
        p = known.get(citation.get("passage_id"))
        quote = citation.get("quote")
        validity.append(bool(p and isinstance(quote, str) and quote.strip() and quote in p["text"]))
    return {"citation_count": len(citations), "valid_anchor_count": sum(validity),
            "anchor_precision": sum(validity) / len(validity) if validity else None,
            "claim_support_precision": None, "material_claim_coverage": None,
            "strict_applicability_correct_rate": None,
            "invalid_citation_indices": [i for i, ok in enumerate(validity) if not ok]}


def paired_group_bootstrap(rows, a, b, metric, repetitions=2000, seed=418):
    """Paired differences; cases within one normative group never resampled alone."""
    groups = {}
    for row in rows:
        if row[a][metric] is None or row[b][metric] is None:
            continue
        groups.setdefault(row["group_id"], []).append(row[b][metric] - row[a][metric])
    if not groups:
        return {"difference": None, "ci95": None, "groups": 0, "cases": 0}
    keys = sorted(groups)
    rng = random.Random(seed)
    samples = []
    for _ in range(repetitions):
        vals = [v for key in rng.choices(keys, k=len(keys)) for v in groups[key]]
        samples.append(sum(vals) / len(vals))
    samples.sort()
    values = [v for key in keys for v in groups[key]]
    return {"difference": sum(values) / len(values),
            "ci95": [samples[int(.025 * repetitions)], samples[int(.975 * repetitions)]],
            "groups": len(keys), "cases": len(values), "bootstrap_repetitions": repetitions,
            "seed": seed, "confirmatory": False}


def cost_per_correct(total_cost, correct_count):
    return total_cost / correct_count if total_cost is not None and correct_count else None
