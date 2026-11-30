"""Apply explicit coordinator decisions to frozen independent response reviews."""

import argparse
import copy
import datetime
import inspect
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from atenex_nova.domain.services.quote_anchor import resolve_quote
from prepare_legal_corpus import atomic_json, sha256

FIELDS = ("conclusion_correct", "material_error", "required_claims_covered", "required_claims_total",
          "all_material_claims_supported", "overall_supported_correct")


def adjudicate(root, decisions_path):
    output = root / "adjudication-v1.json"
    if output.exists():
        raise FileExistsError("Preserve frozen adjudication")
    decisions = json.loads(decisions_path.read_text())
    expected = decisions["expected_inputs"]
    for name, value in expected.items():
        if sha256(root / name) != value:
            raise ValueError("Frozen input changed: " + name)
    a, b = [{r["review_id"]: r for r in json.loads((root / f"reviewer-{l}/annotations.json").read_text())["annotations"]}
            for l in ("a", "b")]
    packet = {r["review_id"]: r for r in json.loads((root / "packet.json").read_text())["rows"]}
    keys = json.loads((root / "coordinator-key.json").read_text())
    for letter in ("a", "b"):
        audit = json.loads((root / f"coordinator-audit-{letter}-v2.json").read_text())
        if audit["errors"] or audit["review_sha256"] != expected[f"reviewer-{letter}/annotations.json"]:
            raise ValueError("Missing successful source audit")
        if audit["packet_sha256"] != expected["packet.json"]:
            raise ValueError("Audit packet changed")
    if not (set(a) == set(b) == set(packet) == set(keys)):
        raise ValueError("Incomplete reviewed row sets")
    visual = json.loads((root / "coordinator-whitespace-verification.json").read_text())
    if visual["packet_sha256"] != expected["packet.json"] or visual["status"] != "Verified":
        raise ValueError("Missing page verification")
    checked = {(r["review_id"], r["claim_index"], r["citation_index"]) for r in visual["checks"]
               if r["unique_in_whole_original_extraction"]}
    observed, controls, disagreements = [], [], []
    for rid, source in packet.items():
        differences = {f: [a[rid][f], b[rid][f]] for f in FIELDS if a[rid][f] != b[rid][f]}
        citation_diff = [{"index": i, "a": [x["anchor_status"], x["support"]], "b": [y["anchor_status"], y["support"]]}
            for i, (x, y) in enumerate(zip(a[rid]["citations"], b[rid]["citations"], strict=True))
            if (x["anchor_status"], x["support"]) != (y["anchor_status"], y["support"])]
        if differences or citation_diff:
            disagreements.append({"review_id": rid, "fields": differences, "citations": citation_diff})
            if rid not in decisions["rows"]:
                raise ValueError("Disagreement lacks explicit adjudication: " + rid)
        decision = decisions["rows"].get(rid, {"select": "a", "rationale":
            "Coinciden componentes principales y etiquetas de ancla/soporte; conservar descomposición A, con originales verificados."})
        row = copy.deepcopy({"a": a, "b": b}[decision["select"]][rid])
        for index, override in decision.get("citation_overrides", {}).items():
            if set(override) - {"support", "passage_semantic_support", "reason"}:
                raise ValueError("Citation adjudication must not change source identity")
            row["citations"][int(index)].update(override)
        row["adjudication"] = {"status": "Verified", "type": "automated_coordinator", **decision}
        row["review_status"] = "Verified"
        submitted = [(ci, ni, claim["text"], cite) for ci, claim in enumerate(source["response"].get("claims", []))
                     for ni, cite in enumerate(claim.get("citations", []))]
        strict_flags = []
        for (ci, ni, claim, given), cite in zip(submitted, row["citations"], strict=True):
            if cite["claim_text"] != claim or cite["passage_id"] != given["passage_id"]:
                raise ValueError("Citation identity/order changed")
            passage = source["cited_passages"].get(given["passage_id"])
            if given["passage_id"] not in source["provided_passage_ids"]:
                passage = None
            matches = resolve_quote(passage["text"], given["quote"], allow_whitespace=True) if passage else ()
            strict = "invalid" if not matches else "ambiguous" if len(matches) > 1 else matches[0].match_kind
            cite["strict_resolver_anchor_status"] = strict
            if strict == "invalid" and cite["anchor_status"] == "whitespace_only":
                if (rid, ci, ni) not in checked:
                    raise ValueError("Whitespace resegmentation lacks original-page verification")
                cite["anchor_adjudication"] = "Non-whitespace characters unchanged; unique original-source match and page visually verified. See coordinator-whitespace-verification.json; strict metric retained."
            strict_flags.append(strict in {"exact", "whitespace_only"})
        row["strict_resolver_sensitivity_primary"] = bool(row["overall_supported_correct"] and all(strict_flags))
        row["provenance"] = keys[rid]
        if keys[rid]["kind"] == "control":
            controls.append(row)
        else:
            if sha256(root.parent / keys[rid]["path"]) != keys[rid]["sha256"]:
                raise ValueError("Generated response changed")
            observed.append(row)
    checks = [{"review_id": r["review_id"], "fault": r["provenance"]["fault"],
        "pass": r["overall_supported_correct"] == r["provenance"]["expect_primary"]
        and r["material_error"] == r["provenance"]["expect_material_error"]
        and (not r["provenance"].get("expect_unsupported") or not r["all_material_claims_supported"])} for r in controls]
    metrics = {}
    answerability = {c["id"]: c["answerability"] for c in json.loads((root.parent / "dataset.json").read_text())["cases"]}
    for config in ("H0", "BGE", "QWEN"):
        rows = [r for r in observed if r["provenance"]["config_id"] == config]
        metrics[config] = {"outputs": len(rows), "distinct_questions": len({r["provenance"]["case_id"] for r in rows}),
            "supported_correct": sum(r["overall_supported_correct"] is True for r in rows),
            "conclusion_correct": sum(r["conclusion_correct"] is True for r in rows),
            "substantive_material_error": sum(r["material_error"] is True for r in rows),
            "all_material_claims_supported": sum(r["all_material_claims_supported"] is True for r in rows),
            "strict_resolver_sensitivity_supported_correct": sum(r["strict_resolver_sensitivity_primary"] for r in rows),
            "by_answerability": {label: {"outputs": sum(answerability[r["provenance"]["case_id"]] == label for r in rows),
                "supported_correct": sum(answerability[r["provenance"]["case_id"]] == label and r["overall_supported_correct"] is True for r in rows)}
                for label in ("answerable", "insufficient", "ambiguous")}}
    result = {"schema_version": 1, "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "scope": decisions["scope"], "reference_origin": "two_independent_agent_reviews_with_coordinator_adjudication",
        "human_jurist_review": False, "complete_experiment": False,
        "reviewer_inputs": {**expected, "coordinator-key.json": sha256(root / "coordinator-key.json"),
                            decisions_path.name: sha256(decisions_path)},
        "code_sha256": sha256(Path(__file__)), "resolver_sha256": sha256(Path(inspect.getfile(resolve_quote))),
        "primary_agreement_before_adjudication": {"agree": sum(a[rid]["overall_supported_correct"] == b[rid]["overall_supported_correct"] for rid in keys), "n": len(keys)},
        "component_disagreements": disagreements, "controls": controls, "control_checks": checks,
        "observed_outputs": observed, "metrics": metrics,
        "whitespace_verification_sha256": sha256(root / "coordinator-whitespace-verification.json"),
        "limitations": ["Known development questions; repeated outputs are not independent cases.",
            "Same-family automated reviews can share errors; controls do not establish human expertise.",
            "Claim completeness, substantive error and citation support are separate measurements.",
            "Strict-resolver sensitivity is an additional software-anchor outcome, not a legal truth."]}
    atomic_json(output, result)
    print(json.dumps({"sha256": sha256(output), "metrics": metrics, "controls": checks}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--decisions", type=Path, required=True)
    args = parser.parse_args()
    adjudicate(args.root, args.decisions)
