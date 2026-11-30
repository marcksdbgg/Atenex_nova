"""Posthoc coverage of caller-pinned temporal packs, never answer quality."""

import argparse
import json
import statistics
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from atenex_nova.legal_evidence.infrastructure.file_generation_store import (
    FileGenerationStore,
)
from atenex_nova.legal_evidence.infrastructure.json_inventory import (
    load_active_inventory,
)
from build_legal_dev_experiment import QWEN_REV
from compile_legal_temporal_registry import pinned_files
from legal_experiment_core import digest
from legal_temporal_context import reviewed_temporal_context
from pack_legal_e0_temporal import render_temporal
from prepare_legal_corpus import atomic_json, sha256
from run_legal_pilot_bm25 import coverage


def evaluate(dataset_path, root, pin, inventory_root, output):
    from transformers import AutoTokenizer

    if output.exists():
        raise FileExistsError("Preserve prior coverage evaluation")
    pinned_files(root / "freeze-v1.json", pin)
    manifest = json.loads((root / "manifest.json").read_text())
    for path, checksum in manifest["inputs"].items():
        if sha256(Path(path)) != checksum:
            raise ValueError("Temporal packing input changed")
    registry_paths = [Path(p) for p in manifest["inputs"] if Path(p).name == "registry.json"]
    question_paths = [Path(p) for p in manifest["inputs"] if Path(p).name == "query-inputs.json"]
    if len(registry_paths) != 1 or len(question_paths) != 1:
        raise ValueError("Expected one frozen registry and question annotation input")
    registry = json.loads(registry_paths[0].read_text())
    annotations = {q["case_id"]: q for q in json.loads(question_paths[0].read_text())["cases"]}
    dataset = json.loads(dataset_path.read_text())
    if (dataset["dataset_version"] != "pilot-development-" + digest({k: v for k, v in dataset.items() if k != "dataset_version"})
            or dataset["held_out_test"] or dataset["dataset_role"] != "development"):
        raise ValueError("Expected immutable known development references")
    cases = {q["id"]: q for q in dataset["cases"]}
    units = {u["id"]: u for u in dataset["evidence_units"]}
    if len(cases) != len(dataset["cases"]) or len(units) != len(dataset["evidence_units"]):
        raise ValueError("Duplicate reference identity")
    docs = {}
    for unit in units.values():
        for span in unit["spans"]:
            docs.setdefault(span["source_sha256"], set()).add(span["document_id"])
    if any(len(ids) != 1 for ids in docs.values()):
        raise ValueError("Ambiguous source document identity")
    for source in dataset["sources"]:
        if sha256(Path(source["source_path"])) != source["source_sha256"]:
            raise ValueError("Reference original source changed")
    inventory = load_active_inventory(FileGenerationStore(inventory_root / "store"))
    typed = {p.id: p for p in inventory.passages}
    tokenizer = AutoTokenizer.from_pretrained("Qwen/Qwen3-Reranker-0.6B", revision=QWEN_REV, local_files_only=True)
    rows, hashes = [], {}

    def convert(p):
        return {"document_id": next(iter(docs[p.version.source_sha256])), "source_sha256": p.version.source_sha256,
                "extraction_sha256": p.extraction_id, "version_id": p.version.source_sha256, "start": p.start, "end": p.end}

    for arm in ("E0-TIME", "E0-FULL"):
        paths = sorted((root / arm).glob("*.json"))
        if {p.stem for p in paths} != set(cases):
            raise ValueError("Temporal factorial has missing/unexpected cases")
        for path in paths:
            row = json.loads(path.read_text())
            bundle = row["bundle"]
            case = cases[path.stem]
            if (row["envelope_hash"] != digest({k: v for k, v in row.items() if k != "envelope_hash"})
                    or row["bundle_hash"] != digest(bundle) or row["arm"] != arm
                    or row["query"] != {"id": case["id"], "question": case["question"]}
                    or bundle["query_id"] != case["id"] or row["registry_id"] != registry["registry_id"]
                    or (bundle["snapshot_id"], bundle["generation_id"]) != (inventory.reference.snapshot_id, inventory.reference.id)):
                raise ValueError("Temporal envelope identity changed")
            passages = [typed[p["id"]] for p in bundle["passages"]]
            if len(passages) != len({p.id for p in passages}):
                raise ValueError("Duplicate packed passage")
            if digest(bundle["passages"]) != digest([asdict(p) for p in passages]):
                raise ValueError("Passage differs from immutable inventory")
            rendered = render_temporal(passages, registry, annotations[case["id"]])
            count = len(tokenizer.encode(rendered, add_special_tokens=False))
            visible, missing = reviewed_temporal_context(registry, passages)
            if (rendered != row["evidence_rendered"] or count != bundle["used_tokens"]
                    or count > manifest["token_budget"] or digest(visible) != digest(row["temporal_visible"])
                    or digest(missing) != digest(row["temporal_diagnostics_not_generator_context"])):
                raise ValueError("Temporal projection, proof or exact token count differs")
            rows.append({"case_id": case["id"], "arm": arm, "answerability": case["answerability"],
                "root_candidate_coverage": coverage(case, [convert(typed[p]) for p in row["ranked_root_ids"]], units),
                "packed_coverage": coverage(case, [convert(p) for p in passages], units), "used_tokens": count,
                "passages": len(passages), "visible_temporal_groups": len(visible),
                "has_formal_candidate": any(v["formal_onset_candidate"] is not None for v in visible),
                "missing_proof_groups": len(missing)})
            hashes[str(path)] = sha256(path)
    metrics = {}
    for arm in ("E0-TIME", "E0-FULL"):
        selected = [r for r in rows if r["arm"] == arm and r["answerability"] == "answerable"]
        metrics[arm] = {"answerable_cases": len(selected), "excluded_nonanswerable_cases": len(cases)-len(selected),
            **{stage: {"cei": statistics.mean(r[stage]["cei"] for r in selected),
                       "cc": statistics.mean(r[stage]["cc"] for r in selected),
                       "complete_cases": sum(r[stage]["cc"] for r in selected)}
               for stage in ("root_candidate_coverage", "packed_coverage")}}
    atomic_json(output, {"status": "Verified", "scope": "Posthoc interval coverage, not answer quality or applicability",
        "dataset_sha256": sha256(dataset_path), "bundle_freeze_sha256": pin, "code_sha256": sha256(Path(__file__)),
        "rows": rows, "metrics": metrics, "bundle_hashes": hashes, "source_only_replay_verified_by_this_evaluator": False,
        "verification": "Caller-pinned immutable pack receipt plus source identity, complete proof projection and retokenization",
        "generation_executed": False, "five_arm_answer_evaluation_complete": False, "legal_correctness": None,
        "limits": ["Known development references read only after packing", "No governing event/law selection or hard legal filter",
                   "Temporal metadata and question annotations share the 3000-token evidence budget",
                   "Complete source interval sets do not alone prove legal correctness"]})
    print(json.dumps(metrics))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("dataset", "root", "inventory-root", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--pin", required=True)
    args = parser.parse_args()
    evaluate(args.dataset, args.root, args.pin, args.inventory_root, args.output)
