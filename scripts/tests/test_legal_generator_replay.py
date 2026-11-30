import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_legal_generator_replay as replay
from legal_experiment_core import digest, make_bundle
from prepare_legal_corpus import atomic_json


@pytest.fixture
def source(tmp_path):
    root = tmp_path / "source"
    passage = {"id": "p", "text": "Regla", "document_id": "doc", "page_start": 1, "page_end": 1,
               "start": 0, "end": 5, "source_sha256": "s", "extraction_sha256": "x", "version_id": "v"}
    case = {"id": "q", "question": "Pregunta"}
    dataset = {"dataset_version": "d", "snapshot_id": "s", "generation_id": "g",
               "cases": [case], "passages": [passage]}
    atomic_json(root / "dataset.json", dataset)
    atomic_json(root / "manifest-generate.json", {"fixture": True})
    prompt = replay.RESPONSE_INSTRUCTION + "\n\nPREGUNTA:\nPregunta\n\nPASAJES:\n" + replay.render_passages([passage])
    for config in ["H0", "BGE", "QWEN"]:
        bundle = make_bundle(dataset, case, [passage], config, 4096, "fixture")
        atomic_json(root / "bundles" / config / "q.json", {"bundle": bundle})
        for rep in range(3):
            atomic_json(root / "responses" / config / f"q-r{rep}.json",
                        {"prompt_sha256": digest(prompt), "bundle_hash": bundle["bundle_hash"]})
    return root


def wire(monkeypatch, finish="stop", malformed=False):
    calls = []
    monkeypatch.setattr(replay, "assert_model", lambda *_: {"name": replay.MODEL, "digest": replay.MODEL_DIGEST})

    def request(endpoint, body=None):
        calls.append((endpoint, body))
        if endpoint == "/api/ps":
            return {"models": []}
        if body.get("keep_alive") == 0:
            return {}
        return {"response": "broken" if malformed else json.dumps({"answer": "Respuesta", "claims": []}),
                "done_reason": finish, "prompt_eval_count": 100, "eval_count": 20}

    monkeypatch.setattr(replay, "request", request)
    return calls


def test_replay_preserves_prompts_bundles_and_resumes_without_calls(source, tmp_path, monkeypatch):
    calls = wire(monkeypatch)
    output = tmp_path / "out"
    replay.replay(source, output)
    generated = [body for _, body in calls if body and "prompt" in body]
    assert len(generated) == 9
    assert {body["options"]["seed"] for body in generated} == {418, 419, 420}
    for path in (output / "responses").glob("*/*.json"):
        actual = json.loads(path.read_text())
        first = json.loads((source / path.relative_to(output)).read_text())
        assert actual["prompt_sha256"] == first["prompt_sha256"]
        assert actual["bundle_hash"] == first["bundle_hash"]
    calls.clear()
    replay.replay(source, output)
    assert not [body for _, body in calls if body and "prompt" in body]


def test_changed_first_generator_prompt_is_rejected_before_inference(source, tmp_path, monkeypatch):
    calls = wire(monkeypatch)
    path = source / "responses/H0/q-r0.json"
    row = json.loads(path.read_text())
    row["prompt_sha256"] = "changed"
    atomic_json(path, row)
    with pytest.raises(ValueError, match="prompt or bundle"):
        replay.replay(source, tmp_path / "out")
    assert calls == []


@pytest.mark.parametrize("malformed,finish", [(True, "stop"), (False, "length")])
def test_failures_and_truncation_are_preserved(source, tmp_path, monkeypatch, malformed, finish):
    wire(monkeypatch, finish=finish, malformed=malformed)
    output = tmp_path / "out"
    replay.replay(source, output, limit=1)
    row = json.loads((output / "responses/H0/q-r0.json").read_text())
    assert row["status"] == ("failed" if malformed else "ok")
    assert row["complete_generation"] == (finish == "stop")
    assert row["primary_success"] is None
