import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from legal_experiment_core import digest, make_bundle
from prepare_legal_additional_review import prepare
from prepare_legal_corpus import atomic_json, sha256
from run_legal_additional_generation import CONFIGS, inspect_generation_row
from run_legal_dev_experiment import RESPONSE_INSTRUCTION, render_passages


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    tokenizer = SimpleNamespace(apply_chat_template=lambda *a, **k: {"input_ids": list(range(100))})
    monkeypatch.setitem(sys.modules, "transformers", SimpleNamespace(
        AutoTokenizer=SimpleNamespace(from_pretrained=lambda *a, **k: tokenizer)))
    source, replay, controls = (tmp_path / x for x in ("source", "replay", "controls"))
    passage = {"id": "p", "text": "Regla", "document_id": "doc", "page_start": 1, "page_end": 1,
               "start": 0, "end": 5, "source_sha256": "s", "extraction_sha256": "x", "version_id": "v"}
    case = {"id": "q", "question": "Pregunta", "fact_date": None, "answerability": "answerable",
            "reference_answer": "Referencia", "required_claims": [], "forbidden_claims": [],
            "required_evidence_sets": [["e"]]}
    dataset = {"dataset_version": "d", "snapshot_id": "s", "generation_id": "g",
               "cases": [case], "passages": [passage], "evidence": [{"id": "e", "quote": "Regla"}]}
    atomic_json(source / "dataset.json", dataset)
    manifest = {"source_root": str(source), "configurations": list(CONFIGS),
        "frozen_input_sha256": {"dataset.json": sha256(source / "dataset.json")},
        "tokenizer": {"snapshot_path": str(tmp_path), "files": {}}, "options": {"num_predict": 768, "num_ctx": 8192}}
    atomic_json(replay / "manifest.json", manifest)
    for config in CONFIGS:
        bundle = make_bundle(dataset, case, [passage], config, 4096, "fixture")
        atomic_json(source / f"bundles/{config}/q.json", {"bundle": bundle})
        prompt = RESPONSE_INSTRUCTION + "\n\nPREGUNTA:\nPregunta\n\nPASAJES:\n" + render_passages([passage])
        for rep in range(3):
            body = {"answer": "Respuesta", "claims": [], "insufficiency": None}
            row = {"status": "ok", "response": body, "complete_generation": True,
                "raw_response": {"response": json.dumps(body), "done": True, "done_reason": "stop", "prompt_eval_count": 104},
                "case_id": "q", "config_id": config, "repetition": rep, "seed": 418+rep,
                "run_hash": digest(manifest), "bundle_hash": bundle["bundle_hash"],
                "prompt_sha256": digest(prompt), "expected_prompt_tokens": 100}
            if config == "JINA" and rep == 2:
                row["complete_generation"] = False
                row["raw_response"]["done_reason"] = "length"
            problems = inspect_generation_row(row)[2]
            row.update(technical_complete=not problems, technical_problems=problems)
            atomic_json(replay / f"responses/{config}/q-r{rep}.json", row)
    atomic_json(controls / "packet.json", {"rubric": {}, "rows": [{"review_id": "old", "response": {"answer": "Control"}}]})
    atomic_json(controls / "coordinator-key.json", {"old": {"kind": "control", "expect_primary": True}})
    return source, replay, controls


def test_blind_packet_preserves_failures_and_excludes_control_from_denominator(inputs, tmp_path):
    source, replay, controls = inputs
    prepare(source, replay, tmp_path / "batch", 0, 1, controls)
    result = json.loads((tmp_path / "batch/preparation-manifest.json").read_text())
    assert (result["observed"], result["technical_complete"], result["controls"]) == (9, 8, 1)
    rows = json.loads((tmp_path / "batch/packet.json").read_text())["rows"]
    assert len(rows) == 10
    assert all("config_id" not in row and "generator_id" not in row for row in rows)


@pytest.mark.parametrize("defect", ["missing", "wrong_seed", "edited_prompt"])
def test_missing_or_misattributed_response_cannot_enter_blind_batch(inputs, tmp_path, defect):
    source, replay, controls = inputs
    path = replay / "responses/JINA/q-r0.json"
    if defect == "missing":
        path.unlink()
    else:
        row = json.loads(path.read_text())
        row["seed" if defect == "wrong_seed" else "prompt_sha256"] = "changed"
        atomic_json(path, row)
    with pytest.raises((ValueError, FileNotFoundError)):
        prepare(source, replay, tmp_path / "batch", 0, 1, controls)
    assert not (tmp_path / "batch").exists()
