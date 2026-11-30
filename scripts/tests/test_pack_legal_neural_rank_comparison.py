import copy
from pathlib import Path

import pytest
from legal_experiment_core import digest
from pack_legal_neural_rank_comparison import POLICY, summarize, validate_manifest
from test_pack_legal_pilot_jina import fixture


def manifest_fixture():
    dataset = fixture()[4]
    config = {'arm': 'BGE-FT', 'training_seed': 418, 'epoch': 8}
    root = Path('/tmp/rank-run')
    body = {'rank_root': str(root), 'rank_pin': 'pinned', 'config': config, 'policy': POLICY,
            'dataset_digest': digest(dataset), 'reference_read': False, 'inference_executed': False,
            'rows': len(dataset['cases'])}
    return body, root, 'pinned', config, dataset


def test_original_provenance_validates():
    validate_manifest(*manifest_fixture())


@pytest.mark.parametrize('field,value', [('rank_root', '/tmp/other'), ('rank_pin', 'resealed'),
    ('dataset_digest', 'other'), ('reference_read', True), ('inference_executed', True),
    ('rows', True), ('rows', 2)])
def test_mismatched_provenance_rejected(field, value):
    args = list(manifest_fixture())
    args[0] = copy.deepcopy(args[0])
    args[0][field] = value
    with pytest.raises(ValueError):
        validate_manifest(*args)


@pytest.mark.parametrize('key,value', [('training_seed', 419), ('epoch', 4), ('arm', 'LAYA-ZS')])
def test_cannot_substitute_seed_epoch_or_model(key, value):
    args = list(manifest_fixture())
    args[0] = copy.deepcopy(args[0])
    args[0]['config'][key] = value
    with pytest.raises(ValueError):
        validate_manifest(*args)


def test_cannot_reseal_temporal_or_larger_budget_policy():
    for key, value in [('token_budget', 6000), ('temporal_filter', True), ('gold_read', True)]:
        args = list(manifest_fixture())
        args[0] = copy.deepcopy(args[0])
        args[0]['policy'][key] = value
        with pytest.raises(ValueError):
            validate_manifest(*args)


def test_coverage_denominators_keep_unknowns_out_and_roles_separate():
    rows = [{'role': 'train', 'answerability': 'answerable', 'coverage': {'cc': 1, 'cei': 1}},
            {'role': 'train', 'answerability': 'answerable', 'coverage': {'cc': 0, 'cei': .5}},
            {'role': 'train', 'answerability': 'ambiguous', 'coverage': {'cc': None, 'cei': None}},
            {'role': 'tuning_validation', 'answerability': 'insufficient', 'coverage': {}},
            {'role': 'teacher_validation', 'answerability': 'answerable', 'coverage': {'cc': 0, 'cei': 0}}]
    result = summarize(rows)
    assert result['train'] == {'questions': 3, 'answerable': 2, 'excluded_nonanswerable': 1,
                               'complete_cases': 1, 'cc': .5, 'cei': .75}
    assert result['tuning_validation']['cc'] is None
    assert result['tuning_validation']['questions'] == 1
