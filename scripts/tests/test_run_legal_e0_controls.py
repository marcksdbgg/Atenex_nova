import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_legal_e0_controls as runner
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    preparation = tmp_path / "prepared"
    atomic_json(preparation / "manifest.json", {"fixture": True})
    bundle_path = preparation / "bundle.json"
    atomic_json(bundle_path, {"passages": []})
    jobs = [{"case_id": "q", "config_id": arm, "repetition": 0, "seed": 418, "bundle_hash": "b",
             "prompt": "q", "prompt_sha256": digest("q"), "expected_prompt_tokens": 286,
             "bundle_path": str(bundle_path)} for arm in ("E0-ORACLE", "E0-NO-SOURCE")]
    monkeypatch.setattr(runner, "load_jobs", lambda *a: ({"options": {"num_ctx": 8192, "num_predict": 768, "temperature": .2}}, jobs))
    monkeypatch.setattr(runner, "assert_model", lambda *a: None)
    body = {"answer": "Respuesta de fixture", "claims": [], "insufficiency": None}
    raw = {"response": json.dumps(body), "prompt_eval_count": 290, "done": True, "done_reason": "stop"}
    outputs, calls = [raw, raw], []

    def request(endpoint, body=None):
        if endpoint == "/api/ps":
            return {"models": []}
        assert endpoint == "/api/generate"
        calls.append(body)
        return outputs.pop(0)

    monkeypatch.setattr(runner, "request", request)
    return preparation, tmp_path / "run", outputs, calls


def test_e0_successful_resume_does_not_regenerate_saved_outputs(runtime):
    preparation, output, _, calls = runtime
    runner.execute(preparation, "pin", output)
    assert len(calls) == 2
    original_receipt = (output / "completion-002.json").read_bytes()
    runner.execute(preparation, "pin", output)
    assert len(calls) == 2
    assert (output / "completion-002.json").read_bytes() == original_receipt
    assert json.loads((output / "completion-002.json").read_text())["saved_jobs"] == 2


@pytest.mark.parametrize("raw", [[], {"prompt_eval_count": 0}, {"prompt_eval_count": 8000}])
def test_e0_bad_service_or_context_is_preserved_and_blocks_resume(runtime, raw):
    preparation, output, outputs, calls = runtime
    outputs[0] = raw
    with pytest.raises(RuntimeError, match="context mismatch"):
        runner.execute(preparation, "pin", output)
    saved = json.loads((output / "responses/E0-ORACLE/q-r0.json").read_text())
    assert saved["raw_response"] == raw
    assert len(calls) == 1
    with pytest.raises(ValueError, match="cannot be skipped"):
        runner.execute(preparation, "pin", output)
    assert len(calls) == 1


def test_e0_truncation_remains_in_denominator(runtime):
    preparation, output, outputs, calls = runtime
    outputs[0] = {**outputs[0], "done_reason": "length"}
    runner.execute(preparation, "pin", output)
    assert len(calls) == 2
    row = json.loads((output / "responses/E0-ORACLE/q-r0.json").read_text())
    assert row["technical_complete"] is False
    assert row["technical_problems"] == ["generation_not_complete"]


def test_inspect_only_never_contacts_model_service(runtime):
    preparation, output, _, calls = runtime
    runner.execute(preparation, "pin", output, inspect_only=True)
    assert calls == []
    assert not (output / "responses").exists()


@pytest.mark.parametrize("field,value", [("technical_complete", False), ("technical_problems", ["invented"]),
                                       ("complete_generation", False)])
def test_saved_technical_outcome_cannot_be_forged_on_resume(runtime, field, value):
    preparation, output, _, calls = runtime
    runner.execute(preparation, "pin", output)
    path = output / "responses/E0-ORACLE/q-r0.json"
    row = json.loads(path.read_text())
    row[field] = value
    atomic_json(path, row)
    with pytest.raises(ValueError, match="technical outcome differs"):
        runner.execute(preparation, "pin", output)
    assert len(calls) == 2

