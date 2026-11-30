"""Pack CURRENT/MULTI/LINKS diagnostics using frozen BGE candidates and typed sources.

TIME/FULL await independently reviewed temporal bindings. This stage reads no gold.
"""

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from atenex_nova.legal_evidence.application.build_bundle import build_bundle
from atenex_nova.legal_evidence.infrastructure.file_generation_store import (
    FileGenerationStore,
)
from atenex_nova.legal_evidence.infrastructure.json_inventory import (
    load_active_inventory,
)
from build_legal_dev_experiment import QWEN_REV
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_e0_candidates import validate_flat_records, validate_queries


def attach_reviewed_anchors(roots, inventory, anchor_ids):
    """Source-overlap attachment is retrieval structure, never a legal relation."""
    ordered, attachments = [], []
    for root_id in roots:
        root = inventory[root_id]
        ordered.append(root_id)
        for aid in sorted(anchor_ids):
            anchor = inventory[aid]
            if ((anchor.version.source_sha256, anchor.extraction_id) ==
                    (root.version.source_sha256, root.extraction_id)
                    and max(anchor.start, root.start) < min(anchor.end, root.end)):
                ordered.append(aid)
                attachments.append({"window_id": root_id, "anchor_id": aid,
                                    "kind": "exact_source_interval_overlap"})
    return list(dict.fromkeys(ordered)), attachments


def render(passages):
    return "\n\n".join(f"[{p.id}] fuente={p.version.source_sha256} páginas={p.page_start}-{p.page_end}\n{p.text}"
                       for p in passages)


