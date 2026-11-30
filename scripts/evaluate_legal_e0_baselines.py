"""Evaluate frozen E0 bundles after retrieval; never supply reference spans to rankers."""

import argparse
import hashlib
import json
import statistics
import subprocess
import sys
import tempfile
from collections import Counter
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
from legal_experiment_core import digest
from pack_legal_e0_baselines import execute as pack_baselines
from prepare_legal_corpus import atomic_json, sha256
from run_legal_e0_baseline_retrieval import ARMS
from run_legal_pilot_bm25 import coverage


def validate_reference(dataset):
    """Validate annotation structure and exact original spans before any scoring."""
    def unique(rows, key):
        ids = [r[key] for r in rows]
        if any(not isinstance(i, str) or not i for i in ids) or len(set(ids)) != len(ids):
            raise ValueError("Duplicate or invalid reference identity")
        return {r[key]: r for r in rows}

    cases = unique(dataset["cases"], "id")
    units = unique(dataset["evidence_units"], "id")
    sources = unique(dataset["sources"], "source_sha256")
    if not cases or not units or not sources:
        raise ValueError("Empty reference inventory")
    raw_sources = {}
    for source_hash, source in sources.items():
        path = Path(source["source_path"])
        if sha256(path) != source_hash:
            raise ValueError("Reference original source changed")
        raw = subprocess.run(["pdftotext", "-raw", str(path), "-"],
                             check=True, capture_output=True, timeout=60).stdout
        if hashlib.sha256(raw).hexdigest() != source["extraction_sha256"]:
            raise ValueError("Reference extraction differs from original")
        raw_sources[source_hash] = raw.decode()
    documents = {}
    for unit in units.values():
        if not unit["spans"] or len({digest(x) for x in unit["spans"]}) != len(unit["spans"]):
            raise ValueError("Empty or duplicate reference spans")
        for span in unit["spans"]:
            source_hash = span["source_sha256"]
            if source_hash not in sources:
                raise ValueError("Reference source is absent")
            raw = raw_sources[source_hash]
            start, end = span["start"], span["end"]
            if (type(start) is not int or type(end) is not int or not 0 <= start < end <= len(raw)
                    or span["quote"] != raw[start:end]
                    or span["extraction_sha256"] != sources[source_hash]["extraction_sha256"]
                    or type(span["physical_pdf_page_start"]) is not int
                    or type(span["physical_pdf_page_end"]) is not int
                    or (span["physical_pdf_page_start"], span["physical_pdf_page_end"]) !=
                       (raw[:start].count("\f") + 1, raw[:end-1].count("\f") + 1)
                    or not isinstance(span["document_id"], str) or not span["document_id"]):
                raise ValueError("Reference span differs from original")
            documents.setdefault(source_hash, set()).add(span["document_id"])
    if any(len(ids) != 1 for ids in documents.values()) or set(documents) != set(sources):
        raise ValueError("Ambiguous or unused reference source identity")

    def members(ids, allow_empty=False):
        if (not isinstance(ids, list) or (not ids and not allow_empty)
                or any(not isinstance(i, str) or i not in units for i in ids)
                or len(set(ids)) != len(ids)):
            raise ValueError("Invalid or duplicate reference evidence-set member")

    for case in cases.values():
        alternatives = case["alternative_complete_evidence_sets"]
        if (case["answerability"] not in {"answerable", "insufficient", "ambiguous"}
                or not isinstance(alternatives, list)
                or (case["answerability"] == "answerable") != bool(alternatives)):
            raise ValueError("Reference answerability and complete sets disagree")
        for field in ("alternative_complete_evidence_sets", "abstention_support_sets"):
            sets = case[field]
            if not isinstance(sets, list):
                raise TypeError("Reference sets must be a list")
            for ids in sets:
                members(ids)
            if len({tuple(sorted(ids)) for ids in sets}) != len(sets):
                raise ValueError("Duplicate reference evidence alternative")
        claims = unique(case["required_claims"], "id")
        for claim in claims.values():
            members(claim["evidence_unit_ids"], allow_empty=True)
        for field in ("additional_context_evidence_unit_ids", "declared_evidence_unit_ids"):
            members(case[field], allow_empty=True)
    return cases, units


