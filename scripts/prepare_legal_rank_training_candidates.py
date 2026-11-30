"""Select train-only passage pairs for review; never infer negative legal labels."""

import argparse
import hashlib
import json
from pathlib import Path


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def frozen(root, pin):
    if sha256(root / "freeze.json") != pin:
        raise ValueError("Freeze differs")
    members = json.loads((root / "freeze.json").read_text())["files"]
    for name, expected in members.items():
        path = (root / name).resolve()
        if Path(name).is_absolute() or not path.is_relative_to(root.resolve()):
            raise ValueError("Frozen path escapes")
        if sha256(path) != expected:
            raise ValueError("Frozen member differs")
    return members


def interval(span):
    start, end = span["start"], span["end"]
    if type(start) is not int or type(end) is not int or not 0 <= start < end:
        raise ValueError("Invalid interval")
    return start, end


def related(candidate, span, complete=False):
    a, b = interval(candidate)
    c, d = interval(span)
    # This projection identifies an edition by original bytes, not legal validity.
    # Older normalized spans omit the redundant version_id; never omit source hashes.
    same = (all(candidate[k] == span[k] for k in
                ("document_id", "source_sha256", "extraction_sha256"))
            and candidate['version_id'] == span.get('version_id', span['source_sha256']))
    return same and (a <= c and d <= b if complete else max(a, c) < min(b, d))


def select(dataset, projected, split, rankings):
    """One containing window and one nonoverlapping window, both still unlabelled."""
    if dataset.get("held_out_test") is not False or dataset.get("dataset_role") != "development":
        raise ValueError("Only known development is eligible")
    cases = {c["id"]: c for c in dataset["cases"]}
    passages = {p["id"]: p for p in projected["passages"]}
    units = {u["id"]: u for u in dataset["evidence_units"]}
    if (len(cases) != len(dataset["cases"]) or len(passages) != len(projected["passages"])
            or len(units) != len(dataset["evidence_units"])):
        raise ValueError("Duplicate identities")
    assignments = split["assignments"]
    if set(assignments) != set(cases) or set(assignments.values()) - {
            "train", "tuning_validation", "teacher_validation"}:
        raise ValueError("Role universe differs")
    if any(c["split"] != "development" for c in cases.values()):
        raise ValueError("Mixed dataset roles")
    queries = {c["id"]: c["question"] for c in projected["cases"]}
    if len(queries) != len(projected["cases"]) or queries != {
            cid: c["question"] for cid, c in cases.items()}:
        raise ValueError("Question projection differs")
    eligible = {cid for cid, c in cases.items()
                if assignments[cid] == "train" and c["answerability"] == "answerable"}
    if set(rankings) != eligible:
        raise ValueError("Only and all eligible train rankings may be consumed")
    rows, keys, exclusions = [], {}, []
    for cid in sorted(eligible):
        case = cases[cid]
        unit_ids = (set(case["declared_evidence_unit_ids"])
                    | set(case.get('additional_context_evidence_unit_ids', []))
                    | {uid for group in case.get('alternative_complete_evidence_sets', []) for uid in group}
                    | {uid for claim in case['required_claims'] for uid in claim.get('evidence_unit_ids', [])})
        if not unit_ids or not unit_ids <= units.keys():
            raise ValueError("Missing reference evidence")
        spans = [s for uid in sorted(unit_ids) for s in units[uid]["spans"]]
        for span in spans:
            a, b = interval(span)
            if not isinstance(span["quote"], str) or len(span["quote"]) != b-a:
                raise ValueError("Reference span text/interval differs")
        ranking = rankings[cid]
        if ranking["case_id"] != cid or ranking["config_id"] != "E0-HYBRID":
            raise ValueError("Ranking identity differs")
        ids = [r["passage_id"] for r in ranking["ranking"]]
        if not 1 <= len(ids) <= 100 or len(ids) != len(set(ids)) or not set(ids) <= passages.keys():
            raise ValueError("Invalid candidate pool")
        for pid in ids:
            a, b = interval(passages[pid])
            if len(passages[pid]["text"]) != b-a:
                raise ValueError("Passage text/interval differs")
            for span in spans:
                if related(passages[pid], span):
                    start, end = max(a, span['start']), min(b, span['end'])
                    excerpt = passages[pid]["text"][start-a:end-a]
                    expected = span['quote'][start-span['start']:end-span['start']]
                    if excerpt != expected:
                        raise ValueError("Same extraction identity has contradictory text")
        containing = next((pid for pid in ids if any(
            related(passages[pid], s, True) for s in spans)), None)
        nonoverlap = next((pid for pid in ids if not any(
            related(passages[pid], s) for s in spans)), None)
        if containing is None or nonoverlap is None:
            exclusions.append({"case_id": cid, "reason": "No complete pair inside fixed pool",
                               "containing_found": containing is not None,
                               "nonoverlap_found": nonoverlap is not None})
            continue
        for kind, pid in (("contains_reference_span", containing),
                          ("no_reference_overlap", nonoverlap)):
            review_id = "RT-" + digest([cid, pid])[:24]
            if review_id in keys:
                raise ValueError("Review identity collision")
            keys[review_id] = {"case_id": cid, "passage_id": pid, "role": "train",
                               "selection_stratum": kind, "hybrid_rank": ids.index(pid)+1}
            rows.append({"review_id": review_id, "question": case["question"],
                         "reference_answer": case["acceptable_answer"],
                         "required_claims": case["required_claims"],
                         "forbidden_claims": case["forbidden_claims"],
                         "reference_spans": spans, "candidate": passages[pid],
                         "relevance_label": None})
    rows.sort(key=lambda r: digest([418, r["review_id"]]))
    return {"schema_version": 1, "status": "Planned", "rows": rows,
            "rubric": {
                "scope": "Closed supplied snapshot; review actual candidate text, not model output.",
                "labels": "1 only if the candidate supplies a material rule, exception or limitation useful to this question; 0 only if source-based review establishes no material relevance; null for unresolved interpretation or extraction.",
                "incomplete": "A relevant passage need not answer the entire question. Partial evidence is not automatically negative.",
                "nonexhaustive": "Reference spans are not exhaustive relevance judgements. No reference overlap is never a negative label by itself.",
                "required": "Independent source-based rationale, cited candidate intervals, ambiguity and extraction flags. No training before double review and adjudication.",
                "provenance": "Automated reviewers, not human certification. Known development only."}}, keys, exclusions


