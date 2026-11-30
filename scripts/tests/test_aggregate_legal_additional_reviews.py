import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aggregate_legal_additional_reviews import CONFIGS, OUTCOMES, aggregate
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256
from run_legal_dev_experiment import RESPONSE_INSTRUCTION


@pytest.fixture
def inputs(tmp_path):
    source, run = tmp_path / "source", tmp_path / "run"
    dataset = {"cases": [{"id": "q", "question": "Pregunta", "answerability": "answerable", "group_id": "g", "required_claims": ["c"]}]}
    atomic_json(source / "dataset.json", dataset)
    manifest = {"source_root": str(source), "configurations": list(CONFIGS),
                "frozen_input_sha256": {"dataset.json": sha256(source / "dataset.json")}}
    atomic_json(run / "manifest.json", manifest)
    batch = run / "blind-review-batch-01"
    atomic_json(batch / "coordinator-decisions-v1.json", {})
    rows = []
    for config in CONFIGS:
        pack = {"bundle_hash": "b", "passages": []}
        atomic_json(source / f"bundles/{config}/q.json", {"bundle": pack})
        for rep in range(3):
            body = {"answer": "Respuesta", "claims": [], "insufficiency": None}
            raw = {"status": "ok", "complete_generation": True, "response": body,
                "raw_response": {"response": json.dumps(body), "done_reason": "stop"},
                "case_id": "q", "config_id": config, "repetition": rep, "seed": 418+rep,
                "run_hash": digest(manifest), "bundle_hash": "b",
                "prompt_sha256": digest(RESPONSE_INSTRUCTION + "\n\nPREGUNTA:\nPregunta\n\nPASAJES:\n")}
            path = run / f"responses/{config}/q-r{rep}.json"
            atomic_json(path, raw)
            row = {"provenance": {"case_id": "q", "config_id": config, "rep": rep,
                "path": str(path), "sha256": sha256(path), "answerability": "answerable"},
                **dict.fromkeys(OUTCOMES, True), "material_error": False,
                "citations": [], "required_claims_covered": 1, "required_claims_total": 1, "technical_problems": []}
            rows.append(row)
    adjudication = {"expected_inputs": {}, "decisions_sha256": sha256(batch / "coordinator-decisions-v1.json"),
        "control_checks": [{"pass": True}], "observed_outputs": rows}
    atomic_json(batch / "adjudication-v1.json", adjudication)
    freeze_batch(batch)
    return source, run, batch


def test_complete_new_factorial_aggregates_all_nine_outputs(inputs, tmp_path):
    source, run, _ = inputs
    aggregate(source, run, tmp_path / "summary.json")
    summary = json.loads((tmp_path / "summary.json").read_text())
    assert summary["outputs"] == 9
    assert set(summary["metrics_by_answerability"]) == set(CONFIGS)
    assert summary["controls_reused_excluded"] == 1


@pytest.mark.parametrize("defect", ["missing", "duplicate", "wrong_seed", "wrong_prompt"])
def test_incomplete_or_wrong_generation_identity_cannot_publish_summary(inputs, tmp_path, defect):
    source, run, batch = inputs
    path = batch / "adjudication-v1.json"
    adjudication = json.loads(path.read_text())
    if defect == "missing":
        adjudication["observed_outputs"].pop()
    elif defect == "duplicate":
        adjudication["observed_outputs"].append(adjudication["observed_outputs"][0])
    else:
        provenance = adjudication["observed_outputs"][0]["provenance"]
        response_path = Path(provenance["path"])
        raw = json.loads(response_path.read_text())
        raw["seed" if defect == "wrong_seed" else "prompt_sha256"] = "changed"
        atomic_json(response_path, raw)
        provenance["sha256"] = sha256(response_path)
    atomic_json(path, adjudication)
    freeze_batch(batch)
    with pytest.raises(ValueError):
        aggregate(source, run, tmp_path / "summary.json")
    assert not (tmp_path / "summary.json").exists()


def freeze_batch(batch):
    atomic_json(batch / 'freeze-adjudication-v1.json', {'files': {n: sha256(batch / n)
        for n in ('adjudication-v1.json', 'coordinator-decisions-v1.json')}})


def test_changed_frozen_result_is_rejected(inputs, tmp_path):
    source, run, batch = inputs
    path = batch / 'adjudication-v1.json'
    data = json.loads(path.read_text()); data['observed_outputs'][0]['overall_supported_correct'] = False
    atomic_json(path, data)
    with pytest.raises(ValueError, match='Frozen adjudication artifact changed'):
        aggregate(source, run, tmp_path / 'summary.json')


def test_resealed_inconsistent_primary_is_rejected(inputs, tmp_path):
    source, run, batch = inputs
    path = batch / 'adjudication-v1.json'
    data = json.loads(path.read_text()); data['observed_outputs'][0]['material_error'] = True
    atomic_json(path, data); freeze_batch(batch)
    with pytest.raises(ValueError, match='Deployment outcome'):
        aggregate(source, run, tmp_path / 'summary.json')
