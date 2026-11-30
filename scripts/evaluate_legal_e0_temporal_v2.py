"""Posthoc interval coverage of E0 v2 packs against their sealed baselines.

Reuses the E0 coverage definition (CEI/CC over complete alternative evidence sets)
and adds what the comparison needs: unit-level gains and losses per pair of
configurations and the required units whose only packed route was removed by the
temporal filter. Coverage is not answer quality or applicability.
"""

import argparse
import json
import re
import statistics
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from build_legal_dev_experiment import QWEN_REV
from legal_experiment_core import covered, digest
from pack_legal_e0_structural import render
from prepare_legal_corpus import atomic_json, sha256
from run_legal_pilot_bm25 import coverage

from atenex_nova.legal_evidence.infrastructure.file_generation_store import (
    FileGenerationStore,
)
from atenex_nova.legal_evidence.infrastructure.json_inventory import (
    load_active_inventory,
)

PAIRS = (
    ("E0-LINKS", "E0-LINKS-v2"), ("E0-TIME", "E0-TIME-v2"), ("E0-FULL", "E0-FULL-v2"),
    ("E0-FULL", "E0-FULL-v2-DIAG-RELATIONS-ONLY"), ("E0-FULL", "E0-FULL-v2-DIAG-TEMPORAL-ONLY"),
    ("E0-TIME", "E0-TIME-v2-ABL-NAIVE-FACT"), ("E0-FULL", "E0-FULL-v2-ABL-NAIVE-FACT"),
    ("E0-TIME", "E0-TIME-v2-ABL-ALL-EVENTS"), ("E0-FULL", "E0-FULL-v2-ABL-ALL-EVENTS"),
)
# A question "names an article or norm number" when it writes one explicitly.
ARTICLE_OR_NORM = re.compile(
    r"(?i)\b(?:art(?:ículo|iculo|\.|s\.?|ículos)?\s*\d+|(?:ley|d\.?\s?l\.?|decreto legislativo|"
    r"decreto supremo|d\.?\s?s\.?|cpp|cp|ncpp|cpconst|constitución)\s*(?:n[°ºo.]*\s*)?\d+|"
    r"\b\d+(?:\.\d+)+\b|inciso\s+\d+|numeral\s+\d+)")


def names_article_or_norm(question):
    return bool(ARTICLE_OR_NORM.search(question))


def covered_units(case, selected, units):
    """Reference units of any alternative set fully covered by the selection."""
    wanted = sorted({uid for group in case["alternative_complete_evidence_sets"] for uid in group})
    return [uid for uid in wanted
            if all(covered({**span, "version_id": span["source_sha256"]}, selected)
                   for span in units[uid]["spans"])]


def summarize(rows):
    answerable = [r for r in rows if r["answerability"] == "answerable"]
    if not answerable:
        return {"answerable_cases": 0}
    return {"answerable_cases": len(answerable),
            **{stage: {"cei": statistics.mean(r[stage]["cei"] for r in answerable),
                       "complete_cases": sum(r[stage]["cc"] for r in answerable)}
               for stage in ("root_candidate_coverage", "packed_coverage")}}


def compare(base_rows, new_rows):
    base = {r["case_id"]: r for r in base_rows}
    changed, lost, gained, removed_required = [], [], [], []
    identical = 0
    for row in new_rows:
        old = base[row["case_id"]]
        identical += old["packed_passage_ids"] == row["packed_passage_ids"]
        for uid in sorted(set(old["covered_unit_ids"]) - set(row["covered_unit_ids"])):
            lost.append([row["case_id"], uid])
        for uid in sorted(set(row["covered_unit_ids"]) - set(old["covered_unit_ids"])):
            gained.append([row["case_id"], uid])
        removed_required.extend([row["case_id"], uid] for uid in row["required_units_removed_by_filter"])
        if row["answerability"] == "answerable" and old["packed_coverage"] != row["packed_coverage"]:
            changed.append({"case_id": row["case_id"], "has_fact_date": row["has_fact_date"],
                            "cei": [old["packed_coverage"]["cei"], row["packed_coverage"]["cei"]],
                            "cc": [old["packed_coverage"]["cc"], row["packed_coverage"]["cc"]]})
    return {"identical_packs": identical, "cases": len(new_rows), "changed_answerable_cases": changed,
            "units_lost_from_pack": lost, "units_gained_in_pack": gained,
            "required_units_removed_by_filter": removed_required,
            "cases_with_governing_event": sum(r["governing_event_selected"] for r in new_rows),
            "candidates_removed": sum(r["removed_candidates"] for r in new_rows),
            "candidates_flagged": sum(r["flagged_candidates"] for r in new_rows)}


