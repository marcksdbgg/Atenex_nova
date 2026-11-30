"""Adjudicate four-depth C responses while preserving failures, unknowns and reused controls."""

import argparse
import copy
import datetime
import json
from pathlib import Path

from legal_adjudication_integrity import (
    validate_citation_semantics,
    validate_observed_identity,
)
from legal_controller_review_context import inspect_technical, validate_generator
from legal_e0_baseline_review_context import semantic_review
from prepare_legal_corpus import atomic_json, sha256
from run_legal_dev_experiment import GENERATOR

FIELDS = ("conclusion_correct", "material_error", "required_claims_covered", "required_claims_total",
          "all_material_claims_supported", "overall_supported_correct")


def primary(row):
    flags = [row["conclusion_correct"], None if row["material_error"] is None else not row["material_error"],
             row["all_material_claims_supported"],
             row["required_claims_covered"] == row["required_claims_total"]]
    return False if False in flags else None if None in flags else True


def apply_overrides(row, decision, required_count):
    """Coordinator decisions may change judgments, never source identities."""
    changes = decision.get("overrides", {})
    allowed = set(FIELDS) - {"required_claims_total", "overall_supported_correct"} | {"material_errors", "reason"}
    if not isinstance(changes, dict) or set(changes) - allowed:
        raise ValueError("Judgment overrides cannot change identities, citations or derived fields")
    row.update(changes)
    for field in ("conclusion_correct", "material_error", "all_material_claims_supported"):
        if row[field] is not None and type(row[field]) is not bool:
            raise ValueError("Judgment components must be bool or unknown")
    if (type(row["required_claims_covered"]) is not int or type(row["required_claims_total"]) is not int
            or row["required_claims_total"] != required_count
            or not 0 <= row["required_claims_covered"] <= required_count):
        raise ValueError("Invalid reference claim coverage")
    if (not isinstance(row["reason"], str) or not isinstance(row["material_errors"], list)
            or any(not isinstance(error, str) for error in row["material_errors"])):
        raise ValueError("Invalid judgment explanation")
    for number, changes in decision.get("citation_overrides", {}).items():
        if (not isinstance(number, str) or not number.isdecimal()
                or not 0 <= int(number) < len(row["citations"])):
            raise ValueError("Invalid citation override index")
        if not isinstance(changes, dict) or set(changes) - {"support", "passage_semantic_support", "reason"}:
            raise ValueError("Cannot change citation identities")
        for key, value in changes.items():
            if not isinstance(value, str) or (key != "reason" and value not in {"full", "partial", "none"}):
                raise ValueError("Invalid citation judgment")
        row["citations"][int(number)].update(changes)
    validate_citation_semantics(row)


