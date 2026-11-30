"""Export adjudicated development packets without changing labels or evidence sets."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256


def collect_units(data):
    units = list(data.get("evidence_units", []))
    for source in data.get("sources", {}).values():
        reviewed = source["reviewed_units"]
        units.extend(reviewed if isinstance(reviewed, list) else reviewed.values())
    return units


def normalize_case(case, namespace, known):
    if case.get("review_status") != "Verified" or case.get("adjudication", {}).get("status") != "Verified":
        raise ValueError("Only adjudicated references can enter this export")
    if case.get("split") != "development":
        raise ValueError("Known pilot material must remain development")

    def refs(values):
        result = [namespace + "::" + value for value in values]
        if len(result) != len(set(result)) or set(result) - known:
            raise ValueError("Duplicate or unresolved evidence reference")
        return result

    claims = []
    for claim in case["required_claims"]:
        text = claim.get("text", claim.get("claim"))
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Missing claim text")
        claims.append({"id": case["case_id"] + "::" + claim["claim_id"], "text": text,
            "evidence_unit_ids": refs(claim.get("evidence_unit_ids", claim.get("supporting_unit_ids", [])))})
    if len({c["id"] for c in claims}) != len(claims):
        raise ValueError("Duplicate claim IDs within a case")
    alternatives = case.get("alternative_complete_evidence_sets")
    if alternatives is None:
        alternatives = [{"unit_ids": group} for group in case.get("alternative_minimal_complete_evidence_sets", [])]
    annotations = [{"unit_ids": refs(group["unit_ids"]), "claim_evidence_map": {
        case["case_id"] + "::" + cid: refs(ids) for cid, ids in group.get("claim_evidence_map", {}).items()}}
        for group in alternatives]
    alternatives = [refs(group["unit_ids"]) for group in alternatives]
    if case["answerability"] not in {"answerable", "insufficient", "ambiguous"}:
        raise ValueError("Unknown answerability")
    if (case["answerability"] == "answerable") != bool(alternatives) or any(not group for group in alternatives):
        raise ValueError("Sufficient evidence alternatives contradict answerability")
    context = list(dict.fromkeys(case.get("additional_context_evidence_unit_ids", [])
                                + case.get("supporting_context_unit_ids", [])))
    return {"id": case["case_id"], "question": case["question"], "split": "development",
        "answerability": case["answerability"], "acceptable_answer": case["acceptable_answer"],
        "fact_date": case.get("fact_date"), "facts": case.get("facts_from_packet", {}),
        "required_claims": claims, "forbidden_claims": case.get("forbidden_claims", []),
        "alternative_complete_evidence_sets": alternatives,
        "alternative_evidence_annotations": annotations,
        "abstention_support_sets": [refs(group["unit_ids"]) for group in case.get("abstention_support_sets", [])],
        "additional_context_evidence_unit_ids": refs(context),
        "declared_evidence_unit_ids": refs(case.get("evidence_unit_ids", [])),
        "missing_facts_or_sources": case.get("missing_facts_or_sources", []),
        "original_complexity_annotation": case.get("complexity", case.get("chain_assessment", case.get("multi_unit_assessment"))),
        "reference_annotations": {key: case[key] for key in (
            "query_mode", "temporal_event", "temporal_scope", "stipulated_scenario_facts",
            "facts_established_by_provided_sources", "limitations", "packet_scope_evidence",
        ) if key in case},
        "adjudication": case["adjudication"], "source_packet": namespace,
        "human_jurist_review": False, "held_out_test": False}


def export(packets, output):
    if output.exists():
        raise FileExistsError("Use a new dataset version; never overwrite")
    inputs, units, cases, sources, verified_paths = {}, {}, [], {}, {}
    for packet in packets:
        data = json.loads(packet.read_text())
        if data.get("held_out_test") is not False or data.get("dataset_role") != "development":
            raise ValueError("Expected known development packet")
        namespace = packet.parent.name
        if namespace in inputs:
            raise ValueError("Duplicate packet namespace")
        inputs[namespace] = {"path": str(packet.resolve()), "sha256": sha256(packet)}
        for unit in collect_units(data):
            source_path = Path(unit["source_path"])
            source_id = unit["source_sha256"]
            if source_path not in verified_paths:
                verified_paths[source_path] = sha256(source_path)
            if verified_paths[source_path] != source_id:
                raise ValueError("Original source changed")
            if source_id not in sources:
                raw = subprocess.run(["pdftotext", "-raw", str(source_path), "-"], check=True,
                                     capture_output=True, timeout=60).stdout
                sources[source_id] = {"source_path": str(source_path), "source_sha256": source_id,
                    "extraction_sha256": hashlib.sha256(raw).hexdigest(), "text": raw.decode("utf-8")}
            source = sources[source_id]
            expected = unit.get("extraction_sha256", unit.get("extracted_text_sha256", unit.get("own_extraction_sha256")))
            if expected is not None and expected != source["extraction_sha256"]:
                raise ValueError("Extraction identity changed")
            spans = []
            for span in unit.get("evidence_spans", [unit]):
                start = span.get("raw_char_start", span.get("raw_text_char_start"))
                end = span.get("raw_char_end", span.get("raw_text_char_end"))
                if (span.get("source_sha256", source_id) != source_id or not isinstance(start, int)
                        or not isinstance(end, int) or not 0 <= start < end <= len(source["text"])
                        or source["text"][start:end] != span["quote"]):
                    raise ValueError("Source interval or exact quote changed")
                spans.append({"document_id": span.get("document_id", unit["document_id"]),
                    "source_sha256": source_id, "extraction_sha256": source["extraction_sha256"],
                    "start": start, "end": end, "quote": span["quote"],
                    "physical_pdf_page_start": source["text"][:start].count("\f") + 1,
                    "physical_pdf_page_end": source["text"][:end - 1].count("\f") + 1})
            uid = namespace + "::" + unit["unit_id"]
            normalized = {"id": uid, "original_unit_id": unit["unit_id"], "source_packet": namespace,
                "instrument_locator": unit.get("instrument_locator"), "spans": spans}
            if uid in units and units[uid] != normalized:
                raise ValueError("Conflicting unit identities")
            units[uid] = normalized
        cases.extend(normalize_case(case, namespace, units.keys()) for case in data["cases"])
    if len({case["id"] for case in cases}) != len(cases):
        raise ValueError("Duplicate case IDs across packets")
    result = {"schema_version": 1, "dataset_role": "development", "human_jurist_review": False,
        "held_out_test": False, "independent_case_count": None, "semantic_grouping_complete": False,
        "reference_origin": "two_agent_reviews_with_coordinator_adjudication", "inputs": inputs,
        "sources": [{k: v for k, v in source.items() if k != "text"} for source in sources.values()],
        "evidence_units": list(units.values()), "cases": cases,
        "counts": {label: sum(case["answerability"] == label for case in cases)
                   for label in ("answerable", "insufficient", "ambiguous")},
        "code_sha256": sha256(Path(__file__)),
        "limits": ["Normalization preserves existing labels; it adds no legal adjudication.",
            "Multiple spans belonging to one evidence unit remain a conjunction, not alternatives.",
            "Context supporting a refusal is not silently promoted to a sufficient answer set.",
            "Complexity annotations are preserved, not converted into certified inferential depth."]}
    result["dataset_version"] = "pilot-development-" + digest(result)
    atomic_json(output, result)
    print(json.dumps({"dataset_version": result["dataset_version"], "cases": len(cases),
                      "units": len(units), "sources": len(sources), "counts": result["counts"]}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", type=Path, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    export(args.packet, args.output)
