import copy
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from adjudicate_legal_controller_reviews import adjudicate, apply_overrides, primary
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_replay_review import inspect_response


def test_unresolved_judgment_is_not_success_but_known_failure_still_fails():
    row = {"conclusion_correct": True, "material_error": None,
           "all_material_claims_supported": True, "required_claims_covered": 1, "required_claims_total": 1}
    assert primary(row) is None
    row["required_claims_covered"] = 0
    assert primary(row) is False


@pytest.fixture
def replay(tmp_path):
    body = {"answer": "Texto legible", "claims": ["insufficiency"]}
    raw = {"case_id": "q", "config_id": "BGE-DEPTH0", "repetition": 0, "seed": 418, "status": "failed", "generator_id": "qwen3:8b", "complete_generation": True, "expected_prompt_tokens": 100, "action_depth": 0, "role": "tuning_validation",
           "raw_response": {"response": json.dumps(body), "done_reason": "stop", "done": True, "prompt_eval_count": 104}}
    response = tmp_path / "raw.json"
    problems = inspect_response(raw)[2]
    raw.update(technical_complete=False, technical_problems=problems)
    atomic_json(response, raw)
    atomic_json(tmp_path / "packet.json", {"rows": [{"review_id": "r", "response": body, "answerability": "answerable", "required_claims": ["claim"]}]})
    atomic_json(tmp_path / "coordinator-key.json", {"r": {"kind": "observed", "path": str(response),
        "sha256": sha256(response), "case_id": "q", "config_id": "BGE-DEPTH0", "rep": 0, "action_depth": 0, "answerability": "answerable"}})
    atomic_json(tmp_path / "technical-ledger.json", [{"review_id": "r", "problems": problems, "technical_complete": False}])
    review = {"review_id": "r", "conclusion_correct": True, "material_error": None, "material_errors": [],
              "required_claims_covered": 1, "required_claims_total": 1, "all_material_claims_supported": None,
              "overall_supported_correct": None, "citations": [], "reason": "Unassessable malformed element retained"}
    for letter in ("a", "b"):
        path = tmp_path / f"reviewer-{letter}/annotations.json"
        atomic_json(path, {"packet_sha256": sha256(tmp_path / "packet.json"),
                           "annotations" if letter == "a" else "reviews": [copy.deepcopy(review)]})
        atomic_json(tmp_path / f"coordinator-audit-{letter}-v1.json", {"errors": [], "anchors": [],
            "review_sha256": sha256(path), "packet_sha256": sha256(tmp_path / "packet.json")})
        atomic_json(tmp_path / f"coordinates-{letter}.json", {"errors": [],
            "review_sha256": sha256(path), "packet_sha256": sha256(tmp_path / "packet.json")})
    return tmp_path


def decisions(root):
    path = root / "decisions.json"
    atomic_json(path, {"scope": "synthetic technical failure fixture", "rows": {},
        "coordinate_audits": {letter: f"coordinates-{letter}.json" for letter in ("a", "b")},
        "expected_inputs": {str(p.relative_to(root)): sha256(p) for p in root.rglob("*.json") if p != path}})
    return path


def test_malformed_output_stays_in_denominator_and_unknown_legal_is_not_false(replay):
    original = (replay / "raw.json").read_bytes()
    adjudicate(replay, decisions(replay))
    result = json.loads((replay / "adjudication-v1.json").read_text())
    row = result["observed_outputs"][0]
    assert row["overall_supported_correct"] is None
    assert row["technical_complete"] is False and row["deployment_success"] is False
    assert result["metrics"]["BGE-DEPTH0"]["answerable"]["outputs"] == 1
    assert (replay / "raw.json").read_bytes() == original


def test_forged_technical_completion_rejected_even_with_matching_input_hash(replay):
    ledger = json.loads((replay / "technical-ledger.json").read_text())
    ledger[0]["technical_complete"] = True
    atomic_json(replay / "technical-ledger.json", ledger)
    with pytest.raises(ValueError, match="ledger inconsistent"):
        adjudicate(replay, decisions(replay))
    assert not (replay / "adjudication-v1.json").exists()


@pytest.mark.parametrize("changes", [{"review_id": "forged"}, {"citations": [{"quote": "invented"}]},
                                     {"required_claims_total": 0}, {"overall_supported_correct": True}])
def test_coordinator_cannot_bypass_citation_identity_guard(changes):
    with pytest.raises(ValueError, match="cannot change identities"):
        apply_overrides({}, {"overrides": changes}, 1)