def replay_source_only(manifest, inventory_root):
    """Reconstruct the entire trace from frozen source-only inputs, never gold."""
    rank_root = Path(manifest['rank_root'])
    rank_pin = manifest['rank_freeze_sha256']
    if (type(manifest['token_budget']) is not int or manifest['token_budget'] < 1
            or manifest['max_depth'] != 3 or manifest['max_nodes'] != 512):
        raise ValueError('Invalid baseline packing parameters')
    with tempfile.TemporaryDirectory(prefix="e0-source-only-replay-") as temporary:
        output = Path(temporary) / "bundles"
        pack_baselines(rank_root, rank_pin, inventory_root, output, manifest["token_budget"])
        replay_manifest = json.loads((output / "manifest.json").read_text())
        if (replay_manifest["inputs"] != manifest["inputs"]
                or replay_manifest["totals"] != manifest["totals"]):
            raise ValueError("Packing inputs or aggregate trace differ from source replay")
        return {(path.parent.name, path.stem): json.loads(path.read_text())
                for path in output.glob("E0-*/*.json")}


def validate_bundle_trace(row, expected):
    # Hash the whole envelope: roots and attachments sit outside bundle_hash.
    # Comparing canonical bytes also rejects bool/int substitutions JSON equality
    # would otherwise consider equivalent.
    if digest(row) != digest(expected):
        raise ValueError("Bundle, roots, attachments or trace differ from frozen source replay")


def replay_strong_source_only(manifest, inventory_root):
    from pack_legal_e0_hybrid_bge import ARM, execute

    if manifest['arm'] != ARM or manifest['token_budget'] != 3000:
        raise ValueError('Unexpected strong-baseline packing parameters')
    with tempfile.TemporaryDirectory(prefix='e0-strong-source-replay-') as temporary:
        output = Path(temporary) / 'bundles'
        execute(Path(manifest['rank_root']), manifest['rank_freeze_sha256'], inventory_root, output)
        replay = json.loads((output / 'manifest.json').read_text())
        if replay['inputs'] != manifest['inputs'] or replay['bundles'] != manifest['bundles']:
            raise ValueError('Strong-baseline source replay inputs or count differ')
        return {(path.parent.name, path.stem): json.loads(path.read_text())
                for path in output.glob('E0-*/*.json')}


