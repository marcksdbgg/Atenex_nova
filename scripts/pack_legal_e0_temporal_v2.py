"""Pack E0 v2 configurations: governing event, conservative version filter, resolved relations.

Sealed configuration IDs keep their meaning: ``E0-LINKS``, ``E0-TIME`` and ``E0-FULL``
are replayed here with the unchanged v1 code and must reproduce the frozen bundles
byte for byte before any v2 result is written. New behaviour lives only under new IDs.
This stage reads no answer reference: case dates come from a gold-free projection.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from build_legal_dev_experiment import QWEN_REV
from compile_legal_temporal_registry import pinned_files
from legal_experiment_core import digest
from legal_temporal_context import reviewed_temporal_context
from legal_temporal_v2 import (
    case_selection,
    registry_bindings,
    render_temporal_v2,
    validate_case_inputs,
)
from pack_legal_e0_structural import attach_reviewed_anchors, render
from pack_legal_e0_temporal import attach_temporal_proofs, render_temporal
from prepare_legal_corpus import atomic_json, sha256
from resolve_legal_e0_relation_targets import load_resolved_relations

from atenex_nova.legal_evidence.application.build_bundle import build_bundle
from atenex_nova.legal_evidence.domain.models import TemporalReference
from atenex_nova.legal_evidence.domain.temporal_resolution import (
    ABLATION_ALL_EVENTS,
    ABLATION_NAIVE_FACT,
    CONSERVATIVE,
    decide_passage,
    resolve_candidates,
)
from atenex_nova.legal_evidence.infrastructure.file_generation_store import (
    FileGenerationStore,
)
from atenex_nova.legal_evidence.infrastructure.json_inventory import (
    load_active_inventory,
)

# base: frozen structural arm that supplies the ranked roots; temporal: None | "v1" | "v2".
CONFIGURATIONS = {
    "E0-LINKS": {"base": "E0-LINKS", "expand": True, "temporal": None, "relations": "frozen",
                 "replays": "structural"},
    "E0-TIME": {"base": "E0-MULTI", "expand": False, "temporal": "v1", "relations": "frozen",
                "replays": "temporal"},
    "E0-FULL": {"base": "E0-LINKS", "expand": True, "temporal": "v1", "relations": "frozen",
                "replays": "temporal"},
    "E0-LINKS-v2": {"base": "E0-LINKS", "expand": True, "temporal": None, "relations": "resolved"},
    "E0-TIME-v2": {"base": "E0-MULTI", "expand": False, "temporal": "v2", "relations": "frozen",
                   "policy": CONSERVATIVE},
    "E0-FULL-v2": {"base": "E0-LINKS", "expand": True, "temporal": "v2", "relations": "resolved",
                   "policy": CONSERVATIVE},
    # Decomposition and loss diagnostics; never recommended configurations.
    "E0-FULL-v2-DIAG-RELATIONS-ONLY": {"base": "E0-LINKS", "expand": True, "temporal": "v1",
                                       "relations": "resolved"},
    "E0-FULL-v2-DIAG-TEMPORAL-ONLY": {"base": "E0-LINKS", "expand": True, "temporal": "v2",
                                      "relations": "frozen", "policy": CONSERVATIVE},
    "E0-TIME-v2-ABL-NAIVE-FACT": {"base": "E0-MULTI", "expand": False, "temporal": "v2",
                                  "relations": "frozen", "policy": ABLATION_NAIVE_FACT},
    "E0-FULL-v2-ABL-NAIVE-FACT": {"base": "E0-LINKS", "expand": True, "temporal": "v2",
                                  "relations": "resolved", "policy": ABLATION_NAIVE_FACT},
    "E0-TIME-v2-ABL-ALL-EVENTS": {"base": "E0-MULTI", "expand": False, "temporal": "v2",
                                  "relations": "frozen", "policy": ABLATION_ALL_EVENTS},
    "E0-FULL-v2-ABL-ALL-EVENTS": {"base": "E0-LINKS", "expand": True, "temporal": "v2",
                                  "relations": "resolved", "policy": ABLATION_ALL_EVENTS},
}

def pack_case(*, arm, config, source, query_input, case_input, published, inventory, anchors,
              registry, bindings, relations, count_tokens_for, budget):
    """One bundle envelope. ``count_tokens_for(render_fn)`` returns a passage counter."""
    query = source["query"]
    roots = source["ranked_root_ids"]
    if len(roots) != len(set(roots)) or any(pid not in inventory for pid in roots):
        raise ValueError("Invalid frozen root sequence")
    expand = config["expand"]
    structural, structural_attachments = (
        attach_reviewed_anchors(roots, inventory, anchors) if expand else (roots, []))
    temporal = config["temporal"]
    row = {"query": query, "arm": arm}
    if temporal is None:
        candidates, renderer, extra = structural, render, {}
        excluded, fact_date, references = frozenset(), None, ()
    else:
        candidates, temporal_attachments = attach_temporal_proofs(structural, inventory, registry)
        extra = {"temporal_attachments": temporal_attachments}
        if temporal == "v1":
            def renderer(ps):
                return render_temporal(ps, registry, query_input)
            excluded, fact_date, references = frozenset(), None, ()
        else:
            policy = config["policy"]
            selection = case_selection(case_input, query_input)
            texts = {pid: p.text for pid, p in inventory.items()}
            # Decide over the whole generation so that expansion cannot re-admit a version.
            excluded = frozenset(
                pid for pid in inventory
                if decide_passage(pid, bindings.get(pid, ()), selection, text=texts[pid],
                                  policy=policy).action == "filter")
            resolution = resolve_candidates(candidates, bindings, selection, texts=texts, policy=policy)
            if set(resolution.filtered_ids) != excluded & set(candidates):
                raise ValueError("Candidate and generation-wide temporal decisions disagree")
            def renderer(ps):
                return render_temporal_v2(ps, registry, query_input, selection)
            primary = selection.primary if selection.filtering_enabled else None
            fact_date = primary.event_date if primary and primary.kind == "fact" else None
            references = () if primary is None else tuple(
                TemporalReference(pid, primary.kind, primary.event_date, (primary.basis_id,))
                for pid in sorted(set(candidates)) if any(b.has_interval for b in bindings.get(pid, ())))
            extra.update({
                "temporal_treatment": "v2", "temporal_policy": policy.id,
                "governing_event_selected": selection.filtering_enabled,
                "governing_event": selection.as_dict(),
                "hard_legal_filter_enabled": True,
                "hard_legal_filter_authorised_bindings": sum(
                    b.hard_filter_allowed and b.has_interval
                    for pid in candidates for b in bindings.get(pid, ())),
                "hard_legal_filter_removed_candidates": list(resolution.filtered_ids),
                "hard_legal_filter_removed_in_generation": sorted(excluded),
                "temporal_decisions": [d.as_dict() for d in resolution.decisions
                                       if d.action != "keep"],
                "temporal_issues": [list(i) for i in resolution.issues]})
    count = count_tokens_for(renderer)
    if count(()) > budget:
        raise ValueError("Annotated question/limits alone exceed shared evidence budget")
    bundle = build_bundle(
        query_id=query["id"], snapshot_id=published.reference.snapshot_id,
        generation_id=published.reference.id, candidates=candidates, inventory=inventory,
        relations=relations if expand else (), expand=expand, count_tokens=count,
        tokenizer_id="Qwen/Qwen3-Reranker-0.6B@" + QWEN_REV, token_budget=budget,
        max_depth=3, max_nodes=512, fact_date=fact_date, temporal_references=references,
        temporally_excluded=excluded)
    row.update({"bundle": json.loads(bundle.canonical_json()), "bundle_hash": bundle.content_hash,
                "evidence_rendered": renderer(bundle.passages), "ranked_root_ids": roots,
                "structural_attachments": structural_attachments})
    if temporal is None:
        row.update({"temporal_treatment_active": False, "dates_inferred_from_question": False})
    else:
        visible, diagnostics = reviewed_temporal_context(registry, bundle.passages)
        row.update({"temporal_attachments": extra.pop("temporal_attachments"),
                    "temporal_visible": visible,
                    "temporal_diagnostics_not_generator_context": diagnostics})
    return row, extra, bundle


def execute(structural_root, structural_pin, temporal_root, temporal_pin, inventory_root,
            registry_path, registry_pin, question_path, question_freeze, question_pin,
            case_inputs_path, resolutions_path, output, budget=3000, arms=None):
    from transformers import AutoTokenizer

    if output.exists():
        raise FileExistsError("Preserve prior v2 packing")
    pinned_files(structural_root / "freeze-v1.json", structural_pin)
    pinned_files(temporal_root / "freeze-v1.json", temporal_pin)
    question_receipt = pinned_files(question_freeze, question_pin)
    if (sha256(registry_path) != registry_pin or question_receipt["files"].get(
            str(question_path.relative_to(question_freeze.parent))) != sha256(question_path)):
        raise ValueError("Registry or question annotations differ from pinned receipt")
    registry = json.loads(registry_path.read_text())
    if registry["registry_id"] != "temporal-registry-" + digest(
            {k: v for k, v in registry.items() if k != "registry_id"}):
        raise ValueError("Registry content identity changed")
    for name, checksum in registry["inputs"].items():
        if sha256(Path(name)) != checksum:
            raise ValueError("Registry input changed after compilation")
    question_inputs = json.loads(question_path.read_text())
    if question_inputs["question_only"] is not True or question_inputs["answer_gold"] is not False:
        raise ValueError("Question projection is not question-only")
    queries = {q["case_id"]: q for q in question_inputs["cases"]}
    case_inputs = validate_case_inputs(json.loads(case_inputs_path.read_text()))
    if set(case_inputs) != set(queries):
        raise ValueError("Case temporal inputs and annotated questions differ")
    published = load_active_inventory(FileGenerationStore(inventory_root / "store"))
    if (published.reference.snapshot_id, published.reference.id) != (
            registry["snapshot_id"], registry["inventory_generation_id"]):
        raise ValueError("Temporal registry belongs to another inventory")
    inventory = {p.id: p for p in published.passages}
    origins_path = inventory_root / "source-origins.json"
    publication = json.loads((inventory_root / "publication.json").read_text())
    if sha256(origins_path) != publication["source_origins_sha256"]:
        raise ValueError("Source origin mapping changed")
    anchors = {pid for pid, origin in json.loads(origins_path.read_text()).items()
               if origin["kind"] == "reviewed_source_anchor"}
    resolved = load_resolved_relations(resolutions_path, published)
    relation_sets = {"frozen": published.relations, "resolved": resolved.relations}
    bindings = registry_bindings(registry, published.passages)
    tokenizer = AutoTokenizer.from_pretrained("Qwen/Qwen3-Reranker-0.6B", revision=QWEN_REV,
                                              local_files_only=True)

    def count_tokens_for(renderer):
        return lambda ps: len(tokenizer.encode(renderer(ps), add_special_tokens=False))

    inputs = {str(p): sha256(p) for p in (
        structural_root / "freeze-v1.json", temporal_root / "freeze-v1.json", registry_path,
        question_path, question_freeze, origins_path, case_inputs_path, resolutions_path)}
    selected_arms = list(arms or CONFIGURATIONS)
    totals, replay = {}, {}
    for arm in selected_arms:
        config = CONFIGURATIONS[arm]
        paths = sorted((structural_root / config["base"]).glob("*.json"))
        if {p.stem for p in paths} != set(queries):
            raise ValueError("Question coverage differs from structural arms")
        totals[arm] = {"bundles": 0, "passages": 0, "relations": 0, "governing_event_selected": 0,
                       "removed_candidates": 0, "flagged_candidates": 0, "authorised_bindings": 0}
        for path in paths:
            source = json.loads(path.read_text())
            q = queries[source["query"]["id"]]
            if q["question"] != source["query"]["question"]:
                raise ValueError("Annotated question differs from frozen retrieval question")
            row, extra, bundle = pack_case(
                arm=arm, config=config, source=source, query_input=q,
                case_input=case_inputs[q["case_id"]], published=published, inventory=inventory,
                anchors=anchors, registry=registry, bindings=bindings,
                relations=relation_sets[config["relations"]], count_tokens_for=count_tokens_for,
                budget=budget)
            if "replays" in config:
                frozen_root = structural_root if config["replays"] == "structural" else temporal_root
                frozen = json.loads((frozen_root / arm / path.name).read_text())
                if (frozen["bundle_hash"] != row["bundle_hash"]
                        or frozen["evidence_rendered"] != row["evidence_rendered"]
                        or frozen["bundle"] != row["bundle"]):
                    raise ValueError(f"Sealed configuration {arm} no longer reproduces {path.stem}")
                replay[arm] = replay.get(arm, 0) + 1
            if config["temporal"] == "v1":
                row.update({"query_input_sha256": sha256(question_path),
                            "registry_id": registry["registry_id"], "temporal_treatment_active": True,
                            "hard_legal_filter_active": False, "governing_event_selected": False,
                            "valid_time_overwritten": False, "dates_inferred_from_question": False})
            elif config["temporal"] == "v2":
                row.update({"query_input_sha256": sha256(question_path),
                            "case_inputs_sha256": sha256(case_inputs_path),
                            "registry_id": registry["registry_id"], "temporal_treatment_active": True,
                            "valid_time_overwritten": False, "dates_inferred_from_question": False,
                            **extra})
                totals[arm]["governing_event_selected"] += extra["governing_event_selected"]
                totals[arm]["removed_candidates"] += len(extra["hard_legal_filter_removed_candidates"])
                totals[arm]["flagged_candidates"] += len(extra["temporal_decisions"]) - len(
                    extra["hard_legal_filter_removed_candidates"])
                totals[arm]["authorised_bindings"] += extra["hard_legal_filter_authorised_bindings"]
            row["relations_source"] = config["relations"] if config["expand"] else "not_expanded"
            row["envelope_hash"] = digest(row)
            atomic_json(output / arm / path.name, row)
            totals[arm]["bundles"] += 1
            totals[arm]["passages"] += len(bundle.passages)
            totals[arm]["relations"] += len(bundle.relations)
    atomic_json(output / "manifest.json", {
        "status": "Implemented", "inputs": inputs,
        "code": {n: sha256(Path(__file__).with_name(n)) for n in (
            Path(__file__).name, "legal_temporal_v2.py", "legal_temporal_context.py",
            "pack_legal_e0_temporal.py", "pack_legal_e0_structural.py",
            "resolve_legal_e0_relation_targets.py")},
        "configurations": {arm: {k: (v.id if k == "policy" else v)
                                 for k, v in CONFIGURATIONS[arm].items()} for arm in selected_arms},
        "sealed_replay_byte_identical": replay, "totals": totals, "token_budget": budget,
        "tokenizer_revision": QWEN_REV,
        "relation_resolution": {"resolved": list(resolved.resolved),
                                "located_outside_generation": list(resolved.located_outside_generation),
                                "unresolved": list(resolved.unresolved)},
        "selection": "Governing event from case fact_date/facts; question mentions are alternatives only",
        "filter_rule": "Remove only when a reviewed, authorised, complete-scope interval with a known "
                       "regime excludes every accepted candidate event; otherwise flag",
        "generation_executed": False, "answer_quality_evaluated": False, "gold_read": False,
        "held_out": False,
        "limitations": [
            "Registry v1 authorises no hard filter and has no end dates or regimes",
            "Ablation and diagnostic IDs are measurements, not recommended configurations",
            "Relation targets were resolved by one automated pass; independent review Planned"]})
    print(json.dumps(totals))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("structural-root", "temporal-root", "inventory-root", "registry", "question-inputs",
                 "question-freeze", "case-inputs", "resolutions", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("structural-pin", "temporal-pin", "registry-pin", "question-pin"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--budget", type=int, default=3000)
    parser.add_argument("--arm", action="append")
    args = parser.parse_args()
    execute(args.structural_root, args.structural_pin, args.temporal_root, args.temporal_pin,
            args.inventory_root, args.registry, args.registry_pin, args.question_inputs,
            args.question_freeze, args.question_pin, args.case_inputs, args.resolutions,
            args.output, args.budget, args.arm)
