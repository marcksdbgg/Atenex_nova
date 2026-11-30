"""Apply the conservative temporal treatment to frozen pilot packs of one split role.

Only the requested role (default ``tuning_validation``) is read from the reference.
The treatment receives the case-supplied dates and the edition labels of the
coverage manifest; it never sees answers or evidence labels. Coverage is then
recomputed with the E0 definition and checked against the frozen pilot result.
No pilot pack has relations, so relation resolution does not apply here.
"""

import argparse
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from evaluate_legal_e0_temporal_v2 import names_article_or_norm
from legal_experiment_core import digest
from legal_temporal_v2 import manifest_bindings, project_case_inputs
from prepare_legal_corpus import atomic_json, sha256
from run_legal_pilot_bm25 import coverage

from atenex_nova.legal_evidence.domain.temporal_resolution import (
    CONSERVATIVE,
    resolve_candidates,
    select_governing_event,
)


def summarize(rows, key):
    answerable = [r for r in rows if r["answerability"] == "answerable"]
    if not answerable:
        return {"questions": len(rows), "answerable": 0}
    return {"questions": len(rows), "answerable": len(answerable),
            "cei": statistics.mean(r[key]["cei"] for r in answerable),
            "complete_cases": sum(r[key]["cc"] for r in answerable)}


def evaluate(reference_path, split_path, packs_root, frozen_results_path, manifest_path, output,
             role="tuning_validation"):
    if output.exists():
        raise FileExistsError("Preserve prior pilot temporal evaluation")
    dataset = json.loads(reference_path.read_text())
    if (dataset["dataset_version"] != "pilot-development-" + digest(
            {k: v for k, v in dataset.items() if k != "dataset_version"})
            or dataset["held_out_test"] or dataset["dataset_role"] != "development"):
        raise ValueError("Expected immutable known development references")
    split = json.loads(split_path.read_text())
    if split["inputs"].get(str(reference_path)) != sha256(reference_path):
        raise ValueError("Split belongs to another reference dataset")
    chosen = sorted(cid for cid, value in split["assignments"].items() if value == role)
    cases = {c["id"]: c for c in dataset["cases"] if c["id"] in set(chosen)}
    case_inputs = {c["id"]: c for c in project_case_inputs({"cases": list(cases.values())})}
    units = {u["id"]: u for u in dataset["evidence_units"]}
    docs = {}
    for unit in units.values():
        for span in unit["spans"]:
            docs.setdefault(span["source_sha256"], set()).add(span["document_id"])
    if any(len(ids) != 1 for ids in docs.values()):
        raise ValueError("Ambiguous source document identity")
    frozen = json.loads(frozen_results_path.read_text())
    frozen_rows = {(r["case_id"], r["arm"]): r for r in frozen["rows"]}
    manifest = json.loads(manifest_path.read_text())
    packs_manifest = json.loads((packs_root / "manifest.json").read_text())
    rows = []
    for arm in packs_manifest["arms"]:
        for case_id in chosen:
            case = cases[case_id]
            pack_path = packs_root / arm / (case_id + ".json")
            row = json.loads(pack_path.read_text())
            bundle = row["bundle"]
            if (row["bundle_hash"] != digest(bundle) or row["query"]["id"] != case_id
                    or row["query"]["question"] != case["question"]
                    or sha256(pack_path) != frozen_rows[(case_id, arm)]["bundle_sha256"]):
                raise ValueError("Pilot pack differs from the frozen coverage evaluation")
            passages = bundle["passages"]
            selection = select_governing_event(fact_date=case_inputs[case_id]["fact_date"],
                                               facts=case_inputs[case_id]["facts"] or {})
            bindings = manifest_bindings(manifest, passages, lambda p: p["version"]["source_sha256"])
            resolution = resolve_candidates(
                [p["id"] for p in passages], bindings, selection,
                texts={p["id"]: p["text"] for p in passages}, policy=CONSERVATIVE)
            kept = set(resolution.kept_ids)

            def convert(p):
                source = p["version"]["source_sha256"]
                return {"document_id": next(iter(docs[source])), "source_sha256": source,
                        "extraction_sha256": p["extraction_id"], "version_id": source,
                        "start": p["start"], "end": p["end"]}

            baseline = coverage(case, [convert(p) for p in passages], units)
            treated = coverage(case, [convert(p) for p in passages if p["id"] in kept], units)
            if baseline != frozen_rows[(case_id, arm)]["packed"]:
                raise ValueError("Recomputed baseline coverage differs from the frozen result")
            rows.append({
                "case_id": case_id, "arm": arm, "answerability": case["answerability"],
                "names_article_or_norm": names_article_or_norm(case["question"]),
                "governing_event_status": selection.status,
                "packed_passages": len(passages), "passages_with_edition_label": len(bindings),
                "removed": len(resolution.filtered_ids),
                "flagged": sum(d.action == "flag" for d in resolution.decisions),
                "baseline": baseline, "temporal_v2": treated})
    metrics = {}
    for arm in packs_manifest["arms"]:
        arm_rows = [r for r in rows if r["arm"] == arm]
        metrics[arm] = {
            "governing_event_status": dict(Counter(r["governing_event_status"] for r in arm_rows)),
            "passages_removed": sum(r["removed"] for r in arm_rows),
            "passages_flagged": sum(r["flagged"] for r in arm_rows),
            "packs_changed": sum(r["baseline"] != r["temporal_v2"] or r["removed"] > 0 for r in arm_rows),
            **{name: {"baseline": summarize(subset, "baseline"),
                      "temporal_v2": summarize(subset, "temporal_v2")}
               for name, subset in (
                   ("all", arm_rows),
                   ("names_article_or_norm", [r for r in arm_rows if r["names_article_or_norm"]]),
                   ("no_article_or_norm", [r for r in arm_rows if not r["names_article_or_norm"]]))}}
    atomic_json(output, {
        "status": "Verified", "scope": "Posthoc interval coverage of frozen pilot packs; one split role",
        "role": role, "questions": len(chosen),
        "questions_with_case_dates": sorted(c for c in chosen if case_inputs[c]["fact_date"]
                                            or case_inputs[c]["facts"]),
        "inputs": {str(p): sha256(p) for p in (reference_path, split_path, frozen_results_path,
                                               manifest_path, packs_root / "manifest.json")},
        "code_sha256": sha256(Path(__file__)), "policy": CONSERVATIVE.id, "metrics": metrics,
        "rows": rows, "generation_executed": False, "other_roles_read": False,
        "article_rule": "Explicit article/norm reference with digits (regex in "
                        "evaluate_legal_e0_temporal_v2.ARTICLE_OR_NORM)",
        "limits": ["No question of this role supplies a fact date: the treatment cannot act",
                   "Pilot packs come from five single-edition documents and carry no relations",
                   "Edition labels are flags only; none is a validity bound"]})
    print(json.dumps({arm: {k: v for k, v in value.items() if k in (
        "governing_event_status", "passages_removed", "packs_changed")} for arm, value in metrics.items()}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("reference", "split", "packs-root", "frozen-results", "manifest", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--role", default="tuning_validation")
    args = parser.parse_args()
    evaluate(args.reference, args.split, args.packs_root, args.frozen_results, args.manifest,
             args.output, args.role)
