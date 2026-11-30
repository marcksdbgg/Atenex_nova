import copy
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from adjudicate_legal_neural_response_reviews import (
    adjudicate,
    apply_overrides,
    primary,
)
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_replay_review import inspect_response


def test_unresolved_judgment_is_not_success_but_known_failure_still_fails():
    row = {"conclusion_correct": True, "material_error": None,
           "all_material_claims_supported": True, "required_claims_covered": 1, "required_claims_total": 1}
    assert primary(row) is None
    row["required_claims_covered"] = 0
    assert primary(row) is False


@pytest.fixture
def replay(tmp_path, monkeypatch):
    import adjudicate_legal_neural_response_reviews as module
    original_profile = module.profile
    # The pre-existing fixtures represent historical R1/C-style failures.
    monkeypatch.setattr(module, 'profile', lambda family: {
        **original_profile(family), 'module': 'run_legal_rank_responses' if family == 'R'
        else 'run_legal_applicability_responses'})
    body = {"answer": "Texto legible", "claims": ["insufficiency"]}
    raw = {"case_id": "q", "config_id": "LAYA-ZS", "repetition": 0, "seed": 418, "status": "failed", "generator_id": "qwen3:8b", "complete_generation": True, "expected_prompt_tokens": 100, "rank_config": {"arm": "LAYA-ZS", "training_seed": None, "epoch": None}, "rank_pin": "rp", "pack_pin": "pp", "role": "tuning_validation",
           "raw_response": {"response": json.dumps(body), "done_reason": "stop", "done": True, "prompt_eval_count": 104}}
    response = tmp_path / "raw.json"
    problems = inspect_response(raw)[2]
    raw.update(technical_complete=False, technical_problems=problems)
    atomic_json(response, raw)
    atomic_json(tmp_path / "packet.json", {"rows": [{"review_id": "r", "response": body, "answerability": "answerable", "required_claims": ["claim"]}]})
    atomic_json(tmp_path / "coordinator-key.json", {"r": {"kind": "observed", "path": str(response),
        "sha256": sha256(response), "case_id": "q", "config_id": "LAYA-ZS", "rep": 0, "response_family": "R", "job_metadata": {"rank_config": raw["rank_config"], "rank_pin": "rp", "pack_pin": "pp"}, "answerability": "answerable"}})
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
    assert result["metrics"]["LAYA-ZS"]["answerable"]["outputs"] == 1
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
    with pytest.raises(ValueError, match="Unexpected neural response"):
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


def configure_a_mode(replay):
    path = replay / 'raw.json'
    raw = json.loads(path.read_text())
    raw.pop('rank_config')
    raw.pop('rank_pin')
    raw.update(config_id='A-LAYA-10', selector_config={'arm': 'A-LAYA-10', 'mode': 'warning_only', 'primary': True},
               selector_pin='sp')
    atomic_json(path, raw)
    keys = json.loads((replay / 'coordinator-key.json').read_text())
    keys['r'].update(response_family='A', config_id='A-LAYA-10', sha256=sha256(path),
        job_metadata={k: raw[k] for k in ('selector_config', 'selector_pin', 'pack_pin')})
    atomic_json(replay / 'coordinator-key.json', keys)


def test_A_mode_metadata_has_positive_control(replay):
    configure_a_mode(replay)
    adjudicate(replay, decisions(replay))
    result = json.loads((replay / 'adjudication-v1.json').read_text())
    assert result['response_family'] == 'A'
    assert result['metrics']['A-LAYA-10']['answerable']['outputs'] == 1


def test_A4_persistent_profile_rejects_stripped_generation_provenance(replay, monkeypatch):
    import adjudicate_legal_neural_response_reviews as module
    import legal_neural_response_review_context as context
    configure_a_mode(replay)
    # This legacy positive control has no origin or packet state to help the guard.
    adjudicate(replay, decisions(replay))
    (replay / 'adjudication-v1.json').unlink()
    monkeypatch.setattr(context, '_PINNED_A_RUNS', set())
    monkeypatch.setattr(module, 'profile', context.profile)
    with pytest.raises(ValueError, match='historical fallback forbidden'):
        adjudicate(replay, decisions(replay))
    assert not (replay / 'adjudication-v1.json').exists()


@pytest.mark.parametrize('change', ['wrong_endpoint', 'missing_metadata', 'wrong_family'])
def test_neural_metadata_cannot_be_reassigned(replay, change):
    path = replay / 'coordinator-key.json'
    keys = json.loads(path.read_text())
    if change == 'wrong_endpoint':
        keys['r']['job_metadata']['rank_config']['epoch'] = 4
    elif change == 'missing_metadata':
        del keys['r']['job_metadata']['rank_pin']
    else:
        keys['r']['response_family'] = 'unknown'
    atomic_json(path, keys)
    with pytest.raises(ValueError):
        adjudicate(replay, decisions(replay))


