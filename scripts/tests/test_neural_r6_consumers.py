"""R6 two-layer R756 review context against the real sealed replays (read-only, no model)."""
import copy
from pathlib import Path

import legal_neural_response_review_context as context
import pytest

PREPARATION = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/'
                   'pilot240-neural-rank-response-multilayer-preparation-v2')
PREPARATION_PIN = '22231f5b8856a4004e5d6841b498826e7d9de1fba4db7466a90b61588a2cbce8'
R5_REPLAY = Path('/home/mark/Atenex-juridico-runs/pilot240-neural-rank-responses-qwen-multilayer-v1')
R6_REPLAY = Path('/home/mark/Atenex-juridico-runs/pilot240-neural-rank-responses-qwen-r6-v1')
R6_REPLAY_PIN = 'f7c0905c1556ad382bedad0caee35a86cef57ee14048af2f66ea196b9678b1ac'
UNKNOWN = {('PE-P01-A-037', 'LAYA-FT-s419-e8', 0): ['interrupted_response_unobserved'],
           ('PE-P02-B-007', 'BGE-FT-s418-e8', 1): ['interrupted_transport_response_unobserved'],
           ('PE-P03-B-001', 'LAYA-FT-s418-e8', 0): ['user_stop_response_unobserved']}

pytestmark = pytest.mark.skipif(not R6_REPLAY.is_dir(), reason='sealed R6 replay not present')


@pytest.fixture(scope='module')
def real():
    return context.load_complete('R', PREPARATION, PREPARATION_PIN, R6_REPLAY, R6_REPLAY_PIN)


def key_of(job):
    return job['case_id'], job['config_id'], job['repetition']


def test_full_two_layer_matrix_loads_with_three_unknowns(real):
    assert real['profile'] == context.R6_PROFILE and len(real['jobs']) == 756 and len(real['rows']) == 756
    assert real['run_hash'] != real['r5_run_hash']
    problems, layers = {}, {'r5': 0, 'r6': 0}
    for job in real['jobs']:
        row = real['rows'][key_of(job)]
        _, _, found = context.validate_identity(row, job, real['run_hash'], 'R', real)
        problems[key_of(job)] = found
        path, name, _ = context.response_location(real, key_of(job), R6_REPLAY)
        assert path.is_file() and name == f'responses/{job["config_id"]}/{job["case_id"]}-r{job["repetition"]}.json'
        layers['r6' if path.is_relative_to(R6_REPLAY) else 'r5'] += 1
        assert path.is_relative_to(R6_REPLAY if row['run_hash'] == real['run_hash'] else R5_REPLAY)
    assert layers == {'r5': 316, 'r6': 440}
    assert {k: v for k, v in problems.items() if v} == UNKNOWN
    assert sum(context.unobserved_problems(v) for v in problems.values()) == 3


@pytest.mark.parametrize('change', ['row_field', 'row_run_hash_r6_slot', 'row_run_hash_r5_slot', 'call_run_hash',
                                    'job_seed', 'slot_root', 'slot_path', 'r5_hash', 'swap_rows'])
def test_tampered_row_path_or_run_hash_is_refused(real, change):
    ctx = dict(real)
    ctx['rows'] = dict(real['rows'])
    r6_job = next(j for j in real['jobs'] if real['rows'][key_of(j)]['run_hash'] == real['run_hash']
                  and key_of(j) not in UNKNOWN)
    r5_job = next(j for j in real['jobs'] if real['rows'][key_of(j)]['run_hash'] == real['r5_run_hash']
                  and key_of(j) not in UNKNOWN)
    job, run_hash = copy.deepcopy(r6_job), real['run_hash']
    row = copy.deepcopy(real['rows'][key_of(job)])
    if change == 'row_field':
        row['response'] = {'answer': 'otra', 'claims': []}
    elif change == 'row_run_hash_r6_slot':
        row['run_hash'] = real['r5_run_hash']
    elif change == 'row_run_hash_r5_slot':
        job = copy.deepcopy(r5_job)
        row = copy.deepcopy(real['rows'][key_of(job)])
        row['run_hash'] = real['run_hash']
    elif change == 'call_run_hash':
        run_hash = real['r5_run_hash']
    elif change == 'job_seed':
        job['seed'] += 1
    elif change in ('slot_root', 'slot_path'):
        ctx['slots'] = copy.deepcopy(real['slots'])
        slot = next(s for s in ctx['slots'] if tuple(s['key']) == key_of(job))
        slot['root' if change == 'slot_root' else 'relative_path'] = str(R5_REPLAY) if change == 'slot_root' else 'x'
    elif change == 'r5_hash':
        ctx['r5_run_hash'] = 'foreign'
    elif change == 'swap_rows':
        row = copy.deepcopy(real['rows'][key_of(r5_job)])
    with pytest.raises(ValueError):
        context.validate_identity(row, job, run_hash, 'R', ctx)


def test_receipt_rejects_layer_hash_mismatch(real):
    forged = {k: copy.deepcopy(v) for k, v in real.items() if not k.startswith('_')}
    item = next(r for r in forged['r6_technical_receipts'] if r['layer'] == 'r5')
    item['layer'], item['run_hash'] = 'r6', forged['run_hash']
    with pytest.raises(ValueError, match='R6 layer'):
        context._R6Receipt(forged)


def test_unauthenticated_r6_context_is_refused(real):
    job = real['jobs'][0]
    row = real['rows'][key_of(job)]
    stripped = {k: v for k, v in real.items() if k != '_r6_receipt'}
    for supplied in (None, {}, stripped):
        with pytest.raises(ValueError):
            context.validate_identity(row, job, real['run_hash'], 'R', supplied)
    with pytest.raises(ValueError):
        context.response_location(stripped, key_of(job), R6_REPLAY)


def test_a_family_contract_is_unchanged():
    assert context.APPROVED_RUNTIMES['A'] == ('pilot240-applicability-response-runtime-v4',
        '387c7ff9a809af06515a81e3daf4e56552c0cac0b2dc37932b3d64830ea3655c')
    assert context.profile('A') == {'module': 'run_legal_applicability_responses_pinned',
        'arms': list(context.CONDITIONS), 'metadata': ['selector_config', 'selector_pin', 'pack_pin'], 'jobs': 540}
    assert not context.unobserved_problems([]) and context.unobserved_problems(['interrupted_response_unobserved'])


def test_r6_adjudication_requires_generation_inputs():
    import adjudicate_legal_neural_response_reviews as adjudicate
    source = Path(adjudicate.__file__).read_text()
    assert context.profile('R')['module'] == context.R6_MODULE
    assert "'run_legal_applicability_responses_pinned', R6_MODULE)" in source
