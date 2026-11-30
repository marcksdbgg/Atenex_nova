"""Check reviewer-reported quote coordinates against freshly extracted originals."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from prepare_legal_corpus import atomic_json, sha256


def validate_offset(passage, quote, raw, start, end, anchor_status):
    if type(start) is not int or type(end) is not int or not passage["start"] <= start < end <= passage["end"]:
        return False
    actual = raw[start:end]
    if anchor_status == "exact":
        return actual == quote
    if anchor_status == "whitespace_only":
        return "".join(actual.split()) == "".join(quote.split())
    return False


def audit(root, reviewer, dataset_path, output):
    if output.exists():
        raise FileExistsError("Preserve previous coordinate audit")
    dataset = json.loads(dataset_path.read_text())
    snapshot = dataset_path.parents[2] / "snapshots" / dataset["snapshot_id"] / "inputs"
    sources = {s["document_id"]: s for s in dataset["sources"]}
    packet = json.loads((root / "packet.json").read_text())["rows"]
    review_path = root / reviewer / "annotations.json"
    body = json.loads(review_path.read_text())
    reviews = {r["review_id"]: r for r in body.get("annotations", body.get("reviews"))}
    checks, errors, originals = [], [], {}
    for row in packet:
        response = row.get("response") or {}
        submitted = [(claim["text"], citation) for claim in response.get("claims", [])
                     if isinstance(claim, dict) and isinstance(claim.get("text"), str)
                     and isinstance(claim.get("citations"), list) for citation in claim["citations"]
                     if isinstance(citation, dict) and isinstance(citation.get("passage_id"), str)
                     and isinstance(citation.get("quote"), str)]
        for citation, (claim, given) in zip(reviews[row["review_id"]]["citations"], submitted, strict=True):
            if (citation["quote"] != given["quote"] or citation["passage_id"] != given["passage_id"]
                    or citation["claim_text"] != claim):
                raise ValueError("Reviewer citation identity changed")
            if citation["anchor_status"] not in {"exact", "whitespace_only"}:
                continue
            passage = row["cited_passages"][citation["passage_id"]]
            source_path = (snapshot / sources[passage["document_id"]]["source_path"]).resolve()
            if not source_path.is_relative_to(snapshot.resolve()):
                raise ValueError("Source escapes frozen snapshot")
            if source_path not in originals:
                raw = subprocess.run(["pdftotext", "-raw", str(source_path), "-"],
                                     check=True, capture_output=True, timeout=60).stdout
                originals[source_path] = (sha256(source_path), hashlib.sha256(raw).hexdigest(), raw.decode())
            source_hash, extraction_hash, raw_text = originals[source_path]
            if (source_hash != passage["source_sha256"] or extraction_hash != passage["extraction_sha256"]
                    or raw_text[passage["start"]:passage["end"]] != passage["text"]):
                raise ValueError("Original or passage changed")
            metadata_valid = (citation.get("source_sha256") == source_hash
                              and citation.get("extraction_sha256") == extraction_hash
                              and citation.get("document_id") == passage["document_id"])
            offsets = citation.get("source_offsets")
            if offsets is None and "raw_char_start" in citation:
                offsets = [{"start": citation["raw_char_start"], "end": citation["raw_char_end"]}]
            if not offsets:
                errors.append(row["review_id"] + ": valid anchor lacks reviewer coordinates")
                continue
            for interval in offsets:
                start, end = interval["start"], interval["end"]
                valid = metadata_valid and validate_offset(
                    passage, citation["quote"], raw_text, start, end, citation["anchor_status"])
                pages = (raw_text[:start].count("\f") + 1, raw_text[:end - 1].count("\f") + 1)
                # A stores quote pages inside each source_offsets interval;
                # its top-level physical_page_* describe the provided passage.
                expected_pages = (interval.get("physical_pdf_page_start", citation.get("physical_pdf_page_start")),
                                  interval.get("physical_pdf_page_end", citation.get("physical_pdf_page_end")))
                if all(v is not None for v in expected_pages) and expected_pages != pages:
                    valid = False
                checks.append({"review_id": row["review_id"], "passage_id": passage["id"],
                    "start": start, "end": end, "pages": pages, "valid": valid})
                if not valid:
                    errors.append(row["review_id"] + ": reviewer offset or page differs")
    report = {"status": "Verified" if not errors else "Planned", "checks": checks, "errors": errors,
        "packet_sha256": sha256(root / "packet.json"), "review_sha256": sha256(review_path),
        "dataset_sha256": sha256(dataset_path), "code_sha256": sha256(Path(__file__)),
        "originals": {str(p): {"sha256": v[0], "extraction_sha256": v[1]} for p, v in originals.items()},
        "scope": "Reported valid-anchor coordinates and pages only; not semantic support or visual layout review"}
    atomic_json(output, report)
    print(json.dumps({"checks": len(checks), "errors": errors}))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "dataset", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--reviewer", choices=("reviewer-a", "reviewer-b"), required=True)
    args = parser.parse_args()
    audit(args.root, args.reviewer, args.dataset, args.output)