def unobserved_fixture(root, monkeypatch):
    """Bind the technical marker through a mocked isolated full-matrix reader."""
    import adjudicate_legal_neural_response_reviews as module
    import legal_neural_response_review_context as context
    raw_path = root / 'raw.json'
    raw = json.loads(raw_path.read_text())
    raw.update(run_hash='synthetic-adjudication-r2', bundle_hash='b', prompt_sha256='p',
               origin={'kind': 'unobserved_interruption'}, response=None, raw_response=None,
               complete_generation=False, technical_problems=['interrupted_response_unobserved'])
    atomic_json(raw_path, raw)
    job = {k: raw[k] for k in ('case_id', 'config_id', 'repetition', 'seed', 'role',
        'bundle_hash', 'prompt_sha256', 'expected_prompt_tokens', 'rank_config', 'rank_pin', 'pack_pin')}
    # The production reader authenticates a conventional responses path.
    target = root / 'run/responses/LAYA-ZS/q-r0.json'
    atomic_json(target, raw)
    key = json.loads((root / 'coordinator-key.json').read_text())
    key['r'].update(path=str(target), sha256=sha256(target))
    atomic_json(root / 'coordinator-key.json', key)
    packet = json.loads((root / 'packet.json').read_text())
    packet['rows'][0]['response'] = None
    packet['rows'][0]['response_observation_state'] = 'unobserved_intent'
    atomic_json(root / 'packet.json', packet)
    atomic_json(root / 'technical-ledger.json', [{'review_id': 'r', 'technical_complete': False,
                                               'problems': ['interrupted_response_unobserved']}])
    for letter in ('a', 'b'):
        p = root / f'reviewer-{letter}/annotations.json'
        body = json.loads(p.read_text())
        row = body.get('annotations', body.get('reviews'))[0]
        row.update(conclusion_correct=None, material_error=None, all_material_claims_supported=None,
                   overall_supported_correct=None, required_claims_covered=0)
        body['packet_sha256'] = sha256(root / 'packet.json')
        atomic_json(p, body)
        for name in (f'coordinator-audit-{letter}-v1.json', f'coordinates-{letter}.json'):
            audit_path = root / name
            audit = json.loads(audit_path.read_text())
            audit.update(packet_sha256=sha256(root / 'packet.json'), review_sha256=sha256(p))
            atomic_json(audit_path, audit)
    atomic_json(root / 'preparation-manifest.json', {'schema_version': 3, 'generation_inputs': {
        'family': 'R', 'preparation': str(root / 'prep'), 'preparation_pin': 'p',
        'replay': str(root / 'run'), 'replay_pin': 'r'}})
    original_context_profile = context.profile
    monkeypatch.setattr(context, 'profile', lambda family: {**original_context_profile(family),
        'module': 'continue_legal_rank_responses' if family == 'R' else 'run_legal_applicability_responses'})
    proof = {'contract': {**context.profile('R'), 'module': 'continue_legal_rank_responses'},
        'run_hash': raw['run_hash'], 'manifest': {}, 'counts': {}, 'jobs': [job],
        'rows': {('q', 'LAYA-ZS', 0): raw}, 'continuation_technical_receipts': [{
            'key': ['q', 'LAYA-ZS', 0], 'row_digest': context.digest(raw),
            'job_digest': context.digest(job), 'inspection': [None, [], ['interrupted_response_unobserved']]}]}
    proof['_continuation_receipt'] = context._ContinuationReceipt(proof)
    monkeypatch.setattr(module, 'load_complete', lambda *args: proof)
    return proof


def test_unobserved_marker_has_unknown_legal_quality_and_failed_delivery(replay, monkeypatch):
    unobserved_fixture(replay, monkeypatch)
    adjudicate(replay, decisions(replay))
    row = json.loads((replay / 'adjudication-v1.json').read_text())['observed_outputs'][0]
    assert row['material_error'] is None and row['conclusion_correct'] is None
    assert row['overall_supported_correct'] is None and row['deployment_success'] is False
    assert row['required_claims_covered'] == 0 and row['required_claims_total'] == 1


def test_unobserved_marker_cannot_receive_invented_material_error(replay, monkeypatch):
    unobserved_fixture(replay, monkeypatch)
    decision = decisions(replay)
    body = json.loads(decision.read_text())
    body['rows'] = {'r': {'select': 'a', 'overrides': {'material_error': True}}}
    atomic_json(decision, body)
    with pytest.raises(ValueError, match='unknown legal'):
        adjudicate(replay, decision)


