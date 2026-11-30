import json
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prepare_legal_corpus import atomic_json
from replay_legal_pointwise_actions import load_inputs, prefix_order
from test_pack_legal_e0_hybrid_bge import freeze, run  # noqa: F401
from test_pack_legal_pilot_baselines import four_arms  # noqa: F401


def test_prefix_only_reorders_selected_candidates_and_preserves_ties():
    pool = [f'p{i}' for i in range(100)]
    scores = dict.fromkeys(pool, 0.)
    scores.update(p4=1., p19=2., p20=100.)
    assert prefix_order(pool, scores, 0) == pool
    assert prefix_order(pool, scores, 20) == ['p19', 'p4', *[p for p in pool[:20] if p not in {'p19', 'p4'}], *pool[20:]]
    assert prefix_order(pool, scores, 50)[:3] == ['p20', 'p19', 'p4']
    assert prefix_order(pool, scores, 50)[50:] == pool[50:]
    assert set(prefix_order(pool, scores, 100)) == set(pool)


@pytest.mark.parametrize('pool,scores,depth', [
    (['a', 'a'], {'a': 0.}, 20), (['a'], {'b': 1.}, 20),
    (['a'], {'a': float('nan')}, 20), (['a'], {'a': True}, 20),
    (['a'], {'a': 1.}, True), (['a'], {'a': 1.}, 30), ([], {}, 0),
])
def test_invalid_or_partial_action_scores_rejected(pool, scores, depth):
    with pytest.raises(ValueError):
        prefix_order(pool, scores, depth)


def test_bge_scores_are_bound_to_original_rrf_pool(four_arms):  # noqa: F811
    base, base_pin, strong, strong_pin = four_arms
    dataset, data = load_inputs(base, base_pin, strong, strong_pin, 'BGE')
    assert set(data) == {q['id'] for q in dataset['cases']}
    assert set(data['Q1']['pool']) == set(data['Q1']['scores'])
    p = strong / 'rankings/BGE/Q1.json'
    row = json.loads(p.read_text())
    row['ranking'][0]['passage_id'] = 'alien'
    atomic_json(p, row)
    with pytest.raises(ValueError):
        load_inputs(base, base_pin, strong, freeze(strong), 'BGE')


def test_equal_dataset_does_not_authorize_another_retrieval_source(four_arms, tmp_path):  # noqa: F811
    base, _, strong, strong_pin = four_arms
    other = tmp_path / 'another-retrieval'
    shutil.copytree(base, other)
    atomic_json(other / 'different-receipt.json', {'source': 'another run with identical candidates'})
    with pytest.raises(ValueError, match='exact original retrieval source'):
        load_inputs(other, freeze(other), strong, strong_pin, 'BGE')