def execute(rank_root, inventory_root, output, budget=3000):
    from transformers import AutoTokenizer

    if output.exists():
        raise FileExistsError("Preserve previous packing run")
    if budget < 1:
        raise ValueError("Budget must be positive")
    freeze_path = rank_root / "freeze-ranking-v1.json"
    freeze = json.loads(freeze_path.read_text())
    for name, expected in freeze["files"].items():
        if sha256(rank_root / name) != expected:
            raise ValueError("Frozen ranking artifact changed")
    manifest = json.loads((rank_root / "manifest.json").read_text())
    for name, expected in manifest["inputs_sha256"].items():
        if sha256(rank_root / name) != expected:
            raise ValueError("Frozen ranking input changed")
    completion = json.loads((rank_root / "completion.json").read_text())
    if completion["status"] != "Verified" or completion["manifest_sha256"] != sha256(rank_root / "manifest.json"):
        raise ValueError("Reranking not complete or identity changed")
    published = load_active_inventory(FileGenerationStore(inventory_root / "store"))
    inventory = {p.id: p for p in published.passages}
    publication = json.loads((inventory_root / "publication.json").read_text())
    origins_path = inventory_root / "source-origins.json"
    if sha256(origins_path) != publication["source_origins_sha256"]:
        raise ValueError("Source origin mapping changed")
    origins = json.loads(origins_path.read_text())
    if set(origins) != set(inventory):
        raise ValueError("Source origin identities differ from inventory")
    multi_dataset = json.loads((rank_root / "MULTI/dataset.json").read_text())
    validate_flat_records(multi_dataset["passages"], inventory, origins)
    # Validate both boundaries before producing any output, even if an upstream
    # receipt was reissued with answer/date fields attached to a question.
    datasets = {base: json.loads((rank_root / base / "dataset.json").read_text())
                for base in ("CURRENT", "MULTI")}
    for dataset in datasets.values():
        validate_queries(dataset["cases"])
        if dataset["dataset_version"] != "e0-candidates-" + digest({
                k: v for k, v in dataset.items() if k != "dataset_version"}):
            raise ValueError("Candidate dataset identity changed")
        if (dataset["snapshot_id"], dataset["generation_id"]) != (
                published.reference.snapshot_id, published.reference.id):
            raise ValueError("Candidate inventory belongs to another generation")
    if datasets["CURRENT"]["cases"] != datasets["MULTI"]["cases"]:
        raise ValueError("Candidate arms have different questions")
    multi_passages = {p["id"]: p for p in multi_dataset["passages"]}
    if any(p != multi_passages.get(p["id"]) for p in datasets["CURRENT"]["passages"]):
        raise ValueError("Editorial passages differ from immutable flat sources")
    anchors = {pid for pid, origin in origins.items() if origin["kind"] == "reviewed_source_anchor"}
    tokenizer = AutoTokenizer.from_pretrained("Qwen/Qwen3-Reranker-0.6B", revision=QWEN_REV, local_files_only=True)
    count = lambda ps: len(tokenizer.encode(render(ps), add_special_tokens=False))
    inputs = {str(rank_root / "manifest.json"): sha256(rank_root / "manifest.json"),
              str(freeze_path): sha256(freeze_path),
              str(rank_root / "completion.json"): sha256(rank_root / "completion.json"),
              str(origins_path): sha256(origins_path)}
    totals = {}
    for arm, base, expand in (("E0-CURRENT", "CURRENT", False), ("E0-MULTI", "MULTI", False),
                              ("E0-LINKS", "MULTI", True)):
        dataset = datasets[base]
        rank_manifest = json.loads((rank_root / base / "manifest-rank-BGE.json").read_text())
        inputs[str(rank_root / base / "manifest-rank-BGE.json")] = sha256(rank_root / base / "manifest-rank-BGE.json")
        totals[arm] = {"bundles": 0, "passages": 0, "relations": 0, "issues": 0}
        for query in dataset["cases"]:
            path = rank_root / base / "rankings/BGE" / (query["id"] + ".json")
            ranking = json.loads(path.read_text())
            pool = json.loads((rank_root / base / "pools" / (query["id"] + ".json")).read_text())
            roots = [row["passage_id"] for row in ranking["ranking"]]
            if (ranking["status"] != "ok" or ranking["run_hash"] != digest(rank_manifest)
                    or ranking["case_id"] != query["id"] or ranking["config_id"] != "BGE"
                    or ranking["candidate_pool_hash"] != digest(pool["candidates"])
                    or set(roots) != {row["passage_id"] for row in pool["candidates"]}
                    or len(roots) != len(set(roots))
                    or not all(math.isfinite(row["score"]) for row in ranking["ranking"])):
                raise ValueError("Ranking identity, candidate set or scores changed")
            inputs[str(path)] = sha256(path)
            candidates, attachments = attach_reviewed_anchors(roots, inventory, anchors) if expand else (roots, [])
            bundle = build_bundle(query_id=query["id"], snapshot_id=published.reference.snapshot_id,
                generation_id=published.reference.id, candidates=candidates, inventory=inventory,
                relations=published.relations if expand else (), expand=expand,
                count_tokens=count, tokenizer_id="Qwen/Qwen3-Reranker-0.6B@" + QWEN_REV,
                token_budget=budget, max_depth=3, max_nodes=512)
            atomic_json(output / arm / (query["id"] + ".json"), {
                "query": query, "arm": arm, "bundle": json.loads(bundle.canonical_json()),
                "bundle_hash": bundle.content_hash, "evidence_rendered": render(bundle.passages),
                "ranked_root_ids": roots, "structural_attachments": attachments,
                "temporal_treatment_active": False, "dates_inferred_from_question": False})
            totals[arm]["bundles"] += 1
            totals[arm]["passages"] += len(bundle.passages)
            totals[arm]["relations"] += len(bundle.relations)
            totals[arm]["issues"] += len(bundle.issues)
    atomic_json(output / "manifest.json", {
        "status": "Verified", "scope": "Three-arm E0 bundle preparation; no quality result",
        "inputs": inputs, "code_sha256": sha256(Path(__file__)), "totals": totals,
        "token_budget": budget, "max_depth": 3, "max_nodes": 512,
        "attachment_rule": "Every reviewed anchor overlapping a ranked flat window from the identical source/extraction; no query-specific attachment or gold.",
        "packing_rule": "Window first, then its overlapping reviewed anchors in ID order; graph expansion occurs from anchor candidates. Whole dependency group preferred, root fallback and explicit gaps.",
        "dates": "No implicit dates. Existing unknown temporal windows remain unknown for all three arms.",
        "pending_arms": ["E0-TIME", "E0-FULL"], "generation_executed": False,
        "limitations": ["Reviewed graph/anchors come from known development source analysis.",
            "Overlapping windows/anchors may duplicate text and consume budget; tokens counted exactly with one serialization.",
            "Unavailable relation targets and provenance or dependencies outside packing remain explicit.",
            "Three preparations do not complete the five-arm evaluation or prove quality."]})
    print(json.dumps(totals))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("rank-root", "inventory-root", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--budget", type=int, default=3000)
    args = parser.parse_args()
    execute(args.rank_root, args.inventory_root, args.output, args.budget)
