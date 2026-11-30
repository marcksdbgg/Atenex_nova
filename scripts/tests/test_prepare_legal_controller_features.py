import copy
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prepare_legal_controller_features import UNKNOWN, load_base, observe, prepare
from prepare_legal_corpus import atomic_json, sha256
from test_pack_legal_e0_hybrid_bge import freeze, run  # noqa: F401
from test_pack_legal_pilot_baselines import four_arms  # noqa: F401


def test_observations_do_not_read_gold_or_reranker_outputs(four_arms, tmp_path):  # noqa: F811
    base, pin, strong, _ = four_arms
    # Invalid unrelated content must not become a controller observation.
    (strong / 'rankings/BGE/Q1.json').write_text('invalid')
    (base / 'gold.json').write_text('not even JSON')
    prepare(base, pin, tmp_path / 'observations')
    result = json.loads((tmp_path / 'observations/observations.json').read_text())
    features = result['rows'][0]['features']
    assert all(features[k] is None for k in UNKNOWN)
    assert features['documentary_source_count'] == 1
    assert features['lexical_dense_jaccard_100'] == 1
    assert not {'answerability', 'reference_answer', 'required_claims', 'bge_top_score'} & features.keys()


@pytest.mark.parametrize('missing', ['dataset.json', 'completion.json', 'rankings/E0-DENSE/Q1.json'])
def test_omitted_member_rejected_before_feature_output(four_arms, tmp_path, missing):  # noqa: F811
    base, _, _, _ = four_arms
    path = base / 'freeze.json'
    body = json.loads(path.read_text())
    del body['files'][missing]
    atomic_json(path, body)
    with pytest.raises(ValueError):
        prepare(base, sha256(path), tmp_path / 'result')
    assert not (tmp_path / 'result').exists()


def test_actual_disagreement_and_unknown_date_are_distinct(four_arms):  # noqa: F811
    base, pin, _, _ = four_arms
    dataset, rows = load_base(base, pin)
    q = {'id': 'Q1', 'question': 'Hechos 22-11-2023; resolución 2023-11-23: ¿qué falta?'}
    rows = copy.deepcopy(rows['Q1'])
    for i, x in enumerate(rows['E0-DENSE']['ranking']):
        x['passage_id'] = 'other-' + str(i)
    ps = {p['id']: p for p in dataset['passages']}
    features = observe(q, rows, ps)['features']
    assert features['numeric_date_pattern_count'] == 2
    assert features['fact_date_resolved'] is None
    assert features['date_ambiguous'] is None
    assert features['lexical_dense_jaccard_20'] == 0
    with pytest.raises(ValueError):
        observe({**q, 'answerability': 'answerable'}, rows, ps)


def test_completion_rebinding_cannot_hide_nonfinite_component(four_arms):  # noqa: F811
    base, _, _, _ = four_arms
    row_path = base / 'rankings/E0-HYBRID/Q1.json'
    row = json.loads(row_path.read_text())
    row['ranking'][0]['dense'] = float('nan')
    # Deliberately construct invalid JSON numeric input rather than using strict atomic_json.
    row_path.write_text(json.dumps(row))
    completion = json.loads((base / 'completion.json').read_text())
    completion['files']['rankings/E0-HYBRID/Q1.json'] = sha256(row_path)
    atomic_json(base / 'completion.json', completion)
    with pytest.raises(ValueError, match='Nonfinite'):
        load_base(base, freeze(base))
