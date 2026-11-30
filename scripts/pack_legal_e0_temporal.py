"""Prepare TIME/FULL with proof-backed temporal context and an inclusive budget.

This documentary treatment retrieves temporal support without selecting a governing
law/event or hard-filtering unknown legal lifetimes. It reads no answer reference.
"""

import argparse
import json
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
from compile_legal_temporal_registry import pinned_files
from legal_experiment_core import digest
from legal_temporal_context import (
    choose_unit_cover,
    interval_matches,
    question_temporal_projection,
    reviewed_temporal_context,
)
from pack_legal_e0_structural import attach_reviewed_anchors, render
from prepare_legal_corpus import atomic_json, sha256

LIMITS = {
    "scope": "Documentary dates and formal candidates only; not governing law or continuous validity.",
    "end_status": "unknown", "case_applicability": "unknown", "governing_event": "unknown",
    "scope_of_each_date": "Only its exact subject intersections; never the whole passage, PDF or quoted instrument.",
    "conditions": "Full source conditions/exceptions remain required. Publication, edition, formal onset, operation and case events differ.",
    "citation_rule": "Cite source passages, not these annotations. No case favorability or release decision is supplied.",
}


def render_temporal(passages, registry, query_input):
    visible, _ = reviewed_temporal_context(registry, passages)
    context = {"limits": LIMITS, "question_data": question_temporal_projection(query_input),
               "documentary_dates": visible}
    return render(passages) + "\n\nCONTEXTO TEMPORAL:\n" + json.dumps(context, ensure_ascii=False, separators=(",", ":"))


def attach_temporal_proofs(candidates, inventory, registry):
    """Deterministic support retrieval by exact subject overlap, never query gold.

    Existing roots stay first. All complete reviewed units are offered afterward;
    the final context still suppresses any assertion whose proof did not fit.
    """
    units = {u["unit_id"]: u for u in registry["evidence_units"]}
    required = {uid for g in registry["groups"] for uid in g["required_all_of_unit_ids"]}
    covers = {uid: choose_unit_cover(units[uid], tuple(inventory.values())) for uid in required}
    ordered, attachments = [], []
    for pid in candidates:
        ordered.append(pid)
        for group in registry["groups"]:
            if not interval_matches(units[group["subject_unit_id"]], [inventory[pid]]):
                continue
            missing = [uid for uid in group["required_all_of_unit_ids"] if covers[uid] is None]
            proof_ids = list(dict.fromkeys(p for uid in group["required_all_of_unit_ids"] for p in (covers[uid] or [])))
            ordered.extend(proof_ids)
            attachments.append({"root_id": pid, "group_id": group["group_id"], "proof_passage_ids": proof_ids,
                                "unavailable_unit_ids": missing, "kind": "temporal_documentary_support_retrieval"})
    return list(dict.fromkeys(ordered)), attachments


