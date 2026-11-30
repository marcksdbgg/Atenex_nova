"""Build AJ-00 coverage and an AJ-01 page ledger from a verified frozen snapshot."""

import argparse
import json
from pathlib import Path

from prepare_legal_corpus import atomic_json, pdf_pages, verify_snapshot


def inventory(snapshot, seeds_path, output):
    manifest = verify_snapshot(snapshot)
    corpus = snapshot / "inputs"
    catalog = json.loads((corpus / "00_catalogo/catalogo.json").read_text())
    seeds = json.loads(seeds_path.read_text())
    evidence = {e["id"]: e for e in seeds["evidence"]}
    affected = {}
    for case in seeds["cases"]:
        for evidence_set in case["required_evidence_sets"]:
            for evidence_id in evidence_set:
                doc_id = evidence[evidence_id]["document_id"]
                affected.setdefault(doc_id, set()).add(case["id"])
    reconciled = {d["id"]: d for d in manifest["reconciliation"]["documents"]}
    documents, pages, requests = [], [], []
    for doc in catalog["documentos"]:
        entry = reconciled[doc["id"]]
        is_pdf = Path(doc["archivo"]).suffix.lower() == ".pdf"
        count = pdf_pages(corpus / doc["archivo"]) if is_pdf else None
        if is_pdf and count != entry["pages_declared"]:
            raise ValueError(f"Page count mismatch: {doc['id']}")
        documents.append({
            "document_id": doc["id"], "title": doc["titulo"],
            "catalog_topic": doc["carpeta"], "source_role_declared": doc.get("tipo"),
            "source_sha256": entry["source_sha256"], "source_path": doc["archivo"],
            "legacy_text_sha256": entry["text_sha256"],
            "source_url": doc.get("url"), "downloaded_at_utc": doc.get("descarga_utc"),
            "declared_editorial_cutoff": doc.get("corte_declarado"),
            "redistribution_license": None, "applicability_period": None,
            "territorial_scope_verified": None, "physical_pdf_pages": count,
            "affected_development_cases": sorted(affected.get(doc["id"], [])),
            "notice_only_legacy_text": entry["notice_only"],
            "source_integrity_status": "Verified", "legal_coverage_status": "Planned",
            "benchmark_eligible": False})
        for number in range(1, (count or 0) + 1):
            pages.append({"document_id": doc["id"], "pdf_page": number,
                          "source_sha256": entry["source_sha256"],
                          "processing_status": "Planned", "text_sha256": None,
                          "visual_review_status": "Planned", "legal_review_status": "Planned"})
        if entry["notice_only"]:
            requests.append({"request_id": f"extract-{doc['id']}", "priority": "P0",
                             "kind": "defective_text", "document_id": doc["id"],
                             "affected_development_cases": sorted(affected.get(doc["id"], [])),
                             "resolution_status": "Planned",
                             "acceptance": "OCR and visual verification of every physical page"})
    atomic_json(output / "coverage-manifest.json", {
        "schema_version": 1, "snapshot_id": manifest["snapshot_id"],
        "scope": "Closed documentary snapshot; penal/procedural development pilot",
        "limitations": ["Catalog categories are not verified legal coverage",
                        "No complete dependency chains or current-law applicability certified",
                        "HTML requires DOM anchors; PDF pages are never assigned to HTML",
                        "Public availability does not grant redistribution permission"],
        "documents": documents})
    atomic_json(output / "source-requests.json", {
        "schema_version": 1, "snapshot_id": manifest["snapshot_id"],
        "dependency_mapping_status": "Planned",
        "limitations": "Extraction defects only; acquisition dependencies require case review",
        "requests": requests})
    atomic_json(output / "page-ledger-initial.json", {
        "schema_version": 1, "snapshot_id": manifest["snapshot_id"],
        "purpose": "Initial inventory; extraction checkpoints hold subsequent machine processing",
        "pdf_pages": len(pages), "html_documents_without_pdf_pages": sum(d["physical_pdf_pages"] is None for d in documents),
        "pages": pages})
    return {"snapshot_id": manifest["snapshot_id"], "documents": len(documents),
            "pdf_pages": len(pages), "requests": len(requests)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--seeds", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    for protected in (args.snapshot.resolve(),
                      Path(verify_snapshot(args.snapshot)["source_root"]).resolve()):
        if args.output.resolve().is_relative_to(protected):
            parser.error("Keep reports outside source and frozen snapshot")
    print(json.dumps(inventory(args.snapshot, args.seeds, args.output), indent=2))
