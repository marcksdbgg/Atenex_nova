"""Prepare source-bounded E0 candidate pools from question-only inputs.

This stage does not select applicable law, read answers or evaluate any E0 arm.
CURRENT means a frozen editorial edition, not a certification of current law.
"""

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from atenex_nova.legal_evidence.infrastructure.file_generation_store import (
    FileGenerationStore,
)
from atenex_nova.legal_evidence.infrastructure.json_inventory import (
    ARTIFACT,
    load_active_inventory,
)
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256
from run_public_legal_bm25 import BM25


def validate_queries(queries):
    if not isinstance(queries, list) or not queries:
        raise ValueError("Question-only input must be a nonempty array")
    ids = set()
    for query in queries:
        if not isinstance(query, dict) or set(query) != {"id", "question"}:
            raise ValueError("Only id and question are allowed; no answer or gold fields")
        if any(not isinstance(query[k], str) or not query[k].strip() for k in query):
            raise ValueError("Question fields must be nonempty strings")
        if query["id"] in ids or any(c in query["id"] for c in "/\\") or query["id"] in {".", ".."}:
            raise ValueError("Invalid or duplicate question identity")
        ids.add(query["id"])


def select_editorial_ids(passages, origins, policy):
    allowed_sources = policy["allowed_source_sha256"]
    if not allowed_sources or len(set(allowed_sources)) != len(allowed_sources):
        raise ValueError("Editorial sources must be nonempty and unique")
    if policy["allowed_kind"] != "whole_file_window":
        raise ValueError("CURRENT must use flat windows only")
    expected = {p.id for p in passages if p.version.source_sha256 in allowed_sources
                and origins[p.id]["kind"] == "whole_file_window"}
    if set(policy["passage_ids"]) != expected or len(policy["passage_ids"]) != len(expected):
        raise ValueError("Editorial allowlist differs from whole source windows")
    if {p.version.source_sha256 for p in passages if p.id in expected} != set(allowed_sources):
        raise ValueError("Editorial source absent from inventory")
    return expected


def validate_flat_records(flat, typed, origins):
    fields = {"id", "document_id", "source_sha256", "extraction_sha256", "version_id",
              "start", "end", "text", "page_start", "page_end"}
    flat_ids = set()
    for pid, passage in typed.items():
        is_flat = passage.version.authority_role == "unclassified_documentary_window"
        expected_kind = "whole_file_window" if is_flat else "reviewed_source_anchor"
        if origins[pid]["kind"] != expected_kind:
            raise ValueError("Origin kind differs from immutable passage role")
        if is_flat:
            if (passage.version.instrument_id != "unknown"
                    or passage.version.id != "documentary:" + passage.version.source_sha256):
                raise ValueError("Unexpected flat documentary version")
            flat_ids.add(pid)
    if {p["id"] for p in flat} != flat_ids or len(flat) != len(flat_ids):
        raise ValueError("Flat inventory coverage differs")
    for p in flat:
        if set(p) != fields:
            raise ValueError("Unexpected flat passage fields")
        if any(type(p[k]) is not int for k in ("start", "end", "page_start", "page_end")):
            raise ValueError("Flat coordinates must be integers")
        if any(not isinstance(p[k], str) or not p[k].strip() for k in fields - {
                "start", "end", "page_start", "page_end"}):
            raise ValueError("Flat text and identities must be nonempty strings")
        if p["version_id"] != p["source_sha256"]:
            raise ValueError("Flat documentary version differs from original source")
        # The immutable typed passage ID commits the original flat metadata,
        # including document_id which is not a LegalPassage field.
        if p["id"] != "p-" + digest({k: v for k, v in p.items() if k != "id"})[:20]:
            raise ValueError("Flat metadata does not match its immutable passage identity")
        actual = typed[p["id"]]
        if any(p[k] != getattr(actual, k) for k in ("start", "end", "text", "page_start", "page_end")):
            raise ValueError("Flat passage bytes or coordinates differ")
        if (p["source_sha256"], p["extraction_sha256"]) != (actual.version.source_sha256, actual.extraction_id):
            raise ValueError("Flat passage source identity differs")
    return flat_ids


