import copy

import pytest
from legal_experiment_core import digest
from pack_legal_pilot_baselines import pack_one, typed_inventory
from pack_legal_pilot_jina import check_bundle, greedy, summarize
from test_prepare_legal_pilot_jina import dataset_fixture


def fixture():
    dataset, _, _ = dataset_fixture()
    passage = {k: v for k, v in dataset['passages'][0].items() if k != 'id'}
    passage.update(start=10, end=14, text='next')
    dataset['passages'].append({'id': 'p-'+digest(passage)[:20], **passage})
    dataset['dataset_version'] = 'e0-candidates-'+digest({k: v for k, v in dataset.items() if k != 'dataset_version'})
    query = dataset['cases'][0]
    inventory = typed_inventory(dataset)
    roots = list(inventory)
    count = lambda ps: len(ps)*1800
    selected = greedy(roots, inventory, count)
    row = pack_one(query, 'JINA', roots, dataset, inventory, count)
    return row, query, 'JINA', roots, dataset, selected, count


def test_pack_matches_independent_replay():
    args = fixture()
    assert len(args[-2]) == 1
    check_bundle(*args)


@pytest.mark.parametrize('change', ['text', 'offset_float', 'page_bool', 'source', 'duplicate',
                                    'order', 'arm', 'render', 'tokens_float', 'budget_float',
                                    'date', 'relation', 'snapshot', 'query'])
def test_reforged_pack_hash_does_not_hide_mismatches(change):
    args = list(fixture())
    row = args[0] = copy.deepcopy(args[0])
    bundle = row['bundle']; passage = bundle['passages'][0]
    if change == 'text':
        passage['text'] = 'fake'
    elif change == 'offset_float':
        passage['start'] = float(passage['start'])
    elif change == 'page_bool':
        passage['page_start'] = True
    elif change == 'source':
        passage['version']['source_sha256'] = 'other'
    elif change == 'duplicate':
        bundle['passages'].append(copy.deepcopy(passage))
    elif change == 'order':
        row['ranked_root_ids'].reverse()
    elif change == 'arm':
        row['arm'] = 'JINA-REVERSE'
    elif change == 'render':
        row['evidence_rendered'] += 'fake'
    elif change == 'tokens_float':
        bundle['used_tokens'] = float(bundle['used_tokens'])
    elif change == 'budget_float':
        bundle['token_budget'] = float(bundle['token_budget'])
    elif change == 'date':
        bundle['fact_date'] = '2026-01-01'
    elif change == 'relation':
        bundle['relations'] = [{'invented': True}]
    elif change == 'snapshot':
        bundle['snapshot_id'] = 'other'
    elif change == 'query':
        bundle['query_id'] = 'other'
    row['bundle_hash'] = digest(bundle)
    with pytest.raises(ValueError, match='independent'):
        check_bundle(*args)


def test_summary_keeps_unknown_and_teacher_out_of_answerable_denominator():
    rows = [{'arm': 'JINA', 'role': 'train', 'answerability': 'answerable', 'coverage': {'cc': 1, 'cei': .5}},
            {'arm': 'JINA', 'role': 'train', 'answerability': 'insufficient', 'coverage': {'cc': None, 'cei': None}},
            {'arm': 'JINA', 'role': 'teacher_validation', 'answerability': 'answerable', 'coverage': {'cc': 0, 'cei': 0}}]
    assert summarize(rows)['JINA']['train'] == {'questions': 2, 'answerable': 1,
        'excluded_nonanswerable': 1, 'complete_cases': 1, 'cc': 1, 'cei': .5}
    assert summarize(rows)['JINA-REVERSE']['train']['cc'] is None


@pytest.mark.parametrize('change', ['erase', 'invent', 'omit_budget', 'omit_temporal',
                                    'duplicate', 'wrong_source', 'wrong_target', 'detail', 'order'])
def test_resealed_issues_cannot_erase_or_invent_limits(change):
    args = list(fixture())
    row = args[0] = copy.deepcopy(args[0])
    issues = row['bundle']['issues']
    if change == 'erase':
        issues.clear()
    elif change == 'invent':
        issues.append({'kind': 'applicability_certified', 'source_id': 'invented',
                       'target_id': None, 'detail': 'not a measured fact'})
    elif change == 'omit_budget':
        issues[:] = [x for x in issues if x['kind'] != 'evidence_budget']
    elif change == 'omit_temporal':
        issues[:] = [x for x in issues if x['kind'] != 'valid_time_unknown']
    elif change == 'duplicate':
        issues.append(copy.deepcopy(issues[0]))
    elif change == 'wrong_source':
        issues[0]['source_id'] = 'other'
    elif change == 'wrong_target':
        issues[0]['target_id'] = None
    elif change == 'detail':
        issues[0]['detail'] = 'fake limitation'
    elif change == 'order':
        issues.reverse()
    row['bundle_hash'] = digest(row['bundle'])
    with pytest.raises(ValueError, match='independent'):
        check_bundle(*args)