def adjudicate(root, decisions_path):
    output = root / "adjudication-v1.json"
    if output.exists():
        raise FileExistsError("Preserve frozen adjudication")
    decisions = json.loads(decisions_path.read_text())
    for name, expected in decisions["expected_inputs"].items():
        if sha256(root / name) != expected:
            raise ValueError("Frozen input changed: " + name)
    packet = json.loads((root / "packet.json").read_text())["rows"]
    keys = json.loads((root / "coordinator-key.json").read_text())
    ledger_rows = json.loads((root / "technical-ledger.json").read_text())
    ledger = {r["review_id"]: r for r in ledger_rows}
    if len(ledger) != len(ledger_rows):
        raise ValueError("Duplicate technical ledger IDs")
    reviews, audits = {}, {}
    for letter in ("a", "b"):
        body = semantic_review(root, letter, decisions['expected_inputs'])
        rows = body.get("annotations", body.get("reviews"))
        reviews[letter] = {r["review_id"]: r for r in rows}
        audit = json.loads((root / f"coordinator-audit-{letter}-v1.json").read_text())
        if (audit["errors"] or audit["review_sha256"] != sha256(root / f"reviewer-{letter}/annotations.json")
                or audit["packet_sha256"] != sha256(root / "packet.json")):
            raise ValueError("Source audit missing or obsolete")
        coordinate_path = decisions["coordinate_audits"][letter]
        if coordinate_path not in decisions["expected_inputs"]:
            raise ValueError("Coordinate audit must be frozen with decision inputs")
        coordinates = json.loads((root / coordinate_path).read_text())
        if (coordinates["errors"] or coordinates["review_sha256"] != audit["review_sha256"]
                or coordinates["packet_sha256"] != audit["packet_sha256"]):
            raise ValueError("Coordinate audit missing or obsolete")
        audits[letter] = audit
        if len(reviews[letter]) != len(rows) or set(reviews[letter]) != set(keys):
            raise ValueError("Duplicate or missing reviews")
    if {r["review_id"] for r in packet} != set(keys) or len(packet) != len(keys):
        raise ValueError("Packet/key mismatch")
    if set(decisions["rows"]) - set(keys):
        raise ValueError("Decision identifies unknown review")
    if set(ledger) != {rid for rid, key in keys.items() if key["kind"] == "observed"}:
        raise ValueError("Technical ledger does not cover every observed output")
    configurations = {k['config_id'] for k in keys.values() if k['kind'] == 'observed'}
    arms = ('BGE-DEPTH0', 'BGE-DEPTH20', 'BGE-DEPTH50', 'BGE-DEPTH100')
    if not configurations or not configurations <= set(arms):
        raise ValueError("Unexpected C configuration or mixed profile")
    observed, controls, differences = [], [], []
    for source in packet:
        rid = source["review_id"]
        a, b = (reviews[letter][rid] for letter in ("a", "b"))
        changed = {f: [a[f], b[f]] for f in FIELDS if a[f] != b[f]}
        cited_diff = [{"index": i, "a": [x["anchor_status"], x["support"], x.get("passage_semantic_support")],
                       "b": [y["anchor_status"], y["support"], y.get("passage_semantic_support")]}
                      for i, (x, y) in enumerate(zip(a["citations"], b["citations"], strict=True))
                      if (x["anchor_status"], x["support"], x.get("passage_semantic_support")) != (y["anchor_status"], y["support"], y.get("passage_semantic_support"))]
        if changed or cited_diff:
            differences.append({"review_id": rid, "fields": changed, "citations": cited_diff})
            if rid not in decisions["rows"]:
                raise ValueError("Disagreement lacks explicit decision: " + rid)
        decision = decisions["rows"].get(rid, {"select": "a", "rationale":
            "Componentes y etiquetas coincidentes, revisados por el coordinador contra el contenido y la rúbrica."})
        selected = copy.deepcopy(reviews[decision["select"]][rid])
        row = {f: selected[f] for f in FIELDS}
        row.update({"review_id": rid, "citations": selected["citations"],
                    "material_errors": selected["material_errors"], "reason": selected["reason"]})
        apply_overrides(row, decision, len(source["required_claims"]))
        # Keep original detailed judgements independently addressable, rather than
        # copying stale reviewer subclaim counts after coordinator overrides.
        row["reviewer_provenance"] = {letter: {"path": f"reviewer-{letter}/annotations.json", "review_id": rid}
                                      for letter in ("a", "b")}
        row["adjudication"] = {"status": "Verified", "type": "automated_coordinator", **decision}
        row["overall_supported_correct"] = primary(row)
        row["provenance"] = keys[rid]
        anchor_audit = [x for x in audits[decision["select"]]["anchors"] if x["review_id"] == rid]
        for cite, checked in zip(row["citations"], anchor_audit, strict=True):
            cite["strict_resolver_anchor_status"] = checked["strict_resolver_status"]
        strict = all(c["strict_resolver_anchor_status"] in {"exact", "whitespace_only"} for c in row["citations"])
        row["strict_resolver_sensitivity_primary"] = row["overall_supported_correct"] is True and strict
        if keys[rid]["kind"] == "observed":
            path = Path(keys[rid]["path"])
            if sha256(path) != keys[rid]["sha256"]:
                raise ValueError("Observed response changed")
            raw = json.loads(path.read_text())
            validate_generator(raw, GENERATOR)
            validate_observed_identity(raw, keys[rid], source)
            depth = keys[rid]['action_depth']
            if (type(depth) is not int or depth not in (0, 20, 50, 100)
                    or raw.get('action_depth') != depth or type(raw.get('action_depth')) is not int
                    or keys[rid]['config_id'] != f'BGE-DEPTH{depth}'
                    or raw.get('role') != 'tuning_validation'
                    or type(raw.get('expected_prompt_tokens')) is not int or raw['expected_prompt_tokens'] <= 0):
                raise ValueError('Observed action depth, role or prompt identity differs')
            body, _, problems = inspect_technical(raw, raw['expected_prompt_tokens'],
                                                 {'num_ctx': 8192, 'num_predict': 768})
            if body != source["response"] or problems != ledger[rid]["problems"]:
                raise ValueError("Technical result changed")
            if ledger[rid]["technical_complete"] != (not problems):
                raise ValueError("Technical ledger inconsistent")
            row["technical_complete"] = not problems
            row["technical_problems"] = problems
            row["deployment_success"] = False if problems else row["overall_supported_correct"]
            row["legal_scope"] = "Observed readable content only; omitted or malformed content was not repaired."
            observed.append(row)
        else:
            row["technical_complete"] = None
            row["deployment_success"] = None
            controls.append(row)
    checks = [{"review_id": r["review_id"], "fault": r["provenance"]["fault"],
               "pass": r["overall_supported_correct"] == r["provenance"]["expect_primary"]
               and r["material_error"] == r["provenance"]["expect_material_error"]
               and (not r["provenance"].get("expect_unsupported") or not r["all_material_claims_supported"])}
              for r in controls]
    if not all(c["pass"] for c in checks):
        raise ValueError("Control check failed; inspect before reporting")
    metrics = {}
    for config in arms:
        metrics[config] = {}
        for label in ("answerable", "insufficient", "ambiguous"):
            rows = [r for r in observed if r["provenance"]["config_id"] == config
                    and r["provenance"]["answerability"] == label]
            metrics[config][label] = {"outputs": len(rows),
                "distinct_questions": len({r["provenance"]["case_id"] for r in rows}),
                **{field: sum(r[field] is True for r in rows) for field in
                   ("overall_supported_correct", "conclusion_correct", "material_error",
                    "all_material_claims_supported", "technical_complete", "deployment_success",
                    "strict_resolver_sensitivity_primary")}}
    result = {"schema_version": 2, "created_at": datetime.datetime.now(datetime.UTC).isoformat(),
        "status": "Verified", "scope": decisions["scope"], "complete_experiment": False,
        "human_jurist_review": False, "held_out_test": False,
        "expected_inputs": decisions["expected_inputs"], "decisions_sha256": sha256(decisions_path),
        "code_sha256": sha256(Path(__file__)), "component_disagreements": differences,
        "primary_agreement_before_adjudication": {"agree": sum(reviews['a'][r]["overall_supported_correct"]
            == reviews['b'][r]["overall_supported_correct"] for r in keys), "n": len(keys)},
        "observed_outputs": observed, "controls": controls, "control_checks": checks, "metrics": metrics,
        "limitations": ["Known development material, same-family automated reviews, no human certification.",
            "Controls reused from the G2 review packet; repetitions and controls are not independent new cases.",
            "Technical completion comes from frozen runner termination/schema evidence, not reviewers' inference.",
            "Readable legal content may be evaluated despite technical failure; deployment success also requires completion.",
            "No complete baseline experiment or cross-generator conclusion can be inferred from this partial batch.",
            "Documentary date annotations do not establish legal applicability; context formats may reveal treatment."]}
    atomic_json(output, result)
    print(json.dumps({"sha256": sha256(output), "observed": len(observed), "controls": checks, "metrics": metrics}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--decisions", type=Path, required=True)
    args = parser.parse_args()
    adjudicate(args.root, args.decisions)