def prepare(inventory_root, flat_path, policy_path, queries_path, output):
    if output.exists():
        raise FileExistsError("Preserve previous E0 preparation")
    publication = json.loads((inventory_root / "publication.json").read_text())
    inventory = load_active_inventory(FileGenerationStore(inventory_root / "store"))
    policy, queries, flat = (json.loads(p.read_text()) for p in (policy_path, queries_path, flat_path))
    validate_queries(queries)
    if (publication["snapshot_id"], publication["generation_id"]) != (
            inventory.reference.snapshot_id, inventory.reference.id):
        raise ValueError("Publication reference changed")
    if (policy["snapshot_id"], policy["generation_id"], policy["inventory_sha256"]) != (
            inventory.reference.snapshot_id, inventory.reference.id,
            dict(inventory.reference.artifact_hashes)[ARTIFACT]):
        raise ValueError("Editorial policy bound to another generation")
    origins_path = inventory_root / "source-origins.json"
    if sha256(origins_path) != publication["source_origins_sha256"] or sha256(flat_path) != publication["passages_sha256"]:
        raise ValueError("Source origins or flat windows changed")
    origins = json.loads(origins_path.read_text())
    typed = {p.id: p for p in inventory.passages}
    if set(origins) != set(typed):
        raise ValueError("Source origins differ from inventory")
    flat_ids = validate_flat_records(flat, typed, origins)
    current_ids = select_editorial_ids(inventory.passages, origins, policy)
    inputs = {str(p): sha256(p) for p in (
        inventory_root / "publication.json", origins_path, flat_path, policy_path, queries_path)}
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix="." + output.name + "-staging-", dir=output.parent))
    counts = {}
    for arm, allowed in (("CURRENT", current_ids), ("MULTI", flat_ids)):
        passages = [p for p in flat if p["id"] in allowed]
        dataset = {"schema_version": 1, "snapshot_id": inventory.reference.snapshot_id,
            "generation_id": inventory.reference.id, "cases": queries, "passages": passages,
            "query_inputs": "id and question only; no gold, facts, event dates or answerability inferred"}
        dataset["dataset_version"] = "e0-candidates-" + digest(dataset)
        atomic_json(staging / arm / "dataset.json", dataset)
        index = BM25([p["text"] for p in passages])
        for query in queries:
            scores = index.scores(query["question"])
            ranking = sorted(range(len(passages)), key=lambda i: (-scores[i], i))[:100]
            candidates = [{"passage_id": passages[i]["id"], "bm25": scores[i]} for i in ranking]
            atomic_json(staging / arm / "pools" / (query["id"] + ".json"), {
                "case_id": query["id"], "candidate_pool_hash": digest(candidates), "candidates": candidates})
        counts[arm] = {"source_windows": len(passages), "queries": len(queries)}
    atomic_json(staging / "preparation.json", {
        "status": "Verified", "scope": "E0 source/candidate preparation only",
        "inputs": inputs, "code_sha256": sha256(Path(__file__)), "counts": counts,
        "ranking": {"retriever": "BM25", "k1": 1.5, "b": .75, "limit": 100,
                    "ties": "original flat source/offset order", "query_fields": ["question"],
                    "statistics": "recomputed within each allowed source corpus"},
        "arm_dependencies": {"E0-CURRENT": "CURRENT", "E0-MULTI": "MULTI", "E0-TIME": "MULTI",
                             "E0-LINKS": "MULTI", "E0-FULL": "MULTI"},
        "generation_executed": False, "five_arm_evaluation_complete": False,
        "legal_validity_filter": False, "dataset_gold_read_by_preparer": False,
        "limits": ["No retrieval coverage or answer quality is scored in this stage.",
            "Source grouping and questions are known development material.",
            "TIME/LINKS/FULL treatments, reranking and generation remain separate stages.",
            "CURRENT is an editorial snapshot control; historical editorial notes remain in its full files.",
            "No dates inferred from questions and no missing end bound treated as infinite."]})
    if output.exists():
        raise FileExistsError("Concurrent E0 publication appeared; preserved staging")
    os.rename(staging, output)
    print(json.dumps(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("inventory-root", "flat", "policy", "queries", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    prepare(args.inventory_root, args.flat, args.policy, args.queries, args.output)
