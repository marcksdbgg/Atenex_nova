"""Freeze a diagnostic dataset from reviewed pages, not just relevant gold spans."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from legal_experiment_core import digest, evidence_metrics
from prepare_legal_corpus import atomic_json, sha256, verify_snapshot

BGE_REV = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"
QWEN_REV = "e61197ed45024b0ed8a2d74b80b4d909f1255473"


def build(snapshot, review, output):
    from transformers import AutoTokenizer

    if output.exists():
        raise ValueError("Dataset output already exists; do not mutate a frozen run")
    manifest = verify_snapshot(snapshot)
    packet = json.loads((review / "blind-review-packet.json").read_text())
    annotations = json.loads((review / "annotator-b/annotations.json").read_text())
    validation = json.loads((review / "annotator-b/validation.json").read_text())
    for reviewer in ("a", "b"):
        audit = json.loads((review / f"audit-{reviewer}.json").read_text())
        if audit["failed_cases"] or audit["annotations_sha256"] != sha256(review / f"annotator-{reviewer}/annotations.json"):
            raise ValueError("Review audit failed or changed")
    if packet["snapshot_id"] != manifest["snapshot_id"] or annotations["snapshot_id"] != manifest["snapshot_id"]:
        raise ValueError("Snapshot mismatch")
    tokenizer = AutoTokenizer.from_pretrained("BAAI/bge-reranker-v2-m3", revision=BGE_REV, local_files_only=True)
    canonical = AutoTokenizer.from_pretrained("Qwen/Qwen3-Reranker-0.6B", revision=QWEN_REV, local_files_only=True)
    inventory = {d["id"]: d for d in manifest["reconciliation"]["documents"]}
    passages, evidence, raw_docs, sources = [], {}, {}, []
    for doc_id, pages in sorted(validation["textual_complete_pages_read"].items()):
        doc = inventory[doc_id]
        source = snapshot / "inputs" / doc["source_path"]
        raw = subprocess.run(["pdftotext", "-raw", str(source), "-"], capture_output=True, check=True).stdout.decode()
        raw_docs[doc_id] = raw
        raw_hash = hashlib.sha256(raw.encode()).hexdigest()
        identity = {"document_id": doc_id, "source_sha256": doc["source_sha256"],
                    "extraction_sha256": raw_hash, "version_id": doc["source_sha256"],
                    "valid_from": None, "valid_to": None, "recorded_from": "2026-10-18",
                    "recorded_to": None, "source_path": doc["source_path"]}
        sources.append({**identity, "reviewed_pages": pages, "review_origin": "agent_reviewed"})
        boundaries = [0]
        for page in raw.split("\f"):
            boundaries.append(boundaries[-1] + len(page) + 1)
        # Adjacent reviewed pages stay contiguous; windows never bridge an unread page.
        groups = []
        for page in sorted(pages):
            if groups and groups[-1][-1] == page - 1:
                groups[-1].append(page)
            else:
                groups.append([page])
        for group in groups:
            begin, finish = boundaries[group[0] - 1], min(boundaries[group[-1]], len(raw))
            text = raw[begin:finish]
            offsets = tokenizer(text, add_special_tokens=False, return_offsets_mapping=True)["offset_mapping"]
            for idx in range(0, len(offsets), 280):
                start = begin + offsets[idx][0]
                end = begin + (offsets[idx + 360][0] if idx + 360 < len(offsets) else len(text))
                body = raw[start:end]
                if not body.strip():
                    continue
                passage = {**identity, "start": start, "end": end, "text": body,
                           "page_start": raw[:start].count("\f") + 1,
                           "page_end": raw[:max(start, end - 1)].count("\f") + 1}
                passage["id"] = "p-" + digest(passage)[:20]
                passage["canonical_tokens"] = len(canonical(body, add_special_tokens=False)["input_ids"])
                passages.append(passage)
                if idx + 360 >= len(offsets):
                    break
    # Explicit TXT-only scope remains distinct from the PDF/OCR representation.
    doc = inventory["PJ-PENAL-1"]
    raw = (snapshot / "inputs" / doc["text_path"]).read_bytes().decode()
    p = {"document_id": "PJ-PENAL-1-TXT", "source_sha256": doc["text_sha256"],
         "extraction_sha256": doc["text_sha256"], "version_id": doc["text_sha256"],
         "source_path": doc["text_path"], "start": 0, "end": len(raw), "text": raw,
         "page_start": None, "page_end": None, "valid_from": None, "valid_to": None,
         "recorded_from": "2026-10-18", "recorded_to": None}
    p["id"] = "p-" + digest(p)[:20]
    p["canonical_tokens"] = len(canonical(raw, add_special_tokens=False)["input_ids"])
    passages.append(p)
    cases = []
    questions = {c["id"]: c for c in packet["cases"]}
    for c in annotations["cases"]:
        alternatives = []
        if c["answerability"] == "answerable":
            sets = c.get("minimal_evidence_sets_for_core_negative_conclusion", c["alternative_complete_evidence_sets"])
            for alternative in sets:
                ids = []
                for e in alternative["evidence"]:
                    raw = raw_docs[e["document_id"]]
                    start, end = e["raw_char_start"], e["raw_char_end"]
                    if raw[start:end] != e["quote"]:
                        raise ValueError(f"Offset mismatch {c['case_id']}")
                    unit = {"document_id": e["document_id"], "source_sha256": e["source_sha256"],
                            "extraction_sha256": hashlib.sha256(raw.encode()).hexdigest(),
                            "version_id": e["source_sha256"], "start": start, "end": end,
                            "quote": e["quote"], "weight": 1}
                    eid = "e-" + digest(unit)[:20]
                    evidence[eid] = {"id": eid, **unit}
                    ids.append(eid)
                alternatives.append(ids)
        question = questions[c["case_id"]]
        # Connected normative groups are computed below, not independently per paraphrase.
        cases.append({**question, "answerability": c["answerability"],
                      "required_evidence_sets": alternatives, "reference_answer": c["answer"],
                      "required_claims": c["required_claims"], "forbidden_claims": c["forbidden_claims"],
                      "reference_origin": "agent_reviewed", "split": "development"})
    components = [{evidence[eid]["document_id"] for s in c["required_evidence_sets"] for eid in s} for c in cases]
    for _ in cases:
        for i, group in enumerate(components):
            for j, other in enumerate(components):
                if group & other:
                    components[i] = components[j] = group | other
                    group = components[i]
    for case, group in zip(cases, components):
        case["group_id"] = "norm-" + digest(sorted(group))[:12] if group else case["id"]
        score = evidence_metrics(case, passages, evidence)
        if case["answerability"] == "answerable" and score["cc"] != 1:
            raise ValueError(f"Reviewed corpus does not contain complete evidence: {case['id']}")
    result = {"schema_version": 1, "snapshot_id": manifest["snapshot_id"],
              "plan_revision": "AJ-plan-v2", "split": "development", "reference_origin": "agent_reviewed",
              "sources": sources, "passages": passages, "cases": cases, "evidence": list(evidence.values()),
              "segmentation": {"tokenizer": "BAAI/bge-reranker-v2-m3", "revision": BGE_REV,
                               "window_tokens": 360, "overlap_tokens": 80, "source_mode": "pdftotext -raw"},
              "canonical_tokenizer": {"model": "Qwen/Qwen3-Reranker-0.6B", "revision": QWEN_REV},
              "reference_inputs": {name: sha256(review / name) for name in ["blind-review-packet.json",
                   "annotator-a/annotations.json", "annotator-b/annotations.json", "coordinator-review.json"]},
              "limitations": ["Reviewed-page subset selected using known development anchors; strong selection bias",
                              "Full-source retrieval quality cannot be inferred", "Not held-out or human-adjudicated",
                              "Fixed token windows deliberately allow evidence chains to require several chunks",
                              "Case 014 CEI/CC targets minimal core negative conclusion; all generated claims need separate support review",
                              "Current legal applicability and unknown validity intervals not adjudicated"]}
    result["generation_id"] = "gen-" + digest(passages)
    result["dataset_version"] = "dev28-" + digest(result)
    output.mkdir(parents=True)
    atomic_json(output / "dataset.json", result)
    print(json.dumps({"dataset_version": result["dataset_version"], "cases": len(cases),
                      "passages": len(passages), "sources": len(sources), "evidence_units": len(evidence)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--review", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.snapshot, args.review, args.output)