def execute(structural_root, structural_pin, inventory_root, registry_path, registry_pin,
            question_path, question_freeze, question_pin, output, budget=3000):
    from transformers import AutoTokenizer

    if output.exists():
        raise FileExistsError("Preserve prior temporal treatment")
    pinned_files(structural_root / "freeze-v1.json", structural_pin)
    question_receipt = pinned_files(question_freeze, question_pin)
    if (sha256(registry_path) != registry_pin or
            question_receipt["files"].get(str(question_path.relative_to(question_freeze.parent))) != sha256(question_path)):
        raise ValueError("Registry or question annotations differ from pinned receipt")
    registry = json.loads(registry_path.read_text())
    if registry["registry_id"] != "temporal-registry-" + digest({k: v for k, v in registry.items() if k != "registry_id"}):
        raise ValueError("Registry content identity changed")
    # Revalidate the independent receipts and original sources, not a self-issued
    # registry status flag. The registry pin is supplied by the coordinator.
    for name, checksum in registry["inputs"].items():
        if sha256(Path(name)) != checksum:
            raise ValueError("Registry input changed after compilation")
    question_inputs = json.loads(question_path.read_text())
    if question_inputs["question_only"] is not True or question_inputs["answer_gold"] is not False:
        raise ValueError("Question projection is not question-only")
    queries = {q["case_id"]: q for q in question_inputs["cases"]}
    if len(queries) != len(question_inputs["cases"]):
        raise ValueError("Duplicate annotated question")
    published = load_active_inventory(FileGenerationStore(inventory_root / "store"))
    if (published.reference.snapshot_id, published.reference.id) != (
            registry["snapshot_id"], registry["inventory_generation_id"]):
        raise ValueError("Temporal registry belongs to another inventory")
    inventory = {p.id: p for p in published.passages}
    origins_path = inventory_root / "source-origins.json"
    publication = json.loads((inventory_root / "publication.json").read_text())
    if sha256(origins_path) != publication["source_origins_sha256"]:
        raise ValueError("Source origin mapping changed")
    origins = json.loads(origins_path.read_text())
    anchors = {pid for pid, origin in origins.items() if origin["kind"] == "reviewed_source_anchor"}
    tokenizer = AutoTokenizer.from_pretrained("Qwen/Qwen3-Reranker-0.6B", revision=QWEN_REV, local_files_only=True)
    inputs = {str(p): sha256(p) for p in (
        structural_root / "freeze-v1.json", registry_path, question_path, question_freeze, origins_path)}
    totals = {}
    for arm, base, expand in (("E0-TIME", "E0-MULTI", False), ("E0-FULL", "E0-LINKS", True)):
        paths = sorted((structural_root / base).glob("*.json"))
        if {p.stem for p in paths} != set(queries):
            raise ValueError("Question coverage differs from structural arms")
        totals[arm] = {"bundles": 0, "passages": 0, "visible_temporal_groups": 0,
                       "cases_with_formal_candidate": 0, "missing_proof_groups": 0}
        for path in paths:
            source = json.loads(path.read_text())
            query = source["query"]
            q = queries[query["id"]]
            if q["question"] != query["question"]:
                raise ValueError("Annotated question differs from frozen retrieval question")
            inputs[str(path)] = sha256(path)
            roots = source["ranked_root_ids"]
            if len(roots) != len(set(roots)) or any(pid not in inventory for pid in roots):
                raise ValueError("Invalid frozen root sequence")
            structural, structural_attachments = attach_reviewed_anchors(roots, inventory, anchors) if expand else (roots, [])
            candidates, temporal_attachments = attach_temporal_proofs(structural, inventory, registry)
            count = lambda ps, query_input=q: len(tokenizer.encode(render_temporal(ps, registry, query_input), add_special_tokens=False))
            if count(()) > budget:
                raise ValueError("Annotated question/limits alone exceed shared evidence budget")
            bundle = build_bundle(query_id=query["id"], snapshot_id=published.reference.snapshot_id,
                generation_id=published.reference.id, candidates=candidates, inventory=inventory,
                relations=published.relations if expand else (), expand=expand, count_tokens=count,
                tokenizer_id="Qwen/Qwen3-Reranker-0.6B@" + QWEN_REV, token_budget=budget,
                max_depth=3, max_nodes=512)
            visible, diagnostics = reviewed_temporal_context(registry, bundle.passages)
            row = {"query": query, "arm": arm, "bundle": json.loads(bundle.canonical_json()),
                "bundle_hash": bundle.content_hash, "evidence_rendered": render_temporal(bundle.passages, registry, q),
                "ranked_root_ids": roots, "structural_attachments": structural_attachments,
                "temporal_attachments": temporal_attachments, "temporal_visible": visible,
                "temporal_diagnostics_not_generator_context": diagnostics,
                "query_input_sha256": sha256(question_path), "registry_id": registry["registry_id"],
                "temporal_treatment_active": True, "hard_legal_filter_active": False,
                "governing_event_selected": False, "valid_time_overwritten": False,
                "dates_inferred_from_question": False}
            row["envelope_hash"] = digest(row)
            atomic_json(output / arm / path.name, row)
            totals[arm]["bundles"] += 1
            totals[arm]["passages"] += len(bundle.passages)
            totals[arm]["visible_temporal_groups"] += len(visible)
            totals[arm]["cases_with_formal_candidate"] += any(v["formal_onset_candidate"] is not None for v in visible)
            totals[arm]["missing_proof_groups"] += len(diagnostics)
    atomic_json(output / "manifest.json", {"status": "Implemented", "inputs": inputs,
        "code": {n: sha256(Path(__file__).with_name(n)) for n in (
            Path(__file__).name, "legal_temporal_context.py", "compile_legal_temporal_registry.py", "pack_legal_e0_structural.py")},
        "totals": totals, "token_budget": budget, "tokenizer_revision": QWEN_REV,
        "counted_context": "Every passage, temporal annotation, question annotation and limit in evidence_rendered",
        "identity_route": "Independent pinned external exact-unit/role/block receipt; no whole-PDF identity propagation",
        "selection": "Source-overlap support retrieval in ranked-root order; no governing law/event or hard legal filter",
        "differences_from_structural_arms": ["Question temporal annotations consume evidence budget",
            "Temporal source support may add passages beyond ranked candidates", "All visible annotations require full proof units"],
        "generation_executed": False, "answer_quality_evaluated": False, "held_out": False,
        "limitations": ["Documentary temporal treatment is not completed legal applicability resolution",
            "Known development source annotations are reused; no held-out claim", "No E0 quality gate closed by bundle preparation"]})
    print(json.dumps(totals))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("structural-root", "inventory-root", "registry", "question-inputs", "question-freeze", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("structural-pin", "registry-pin", "question-pin"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--budget", type=int, default=3000)
    args = parser.parse_args()
    execute(args.structural_root, args.structural_pin, args.inventory_root, args.registry, args.registry_pin,
            args.question_inputs, args.question_freeze, args.question_pin, args.output, args.budget)