def evaluate(dataset_path, root, inventory_root, output):
    from transformers import AutoTokenizer

    if output.exists():
        raise FileExistsError("Preserve prior coverage evaluation")
    manifest = json.loads((root / "manifest.json").read_text())
    for path, checksum in manifest["inputs"].items():
        if sha256(Path(path)) != checksum:
            raise ValueError("Packing input changed")
    case_paths = [Path(p) for p in manifest["inputs"] if Path(p).name == "case-temporal-inputs.json"]
    if len(case_paths) != 1:
        raise ValueError("Expected one case temporal projection")
    case_inputs = {c["id"]: c for c in json.loads(case_paths[0].read_text())["cases"]}
    dataset = json.loads(dataset_path.read_text())
    if (dataset["dataset_version"] != "pilot-development-" + digest(
            {k: v for k, v in dataset.items() if k != "dataset_version"})
            or dataset["held_out_test"] or dataset["dataset_role"] != "development"):
        raise ValueError("Expected immutable known development references")
    cases = {q["id"]: q for q in dataset["cases"]}
    units = {u["id"]: u for u in dataset["evidence_units"]}
    docs = {}
    for unit in units.values():
        for span in unit["spans"]:
            docs.setdefault(span["source_sha256"], set()).add(span["document_id"])
    if any(len(ids) != 1 for ids in docs.values()):
        raise ValueError("Ambiguous source document identity")
    inventory = load_active_inventory(FileGenerationStore(inventory_root / "store"))
    typed = {p.id: p for p in inventory.passages}
    tokenizer = AutoTokenizer.from_pretrained("Qwen/Qwen3-Reranker-0.6B", revision=QWEN_REV,
                                              local_files_only=True)

    def convert(p):
        return {"document_id": next(iter(docs[p.version.source_sha256])),
                "source_sha256": p.version.source_sha256, "extraction_sha256": p.extraction_id,
                "version_id": p.version.source_sha256, "start": p.start, "end": p.end}

    rows, hashes = {}, {}
    for arm in manifest["configurations"]:
        paths = sorted((root / arm).glob("*.json"))
        if {p.stem for p in paths} != set(cases):
            raise ValueError("Configuration has missing or unexpected cases")
        rows[arm] = []
        for path in paths:
            row = json.loads(path.read_text())
            bundle, case = row["bundle"], cases[path.stem]
            if (row["envelope_hash"] != digest({k: v for k, v in row.items() if k != "envelope_hash"})
                    or row["bundle_hash"] != digest(bundle) or row["arm"] != arm
                    or row["query"] != {"id": case["id"], "question": case["question"]}
                    or (bundle["snapshot_id"], bundle["generation_id"]) != (
                        inventory.reference.snapshot_id, inventory.reference.id)):
                raise ValueError("Envelope identity changed")
            passages = [typed[p["id"]] for p in bundle["passages"]]
            if digest(bundle["passages"]) != digest([asdict(p) for p in passages]):
                raise ValueError("Passage differs from immutable inventory")
            tokens = len(tokenizer.encode(row["evidence_rendered"], add_special_tokens=False))
            if (tokens != bundle["used_tokens"] or tokens > manifest["token_budget"]
                    or not row["evidence_rendered"].startswith(render(passages))):
                raise ValueError("Rendered evidence or exact token count differs")
            removed = row.get("hard_legal_filter_removed_in_generation", [])
            if set(removed) & {p.id for p in passages}:
                raise ValueError("A temporally removed passage was packed")
            packed = [convert(p) for p in passages]
            packed_units = covered_units(case, packed, units)
            with_removed = covered_units(case, packed + [convert(typed[pid]) for pid in removed], units)
            rows[arm].append({
                "case_id": case["id"], "arm": arm, "answerability": case["answerability"],
                "has_fact_date": bool(case_inputs[case["id"]]["fact_date"]),
                "names_article_or_norm": names_article_or_norm(case["question"]),
                "root_candidate_coverage": coverage(
                    case, [convert(typed[p]) for p in row["ranked_root_ids"]], units),
                "packed_coverage": coverage(case, packed, units),
                "covered_unit_ids": packed_units,
                "required_units_removed_by_filter": sorted(set(with_removed) - set(packed_units)),
                "packed_passage_ids": [p.id for p in passages], "used_tokens": tokens,
                "governing_event_selected": bool(row.get("governing_event_selected")),
                "removed_candidates": len(row.get("hard_legal_filter_removed_candidates", [])),
                "flagged_candidates": len(row.get("temporal_decisions", []))
                - len(row.get("hard_legal_filter_removed_candidates", [])),
                "relations_used": len(bundle["relations"]),
                "relations_with_target_packed": sum(
                    r["target_id"] in {p.id for p in passages} for r in bundle["relations"]
                    if r["target_id"])})
            hashes[str(path)] = sha256(path)
    metrics = {}
    for arm, arm_rows in rows.items():
        metrics[arm] = {
            "all": summarize(arm_rows),
            "with_fact_date": summarize([r for r in arm_rows if r["has_fact_date"]]),
            "without_fact_date": summarize([r for r in arm_rows if not r["has_fact_date"]]),
            "names_article_or_norm": summarize([r for r in arm_rows if r["names_article_or_norm"]]),
            "no_article_or_norm": summarize([r for r in arm_rows if not r["names_article_or_norm"]]),
            "cases_with_fact_date": sum(r["has_fact_date"] for r in arm_rows),
            "cases_naming_article_or_norm": sum(r["names_article_or_norm"] for r in arm_rows)}
    comparisons = {f"{base} -> {new}": compare(rows[base], rows[new])
                   for base, new in PAIRS if base in rows and new in rows}
    atomic_json(output, {
        "status": "Verified", "scope": "Posthoc interval coverage, not answer quality or applicability",
        "dataset_sha256": sha256(dataset_path), "packing_manifest_sha256": sha256(root / "manifest.json"),
        "code_sha256": sha256(Path(__file__)), "metrics": metrics, "comparisons": comparisons,
        "rows": [r for arm_rows in rows.values() for r in arm_rows], "bundle_hashes": hashes,
        "sealed_replay_byte_identical": manifest["sealed_replay_byte_identical"],
        "generation_executed": False, "legal_correctness": None,
        "loss_definition": "required_units_removed_by_filter: reference units absent from the pack "
                           "that the temporally removed passages would complete",
        "limits": ["Known development references read only after packing",
                   "Six insufficient cases are outside CEI/CC",
                   "Only two answerable cases carry a fact date",
                   "Complete source interval sets do not alone prove legal correctness"]})
    print(json.dumps({arm: value["all"] for arm, value in metrics.items()}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("dataset", "root", "inventory-root", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    evaluate(args.dataset, args.root, args.inventory_root, args.output)