def test_unexpected_configuration_cannot_disappear_from_metrics(replay):
    path = replay / "coordinator-key.json"
    key = json.loads(path.read_text())
    key["r"]["config_id"] = "H0"
    atomic_json(path, key)
    with pytest.raises(ValueError, match="Unexpected C"):
        adjudicate(replay, decisions(replay))


def test_semantic_passage_disagreement_requires_explicit_decision(replay):
    for letter, support in (("a", "full"), ("b", "none")):
        path = replay / f"reviewer-{letter}/annotations.json"
        body = json.loads(path.read_text())
        rows = body.get("annotations", body.get("reviews"))
        rows[0]["citations"] = [{"anchor_status": "exact", "support": "full", "passage_semantic_support": support}]
        atomic_json(path, body)
        for name in (f"coordinator-audit-{letter}-v1.json", f"coordinates-{letter}.json"):
            audit_path = replay / name
            audit = json.loads(audit_path.read_text())
            audit["review_sha256"] = sha256(path)
            atomic_json(audit_path, audit)
    with pytest.raises(ValueError, match="Disagreement lacks explicit decision"):
        adjudicate(replay, decisions(replay))


@pytest.mark.parametrize('status', ['invalid', 'ambiguous'])
def test_coordinator_cannot_credit_invalid_canonical_anchor(status):
    row = {'conclusion_correct': True, 'material_error': False,
           'all_material_claims_supported': True, 'required_claims_covered': 1,
           'required_claims_total': 1, 'reason': 'Synthetic', 'material_errors': [],
           'citations': [{'anchor_status': status, 'support': 'none', 'passage_semantic_support': 'full'}]}
    with pytest.raises(ValueError, match='cannot receive citation credit'):
        apply_overrides(row, {'citation_overrides': {'0': {'support': 'full'}}}, 1)


def test_key_identity_cannot_reassign_frozen_response(replay):
    path = replay / 'coordinator-key.json'
    data = json.loads(path.read_text()); data['r']['case_id'] = 'other'
    atomic_json(path, data)
    with pytest.raises(ValueError, match='raw identity'):
        adjudicate(replay, decisions(replay))
    assert not (replay / 'adjudication-v1.json').exists()


def test_duplicate_ledger_cannot_be_silently_collapsed(replay):
    path = replay / 'technical-ledger.json'
    data = json.loads(path.read_text()); data.append(data[0])
    atomic_json(path, data)
    with pytest.raises(ValueError, match='Duplicate technical ledger'):
        adjudicate(replay, decisions(replay))


@pytest.mark.parametrize('defect', ['changed_packet', 'missing_commitment'])
def test_fresh_mechanical_audits_cannot_reassign_semantic_review(replay, defect):
    if defect == 'changed_packet':
        packet_path = replay / 'packet.json'
        packet = json.loads(packet_path.read_text())
        packet['rows'][0]['response']['answer'] = 'A different semantic answer'
        atomic_json(packet_path, packet)
        raw_path = replay / 'raw.json'
        raw = json.loads(raw_path.read_text())
        raw['raw_response']['response'] = json.dumps(packet['rows'][0]['response'])
        atomic_json(raw_path, raw)
        key_path = replay / 'coordinator-key.json'
        keys = json.loads(key_path.read_text()); keys['r']['sha256'] = sha256(raw_path)
        atomic_json(key_path, keys)
    else:
        review_path = replay / 'reviewer-a/annotations.json'
        body = json.loads(review_path.read_text()); body.pop('packet_sha256')
        atomic_json(review_path, body)
    for letter in ('a', 'b'):
        for name in (f'coordinator-audit-{letter}-v1.json', f'coordinates-{letter}.json'):
            path = replay / name
            audit = json.loads(path.read_text())
            audit.update(packet_sha256=sha256(replay / 'packet.json'),
                         review_sha256=sha256(replay / f'reviewer-{letter}/annotations.json'))
            atomic_json(path, audit)
    with pytest.raises(ValueError, match='Semantic reviewer packet commitment'):
        adjudicate(replay, decisions(replay))
    assert not (replay / 'adjudication-v1.json').exists()


@pytest.mark.parametrize('field', ['generator_id', 'raw_model'])
def test_adjudication_checks_generator_before_assigning_verified_status(replay, field):
    path = replay / 'raw.json'
    row = json.loads(path.read_text())
    if field == 'generator_id':
        row[field] = 'other'
    else:
        row['raw_response']['model'] = 'other'
    atomic_json(path, row)
    key_path = replay / 'coordinator-key.json'
    keys = json.loads(key_path.read_text()); keys['r']['sha256'] = sha256(path)
    atomic_json(key_path, keys)
    with pytest.raises(ValueError, match='generator identity'):
        adjudicate(replay, decisions(replay))
