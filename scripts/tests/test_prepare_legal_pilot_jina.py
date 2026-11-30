import copy

import pytest
from prepare_legal_pilot_jina import digest, partition, validate_result


def dataset_fixture():
    p = {'document_id': 'D', 'source_sha256': 's', 'extraction_sha256': 'e', 'version_id': 's',
         'start': 0, 'end': 4, 'text': 'rule', 'page_start': 1, 'page_end': 1}
    p = {'id': 'p-'+digest(p)[:20], **p}
    d = {'schema_version': 1, 'snapshot_id': 's', 'generation_id': 'g',
         'cases': [{'id': c, 'question': 'Query '+c} for c in ['train', 'tune', 'teacher']],
         'passages': [p], 'query_inputs': 'id/question only'}
    d['dataset_version'] = 'e0-candidates-'+digest(d)
    pools = {c['id']: {'case_id': c['id'], 'candidates': [{'passage_id': p['id'], 'rrf': 1}]}
             for c in d['cases']}
    s = {'held_out_test_created': False, 'dataset_role': 'development',
         'assignments': {'train': 'train', 'tune': 'tuning_validation', 'teacher': 'teacher_validation'}}
    return d, pools, s


def test_partition_preserves_candidates_and_never_selects_teacher():
    d, p, s = dataset_fixture()
    before = copy.deepcopy((d, p, s))
    selected, pools = partition(d, p, s)
    assert [x['id'] for x in selected['cases']] == ['train', 'tune']
    assert set(pools) == {'train', 'tune'} and pools['train'] == p['train']
    assert (d, p, s) == before and selected['passages'] == d['passages']
    assert selected['dataset_version'] != d['dataset_version']


@pytest.mark.parametrize('change', ['role', 'missing', 'extra', 'heldout', 'unknown'])
def test_partition_rejects_changed_scope(change):
    d, p, s = dataset_fixture()
    if change == 'role':
        s['dataset_role'] = 'test'
    elif change == 'missing':
        del s['assignments']['train']
    elif change == 'extra':
        s['assignments']['other'] = 'train'
    elif change == 'heldout':
        s['held_out_test_created'] = True
    else:
        s['assignments']['teacher'] = 'test'
    with pytest.raises(ValueError):
        partition(d, p, s)


def result_fixture(reverse=False):
    ids = ['p1', 'p2', 'p3']
    if reverse:
        ids.reverse()
    config = {'config_id': 'JINA-REVERSE' if reverse else 'JINA'}
    pool = {'candidate_pool_hash': 'pool'}
    window = {'input_order': ids, 'window_sizes': [2, 1], 'window_tokens': [3000, 1000]}
    row = {'case_id': 'q', 'config_id': config['config_id'], 'config_hash': digest(config),
           'candidate_pool_hash': 'pool', 'status': 'ok', 'input_order': ids,
           'ranking': [{'passage_id': pid, 'score': .3} for pid in ids],
           'truncated_passages': 0, 'window_sizes': [2, 1], 'window_tokens': [3000, 1000],
           'window_weights': [.6, .7], 'wall_seconds': 2., 'peak_vram_bytes': 10}
    return row, pool, window, config, config['config_id'], 'q'


@pytest.mark.parametrize('reverse', [False, True])
def test_score_ties_follow_actual_order(reverse):
    validate_result(*result_fixture(reverse))
    args = result_fixture(reverse)
    args[0]['ranking'].reverse()
    with pytest.raises(ValueError, match='ordering'):
        validate_result(*args)


@pytest.mark.parametrize('change', ['duplicate', 'missing', 'unknown', 'nan', 'bool_score',
                                   'pool', 'config', 'query', 'failure', 'truncation',
                                   'window', 'weight_count', 'weight_nan', 'negative_time', 'no_vram'])
def test_outputs_preserve_full_pool_and_actual_measurements(change):
    args = result_fixture()
    r = args[0]
    if change == 'duplicate':
        r['ranking'][1] = copy.deepcopy(r['ranking'][0])
    elif change == 'missing':
        r['ranking'].pop()
    elif change == 'unknown':
        r['ranking'][0]['passage_id'] = 'other'
    elif change == 'nan':
        r['ranking'][0]['score'] = float('nan')
    elif change == 'bool_score':
        r['ranking'][0]['score'] = True
    elif change == 'pool':
        r['candidate_pool_hash'] = 'other'
    elif change == 'config':
        r['config_hash'] = 'other'
    elif change == 'query':
        r['case_id'] = 'other'
    elif change == 'failure':
        r['status'] = 'failed'
    elif change == 'truncation':
        r['truncated_passages'] = 1
    elif change == 'window':
        r['window_tokens'] = [3001, 1000]
    elif change == 'weight_count':
        r['window_weights'].pop()
    elif change == 'weight_nan':
        r['window_weights'][0] = float('nan')
    elif change == 'negative_time':
        r['wall_seconds'] = -1
    elif change == 'no_vram':
        r['peak_vram_bytes'] = 0
    with pytest.raises(ValueError):
        validate_result(*args)
