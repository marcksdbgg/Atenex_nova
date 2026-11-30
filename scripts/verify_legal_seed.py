#!/usr/bin/env python3
"""Verify seed provenance and offsets, not the legal correctness of its answers."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from audit_research_corpus import confined, sha256


def verify(root, dataset):
    evidence = dataset["evidence"]
    ids = [item["id"] for item in evidence]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate evidence IDs")
    case_ids = [case["id"] for case in dataset["cases"]]
    if len(case_ids) != len(set(case_ids)):
        raise ValueError("Duplicate case IDs")
    cache = {}
    for item in evidence:
        path = confined(root, item["source_path"])
        if path not in cache:
            raw = subprocess.run(
                ["pdftotext", "-raw", str(path), "-"],
                check=True, capture_output=True,
            ).stdout
            cache[path] = (sha256(path), hashlib.sha256(raw).hexdigest(), raw.decode("utf-8"))
        source_hash, text_hash, text = cache[path]
        if source_hash != item["source_sha256"]:
            raise ValueError(f"Source changed: {item['id']}")
        if text_hash != item["extracted_text_sha256"]:
            raise ValueError(f"Extraction changed (check Poppler version): {item['id']}")
        start, end = item["char_start"], item["char_end"]
        if not 0 <= start < end <= len(text) or text[start:end] != item["quote"]:
            raise ValueError(f"Invalid evidence span: {item['id']}")
        pages = (text[:start].count("\f") + 1, text[:end - 1].count("\f") + 1)
        if pages != (item["pdf_page_start"], item["pdf_page_end"]):
            raise ValueError(f"Invalid PDF pages: {item['id']}")
    for case in dataset["cases"]:
        if case["split"] != "development" or case["expert_review_status"] != "Planned":
            raise ValueError("This validator only accepts unadjudicated development seeds")
        bundles = case["required_evidence_sets"]
        if case["answerability"] == "answerable_within_snapshot" and not bundles:
            raise ValueError(f"Missing evidence: {case['id']}")
        for bundle in bundles:
            if not bundle or not set(bundle).issubset(ids):
                raise ValueError(f"Unknown or empty evidence bundle: {case['id']}")
    return {"cases": len(case_ids), "evidence_units": len(ids), "source_pdfs": len(cache),
            "provenance_status": "Verified", "legal_validation_status": "Planned"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--dataset", type=Path, required=True)
    args = parser.parse_args()
    result = verify(args.corpus.resolve(strict=True), json.loads(args.dataset.read_text(encoding="utf-8")))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
