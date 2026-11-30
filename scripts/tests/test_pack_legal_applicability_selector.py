"""A packing invariants, complete source replay and adversarial envelope checks."""

import copy
import math

import prepare_legal_applicability_selector as a
import pytest
from pack_legal_applicability_selector import (
    CONDITIONS,
    pack_one,
    paired_coverage,
    validate_row,
)
from pack_legal_pilot_baselines import typed_inventory


def fixture(monkeypatch):
    monkeypatch.setattr(a, 'REVIEW_DEPTH', 2)
    passages = []
    for i, size in enumerate((15000, 2500, 2500)):
        p = {'document_id': 'doc', 'source_sha256': 'a' * 64, 'extraction_sha256': 'b' * 64,
             'version_id': 'a' * 64, 'start': i * 20000, 'end': i * 20000 + size,
             'text': chr(65 + i) * size, 'page_start': i + 1, 'page_end': i + 1}
        passages.append({'id': 'p-' + a.digest(p)[:20], **p})
    data = {'schema_version': 1, 'snapshot_id': 'snapshot', 'generation_id': 'generation',
            'query_inputs': a.QUERY_INPUTS, 'cases': [{'id': 'Q1', 'question': '¿Qué regla corresponde?'}],
            'passages': passages}
    data['dataset_version'] = 'e0-candidates-' + a.digest(data)
    ids = [p['id'] for p in passages]
    common = a.common_input('Q1', data['cases'][0]['question'], 'train', {'ordered_ids': ids})
    bundles, decisions = [], []
    for position, passage in enumerate(passages[:2]):
        panel = a.make_panel(passage)
        jobs, records = [], {}
        for head in a.HEADS:
            job = {'job_id': a.digest([position, head]), 'head': head, 'candidate_id': passage['id'],
                'question_sha256': common['question']['sha256'], 'panel_sha256': a.digest(panel),
                'checkpoint_manifest_sha256': 'c' * 64, 'status': 'ready', 'input_tokens': 100}
            probability = .2 if position == 0 else .8
            record = {'schema_version': 1, 'head': head, 'candidate_id': passage['id'],
                'question_sha256': job['question_sha256'], 'panel_sha256': job['panel_sha256'],
                'checkpoint_manifest_sha256': 'c' * 64, 'logits': [0, math.log(probability / (1-probability))],
                'probability': probability, 'input_tokens': 100, 'batch_size': 1,
                'truncated': False, 'wall_seconds': .1, 'synthetic_fixture': True}
            jobs.append(job)
            records[head] = record
        bundles.append({'common': common, 'panel': panel, 'checkpoint_manifest_sha256': 'c' * 64,
                        'records': records, 'jobs': jobs, 'failures': {}})
        decisions.append(a.decision_from_records(common, panel, 'c' * 64, records, jobs, allow_synthetic=True))
    count = lambda text: math.ceil(len(text) / 5)
    return common, bundles, decisions, data, typed_inventory(data), count


def make(args, condition='A-LAYA-20'):
    common, bundles, decisions, data, inventory, count = args
    return pack_one(common, bundles, decisions, condition, data, inventory, count, allow_synthetic=True)


def test_whole_window_skip_and_common_reserve_invariant(monkeypatch):
    args = fixture(monkeypatch)
    off = make(args, 'A-OFF')
    row = make(args)
    assert off['bundle'] == row['bundle']
    assert off['evidence_rendered'] == row['evidence_rendered']
    assert [p['text'] for p in row['bundle']['passages']] == ['B' * 2500, 'C' * 2500]
    assert row['evidence_budget'] == 3000 - 256 - row['common_prefix_tokens']
    assert off['unused_warning_reserve'] == 256
    assert row['context_tokens'] <= 3000
    assert row['explicitly_removed_ids'] == []
    assert row['budget_omitted_ids'] == [args[0]['baseline']['ordered_ids'][0]]
    assert 'MODEL_EXCEPTION_HYPOTHESIS' in row['warnings']['text']
    assert all(r['candidate_id'] in {p['id'] for p in row['bundle']['passages']}
               for r in row['warnings']['all_warnings'] if r['reason']['id'] in row['warnings']['selected_reason_ids'])


