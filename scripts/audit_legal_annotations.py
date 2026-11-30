"""Independently verify automated reviewers' citations against frozen source bytes.

This audit verifies provenance, quotes and page locators, not legal interpretation.
Reviewer-supplied filesystem paths are never opened. All sources come from the
verified snapshot inventory. Claimed self-checks do not count as verification.
"""

import argparse
import json
from pathlib import Path

from prepare_legal_corpus import atomic_json, run, sha256, verify_snapshot


def quotes_in(value):
    if isinstance(value, dict):
        if "quote" in value and "document_id" in value:
            yield value
        for child in value.values():
            yield from quotes_in(child)
    elif isinstance(value, list):
        for child in value:
            yield from quotes_in(child)


def audit(snapshot, packet_path, annotations_path):
    manifest = verify_snapshot(snapshot)
    packet = json.loads(packet_path.read_text())
    annotations = json.loads(annotations_path.read_text())
    if packet["snapshot_id"] != manifest["snapshot_id"]:
        raise ValueError("Packet snapshot mismatch")
    if annotations.get("snapshot_id") != manifest["snapshot_id"]:
        raise ValueError("Annotations snapshot mismatch")
    cases = annotations["cases"]
    expected_ids = {case["id"] for case in packet["cases"]}
    actual_ids = [case["case_id"] for case in cases]
    if set(actual_ids) != expected_ids or len(actual_ids) != len(expected_ids):
        raise ValueError("Incomplete or duplicated case coverage")
    docs = {d["id"]: d for d in manifest["reconciliation"]["documents"]}
    extracted = {}
    rows = []
    for case in cases:
        citations = []
        for quote in quotes_in(case):
            doc_id = quote["document_id"]
            checks = {"document_exists": doc_id in docs}
            if doc_id in docs:
                doc = docs[doc_id]
                legacy_path = doc.get("text_path")
                supplied_path = quote.get("source_path")
                legacy = bool(legacy_path) and supplied_path in (
                    legacy_path, str(snapshot / "inputs" / legacy_path))
                source = snapshot / "inputs" / doc["text_path" if legacy else "source_path"]
                expected_hash = doc["text_sha256" if legacy else "source_sha256"]
                checks["source_hash_matches"] = quote.get("source_sha256") == expected_hash
                cache_key = (doc_id, legacy)
                if cache_key not in extracted:
                    if source.suffix.lower() == ".pdf":
                        extracted[cache_key] = run(["pdftotext", "-raw", source, "-"])[0]
                    else:
                        extracted[cache_key] = source.read_bytes().decode("utf-8")
                raw = extracted[cache_key]
                text = quote["quote"]
                checks["exact_quote_in_source"] = bool(text.strip()) and text in raw
                locator = quote.get("raw_text_locator", quote.get("text_locator", {}))
                start = quote.get("raw_text_char_start", locator.get("char_start"))
                end = quote.get("raw_text_char_end", locator.get("char_end"))
                if start is not None or end is not None:
                    checks["exact_offsets"] = (isinstance(start, int) and isinstance(end, int)
                                                and 0 <= start < end <= len(raw)
                                                and raw[start:end] == text)
                first = quote.get("physical_pdf_page", quote.get("pdf_page",
                                  quote.get("physical_pdf_page_start")))
                last = quote.get("physical_pdf_page_end", first)
                if source.suffix.lower() == ".pdf":
                    checks["valid_page_range"] = (isinstance(first, int) and isinstance(last, int)
                                                  and 1 <= first <= last <= doc["pages_declared"])
                    checks["quote_in_declared_pages"] = False
                    if checks["valid_page_range"]:
                        pages = raw.split("\f")
                        checks["quote_in_declared_pages"] = text in "\f".join(pages[first - 1:last])
            citations.append({"document_id": doc_id, "checks": checks,
                              "passed": bool(checks) and all(checks.values())})
        required = case["answerability"] == "answerable"
        rows.append({"case_id": case["case_id"], "answerability": case["answerability"],
                     "citations": citations,
                     "provenance_pass": (bool(citations) or not required)
                                        and all(c["passed"] for c in citations),
                     "legal_correctness": None})
    return {"schema_version": 1, "snapshot_id": manifest["snapshot_id"],
            "packet_sha256": sha256(packet_path), "annotations_sha256": sha256(annotations_path),
            "case_count": len(rows), "citation_count": sum(len(r["citations"]) for r in rows),
            "failed_cases": [r["case_id"] for r in rows if not r["provenance_pass"]],
            "scope": "Original-source provenance audit; no legal correctness certification",
            "cases": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--packet", type=Path, required=True)
    parser.add_argument("--annotations", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    protected = (args.snapshot.resolve(), Path(verify_snapshot(args.snapshot)["source_root"]).resolve())
    if (any(args.output.resolve().is_relative_to(p) for p in protected)
            or args.output.resolve() in (args.packet.resolve(), args.annotations.resolve())):
        parser.error("Audit must not overwrite inputs")
    report = audit(args.snapshot, args.packet, args.annotations)
    atomic_json(args.output, report)
    print(json.dumps({k: v for k, v in report.items() if k != "cases"}, indent=2))
    if report["failed_cases"]:
        raise SystemExit(1)