def test_unobserved_marker_cannot_bypass_generation_input_authentication(replay, monkeypatch):
    unobserved_fixture(replay, monkeypatch)
    (replay / 'preparation-manifest.json').unlink()
    with pytest.raises(ValueError, match='authenticated generation inputs'):
        adjudicate(replay, decisions(replay))


@pytest.mark.parametrize('strip_packet_state', [False, True])
@pytest.mark.parametrize('producer_module', ['continue_legal_rank_responses', 'continue_legal_rank_responses_multilayer'])
def test_fresh_adjudicator_rejects_stripped_continuation_identity(replay, monkeypatch, strip_packet_state, producer_module):
    import adjudicate_legal_neural_response_reviews as module
    import legal_neural_response_review_context as context
    unobserved_fixture(replay, monkeypatch)
    # Mimic a new process with no remembered run hashes and a resealed altered ledger.
    monkeypatch.setattr(context, '_CONTINUATION_RUNS', set())
    monkeypatch.setattr(context, '_MULTILAYER_RUNS', set())
    if strip_packet_state:
        monkeypatch.setattr(module, 'profile', lambda family: {**context.profile(family), 'module': producer_module})
        packet = json.loads((replay / 'packet.json').read_text())
        packet['rows'][0].pop('response_observation_state')
        atomic_json(replay / 'packet.json', packet)
        for letter in ('a', 'b'):
            review_path = replay / f'reviewer-{letter}/annotations.json'
            review = json.loads(review_path.read_text())
            review['packet_sha256'] = sha256(replay / 'packet.json')
            atomic_json(review_path, review)
            for name in (f'coordinator-audit-{letter}-v1.json', f'coordinates-{letter}.json'):
                audit_path = replay / name
                audit = json.loads(audit_path.read_text())
                audit.update(packet_sha256=sha256(replay / 'packet.json'), review_sha256=sha256(review_path))
                atomic_json(audit_path, audit)
    for target in (replay / 'raw.json', replay / 'run/responses/LAYA-ZS/q-r0.json'):
        raw = json.loads(target.read_text()); raw.pop('origin')
        atomic_json(target, raw)
    (replay / 'preparation-manifest.json').unlink()
    with pytest.raises(ValueError, match='historical fallback forbidden'):
        adjudicate(replay, decisions(replay))
    assert not (replay / 'adjudication-v1.json').exists()


def test_failed_transport_unknown_retains_unknown_legal_judgments(replay, monkeypatch):
    import adjudicate_legal_neural_response_reviews as module
    import legal_neural_response_review_context as context

    proof = unobserved_fixture(replay, monkeypatch)
    proof.update(profile=context.MULTILAYER_PROFILE)
    proof['contract']['module'] = context.MULTILAYER_MODULE
    raw = proof['rows']['q', 'LAYA-ZS', 0]
    raw.update(origin={'kind': 'r5_unobserved_r4_transport', 'profile': context.MULTILAYER_PROFILE,
        'measurement_states': {'recorded_generation_wall_seconds': 'measured',
            'request_wall_seconds': 'measured', 'observation_retention_wall_seconds': 'not_started'}},
        technical_problems=['interrupted_transport_response_unobserved'],
        wall_seconds=.414, request_wall_seconds=.413, observation_retention_wall_seconds=None)
    target = replay / 'run/responses/LAYA-ZS/q-r0.json'
    atomic_json(target, raw)
    keys = json.loads((replay / 'coordinator-key.json').read_text())
    keys['r']['sha256'] = sha256(target)
    atomic_json(replay / 'coordinator-key.json', keys)
    atomic_json(replay / 'technical-ledger.json', [{'review_id': 'r', 'technical_complete': False,
        'problems': raw['technical_problems']}])
    proof['multilayer_technical_receipts'] = [{'key': ['q', 'LAYA-ZS', 0],
        'profile': context.MULTILAYER_PROFILE, 'row_digest': context.digest(raw),
        'job_digest': context.digest(proof['jobs'][0]), 'origin_digest': context.digest(raw['origin']),
        'measurement_states': raw['origin']['measurement_states'], 'inspection': [None, [], raw['technical_problems']]}]
    proof.pop('_continuation_receipt')
    proof.pop('continuation_technical_receipts')
    proof['_multilayer_receipt'] = context._MultilayerReceipt(proof)
    monkeypatch.setattr(module, 'profile', lambda family: proof['contract'])
    adjudicate(replay, decisions(replay))
    row = json.loads((replay / 'adjudication-v1.json').read_text())['observed_outputs'][0]
    assert row['technical_problems'] == ['interrupted_transport_response_unobserved']
    assert row['overall_supported_correct'] is None and row['material_error'] is None
    assert row['conclusion_correct'] is None and row['deployment_success'] is False