def test_reorder_is_explicit_and_tail_preserved(monkeypatch):
    args = fixture(monkeypatch)
    row = make(args, 'A-LAYA-10-REORDER')
    ids = args[0]['baseline']['ordered_ids']
    assert row['policy']['ordered_ids'] == [ids[1], ids[0], ids[2]]
    assert row['mode'] == 'stable_prefix_reorder'
    assert row['explicitly_removed_ids'] == []


@pytest.mark.parametrize('attack', ['source', 'budget', 'common', 'warning', 'warning_diagnostic',
    'condition', 'tokens_bool', 'missing_unknown', 'fake_date', 'omitted', 'rank', 'extra'])
def test_resealed_mutations_rejected(monkeypatch, attack):
    args = fixture(monkeypatch)
    row = make(args)
    mutated = copy.deepcopy(row)
    if attack == 'source':
        mutated['bundle']['passages'][0]['text'] = 'inventado'
        mutated['bundle_hash'] = a.digest(mutated['bundle'])
    elif attack == 'budget':
        mutated['evidence_budget'] += 256
    elif attack == 'common':
        mutated['common_prefix_rendered'] += 'Hecho inventado.'
    elif attack == 'warning':
        mutated['warnings']['text'] += 'Aplicabilidad confirmada.'
    elif attack == 'warning_diagnostic':
        mutated['warnings']['omitted'] = []
    elif attack == 'condition':
        mutated['condition'] = 'A-OFF'
    elif attack == 'tokens_bool':
        mutated['context_tokens'] = True
    elif attack == 'missing_unknown':
        mutated['bundle']['issues'] = []
    elif attack == 'fake_date':
        mutated['bundle']['fact_date'] = '2026-10-19'
    elif attack == 'omitted':
        mutated['budget_omitted_ids'] = []
    elif attack == 'rank':
        mutated['policy']['ordered_ids'].reverse()
    else:
        mutated['answer'] = 'Answer leakage'
    common, bundles, decisions, data, inventory, count = args
    with pytest.raises(ValueError, match='complete source'):
        validate_row(mutated, common, bundles, decisions, 'A-LAYA-20', data, inventory, count,
                     allow_synthetic=True)


def test_cannot_smuggle_warning_from_other_query(monkeypatch):
    args = list(fixture(monkeypatch))
    args[1][1]['records']['exception']['question_sha256'] = 'd' * 64
    with pytest.raises(ValueError, match='provenance'):
        make(args)


def test_synthetic_forward_cannot_enter_production_packing(monkeypatch):
    common, bundles, decisions, data, inventory, count = fixture(monkeypatch)
    with pytest.raises(ValueError, match='Synthetic record'):
        pack_one(common, bundles, decisions, 'A-LAYA-20', data, inventory, count)


def test_combined_context_over_budget_fails_without_truncating(monkeypatch):
    args = list(fixture(monkeypatch))
    original = args[-1]
    args[-1] = lambda text: 3001 if 'Contexto común' in text and 'fuente=' in text else original(text)
    with pytest.raises(ValueError, match='Combined A context'):
        make(args)


def test_missing_prefix_bundle_rejected(monkeypatch):
    args = list(fixture(monkeypatch))
    args[1] = args[1][1:]
    with pytest.raises(ValueError, match='prefix'):
        make(args)


def test_paired_coverage_counts_actual_losses_not_nonanswerable_unknowns():
    rows = []
    for condition in CONDITIONS:
        for cid, answerable in [('answer', True), ('unknown', False)]:
            rows.append({'condition': condition, 'case_id': cid, 'role': 'tuning_validation',
                'answerability': 'answerable' if answerable else 'insufficient',
                'coverage': {'cc': int(condition != 'A-LAYA-20-REORDER') if answerable else None},
                'budget_omitted_ids': ['p'] if condition == 'A-LAYA-20-REORDER' else []})
    result = paired_coverage(rows)['A-LAYA-20-REORDER']['tuning_validation']
    assert result == {'answerable': 1, 'complete_case_gains': 0, 'complete_case_losses': 1,
                      'new_budget_omissions': 1, 'explicit_removals': 0,
                      'indispensable_false_discard_rate': None}
    with pytest.raises(ValueError, match='factorial'):
        paired_coverage(rows[:-1])
    with pytest.raises(ValueError, match='Duplicate'):
        paired_coverage([*rows, rows[0]])
