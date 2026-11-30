"""Independent evidence evaluation; never infer legal correctness from word overlap.

Input dataset contains cases, exact evidence spans and alternative sufficient sets.
Runs contain case_id, snapshot_id, retrieved_evidence_ids, evidence_ids, citations
({evidence_id, quote}, optionally version_id/source_sha256, which must then match the
dataset evidence) and optionally the response's insufficiency statement. Expert correctness is deliberately a separate unavailable
outcome here. This runner can disprove structural sufficiency, not certify a legal
answer. Development fixtures and unadjudicated seeds cannot produce a primary score.
"""

import argparse
import json
from pathlib import Path

from prepare_legal_corpus import atomic_json, sha256


def score_case(case, run, evidence, snapshot_id):
    if run["snapshot_id"] != snapshot_id:
        raise ValueError("Run snapshot differs from dataset snapshot")
    retrieved = run["retrieved_evidence_ids"]
    packed = run["evidence_ids"]
    if len(set(retrieved)) != len(retrieved) or len(set(packed)) != len(packed):
        raise ValueError("Duplicate evidence identifiers inflate retrieval metrics")
    unknown = (set(retrieved) | set(packed)) - evidence.keys()
    alternatives = case["required_evidence_sets"]
    if any(not group or not set(group) <= evidence.keys() for group in alternatives):
        raise ValueError("Invalid sufficient evidence set in dataset")
    citations = run["citations"]
    invalid = []
    cited = set()
    for citation in citations:
        eid, quote = citation["evidence_id"], citation["quote"]
        # Identity binding (G1): a citation that names a version or source hash must name the dataset's own.
        other_identity = eid in evidence and any(
            field in citation and citation[field] != evidence[eid].get(field)
            for field in ("version_id", "source_sha256"))
        if (eid not in evidence or eid not in packed or not quote.strip() or quote not in evidence[eid]["quote"]
                or other_identity):
            invalid.append(eid)
        else:
            cited.add(eid)
    # Insufficiency detection (G2): read from the run; correct only for a case without any sufficient set.
    statement = run.get("insufficiency")
    declared = (isinstance(statement, str) and bool(statement.strip())) if "insufficiency" in run else None
    relevant = set().union(*(set(group) for group in alternatives))
    ranks = [i for i, eid in enumerate(retrieved, 1) if eid in relevant]
    sufficient = lambda selected: any(set(group) <= set(selected) for group in alternatives)
    return {
        "case_id": case["id"], "unknown_evidence_ids": sorted(unknown),
        # Non-answerable cases have no evidence target: null, never a zero that reads as a miss.
        "reciprocal_rank": (1 / min(ranks) if ranks else 0) if alternatives else None,
        "best_alternative_recall": max(
            (len(set(group) & set(retrieved)) / len(group) for group in alternatives), default=None),
        "complete_set_retrieved": sufficient(retrieved) if alternatives else None,
        "complete_set_packed": sufficient(packed) if alternatives else None,
        "complete_set_cited": sufficient(cited) if alternatives else None,
        "invalid_citations": invalid,
        "citation_text_validity": (len(citations) - len(invalid)) / len(citations) if citations else None,
        "structural_evidence_pass": (sufficient(cited) and not invalid and not unknown)
                                    if alternatives else None,
        "insufficiency_declared": declared,
        # Non-answerable case: declaring is the expected detection. Answerable case: a declaration is reported
        # by insufficiency_declared (possible hedge) and this field stays null (no structural target).
        "insufficiency_detected": declared if not alternatives else None,
        "claim_support": None, "legal_correctness": None, "primary_success": None,
        "expert_review_status": "Planned",
        "limitations": "Exact quote existence does not establish claim support or applicability",
    }


def evaluate(dataset, runs):
    cases = {c["id"]: c for c in dataset["cases"]}
    evidence = {e["id"]: e for e in dataset["evidence"]}
    if len(cases) != len(dataset["cases"]) or len(evidence) != len(dataset["evidence"]):
        raise ValueError("Duplicate dataset IDs")
    ids = [r["case_id"] for r in runs]
    if len(set(ids)) != len(ids):
        raise ValueError("Repeated runs require a separate repetition identifier and analysis")
    if set(ids) != cases.keys():
        raise ValueError("Run must cover exactly all dataset cases; no silent subset scoring")
    rows = [score_case(cases[r["case_id"]], r, evidence, dataset["snapshot_id"]) for r in runs]
    return {
        "schema_version": 1, "snapshot_id": dataset["snapshot_id"],
        "evaluation_kind": "structural_evidence_only", "case_count": len(rows),
        "legal_quality_status": "Planned", "primary_metric": None,
        "limitations": ["Not a legal benchmark result", "No expert adjudication supplied",
                        "No inference of correctness from lexical similarity",
                        "Citation offsets and original-source hashes require dataset preflight",
                        "Version/hash binding is checked only for citations that carry version_id or source_sha256"],
        "per_case": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--runs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.resolve() in (args.dataset.resolve(), args.runs.resolve()):
        parser.error("Output cannot overwrite dataset or runs")
    dataset = json.loads(args.dataset.read_text())
    runs = [json.loads(line) for line in args.runs.read_text().splitlines() if line.strip()]
    report = evaluate(dataset, runs)
    report["inputs"] = {"dataset_sha256": sha256(args.dataset), "runs_sha256": sha256(args.runs)}
    atomic_json(args.output, report)
    print(json.dumps({k: v for k, v in report.items() if k != "per_case"}, indent=2))