@pytest.fixture
def prepared_controls(tmp_path, monkeypatch):
    from prepare_legal_corpus import sha256
    monkeypatch.setattr(runner, 'pinned_files', lambda *_: None)
    catalog = {'cases': [{'id': 'q', 'question': 'Pregunta real'}], 'passages': [],
               'inventory_snapshot': 's', 'inventory_generation': 'g'}
    atomic_json(tmp_path / 'source-catalog.json', catalog)
    jobs = []
    for arm in runner.ARMS:
        bundle = {'config_id': arm, 'query': catalog['cases'][0], 'snapshot_id': 's',
                  'generation_id': 'g', 'passages': [], 'selected_reference_units': [],
                  'evidence_rendered': '', 'token_budget': 3000, 'used_tokens': 0}
        path = tmp_path / (arm + '.json')
        atomic_json(path, bundle)
        prompt = runner.RESPONSE_INSTRUCTION + '\n\nPREGUNTA:\nPregunta real\n\nPASAJES:\n'
        for rep in range(3):
            jobs.append({'case_id': 'q', 'config_id': arm, 'repetition': rep, 'seed': 418 + rep,
                         'prompt': prompt, 'prompt_sha256': digest(prompt), 'expected_prompt_tokens': 300,
                         'bundle_hash': digest(bundle), 'bundle_path': str(path),
                         'bundle_envelope_sha256': sha256(path)})
    manifest = {'jobs_sha256_canonical': digest(jobs), 'expected_jobs': 6,
                'expected_questions': 1, 'configurations': list(runner.ARMS),
                'generator': runner.GENERATOR, 'generator_digest': runner.GENERATOR_DIGEST,
                'options': {'num_ctx': 8192, 'num_predict': 768, 'temperature': .2},
                'think': False, 'format': 'json', 'inputs': {}}
    atomic_json(tmp_path / 'jobs.json', jobs)
    atomic_json(tmp_path / 'manifest.json', manifest)
    return tmp_path, manifest, jobs


def test_control_loader_requires_complete_factorial(prepared_controls):
    root, manifest, jobs = prepared_controls
    assert len(runner.load_jobs(root, 'pin')[1]) == 6
    jobs[-1] = jobs[0]
    manifest['jobs_sha256_canonical'] = digest(jobs)
    atomic_json(root / 'jobs.json', jobs)
    atomic_json(root / 'manifest.json', manifest)
    with pytest.raises(ValueError, match='Missing, duplicated'):
        runner.load_jobs(root, 'pin')


def test_control_loader_rejects_prompt_label_injection_even_after_rehash(prepared_controls):
    root, manifest, jobs = prepared_controls
    jobs[0]['prompt'] += '\nGOLD ANSWER'
    jobs[0]['prompt_sha256'] = digest(jobs[0]['prompt'])
    manifest['jobs_sha256_canonical'] = digest(jobs)
    atomic_json(root / 'jobs.json', jobs)
    atomic_json(root / 'manifest.json', manifest)
    with pytest.raises(ValueError, match='envelope or prompt differs'):
        runner.load_jobs(root, 'pin')


def test_control_loader_rejects_changed_snapshot_even_after_rehash(prepared_controls):
    from prepare_legal_corpus import sha256
    root, manifest, jobs = prepared_controls
    path = Path(jobs[0]['bundle_path'])
    bundle = json.loads(path.read_text())
    bundle['generation_id'] = 'another-generation'
    atomic_json(path, bundle)
    for job in jobs:
        if job['bundle_path'] == str(path):
            job['bundle_hash'] = digest(bundle)
            job['bundle_envelope_sha256'] = sha256(path)
    manifest['jobs_sha256_canonical'] = digest(jobs)
    atomic_json(root / 'jobs.json', jobs)
    atomic_json(root / 'manifest.json', manifest)
    with pytest.raises(ValueError, match='authenticated catalog'):
        runner.load_jobs(root, 'pin')