def evaluate(dataset_path, bundle_root, inventory_root, output, profile='baselines'):
    from transformers import AutoTokenizer

    if output.exists():
        raise FileExistsError("Preserve prior evidence evaluation")
    if profile not in ('baselines', 'strong'):
        raise ValueError('Unknown evaluation profile')
    arms = ('E0-HYBRID-BGE',) if profile == 'strong' else ARMS
    dataset = json.loads(dataset_path.read_text())
    if (dataset["dataset_version"] != "pilot-development-" + digest({k: v for k, v in dataset.items() if k != "dataset_version"})
            or dataset["held_out_test"] or dataset["dataset_role"] != "development"):
        raise ValueError("Expected immutable known development references")
    cases, units = validate_reference(dataset)
    doc_ids = {}
    for unit in units.values():
        for span in unit["spans"]:
            doc_ids.setdefault(span["source_sha256"], set()).add(span["document_id"])
    if any(len(ids) != 1 for ids in doc_ids.values()):
        raise ValueError("Ambiguous source document identities")
    for source in dataset["sources"]:
        if sha256(Path(source["source_path"])) != source["source_sha256"]:
            raise ValueError("Reference original source changed")
    inventory = load_active_inventory(FileGenerationStore(inventory_root / "store"))
    typed = {p.id: p for p in inventory.passages}
    token = AutoTokenizer.from_pretrained("Qwen/Qwen3-Reranker-0.6B", revision=QWEN_REV, local_files_only=True)
    manifest_path = bundle_root / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    for name, expected in manifest["inputs"].items():
        if sha256(Path(name)) != expected:
            raise ValueError("Packing input changed")
    replay = replay_strong_source_only if profile == 'strong' else replay_source_only
    expected_rows = replay(manifest, inventory_root)
    hashes, rows = {}, []
    for arm in arms:
        paths = sorted((bundle_root / arm).glob("*.json"))
        if {p.stem for p in paths} != set(cases):
            raise ValueError("Missing or unexpected bundle cases")
        for path in paths:
            row = json.loads(path.read_text())
            validate_bundle_trace(row, expected_rows[(arm, path.stem)])
            bundle = row["bundle"]
            case = cases[path.stem]
            if (row["arm"] != arm or row["query"] != {"id": case["id"], "question": case["question"]}
                    or bundle["query_id"] != case["id"] or digest(bundle) != row["bundle_hash"]
                    or (bundle["snapshot_id"], bundle["generation_id"]) != (inventory.reference.snapshot_id, inventory.reference.id)):
                raise ValueError("Bundle identity or query changed")
            for p in bundle["passages"]:
                original = json.loads(json.dumps(asdict(typed[p["id"]]), default=lambda x: x.isoformat()))
                if p != original:
                    raise ValueError("Packed passage differs from immutable inventory")
            rendered = "\n\n".join(f"[{p['id']}] fuente={p['version']['source_sha256']} páginas={p['page_start']}-{p['page_end']}\n{p['text']}"
                                   for p in bundle["passages"])
            count = len(token.encode(rendered, add_special_tokens=False))
            if rendered != row["evidence_rendered"] or count != bundle["used_tokens"] or count > manifest["token_budget"]:
                raise ValueError("Evidence serialization or token count changed")

            def convert(p):
                source = p["version"]["source_sha256"]
                return {"document_id": next(iter(doc_ids[source])), "source_sha256": source,
                        "extraction_sha256": p["extraction_id"], "version_id": source,
                        "start": p["start"], "end": p["end"]}

            roots = [convert(asdict(typed[pid])) for pid in row["ranked_root_ids"]]
            selected = [convert(p) for p in bundle["passages"]]
            rows.append({"case_id": case["id"], "arm": arm, "answerability": case["answerability"],
                         "root_candidate_coverage": coverage(case, roots, units),
                         "packed_coverage": coverage(case, selected, units), "used_tokens": count,
                         "passages": len(selected), "considered_relation_count": len(bundle["relations"]),
                         "relations_with_endpoints_and_provenance_packed": sum(
                             r["source_id"] in {p["id"] for p in bundle["passages"]}
                             and r["target_id"] in {p["id"] for p in bundle["passages"]}
                             and r["evidence_id"] in {p["id"] for p in bundle["passages"]}
                             for r in bundle["relations"]),
                         "issue_counts": dict(Counter(x["kind"] for x in bundle["issues"]))})
            hashes[str(path)] = sha256(path)
    metrics = {}
    for arm in arms:
        selected = [r for r in rows if r["arm"] == arm and r["answerability"] == "answerable"]
        metrics[arm] = {"answerable_cases": len(selected), "excluded_nonanswerable_cases": len(cases)-len(selected),
            **{stage: {"cei": statistics.mean(r[stage]["cei"] for r in selected),
                       "cc": statistics.mean(r[stage]["cc"] for r in selected),
                       "complete_cases": sum(r[stage]["cc"] for r in selected)}
               for stage in ("root_candidate_coverage", "packed_coverage")}}
    atomic_json(output, {"status": "Verified", "scope": "Frozen E0 baseline-profile evidence-packing diagnostic, not end-to-end quality",
        "configurations": list(arms),
        "dataset_path": str(dataset_path), "dataset_sha256": sha256(dataset_path), "manifest_sha256": sha256(manifest_path),
        "source_only_replay_verified": True,
        "replay_packer_sha256": sha256(Path(__file__).with_name(
            "pack_legal_e0_hybrid_bge.py" if profile == 'strong' else "pack_legal_e0_baselines.py")),
        "bundle_hashes": hashes, "code_sha256": sha256(Path(__file__)), "rows": rows, "metrics": metrics,
        "legal_correctness": None, "generation_executed": False, "baseline_end_to_end_evaluation_complete": False,
        "limits": ["Gold is read by this posthoc evaluator only; frozen question-only retrieval inputs remain unchanged.",
            "Coverage requires the full exact intervals of all spans in an alternative evidence set.",
            "All three baselines share full MULTI windows, original E0 serialization and token budget; no anchors or relation expansion.",
            "Considered relations are an expansion trace; packed endpoints/provenance do not alone certify a sufficient legal chain.",
            "No recall/accuracy claim for unannotated relations, applicability or insufficient questions.",
            "Embedding runtime is fixed to a new exact local manifest; do not equate it to historical dev28 embeddings."]})
    print(json.dumps(metrics))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("dataset", "bundle-root", "inventory-root", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument('--profile', choices=('baselines', 'strong'), default='baselines')
    args = parser.parse_args()
    evaluate(args.dataset, args.bundle_root, args.inventory_root, args.output, args.profile)
