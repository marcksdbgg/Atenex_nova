"""Verify blinded review integrity and literal anchors, never semantic judgments."""

import argparse
import hashlib
import inspect
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from atenex_nova.domain.services.quote_anchor import resolve_quote
from prepare_legal_corpus import atomic_json, sha256


def audit(root, reviewer, output, dataset_path=None):
    if output.exists():
        raise FileExistsError("Preserve previous audit")
    packet_path = root / "packet.json"
    review_path = root / reviewer / "annotations.json"
    packet = json.loads(packet_path.read_text())
    review = json.loads(review_path.read_text())
    annotations = review.get("annotations", review.get("reviews"))
    if not isinstance(annotations, list):
        raise TypeError("Missing review rows")
    by_id = {row["review_id"]: row for row in annotations}
    errors, anchors, originals = [], [], {}
    if len(by_id) != len(annotations) or set(by_id) != {row["review_id"] for row in packet["rows"]}:
        errors.append("Review row identity mismatch")
    dataset_path = dataset_path or root.parent / "dataset.json"
    dataset = json.loads(dataset_path.read_text())
    snapshot = dataset_path.parents[2] / "snapshots" / dataset["snapshot_id"] / "inputs"
    sources = {row["document_id"]: row for row in dataset["sources"]}
    for row in packet["rows"]:
        reviewed = by_id.get(row["review_id"])
        if reviewed is None:
            continue
        if reviewed["required_claims_total"] != len(row["required_claims"]):
            errors.append(row["review_id"] + ": required claims total differs")
        expected_primary = (reviewed["conclusion_correct"] is True and reviewed["material_error"] is False
            and reviewed["all_material_claims_supported"] is True
            and reviewed["required_claims_covered"] == reviewed["required_claims_total"])
        if reviewed["overall_supported_correct"] is True and not expected_primary:
            errors.append(row["review_id"] + ": primary contradicts components")
        body = row.get("response")
        claims = body.get("claims", []) if isinstance(body, dict) else []
        submitted = [(claim["text"], cite) for claim in claims if isinstance(claim, dict)
                     and isinstance(claim.get("text"), str) and isinstance(claim.get("citations"), list)
                     for cite in claim["citations"] if isinstance(cite, dict)
                     and isinstance(cite.get("passage_id"), str) and isinstance(cite.get("quote"), str)]
        if len(submitted) != len(reviewed["citations"]):
            errors.append(row["review_id"] + ": citation count differs")
            continue
        for (claim, citation), assessed in zip(submitted, reviewed["citations"], strict=True):
            passage = row["cited_passages"].get(citation["passage_id"])
            if citation["passage_id"] not in row["provided_passage_ids"]:
                passage = None
            matches = resolve_quote(passage["text"], citation["quote"], allow_whitespace=True) if passage else ()
            expected = "invalid" if not matches else "ambiguous" if len(matches) > 1 else matches[0].match_kind
            compact_quote = "".join(citation["quote"].split())
            compact_text = "".join(passage["text"].split()) if passage else ""
            resegmented = bool(expected == "invalid" and compact_quote
                               and compact_text.count(compact_quote) == 1)
            review_policy_match = assessed["anchor_status"] == expected or (
                resegmented and assessed["anchor_status"] == "whitespace_only")
            ok = (review_policy_match and assessed["passage_id"] == citation["passage_id"]
                  and assessed["claim_text"] == claim and assessed.get("quote", citation["quote"]) == citation["quote"])
            anchors.append({"review_id": row["review_id"], "passage_id": citation["passage_id"],
                "strict_resolver_status": expected, "review_anchor_status": assessed["anchor_status"],
                "whitespace_resegmentation_difference": resegmented, "matches_review_policy": ok})
            if not ok:
                errors.append(row["review_id"] + ": citation identity or anchor status differs")
        for item in [*row["cited_passages"].values(), *row["reference_evidence"]]:
            source = sources[item["document_id"]]
            path = (snapshot / source["source_path"]).resolve()
            if not path.is_relative_to(snapshot.resolve()):
                raise ValueError("Source escapes snapshot")
            if str(path) not in originals:
                raw = subprocess.run(["pdftotext", "-raw", str(path), "-"], check=True, capture_output=True).stdout
                originals[str(path)] = {"source_sha256": sha256(path), "extraction_sha256": hashlib.sha256(raw).hexdigest(), "text": raw.decode()}
            original = originals[str(path)]
            valid = (original["source_sha256"] == item["source_sha256"]
                and original["extraction_sha256"] == item["extraction_sha256"]
                and original["text"][item["start"]:item["end"]] == item.get("text", item.get("quote")))
            if not valid:
                errors.append(row["review_id"] + ": packet source identity/span differs")
    report = {"scope": "structural and source/anchor audit only; semantic adjudication separate", "reviewer": reviewer,
        "status": "Verified" if not errors else "Planned", "packet_sha256": sha256(packet_path),
        "review_sha256": sha256(review_path), "code_sha256": sha256(Path(__file__)),
        "dataset_sha256": sha256(dataset_path),
        "resolver_sha256": sha256(Path(inspect.getfile(resolve_quote))), "row_count": len(annotations),
        "anchor_count": len(anchors), "anchors": anchors,
        "anchor_policy": "Report strict collapse-only resolver separately from reviewers' all-whitespace removal. Neither establishes semantic support.",
        "whitespace_resegmentation_differences": sum(row["whitespace_resegmentation_difference"] for row in anchors),
        "sources": {p: {k: v for k, v in d.items() if k != "text"} for p, d in originals.items()}, "errors": errors}
    atomic_json(output, report)
    print(json.dumps({k: v for k, v in report.items() if k not in {"anchors", "sources"}}))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--reviewer", choices=["reviewer-a", "reviewer-b"], required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--dataset", type=Path)
    args = parser.parse_args()
    audit(args.root, args.reviewer, args.output, args.dataset)
