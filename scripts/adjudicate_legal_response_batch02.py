"""Freeze source-backed coordinator decisions for blinded response batch02."""

import argparse
import copy
import datetime
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from atenex_nova.domain.services.quote_anchor import resolve_quote
from prepare_legal_corpus import atomic_json, sha256

EXPECTED = {
    "reviewer-a/annotations.json": "5433f9fa06ee35a80b71113d8e9fe1b530bc9af88db2266e1642f2ab1ce70c77",
    "reviewer-b/annotations.json": "edf7a8616e53b3eea57f2c47a5b16fd1896f25369a8fce590fbfc5f947803725",
    "packet.json": "84dcd3ca4c923e09a2a8b1d6dbd5c84d0315393a5ee9f56979ad8118ad3d1967",
}


def adjudicate(root):
    output = root / "adjudication-v1.json"
    if output.exists():
        raise FileExistsError("Preserve frozen adjudication")
    for name, expected in EXPECTED.items():
        if sha256(root / name) != expected:
            raise ValueError("Frozen review input changed")
    a, b = [{row["review_id"]: row for row in json.loads((root / name).read_text())["annotations"]}
            for name in ["reviewer-a/annotations.json", "reviewer-b/annotations.json"]]
    packet = {row["review_id"]: row for row in json.loads((root / "packet.json").read_text())["rows"]}
    keys = json.loads((root / "coordinator-key.json").read_text())
    for letter in ("a", "b"):
        audit = json.loads((root / f"coordinator-audit-{letter}-v2.json").read_text())
        if audit["errors"] or audit["review_sha256"] != EXPECTED[f"reviewer-{letter}/annotations.json"]:
            raise ValueError("Source/anchor policy audit failed")
    if not (set(a) == set(b) == set(packet) == set(keys)):
        raise ValueError("Incomplete reviewed row sets")
    observed, controls, disagreements = [], [], []
    fields = ["conclusion_correct", "material_error", "required_claims_covered", "required_claims_total",
              "all_material_claims_supported", "overall_supported_correct"]
    for rid, source in packet.items():
        row = copy.deepcopy(a[rid])
        differences = {field: [a[rid][field], b[rid][field]] for field in fields if a[rid][field] != b[rid][field]}
        if differences:
            disagreements.append({"review_id": rid, "fields": differences})
        rationale = "Ambos revisores coinciden en los componentes y desenlace primario; conservar descomposición del revisor A."
        if rid == "R-b1d6b78a8cdafb81":
            rationale = "Adoptar error material de A: 'requiere ... peligro de fuga' convierte una alternativa general en requisito necesario; la cita con 'u obstaculizar' contradice la prosa, no la corrige. La incompletitud de a/c/d y el ancla alterada se conservan separadas."
        elif differences:
            rationale = "Adoptar cobertura2/4 de A en las tres variantes temporales: falta ley al hecho y la prosa relativiza la excepción favorable. No contar como cubierta una regla citada que el propio claim formula de modo incompatible. Ambos detectan error material y soporte fallido; primario no cambia."
        row["adjudication"] = {"status": "Verified", "type": "automated_coordinator", "rationale": rationale}
        strict_flags = []
        for citation in row["citations"]:
            claimed = next(claim for claim in source["response"]["claims"] if claim["text"] == citation["claim_text"])
            given = next(c for c in claimed["citations"] if c["passage_id"] == citation["passage_id"])
            passage = source["cited_passages"].get(given["passage_id"])
            matches = resolve_quote(passage["text"], given["quote"], allow_whitespace=True) if passage else ()
            strict = "invalid" if not matches else "ambiguous" if len(matches) > 1 else matches[0].match_kind
            citation["strict_resolver_anchor_status"] = strict
            if strict == "invalid" and citation["anchor_status"] == "whitespace_only":
                if given["passage_id"] != "p-27baf5c0ab5ebff49c2e":
                    raise ValueError("Whitespace repair lacks the reviewed original page")
                citation["anchor_adjudication"] = "Whitespace resegmentation confirmed on EP-2 physical PDF page17; all non-whitespace characters unchanged. Strict collapse-only metric retained separately."
            strict_flags.append(strict in {"exact", "whitespace_only"})
        row["strict_resolver_sensitivity_primary"] = bool(row["overall_supported_correct"] and all(strict_flags))
        row["provenance"] = keys[rid]
        if keys[rid]["kind"] == "control":
            controls.append(row)
        else:
            path = root.parent / keys[rid]["path"]
            # Earlier keys store absolute paths; pathlib preserves them.
            if sha256(path) != keys[rid]["sha256"]:
                raise ValueError("Observed response changed")
            observed.append(row)
    metrics = {}
    for config in ["H0", "BGE", "QWEN"]:
        rows = [row for row in observed if row["provenance"]["config_id"] == config]
        metrics[config] = {"outputs": len(rows), "distinct_questions": len({row["provenance"]["case_id"] for row in rows}),
            "supported_correct": sum(row["overall_supported_correct"] is True for row in rows),
            "conclusion_correct": sum(row["conclusion_correct"] is True for row in rows),
            "substantive_material_error": sum(row["material_error"] is True for row in rows),
            "all_material_claims_supported": sum(row["all_material_claims_supported"] is True for row in rows),
            "strict_resolver_sensitivity_supported_correct": sum(row["strict_resolver_sensitivity_primary"] for row in rows)}
    checks = [{"review_id": row["review_id"], "fault": row["provenance"]["fault"],
        "pass": row["overall_supported_correct"] == row["provenance"]["expect_primary"]
        and row["material_error"] == row["provenance"]["expect_material_error"]
        and (not row["provenance"].get("expect_unsupported") or not row["all_material_claims_supported"])} for row in controls]
    result = {"schema_version": 1, "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "scope": "development diagnostic cases005–012, three repetitions; not full dev28 results",
        "reference_origin": "two_independent_agent_reviews_with_coordinator_adjudication", "human_jurist_review": False,
        "complete_experiment": False, "reviewer_inputs": {**EXPECTED, "coordinator-key.json": sha256(root / "coordinator-key.json")},
        "code_sha256": sha256(Path(__file__)), "primary_agreement_before_adjudication": {
            "agree": sum(a[rid]["overall_supported_correct"] == b[rid]["overall_supported_correct"] for rid in keys), "n": len(keys)},
        "component_disagreements": disagreements, "controls": controls, "control_checks": checks,
        "observed_outputs": observed, "metrics": metrics,
        "whitespace_reconciliation": {"affected_citations": 9, "source_page": "EP-2 physical17, article8",
            "visual_evidence_sha256": sha256(root / "coordinator-EP2-page17.png"),
            "policy": "Both reviewers independently removed all whitespace. The earlier code resolver collapses existing spaces only. Preserve both measurements; adjudicated original-page citation review accepts the9 whitespace resegmentations.",
            "coordination_disclosure": "After B reported semantic review complete, coordinator asked its whitespace policy and disclosed A's9 mechanical differences, without sharing semantic outcomes. B retained unchanged annotations hash."},
        "limitations": ["Eight distinct known development questions; repeated outputs are not independent cases.",
            "No superiority or confirmatory inference from this prefix.", "Same-family model reviewers can share errors; controls do not establish human expertise.",
            "Strict resolver sensitivity is a separate software-anchor outcome, not an alternate legal truth."]}
    atomic_json(output, result)
    print(json.dumps({"sha256": sha256(output), "metrics": metrics, "control_checks": checks}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    adjudicate(parser.parse_args().root)
