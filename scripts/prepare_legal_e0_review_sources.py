"""Freeze original-byte copies and source coordinates for E0 response review only."""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from atenex_nova.legal_evidence.infrastructure.file_generation_store import (
    FileGenerationStore,
)
from atenex_nova.legal_evidence.infrastructure.json_inventory import (
    load_active_inventory,
)
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256


def prepare(reference_path, reference_pin, inventory_root, output):
    if output.exists():
        raise FileExistsError("Preserve previous review source catalog")
    if sha256(reference_path) != reference_pin:
        raise ValueError("Reference pin mismatch")
    reference = json.loads(reference_path.read_text())
    if reference["dataset_role"] != "development" or reference["held_out_test"]:
        raise ValueError("Only known development references accepted")
    inventory = load_active_inventory(FileGenerationStore(inventory_root / "store"))
    docs = {}
    for unit in reference["evidence_units"]:
        for span in unit["spans"]:
            docs.setdefault(span["source_sha256"], set()).add(span["document_id"])
    if any(len(values) != 1 for values in docs.values()):
        raise ValueError("Ambiguous original document identity")
    source_hashes = {s["source_sha256"] for s in reference["sources"]}
    if source_hashes != set(docs):
        raise ValueError("Source/reference catalog differs")
    raw_sources = {}
    for source in reference["sources"]:
        path = Path(source["source_path"])
        if sha256(path) != source["source_sha256"]:
            raise ValueError("Original source changed")
        raw = subprocess.run(["pdftotext", "-raw", str(path), "-"], check=True, capture_output=True, timeout=60).stdout
        if hashlib.sha256(raw).hexdigest() != source["extraction_sha256"]:
            raise ValueError("Original extraction changed")
        raw_sources[source["source_sha256"]] = raw.decode()
    passages = []
    extractions = {s["source_sha256"]: s["extraction_sha256"] for s in reference["sources"]}
    for p in inventory.passages:
        source_hash = p.version.source_sha256
        raw = raw_sources[source_hash]
        if (raw[p.start:p.end] != p.text or p.extraction_id != extractions[source_hash]
                or (p.page_start, p.page_end) != (raw[:p.start].count("\f")+1, raw[:p.end-1].count("\f")+1)):
            raise ValueError("Inventory passage differs from original")
        passages.append({"id": p.id, "document_id": next(iter(docs[source_hash])),
            "source_sha256": source_hash, "extraction_sha256": p.extraction_id,
            "version_id": source_hash, "start": p.start, "end": p.end, "text": p.text,
            "physical_pdf_page_start": p.page_start, "physical_pdf_page_end": p.page_end})
    evidence = []
    for unit in reference["evidence_units"]:
        for i, span in enumerate(unit["spans"]):
            raw = raw_sources[span["source_sha256"]]
            if (type(span["start"]) is not int or type(span["end"]) is not int
                    or not 0 <= span["start"] < span["end"] <= len(raw)
                    or type(span["physical_pdf_page_start"]) is not int
                    or type(span["physical_pdf_page_end"]) is not int
                    or (span["physical_pdf_page_start"], span["physical_pdf_page_end"]) !=
                       (raw[:span["start"]].count("\f")+1, raw[:span["end"]-1].count("\f")+1)
                    or raw[span["start"]:span["end"]] != span["quote"]
                    or span["extraction_sha256"] != extractions[span["source_sha256"]]):
                raise ValueError("Reference span differs from original")
            evidence.append({**span, "id": unit["id"] + f"::span-{i}", "unit_id": unit["id"],
                             "version_id": span["source_sha256"]})
    snapshot_id = "e0-review-sources-" + digest(sorted(source_hashes))
    # Same layout as existing source/offset auditors; these are verified copies,
    # never links escaping their frozen input root or a replacement corpus.
    snapshot = output.parents[1] / "snapshots" / snapshot_id / "inputs"
    sources = []
    for source in reference["sources"]:
        name = source["source_sha256"] + ".pdf"
        target = snapshot / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            if sha256(target) != source["source_sha256"]:
                raise ValueError("Existing original-byte copy differs")
        else:
            temporary = target.with_suffix(".tmp")
            shutil.copyfile(source["source_path"], temporary)
            if sha256(temporary) != source["source_sha256"]:
                raise ValueError("Original-byte copy failed")
            temporary.replace(target)
        sources.append({**source, "original_source_path": source["source_path"], "source_path": name,
                        "document_id": next(iter(docs[source["source_sha256"]]))})
    # The five reused controls retain their original EP-70003 document ID.
    cpp = next(s for s in sources if s["source_sha256"] == "29ea6ebe1dc6ccced9bc3c455197a2a0b98e1fbc3d7d0a1662df542dc5db8387")
    sources.append({**cpp, "document_id": "EP-70003", "alias_scope": "Existing reused control identity only"})
    result = {"status": "Verified", "scope": "E0 reviewer source catalog only; not generator input",
        "snapshot_id": snapshot_id, "sources": sources, "passages": passages, "evidence": evidence,
        "reference_path": str(reference_path), "reference_sha256": reference_pin,
        "inventory_generation": inventory.reference.id, "inventory_snapshot": inventory.reference.snapshot_id,
        "cases": reference["cases"], "held_out_test": False, "human_review": False,
        "code_sha256": sha256(Path(__file__)), "source_copy_policy": "Byte-identical verified copies; originals preserved"}
    atomic_json(output / "dataset.json", result)
    (output / Path(__file__).name).write_bytes(Path(__file__).read_bytes())
    atomic_json(output / "freeze.json", {"files": {p.name: sha256(p) for p in output.iterdir() if p.is_file()},
        "source_copies": {str(snapshot / s["source_path"]): s["source_sha256"] for s in sources}})
    print(json.dumps({"passages": len(passages), "reference_spans": len(evidence), "sources": len(source_hashes),
                      "dataset_sha256": sha256(output / "dataset.json")}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("reference", "inventory", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--pin", required=True)
    args = parser.parse_args()
    prepare(args.reference, args.pin, args.inventory, args.output)
