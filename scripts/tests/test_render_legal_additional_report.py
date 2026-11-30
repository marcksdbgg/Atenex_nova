import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from legal_experiment_core import make_bundle
from prepare_legal_corpus import atomic_json, sha256
from render_legal_additional_report import render


def report_fixture(tmp_path, body):
    source = tmp_path / "experiments" / "source"
    replay = tmp_path / "experiments" / "replay"
    case = {"id": "q", "question": "Pregunta", "reference_answer": "Referencia", "required_claims": []}
    dataset = {"snapshot_id": "s", "generation_id": "g", "dataset_version": "d",
               "passages": [], "cases": [case]}
    atomic_json(source / "dataset.json", dataset)
    bundle = make_bundle(dataset, case, [], "JINA", 3000, "fixture")
    atomic_json(source / "bundles/JINA/q.json", {"bundle": bundle, "packed_tokens": 0})
    raw_text = json.dumps(body)
    row = {"status": "failed", "case_id": "q", "config_id": "JINA", "repetition": 0,
           "generator_id": "fixture", "bundle_hash": bundle["bundle_hash"], "wall_seconds": 1,
           "raw_response": {"response": raw_text, "done_reason": "stop"}, "complete_generation": True}
    path = replay / "responses/JINA/q-r0.json"
    atomic_json(path, row)
    before = sha256(path)
    atomic_json(replay / "manifest.json", {"source_root": str(source),
        "frozen_input_sha256": {"dataset.json": sha256(source / "dataset.json")}})
    return source, replay, path, row, before, raw_text


@pytest.mark.parametrize("body", [
    {"answer": "Texto legible", "claims": ["insufficiency"]},
    {"answer": "Texto legible", "claims": None},
    ["Not an object"],
])
def test_report_retains_failed_raw_content_without_repair(tmp_path, body):
    source, replay, path, _, before, raw_text = report_fixture(tmp_path, body)
    output = tmp_path / "report.html"
    render(replay, output, source)
    payload = json.loads(re.search(r'type="application/json">(.*?)</script>', output.read_text(), re.DOTALL)[1])
    result = payload["responses"][0]
    assert result["raw_response_text"] == raw_text
    assert result["response"] == (body if isinstance(body, dict) else None)
    assert "runner_failure" in result["technical_problems"]
    assert payload["response_count"] == 1 and payload["reviewed_count"] == 0
    assert sha256(path) == before
    assert payload["manifest"]["development_response_review_complete"] is False
    assert len(payload["manifest"]["missing_response_keys"]) == 8


@pytest.mark.parametrize("rep", [0, 3, False])
def test_duplicate_or_unexpected_response_is_rejected_before_report(tmp_path, rep):
    source, replay, _, row, _, _ = report_fixture(tmp_path, {"answer": "Text", "claims": []})
    row["repetition"] = rep
    atomic_json(replay / "responses/JINA/copy.json", row)
    output = tmp_path / "rejected.html"
    with pytest.raises(ValueError, match="Duplicate or unexpected response identity"):
        render(replay, output, source)
    assert not output.exists()
