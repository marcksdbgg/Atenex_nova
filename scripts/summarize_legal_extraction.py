"""Validate extraction checkpoints and report machine coverage separately from review."""

import argparse
import hashlib
import json
from pathlib import Path

from prepare_legal_corpus import atomic_json, digest, verify_snapshot


def summarize(snapshot, extraction):
    manifest = verify_snapshot(snapshot)
    config = json.loads((extraction / "config.json").read_text())
    extraction_id = "extract-" + digest(config)
    if config["snapshot_id"] != manifest["snapshot_id"] or extraction.name != extraction_id:
        raise ValueError("Mixed snapshot or extraction configuration")
    documents = []
    for doc in manifest["reconciliation"]["documents"]:
        folder = extraction / doc["id"]
        rows = []
        for path in sorted(folder.glob("page-*.json")):
            row = json.loads(path.read_text())
            text_hash = hashlib.sha256(row["text"].encode()).hexdigest()
            anchor = digest({"source": doc["source_sha256"], "extraction": extraction_id,
                             "page": row["page"], "text": row["text"]})
            if (row["text_sha256"] != text_hash or row["anchor_id"] != anchor
                    or row["source_sha256"] != doc["source_sha256"]
                    or row["extraction_id"] != extraction_id
                    or row["document_id"] != doc["id"]
                    or path.name != f"page-{row['page']:04d}.json"
                    or not 1 <= row["page"] <= doc["pages_declared"]):
                raise ValueError(f"Invalid checkpoint: {path}")
            rows.append(row)
        assembled = folder / "document.json"
        complete = len(rows) == doc["pages_declared"] and bool(rows)
        if complete:
            if not assembled.is_file():
                raise ValueError(f"Missing document assembly: {doc['id']}")
            document = json.loads(assembled.read_text())
            exact = (folder / "document.txt").read_text(encoding="utf-8")
            if exact != "\f".join(row["text"] for row in rows):
                raise ValueError("Document text differs from checkpoints")
            if len(document["pages"]) != len(rows):
                raise ValueError("Document page count differs from checkpoints")
            for page, row in zip(document["pages"], rows, strict=True):
                if (page["anchor_id"] != row["anchor_id"] or page["text"] != row["text"]
                        or exact[page["char_start"]:page["char_end"]] != row["text"]):
                    raise ValueError("Document anchor or offsets differ from checkpoints")
        documents.append({"document_id": doc["id"], "source_sha256": doc["source_sha256"],
                          "pages_expected": doc["pages_declared"], "pages_processed": len(rows),
                          "notice_only_legacy_text": doc["notice_only"],
                          "machine_extraction_status": "Verified" if complete else "Planned",
                          "ocr_pages": sum(r["method"].startswith("tesseract") for r in rows),
                          "characters": sum(r["characters"] for r in rows),
                          "page_processing_seconds": round(sum(r["elapsed_seconds"] for r in rows), 3),
                          "blank_candidates": [r["page"] for r in rows if r["blank_candidate"]],
                          "visual_review_status": "Planned", "legal_review_status": "Planned",
                          "benchmark_eligible": False})
    return {"schema_version": 1, "snapshot_id": manifest["snapshot_id"],
            "extraction_id": extraction_id, "config": config,
            "summary": {"documents": len(documents),
                        "pdf_pages_expected": sum(d["pages_expected"] for d in documents),
                        "pages_processed": sum(d["pages_processed"] for d in documents),
                        "ocr_pages": sum(d["ocr_pages"] for d in documents),
                        "complete_pdf_documents": sum(d["machine_extraction_status"] == "Verified"
                                                      for d in documents),
                        "expert_reviewed_pages": 0, "benchmark_eligible_documents": 0},
            "limitations": ["Processed does not mean faithful, complete or legally reviewed",
                            "Per-page time excludes document-level Poppler and validation overhead",
                            "Human CER/WER reference and stratified comparison are pending"],
            "documents": documents}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--extraction", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = summarize(args.snapshot, args.extraction)
    for protected in (args.snapshot.resolve(), args.extraction.resolve(),
                      Path(verify_snapshot(args.snapshot)["source_root"]).resolve()):
        if args.output.resolve().is_relative_to(protected):
            parser.error("Keep report outside source, snapshot and extraction")
    atomic_json(args.output, report)
    print(json.dumps(report["summary"], indent=2))
