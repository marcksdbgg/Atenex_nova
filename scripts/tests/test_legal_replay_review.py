import copy
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from legal_experiment_core import digest, make_bundle
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_replay_review import inspect_response, prepare


def response(body=None, **changes):
    body = body or {"answer": "Respuesta", "claims": [], "insufficiency": None}
    return {"status": "ok", "response": body, "complete_generation": True,
            "raw_response": {"response": json.dumps(body), "done_reason": "stop"}, **changes}


def test_malformed_claim_is_retained_without_repair_or_legal_label():
    row = response({"answer": "Texto legible", "claims": ["insufficiency"]}, status="failed")
    original = copy.deepcopy(row)
    body, cites, problems = inspect_response(row)
    assert body == original["response"] and row == original and cites == []
    assert {"runner_failure", "invalid_insufficiency", "claim_0_invalid"} <= set(problems)


def test_truncated_valid_json_cannot_be_technical_success():
    row = response(complete_generation=False)
    row["raw_response"]["done_reason"] = "length"
    assert "generation_not_complete" in inspect_response(row)[2]


def test_stored_body_cannot_silently_differ_from_raw_output():
    row = response()
    row["response"]["answer"] = "Edited"
    with pytest.raises(ValueError, match="differs from raw"):
        inspect_response(row)


@pytest.fixture
def inputs(tmp_path):
    source, replay, controls = (tmp_path / x for x in ("source", "replay", "controls"))
    passage = {"id": "p", "text": "Regla", "document_id": "doc", "page_start": 1, "page_end": 1,
               "start": 0, "end": 5, "source_sha256": "s", "extraction_sha256": "x", "version_id": "v"}
    case = {"id": "q", "question": "Pregunta", "fact_date": None, "answerability": "answerable",
            "reference_answer": "Referencia", "required_claims": [], "forbidden_claims": [],
            "required_evidence_sets": [["e"]]}
    dataset = {"dataset_version": "d", "snapshot_id": "s", "generation_id": "g",
               "cases": [case], "passages": [passage], "evidence": [{"id": "e", "quote": "Regla"}]}
    atomic_json(source / "dataset.json", dataset)
    manifest = {"source_root": str(source), "frozen_input_sha256": {"dataset.json": sha256(source / "dataset.json")}}
    atomic_json(replay / "manifest.json", manifest)
    for config in ("H0", "BGE", "QWEN"):
        bundle = make_bundle(dataset, case, [passage], config, 4096, "fixture")
        atomic_json(source / f"bundles/{config}/q.json", {"bundle": bundle})
        for rep in range(3):
            rel = f"responses/{config}/q-r{rep}.json"
            atomic_json(source / rel, {"prompt_sha256": "prompt"})
            row = response(case_id="q", config_id=config, repetition=rep, run_hash=digest(manifest),
                           bundle_hash=bundle["bundle_hash"], prompt_sha256="prompt")
            if config == "BGE" and rep == 2:
                row["status"] = "failed"
            atomic_json(replay / rel, row)
    atomic_json(controls / "packet.json", {"rubric": {}, "rows": [{"review_id": "old", "response": {"answer": "Control"}}]})
    atomic_json(controls / "coordinator-key.json", {"old": {"kind": "control", "expect_primary": True}})
    return source, replay, controls


def test_preparation_keeps_all_jobs_and_excludes_controls_from_observed_count(inputs, tmp_path):
    source, replay, controls = inputs
    out = tmp_path / "batch"
    prepare(source, replay, out, 0, 1, controls)
    manifest = json.loads((out / "preparation-manifest.json").read_text())
    assert (manifest["observed"], manifest["technical_complete"], manifest["controls"]) == (9, 8, 1)
    packet = json.loads((out / "packet.json").read_text())
    assert len(packet["rows"]) == 10
    assert not any("config_id" in row or "generator_id" in row for row in packet["rows"])
    ledger = json.loads((out / "technical-ledger.json").read_text())
    assert all(row["legal_correctness"] is None for row in ledger)


def test_missing_replay_output_rejects_incomplete_batch(inputs, tmp_path):
    source, replay, controls = inputs
    (replay / "responses/QWEN/q-r2.json").unlink()
    with pytest.raises(FileNotFoundError):
        prepare(source, replay, tmp_path / "out", 0, 1, controls)
    assert not (tmp_path / "out").exists()
