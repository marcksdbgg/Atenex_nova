"""Aggregate the pinned C physical response factorial; shared responses remain paired by question."""

import argparse
import itertools
import json
import statistics
from pathlib import Path

from adjudicate_legal_controller_reviews import primary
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
from legal_controller_review_context import validate_for_review
from legal_e0_baseline_review_context import (
    bind_reviewed_response,
    provided_passages,
    review_packet,
)
from legal_experiment_core import digest
from prepare_legal_controller_responses import DEPTHS
from prepare_legal_corpus import atomic_json, sha256
from run_legal_controller_responses import load_jobs


def aggregate(preparation, pin, catalog, catalog_pin, replay, output):
    if output.exists():
        raise FileExistsError("Preserve previous C aggregate")
    design, jobs = load_jobs(preparation, pin)
    prepared = json.loads((preparation / 'manifest.json').read_text())
    arms = [f'BGE-DEPTH{depth}' for depth in DEPTHS]
    pinned_files(catalog / "freeze.json", catalog_pin)
    dataset = json.loads((catalog / "dataset.json").read_text())
    cases = {c["id"]: c for c in dataset["cases"]}
    if len(cases) != len(dataset["cases"]) or not {j["case_id"] for j in jobs} <= set(cases):
        raise ValueError("Review questions differ from frozen jobs")
    cases = {cid: case for cid, case in cases.items() if cid in {j["case_id"] for j in jobs}}
    if (dataset["generation_id"], dataset["evidence_snapshot_id"]) != (prepared["generation_id"], prepared["snapshot_id"]):
        raise ValueError("Review inventory differs from frozen preparation")
    if (sha256(Path(dataset['reference_path'])) != dataset['reference_sha256']
            or design['inputs'].get(str(Path(dataset['reference_path']).resolve())) != dataset['reference_sha256']):
        raise ValueError("Reference changed")
    manifest_path = replay / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    if (manifest["preparation_pin"] != pin
            or manifest["preparation_manifest_sha256"] != sha256(preparation / "manifest.json")
            or Path(manifest["preparation_root"]).resolve() != preparation.resolve()
            or manifest['generator'] != design['generator'] or manifest['generator_digest'] != design['generator_digest']
            or manifest['expected_jobs'] != len(jobs) or manifest['think'] is not False or manifest['format'] != 'json'
            or manifest['options'] != prepared['options']):
        raise ValueError("Replay preparation identity differs")
    for name, expected_hash in manifest['code'].items():
        if sha256(replay / 'code/scripts' / name) != expected_hash:
            raise ValueError('Captured generation code changed')
    for name, expected_hash in json.loads((catalog / 'freeze.json').read_text())['source_copies'].items():
        if sha256(Path(name)) != expected_hash:
            raise ValueError('Original review source copy changed')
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
        packet = review_packet(adjudicated, path.parent)
        validate_batch_identity_and_controls(adjudicated, path.parent, primary)
        validate_control_citations(adjudicated, path.parent, dataset, catalog)
        controls.extend(adjudicated["control_checks"])
        for row in adjudicated["observed_outputs"]:
            origin = row["provenance"]
            key = (origin["case_id"], origin["config_id"], origin["rep"])
            if key not in expected or key in rows:
                raise ValueError("Duplicate or unexpected C output")
            response_path = replay / "responses" / key[1] / f"{key[0]}-r{key[2]}.json"
            if Path(origin["path"]).resolve() != response_path.resolve() or sha256(response_path) != origin["sha256"]:
                raise ValueError("C response provenance changed")
            raw = json.loads(response_path.read_text())
            body, _, problems = validate_for_review(raw, expected[key], digest(manifest), manifest["options"], manifest['generator'])
            if type(origin.get("action_depth")) is not int or origin["action_depth"] != expected[key]["action_depth"]:
                raise ValueError("Adjudicated depth differs from physical job")
            envelope = json.loads(Path(expected[key]['bundle_path']).read_text())
            provided = provided_passages(envelope, dataset)
            bind_reviewed_response(row, raw, packet[row['review_id']], envelope, provided)
            validate_judgment_types(row)
            validate_citations_against_response(row, body, provided)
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
                     for label in ("answerable", "insufficient", "ambiguous")} for arm in arms}
    means = []
    for cid, case in cases.items():
        item = {"case_id": cid, "answerability": case["answerability"]}
        for arm in arms:
            values = [rows[cid, arm, rep]["deployment_success"] for rep in range(3)]
            item[arm] = statistics.mean(values) if None not in values else None
        means.append(item)
    comparisons = {}
    for left, right in itertools.combinations(arms, 2):
        comparisons[right + "-minus-" + left] = {}
        for label in ("answerable", "insufficient"):
            selected = [r for r in means if r["answerability"] == label]
            unknown = any(r[c] is None for r in selected for c in (left, right))
            comparisons[right + "-minus-" + left][label] = {
                "questions": len(selected), "status": "not_computed" if unknown or not selected else "descriptive_only",
                "mean_paired_delta": None if unknown or not selected else statistics.mean(r[right]-r[left] for r in selected),
                "confidence_interval": None,
                "reason": "No independent sampling groups certified; no bootstrap or significance claim. Unknown judgments are not imputed."}
    atomic_json(output, {"status": "Verified", "scope": "Complete C four-depth physical response diagnostic on known-development tuning",
        "configurations": list(arms),
        "outputs": len(rows), "distinct_questions": len(cases), "repetitions": 3,
        "controls_reused_excluded": len(controls), "controls_passed": sum(c["pass"] for c in controls),
        "preparation_freeze_sha256": pin, "catalog_freeze_sha256": catalog_pin,
        "dataset_sha256": sha256(catalog / "dataset.json"), "manifest_sha256": sha256(manifest_path),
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
            "No independent groups, confidence intervals or global superiority inferred.",
            "Fixed BGE prefix depths share a source-only pool and 3000-token evidence budget; controller attribution is separate."]})
    print(json.dumps({"outputs": len(rows), "sha256": sha256(output)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("preparation", "catalog", "replay", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("pin", "catalog-pin"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    aggregate(args.preparation, args.pin, args.catalog, args.catalog_pin, args.replay, args.output)
