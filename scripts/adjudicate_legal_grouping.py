"""Freeze reviewed development grouping; never infer independent sample size."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pair(edge: dict) -> tuple[str, str]:
    return tuple(sorted((edge["left"], edge["right"])))


def components(ids: set[str], edges: list[dict]) -> list[list[str]]:
    graph = {key: set() for key in ids}
    for edge in edges:
        left, right = pair(edge)
        if left == right or left not in ids or right not in ids:
            raise ValueError("Unknown or reflexive grouping edge")
        graph[left].add(right)
        graph[right].add(left)
    remaining = set(ids)
    result = []
    while remaining:
        pending = [min(remaining)]
        group = set()
        while pending:
            key = pending.pop()
            if key in group:
                continue
            group.add(key)
            pending.extend(graph[key] - group)
        remaining -= group
        result.append(sorted(group))
    return sorted(result, key=lambda group: (-len(group), group))


def run(root: Path, decisions_path: Path, output: Path) -> dict:
    paths = {
        "dataset": root / "review/normalized-development-240-v1.json",
        "mechanical": root / "review/overlap-240-v1.json",
        "a": root / "review/semantic-grouping-240/reviewer-a/semantic-grouping.json",
        "b": root / "review/semantic-grouping-240/reviewer-b/semantic-grouping.json",
    }
    decisions = json.loads(decisions_path.read_text())
    for key, path in paths.items():
        if sha(path) != decisions["input_sha256"][key]:
            raise ValueError(f"Frozen input changed: {key}")
    dataset, mechanical, a, b = [json.loads(p.read_text()) for p in paths.values()]
    cases = {c["id"]: c for c in dataset["cases"]}
    units = {u["id"]: u for u in dataset["evidence_units"]}
    if len(cases) != 240 or len(units) != 369:
        raise ValueError("Wrong development dataset")
    for source in dataset["sources"]:
        if sha(Path(source["source_path"])) != source["source_sha256"]:
            raise ValueError("Original source changed")
    # Both independently supplied evidence registries must match the frozen input.
    if a["evidence_index"] != dataset["evidence_units"]:
        raise ValueError("Reviewer A evidence drift")
    mechanical_a = a["edge_reviews_and_proposals"][:135]
    mechanical_b = b["mechanical_bridge_audit"]
    if len(mechanical["edges"]) != 135 or len(mechanical_b) != 135:
        raise ValueError("Incomplete mechanical review")
    rows = []
    agreement = Counter()
    used_overrides = set()
    for index, (ae, be, original) in enumerate(
        zip(mechanical_a, mechanical_b, mechanical["edges"], strict=True)
    ):
        if (ae["original_mechanical_edge_index"] != index
                or be["edge_index"] != index
                or pair(ae) != pair(be) or pair(ae) != pair(original)):
            raise ValueError("Mechanical review identity mismatch")
        for key, quote in ae["question_quotes"].items():
            if cases[key]["question"] != quote:
                raise ValueError("Question quote drift")
        av = ae["recommendation"] == "keep_together"
        bv = be["retain_in_operative_filtered_diagnostic"]
        agreement[f"A_{av}_B_{bv}"] += 1
        override = decisions["mechanical_overrides"].get(ae["edge_id"])
        if av != bv and override is None:
            raise ValueError("Unresolved mechanical disagreement")
        if override:
            used_overrides.add(ae["edge_id"])
        rows.append({
            "id": ae["edge_id"], "left": ae["left"], "right": ae["right"],
            "origin": "mechanical", "operative_keep": override["keep"] if override else av,
            "conservative_keep": True,
            "reason": override["reason"] if override else ae["rationale"],
            "evidence_unit_ids": ae["evidence_unit_ids"],
            "reviewer_a": ae, "reviewer_b": be,
        })
    if used_overrides != set(decisions["mechanical_overrides"]):
        raise ValueError("Unused mechanical decision")
    proposals = {}
    for origin, values in [
        ("A", a["edge_reviews_and_proposals"][135:]),
        ("B", b["additional_recommended_edges"]),
        ("B-candidate", b["candidate_edges_not_in_strict_union"]),
    ]:
        for edge in values:
            proposals.setdefault(pair(edge), []).append({"origin": origin, "proposal": edge})
    manual = {tuple(row["pair"]): row for row in decisions["semantic_decisions"]}
    if set(manual) != set(proposals):
        raise ValueError("Every semantic proposal needs an explicit decision")
    for index, (key, reviews) in enumerate(sorted(proposals.items()), 1):
        decision = manual[key]
        unit_ids = sorted({u for r in reviews for u in r["proposal"]["evidence_unit_ids"]})
        rows.append({
            "id": f"S{index:03}", "left": key[0], "right": key[1],
            "origin": "semantic", "operative_keep": decision["keep"],
            "conservative_keep": True, "reason": decision["reason"],
            "evidence_unit_ids": unit_ids, "reviews": reviews,
        })
    for row in rows:
        for unit_id in row["evidence_unit_ids"]:
            if unit_id not in units:
                raise ValueError("Unknown evidence unit")
        row["question_quotes"] = {k: cases[k]["question"] for k in pair(row)}
    graphs = {}
    for name, edges in [
        ("mechanical_original", mechanical["edges"]),
        ("operative_adjudicated", [r for r in rows if r["operative_keep"]]),
        ("conservative_all_proposals", rows),
    ]:
        groups = components(set(cases), edges)
        graphs[name] = {
            "edge_count": len(edges), "component_count": len(groups),
            "largest_component": len(groups[0]), "components": groups,
        }
    result = {
        "schema_version": 1, "status": "Verified",
        "scope": "Automated development grouping adjudication over reviewed candidate edges",
        "dataset_role": "development", "human_jurist_review": False,
        "held_out_test_created": False, "independent_case_count": None,
        "semantic_pair_search_exhaustive": False,
        "input_sha256": decisions["input_sha256"],
        "decision_file_sha256": sha(decisions_path), "code_sha256": sha(Path(__file__)),
        "case_count": len(cases), "mechanical_agreement": dict(agreement),
        "mechanical_agreement_fraction": sum(v for k, v in agreement.items()
                                              if k in {"A_True_B_True", "A_False_B_False"}) / 135,
        "edge_decisions": rows, "graphs": graphs,
        "evidence_units": [units[k] for k in sorted({u for r in rows for u in r["evidence_unit_ids"]})],
        "limitations": [
            "Components are grouping constraints, not independent statistical units or paraphrase cliques.",
            "Conservative graph retains generic overlap and uncertain proposals to expose grouping sensitivity.",
            "No split or benchmark score is changed. Known development cases cannot become held-out test.",
            "Candidate discovery was bounded reading, not exhaustive all-pairs annotation; missing edges remain possible.",
            "Coordinator reviewed supplied textual evidence; original hashes checked, no new full-PDF visual audit.",
        ],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x") as handle:
        handle.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return {key: {k: v for k, v in value.items() if k != "components"}
            for key, value in graphs.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("decisions", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(run(args.root, args.decisions, args.output), indent=2))
