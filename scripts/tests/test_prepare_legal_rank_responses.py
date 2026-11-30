import copy

import pytest
from prepare_legal_rank_responses import (
    KEYS,
    config_key,
    config_name,
    interleave,
    tuning_ids,
    validate_matrix_keys,
)


def split():
    return {'dataset_role': 'development', 'held_out_test_created': False,
            'assignments': {**{f't{i}': 'train' for i in range(168)},
                            **{f'v{i}': 'tuning_validation' for i in range(36)},
                            **{f'h{i}': 'teacher_validation' for i in range(36)}}}


def test_teacher_and_train_never_enter_response_population():
    assert set(tuning_ids(split())) == {f'v{i}' for i in range(36)}


@pytest.mark.parametrize('change', ['heldout', 'teacher_swap', 'extra', 'missing', 'test_role'])
def test_wrong_split_rejected(change):
    value = split()
    if change == 'heldout':
        value['held_out_test_created'] = True
    elif change == 'teacher_swap':
        value['assignments']['h0'] = 'tuning_validation'
    elif change == 'extra':
        value['assignments']['x'] = 'train'
    elif change == 'missing':
        del value['assignments']['v0']
    else:
        value['dataset_role'] = 'test'
    with pytest.raises(ValueError):
        tuning_ids(value)


@pytest.mark.parametrize('arm,seed,epoch', [('BGE-FT', 418, 4), ('LAYA-FT', 421, 8),
                                         ('LAYA-ZS', 418, None), ('BGE-FT', 418, 8.0)])
def test_cannot_select_epoch_or_substitute_seed(arm, seed, epoch):
    with pytest.raises(ValueError):
        config_key({'arm': arm, 'training_seed': seed, 'epoch': epoch, 'primary_endpoint': True})


def test_complete_fixed_matrix_and_names():
    validate_matrix_keys(list(reversed(KEYS)))
    assert len({config_name(key) for key in KEYS}) == 7
    for key in KEYS:
        assert config_key(dict(zip(['arm', 'training_seed', 'epoch'], key), primary_endpoint=True)) == key
    for altered in [KEYS[:-1], KEYS + [KEYS[0]], KEYS[:-1] + [KEYS[0]]]:
        with pytest.raises(ValueError):
            validate_matrix_keys(altered)


def test_generation_repetitions_cross_all_training_seeds_without_pooling():
    case_ids = tuning_ids(split())
    prepared = {(qid, config_name(key)): {'case_id': qid, 'config_id': config_name(key),
                'rank_config': {'training_seed': key[1]}} for qid in case_ids for key in KEYS}
    before = copy.deepcopy(prepared)
    jobs = interleave(prepared, case_ids)
    assert len(jobs) == 756 and prepared == before
    assert len({(j['case_id'], j['config_id'], j['repetition']) for j in jobs}) == 756
    assert all(j['seed'] == 418 + j['repetition'] for j in jobs)
    for training_seed in (418, 419, 420):
        for generation_seed in (418, 419, 420):
            assert sum(j['rank_config']['training_seed'] == training_seed
                       and j['seed'] == generation_seed for j in jobs) == 72
    names = [config_name(key) for key in KEYS]
    assert [j['config_id'] for j in jobs[:7]] == names
    assert [j['config_id'] for j in jobs[7:14]] == names[1:] + names[:1]
    prepared.pop(next(iter(prepared)))
    with pytest.raises(ValueError):
        interleave(prepared, case_ids)
