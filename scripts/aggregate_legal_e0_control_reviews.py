"""Aggregate pinned separate E0 oracle/no-source responses; paired descriptions without invented independent groups."""

import argparse
import itertools
import json
import statistics
from pathlib import Path

from adjudicate_legal_e0_control_reviews import primary
from aggregate_legal_additional_reviews import OUTCOMES, summarize
from compile_legal_temporal_registry import pinned_files
from legal_adjudication_integrity import (
    validate_batch_identity_and_controls,
    validate_citation_semantics,
    validate_citations_against_response,
    validate_claim_coverage,
    validate_control_citations,
    validate_judgment_types,
    validate_strict_sensitivity,
    verify_adjudication_freeze,
)
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_e0_controls import ARMS
from run_legal_additional_generation import inspect_generation_row
from run_legal_e0_controls import load_jobs, validate_row


def aggregate(preparation, pin, catalog, catalog_pin, replay, output):
    if output.exists():
        raise FileExistsError("Preserve previous E0 aggregate")
    prepared, jobs = load_jobs(preparation, pin)
    pinned_files(catalog / "freeze.json", catalog_pin)
    parent_dataset = json.loads((catalog / "dataset.json").read_text())
    dataset = json.loads((preparation / 'source-catalog.json').read_text())
    if (dataset['parent_catalog_sha256'] != sha256(catalog / 'dataset.json')
            or any(dataset[k] != parent_dataset[k] for k in ('cases', 'evidence', 'sources',
                'reference_path', 'reference_sha256', 'inventory_snapshot', 'inventory_generation'))):
        raise ValueError('Control reference catalog differs from parent')
    cases = {c["id"]: c for c in dataset["cases"]}
    if len(cases) != len(dataset["cases"]) or set(cases) != {j["case_id"] for j in jobs}:
        raise ValueError("Review questions differ from frozen jobs")
    if (dataset["inventory_generation"], dataset["inventory_snapshot"]) != (parent_dataset["inventory_generation"], parent_dataset["inventory_snapshot"]):
        raise ValueError("Review inventory differs from frozen preparation")
    if sha256(Path(dataset["reference_path"])) != dataset["reference_sha256"]:
        raise ValueError("Reference changed")
    manifest_path = replay / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    if (manifest["preparation_freeze_sha256"] != pin
            or manifest["preparation_manifest_sha256"] != sha256(preparation / "manifest.json")
            or Path(manifest["preparation_root"]).resolve() != preparation.resolve()
            or manifest["configurations"] != list(ARMS) or manifest["options"] != prepared["options"]):
        raise ValueError("Replay preparation identity differs")
    expected = {(j["case_id"], j["config_id"], j["repetition"]): j for j in jobs}
    rows, controls, hashes, raw_hashes = {}, [], {}, {}
    freeze_hashes = {}
    for path in sorted(replay.glob("blind-review-batch-*/adjudication-v1.json")):
        freeze_hashes[str(path.parent.relative_to(replay))] = verify_adjudication_freeze(path)
        adjudicated = json.loads(path.read_text())
        hashes[str(path.relative_to(replay))] = sha256(path)
        for name, value in adjudicated["expected_inputs"].items():
            if sha256(path.parent / name) != value:
                raise ValueError("Adjudication input changed")
        if sha256(path.parent / "coordinator-decisions-v1.json") != adjudicated["decisions_sha256"]:
            raise ValueError("Coordinator decisions changed")
        validate_batch_identity_and_controls(adjudicated, path.parent, primary)
        validate_control_citations(adjudicated, path.parent, dataset, catalog)
        controls.extend(adjudicated["control_checks"])
        for row in adjudicated["observed_outputs"]:
            origin = row["provenance"]
            key = (origin["case_id"], origin["config_id"], origin["rep"])
            if key not in expected or key in rows:
                raise ValueError("Duplicate or unexpected E0 output")
            response_path = replay / "responses" / key[1] / f"{key[0]}-r{key[2]}.json"
            if Path(origin["path"]).resolve() != response_path.resolve() or sha256(response_path) != origin["sha256"]:
                raise ValueError("E0 response provenance changed")
            raw = json.loads(response_path.read_text())
            validate_row(raw, expected[key], digest(manifest), manifest["options"])
            envelope = json.loads(Path(expected[key]['bundle_path']).read_text())
            provided = {p['id']: p for p in envelope['passages']}
            catalog_passages = {p['id']: p for p in dataset['passages']}
            if (len(provided) != len(envelope['passages'])
                    or any(p != catalog_passages.get(pid) for pid, p in provided.items())):
                raise ValueError('Provided passages differ from frozen catalog')
            validate_judgment_types(row)
            validate_citations_against_response(row, raw.get('response'), provided)
            problems = inspect_generation_row(raw)[2]
            if (row["technical_complete"] is not (not problems) or row["technical_problems"] != problems
                    or row["overall_supported_correct"] is not primary(row)
                    or row["deployment_success"] is not (False if problems else row["overall_supported_correct"])):
                raise ValueError("Adjudicated outcome inconsistent with raw or components")
            case = cases[key[0]]
            if (origin["answerability"] != case["answerability"]
                    or row["required_claims_total"] != len(case["required_claims"])):
                raise ValueError("Reference labels or coverage denominator changed")
            validate_claim_coverage(row, len(case["required_claims"]))
            validate_citation_semantics(row)
            validate_strict_sensitivity(row)
            for field in OUTCOMES:
                if row[field] is not None and type(row[field]) is not bool:
                    raise ValueError("Outcome must be bool or unknown")
            rows[key] = row
            raw_hashes[str(response_path.relative_to(replay))] = sha256(response_path)
    if set(rows) != set(expected) or not controls or not all(c["pass"] for c in controls):
        raise ValueError("Incomplete factorial or missing/failed controls")
    metrics = {arm: {label: summarize([r for (cid, cfg, _), r in rows.items()
                                      if cfg == arm and cases[cid]["answerability"] == label])
                     for label in ("answerable", "insufficient", "ambiguous")} for arm in ARMS}
    means = []
    for cid, case in cases.items():
        item = {"case_id": cid, "answerability": case["answerability"]}
        for arm in ARMS:
            values = [rows[cid, arm, rep]["deployment_success"] for rep in range(3)]
            item[arm] = statistics.mean(values) if None not in values else None
        means.append(item)
    comparisons = {}
    for left, right in itertools.combinations(ARMS, 2):
        comparisons[right + "-minus-" + left] = {}
        for label in ("answerable", "insufficient"):
            selected = [r for r in means if r["answerability"] == label]
            unknown = any(r[c] is None for r in selected for c in (left, right))
            comparisons[right + "-minus-" + left][label] = {
                "questions": len(selected), "status": "not_computed" if unknown or not selected else "descriptive_only",
                "mean_paired_delta": None if unknown or not selected else statistics.mean(r[right]-r[left] for r in selected),
                "confidence_interval": None,
                "reason": "No independent sampling groups certified; no bootstrap or significance claim. Unknown judgments are not imputed."}
    atomic_json(output, {"status": "Verified", "scope": "Complete separate oracle/no-source E0 documentary response diagnostic",
        "outputs": len(rows), "distinct_questions": len(cases), "repetitions": 3,
        "controls_reused_excluded": len(controls), "controls_passed": sum(c["pass"] for c in controls),
        "preparation_freeze_sha256": pin, "catalog_freeze_sha256": catalog_pin,
        "dataset_sha256": sha256(preparation / "source-catalog.json"), "parent_dataset_sha256": sha256(catalog / "dataset.json"), "manifest_sha256": sha256(manifest_path),
        "adjudication_hashes": hashes, "adjudication_freeze_hashes": freeze_hashes, "response_hashes": raw_hashes, "integrity_code_sha256": sha256(Path(__file__).with_name("legal_adjudication_integrity.py")),
        "code_sha256": sha256(Path(__file__)),
        "metrics_by_answerability": metrics, "per_question_deployment_means": means,
        "descriptive_paired_comparisons": comparisons, "complete_project": False, "held_out_test": False,
        "human_review": False, "limitations": [
            "Known development cases with automated same-family reviews, not human certification.",
            "All failures retained; readable legal correctness and deployment completion are separate.",
            "Controls reused; repetitions are averaged within questions, not counted as independent cases.",
            "Documentary dates and structural links do not certify legal applicability.",
            "Configuration names hidden during review; context formats may reveal treatment.",
            "Some oracle contexts identify sources only by hashes and pages, without readable instrument/year mapping; complete reference spans do not guarantee an answer ceiling.",
            "No independent groups, confidence intervals or global superiority inferred.",
            "Oracle uses known reference evidence; no-source follows the same source-only instruction. Separate diagnostic, not deployable retrieval or a parametric knowledge benchmark."]})
    print(json.dumps({"outputs": len(rows), "sha256": sha256(output)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("preparation", "catalog", "replay", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("pin", "catalog-pin"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    aggregate(args.preparation, args.pin, args.catalog, args.catalog_pin, args.replay, args.output)
