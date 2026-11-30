"""Audit normalized annotation anchors directly against freshly extracted PDFs."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from prepare_legal_corpus import atomic_json, sha256


def audit(packet_path, output):
    if output.exists():
        raise FileExistsError("Preserve previous audit")
    packet = json.loads(packet_path.read_text())
    units = packet["evidence_units"]
    errors, sources, rows = [], {}, []
    if len({u["unit_id"] for u in units}) != len(units):
        errors.append("duplicate unit IDs")
    known = {u["unit_id"] for u in units}
    for unit in units:
        source = unit["source_path"]
        if source not in sources:
            raw = subprocess.run(["pdftotext", "-raw", source, "-"], check=True, capture_output=True, timeout=60).stdout
            sources[source] = {"source_sha256": sha256(Path(source)),
                               "extraction_sha256": hashlib.sha256(raw).hexdigest(), "text": raw.decode("utf-8")}
        extracted = sources[source]
        start, end = unit["raw_char_start"], unit["raw_char_end"]
        text = extracted["text"]
        checks = {"source_hash": unit["source_sha256"] == extracted["source_sha256"],
                  "extraction_hash": unit["extraction_sha256"] == extracted["extraction_sha256"],
                  "span": 0 <= start < end <= len(text), "exact_quote": text[start:end] == unit["quote"],
                  "page_start": text[:start].count("\f") + 1 == unit["physical_pdf_page_start"],
                  "page_end": text[:end - 1].count("\f") + 1 == unit["physical_pdf_page_end"]}
        rows.append({"unit_id": unit["unit_id"], "checks": checks})
        errors.extend(f"{unit['unit_id']}: {key}" for key, value in checks.items() if not value)
    case_ids = [c["case_id"] for c in packet["cases"]]
    if len(set(case_ids)) != len(case_ids):
        errors.append("duplicate case IDs")
    for case in packet["cases"]:
        links = [uid for claim in case["required_claims"] for uid in claim["evidence_unit_ids"]]
        for field in ("alternative_complete_evidence_sets", "abstention_support_sets"):
            for alternative in case.get(field, []):
                links.extend(alternative["unit_ids"])
        if set(links) - known:
            errors.append(f"{case['case_id']}: unresolved evidence links")
    report = {"status": "Verified" if not errors else "Planned", "scope": "source identity and anchors only, not legal correctness",
              "packet_sha256": sha256(packet_path), "code_sha256": sha256(Path(__file__)),
              "sources": {path: {key: value for key, value in item.items() if key != "text"} for path, item in sources.items()},
              "case_count": len(case_ids), "unit_count": len(units), "units": rows, "errors": errors}
    atomic_json(output, report)
    print(json.dumps({key: value for key, value in report.items() if key not in {"units", "sources"}}, indent=2))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packet", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    audit(args.packet, args.output)
