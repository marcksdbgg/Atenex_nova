"""Publish verified whole-file windows and reviewed source anchors, without query gold."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from atenex_nova.legal_evidence.domain.models import (
    InstrumentVersion,
    LegalPassage,
    LegalRelation,
)
from atenex_nova.legal_evidence.infrastructure.file_generation_store import (
    FileGenerationStore,
)
from atenex_nova.legal_evidence.infrastructure.json_inventory import (
    load_active_inventory,
    publish_inventory,
)
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256


def publish(passages_path, graph_path, output):
    if output.exists():
        raise FileExistsError("Preserve prior publication")
    flat = json.loads(passages_path.read_text())
    graph = json.loads(graph_path.read_text())
    if graph["status"] != "Verified":
        raise ValueError("Graph must be explicitly adjudicated")
    originals = {}
    for unit in graph["evidence_units"]:
        source_id = unit["source_sha256"]
        if source_id not in originals:
            source = Path(unit["source_path"])
            if sha256(source) != source_id:
                raise ValueError("Original PDF changed")
            raw = subprocess.run(["pdftotext", "-raw", str(source), "-"], capture_output=True,
                                 check=True, timeout=60).stdout
            originals[source_id] = {"path": str(source), "text": raw.decode(),
                                    "extraction_sha256": hashlib.sha256(raw).hexdigest()}
        source = originals[source_id]
        if (source["extraction_sha256"] != unit["extraction_sha256"]
                or source["text"][unit["raw_char_start"]:unit["raw_char_end"]] != unit["quote"]):
            raise ValueError("Reviewed source anchor changed")
    snapshot_id = "e0-" + digest({"passages": sha256(passages_path), "graph": sha256(graph_path),
                                   "sources": sorted(originals)})
    runtime = []
    origins = {}
    for item in flat:
        source = originals[item["source_sha256"]]
        if (item["version_id"] != item["source_sha256"]
                or source["extraction_sha256"] != item["extraction_sha256"]
                or source["text"][item["start"]:item["end"]] != item["text"]):
            raise ValueError("Flat source window changed")
        # A window may cross instruments and quoted modifications. Do not infer
        # instrument identity or legal validity from a filename or PDF hash.
        version = InstrumentVersion("documentary:" + item["source_sha256"], "unknown",
                                    item["source_sha256"], authority_role="unclassified_documentary_window")
        runtime.append(LegalPassage(item["id"], snapshot_id, "staging", version,
                                   item["extraction_sha256"], item["start"], item["end"], item["text"],
                                   page_start=item["page_start"], page_end=item["page_end"]))
        origins[item["id"]] = {"kind": "whole_file_window", "instrument_resolution": "unknown"}
    aliases = {}
    for unit in graph["evidence_units"]:
        uid = unit["unit_id"]
        if uid in {"L-PUB", "D-PUB"}:
            instrument, role = "unknown", "journal_publication_metadata"
        elif uid in {"L-FINAL-1", "L-FINAL-2"}:
            instrument, role = "pe:ley:30076", "official_original_clause"
        elif uid in {"D-MOD3", "D-ENTRY", "D-PROGRESS", "D-TRANS", "A-DL1585-5", "A-DL1585-10"}:
            instrument, role = "pe:dl:1585", "official_original_clause"
        elif uid in {"A-DL1322-5-QUOTED", "A-DL1322-5A-QUOTED"}:
            instrument, role = "pe:dl:1322", "amended_or_inserted_text_as_printed_with_ellipses"
        elif uid.startswith("C-"):
            instrument, role = "pe:constitucion:1993", "official_compilation_with_editorial_notes"
        elif uid.startswith(("P-", "L-268", "L-274", "D-268", "D-283", "D-284")):
            instrument = "pe:dl:957"
            role = "official_compilation_with_editorial_notes" if uid.startswith("P-") else "amended_text_as_printed"
        else:
            raise ValueError("Unclassified reviewed anchor: " + uid)
        pid = "anchor-" + digest([unit["source_sha256"], unit["extraction_sha256"],
                                  unit["raw_char_start"], unit["raw_char_end"]])[:20]
        aliases[uid] = pid
        if pid in origins:
            raise ValueError("Duplicate source anchor identity")
        version = InstrumentVersion("observed:" + digest([instrument, unit["source_sha256"]]), instrument,
                                    unit["source_sha256"], authority_role=role)
        runtime.append(LegalPassage(pid, snapshot_id, "staging", version, unit["extraction_sha256"],
                                   unit["raw_char_start"], unit["raw_char_end"], unit["quote"],
                                   disposition_id=None, page_start=unit["physical_pdf_page_start"],
                                   page_end=unit["physical_pdf_page_end"]))
        origins[pid] = {"kind": "reviewed_source_anchor", "source_unit_id": uid,
                        "literal_locator": unit["instrument_locator"], "instrument_id": instrument,
                        "legal_validity_interval": "unknown"}
    edges = [LegalRelation(**{**edge, "source_id": aliases[edge["source_id"]],
                              "target_id": aliases[edge["target_id"]] if edge["target_id"] is not None else None,
                              "evidence_id": aliases[edge["evidence_id"]]}) for edge in graph["reviewed_relations"]]
    return _publish_complete_directory(
        output, lambda staging: _write_publication(passages_path, graph_path, staging,
            snapshot_id, runtime, edges, flat, aliases, origins))


def _publish_complete_directory(output, writer):
    """Expose a new output only after inventory, readback and receipts succeed.

    Failed staging is retained for diagnosis; rerunning uses a fresh staging
    directory and never overwrites a completed output.
    """
    if output.exists():
        raise FileExistsError("Preserve prior publication")
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix="." + output.name + "-staging-", dir=output.parent))
    try:
        reference = writer(staging)
        if output.exists():
            raise FileExistsError("Concurrent publication appeared")
        os.rename(staging, output)
    except Exception as exc:
        raise RuntimeError("Publication incomplete; inspect preserved staging: " + str(staging)) from exc
    print(json.dumps({"generation_id": reference.id, "output": str(output)}))
    return reference


def _write_publication(passages_path, graph_path, output, snapshot_id, runtime, edges, flat, aliases, origins):
    store = FileGenerationStore(output / "store")
    published = publish_inventory(store, snapshot_id=snapshot_id, passages=runtime, relations=edges)
    if load_active_inventory(store, expected_snapshot_id=snapshot_id) != published:
        raise ValueError("Published inventory readback differs")
    atomic_json(output / "source-origins.json", origins)
    atomic_json(output / "publication.json", {
        "status": "Verified", "snapshot_id": snapshot_id, "generation_id": published.reference.id,
        "passages_sha256": sha256(passages_path), "graph_sha256": sha256(graph_path),
        "code_sha256": sha256(Path(__file__)), "flat_windows": len(flat), "reviewed_anchors": len(aliases),
        "runtime_passages": len(runtime), "relations": len(edges),
        "unresolved_targets": sum(e.target_id is None for e in edges), "query_gold_read": False,
        "source_origins_sha256": sha256(output / "source-origins.json"),
        "limits": ["Local typed generation readback only; no live API, SQL or vector activation.",
            "Flat windows retain unknown instrument identity, including journal neighbors and crossing boundaries.",
            "Observed source-version identities do not certify applicability or a complete historical validity interval.",
            "The reviewed subgraph was authored on known development material; it is not a held-out graph.",
            "No question, required evidence set or answer is read by this publication adapter.",
            "This publication does not execute the E0 retrieval/generation treatments."]})
    return published.reference



if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("passages", "graph", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    publish(args.passages, args.graph, args.output)