def prepare(dataset_path, dataset_pin, retrieval, retrieval_pin, split_root, split_pin, output):
    if output.exists():
        raise FileExistsError("Preserve prior candidate preparation")
    if sha256(dataset_path) != dataset_pin:
        raise ValueError("Reference dataset differs")
    members = frozen(retrieval, retrieval_pin)
    frozen(split_root, split_pin)
    dataset = json.loads(dataset_path.read_text())
    projected = json.loads((retrieval / "dataset.json").read_text())
    split = json.loads((split_root / "split.json").read_text())
    if split["inputs"].get(str(dataset_path.resolve())) != dataset_pin:
        raise ValueError("Split does not bind reference dataset")
    paths = {}
    for case in dataset["cases"]:
        cid = case["id"]
        if split["assignments"][cid] == "train" and case["answerability"] == "answerable":
            rel = f"rankings/E0-HYBRID/{cid}.json"
            if rel not in members:
                raise ValueError("Train ranking not frozen")
            paths[cid] = retrieval / rel
    packet, keys, exclusions = select(dataset, projected, split,
                                     {cid: json.loads(p.read_text()) for cid, p in paths.items()})
    manifest = {"status": "Implemented", "scope": "Candidate selection only; no training labels or fits",
                "selection": "First hybrid window containing any full referenced span and first window with zero reference overlap, from the same top100 pool; skip whole pair when absent. Reference union includes declared units, complete alternatives, required-claim evidence and additional context. Strata are not labels.",
                "eligible_train_questions": len(paths), "selected_pairs": len(packet["rows"]),
                "selected_questions": len(keys)//2, "exclusions": exclusions,
                "same_supervision_consumers": ["LAYA-FT", "SPECIALIST-FT"],
                "labels_adjudicated": False, "training_executed": False,
                "tuning_or_teacher_examples_selected_or_labelled": False,
                "input_read_scope": "Full development reference and projected datasets parsed and identities/questions checked; frozen retrieval members hashed. Only eligible train rankings parsed for candidate selection; no tuning or teacher example selected or labelled.",
                "held_out_test": False,
                "reference_dataset_sha256": dataset_pin,
                "retrieval_freeze_sha256": retrieval_pin, "split_freeze_sha256": split_pin,
                "inputs": {str(p.resolve()): sha256(p) for p in
                           [dataset_path, retrieval/'freeze.json', retrieval/'dataset.json',
                            split_root/'freeze.json', split_root/'split.json', *paths.values()]},
                "code_sha256": sha256(Path(__file__))}
    output.mkdir(parents=True)
    for name, body in (("packet.json", packet), ("coordinator-key.json", keys),
                       ("manifest.json", manifest)):
        (output/name).write_text(json.dumps(body, ensure_ascii=False, indent=2, allow_nan=False)+'\n')
    (output/Path(__file__).name).write_bytes(Path(__file__).read_bytes())
    (output/'freeze.json').write_text(json.dumps({"status": "Implemented", "files": {
        p.name: sha256(p) for p in sorted(output.iterdir()) if p.is_file()}}, indent=2)+'\n')
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("dataset-path", "retrieval", "split-root", "output"):
        parser.add_argument('--'+name, type=Path, required=True)
    for name in ("dataset-pin", "retrieval-pin", "split-pin"):
        parser.add_argument('--'+name, required=True)
    result = prepare(**vars(parser.parse_args()))
    print(json.dumps({k: result[k] for k in
                      ("eligible_train_questions", "selected_pairs", "selected_questions", "exclusions")}))
