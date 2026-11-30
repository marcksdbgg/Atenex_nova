"""Supplement strict raw-quote scores with explicit whitespace-only anchor resolution.

This is a post-run rendering diagnostic, never a replacement for frozen primary
metrics or a semantic claim-support judge. It does not modify model responses.
"""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from atenex_nova.domain.services.quote_anchor import resolve_quote
from prepare_legal_corpus import atomic_json, sha256


def analyze(root):
    rows = []
    for path in sorted((root / "responses").glob("*/*.json")):
        response = json.loads(path.read_text())
        if response["status"] != "ok":
            rows.append({"response_path": str(path.relative_to(root)), "status": "generation_failed"})
            continue
        bundle = json.loads((root / "bundles" / response["config_id"] / (response["case_id"] + ".json")).read_text())["bundle"]
        if bundle["bundle_hash"] != response["bundle_hash"]:
            raise ValueError("Response bundle mismatch")
        ps = {p["id"]: p for p in bundle["passages"]}
        citations = []
        for ci, claim in enumerate(response["response"]["claims"]):
            for citation in claim.get("citations", []):
                passage = ps.get(citation.get("passage_id"))
                matches = resolve_quote(passage["text"], citation.get("quote", ""), allow_whitespace=True) if passage else ()
                citations.append({"claim_index": ci, "citation": citation, "available_in_bundle": passage is not None,
                   "anchor_matches": [{**asdict(m), "source_start": passage["start"] + m.start,
                                       "source_end": passage["start"] + m.end} for m in matches],
                   "unique_resolved_anchor": len(matches) == 1,
                   "claim_support": None, "legal_applicability": None})
        rows.append({"response_path": str(path.relative_to(root)), "response_sha256": sha256(path),
                     "case_id": response["case_id"], "config_id": response["config_id"],
                     "repetition": response["repetition"], "citations": citations,
                     "raw_exact_valid": sum(any(m["match_kind"] == "exact" for m in c["anchor_matches"]) for c in citations),
                     "unique_anchor_resolved": sum(c["unique_resolved_anchor"] for c in citations),
                     "status": "analyzed"})
    return {"schema_version": 1, "evaluation_kind": "post_run_whitespace_rendering_diagnostic",
            "changes_frozen_primary_metrics": False, "run_complete": len(rows) == 252,
            "semantic_support_evaluated": False, "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = analyze(args.root)
    atomic_json(args.output, result)
    print(json.dumps({"responses": len(result["rows"]), "complete": result["run_complete"],
                      "raw_exact": sum(r.get("raw_exact_valid", 0) for r in result["rows"]),
                      "resolved_whitespace": sum(r.get("unique_anchor_resolved", 0) for r in result["rows"])}))
