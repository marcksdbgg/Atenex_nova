"""Replay document-level evidence faults on reviewed development requirements.

This evaluates the assessment contract with supplied reference plans. It does not
measure automatic requirement discovery, claim semantics or legal applicability.
"""

import argparse
import json
import sys
from dataclasses import asdict, replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from atenex_nova.legal_evidence.application.assess_evidence import assess_evidence
from atenex_nova.legal_evidence.application.build_bundle import build_bundle
from atenex_nova.legal_evidence.domain.assessment import EvidencePlan
from atenex_nova.legal_evidence.domain.models import (
    EvidenceIssue,
    InstrumentVersion,
    LegalPassage,
)
from prepare_legal_corpus import atomic_json, sha256


def execute(packet_path, audit_path, output):
    if output.exists():
        raise FileExistsError("Use a new experiment directory")
    packet = json.loads(packet_path.read_text())
    audit = json.loads(audit_path.read_text())
    if audit["packet_sha256"] != sha256(packet_path) or audit["errors"]:
        raise ValueError("Successful matching source audit required")
    if packet.get("held_out_test") or packet.get("dataset_role") != "development":
        raise ValueError("Only explicitly developmental packets are accepted")
    snapshot_ids = {part for unit in packet["evidence_units"] for part in Path(unit["source_path"]).parts
                    if part.startswith("legal-") and len(part) == 70}
    if len(snapshot_ids) != 1:
        raise ValueError("Expected one identifiable source snapshot")
    snapshot_id = snapshot_ids.pop()
    generation_id = "assessment-fixture-" + sha256(packet_path)
    inventory = {}
    for unit in packet["evidence_units"]:
        version = InstrumentVersion(unit["source_sha256"], unit["document_id"], unit["source_sha256"])
        inventory[unit["unit_id"]] = LegalPassage(unit["unit_id"], snapshot_id, generation_id,
            version, unit["extraction_sha256"], unit["raw_char_start"], unit["raw_char_end"], unit["quote"],
            page_start=unit["physical_pdf_page_start"], page_end=unit["physical_pdf_page_end"])
    rows = []
    for case in packet["cases"]:
        if case["answerability"] != "answerable":
            continue
        plan = EvidencePlan(case["case_id"], snapshot_id, generation_id, sha256(packet_path),
            tuple(frozenset(item["unit_ids"]) for item in case["alternative_complete_evidence_sets"]))
        bundle = build_bundle(query_id=case["case_id"], snapshot_id=snapshot_id, generation_id=generation_id,
            candidates=sorted(inventory), inventory=inventory, relations=[], count_tokens=len,
            tokenizer_id="fixture-unit-counter-not-model-tokens", token_budget=len(inventory), max_nodes=len(inventory))
        needed = set().union(*plan.alternatives)
        source_hash = inventory[min(needed)].version.source_sha256
        # Withdraw the whole document, so overlapping units cannot silently retain
        # the supposedly absent text. Originals are never changed.
        removed = {uid for uid, passage in inventory.items() if passage.version.source_sha256 == source_hash}
        retained = set(inventory) - removed
        reduced = tuple(passage for passage in bundle.passages if passage.id in retained)
        without_source = replace(bundle, passages=reduced, used_tokens=len(reduced))
        distractor = next((uid for uid in sorted(inventory) if uid not in needed), None)
        variants = [
            ("intact", inventory, bundle, set(inventory), set(), set(), "covered_by_plan", None),
            ("source_document_withdrawn", {uid: inventory[uid] for uid in retained}, without_source,
             retained, set(), removed, None, "missing_source"),
            ("retrieval_document_withheld", inventory, without_source, retained, set(), removed, None, "retrieval_miss"),
            ("packing_document_excluded", inventory, replace(without_source, issues=tuple(
                EvidenceIssue("evidence_budget", case["case_id"], uid) for uid in sorted(removed))),
             set(inventory), set(), removed, None, "evidence_budget"),
            ("document_extraction_flagged", inventory, bundle, set(inventory), removed, removed, None, "defective_text"),
        ]
        if distractor:
            remaining = tuple(p for p in bundle.passages if p.id != distractor)
            variants.append(("distractor_withdrawn", {uid: p for uid, p in inventory.items() if uid != distractor},
                replace(bundle, passages=remaining, used_tokens=len(remaining)), set(inventory) - {distractor},
                set(), {distractor}, "covered_by_plan", None))
        for name, available, packed, retrieved, defective, excluded, expected, expected_cause in variants:
            # Oracle from the independently reviewed alternative chains, evaluated
            # before running the production assessment function.
            oracle = expected or ("covered_by_plan" if any(not chain.intersection(excluded)
                                                         for chain in plan.alternatives) else "incomplete")
            assessment = assess_evidence(plan=plan, bundle=packed, inventory=available,
                retrieved_ids=frozenset(retrieved), defective_passage_ids=frozenset(defective))
            causes = {gap.kind for chain in assessment.chains for gap in chain.gaps}
            passed = assessment.status == oracle and (expected_cause is None or expected_cause in causes)
            rows.append({"case_id": case["case_id"], "perturbation": name, "removed_or_flagged_ids": sorted(excluded),
                         "expected_status": oracle, "expected_cause": expected_cause,
                         "passed": passed, "assessment": asdict(assessment)})
    root = Path(__file__).resolve().parents[1]
    files = [Path(__file__), root / "backend/atenex_nova/legal_evidence/application/assess_evidence.py",
             root / "backend/atenex_nova/legal_evidence/application/build_bundle.py",
             root / "backend/atenex_nova/legal_evidence/domain/assessment.py",
             root / "backend/atenex_nova/legal_evidence/domain/models.py"]
    atomic_json(output / "manifest.json", {"packet": str(packet_path), "packet_sha256": sha256(packet_path),
        "source_audit_sha256": sha256(audit_path), "code": {str(p): sha256(p) for p in files},
        "snapshot_id": snapshot_id, "generation_id": generation_id, "track": "reviewed-plan contract perturbation",
        "gold_supplied_to_assessor": True, "requirement_discovery_evaluated": False,
        "legal_correctness_evaluated": False, "held_out": False, "originals_modified": False,
        "packing_faults": "injected document exclusion with explicit budget issue; no model token-performance claim"})
    atomic_json(output / "rows.json", rows)
    metrics = {"cases": len({row["case_id"] for row in rows}), "scenarios": len(rows),
               "passed": sum(row["passed"] for row in rows), "failed": sum(not row["passed"] for row in rows),
               "excluded_nonanswerable_cases": sum(case["answerability"] != "answerable" for case in packet["cases"])}
    atomic_json(output / "metrics.json", metrics)
    print(json.dumps(metrics))
    if metrics["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", type=Path, required=True)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    execute(args.packet, args.audit, args.output)
