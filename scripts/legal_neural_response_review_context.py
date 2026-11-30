"""Authenticate complete R/A physical response matrices before legal review.

Preparation is reloaded source-only; reference material is opened separately.
No partial run, forged completion or repeated physical request is accepted here.
"""

import copy
import importlib
import json
import os
import subprocess
import sys
from pathlib import Path
from types import MappingProxyType

from adjudicate_legal_controller_reviews import primary as historical_primary
from legal_controller_review_context import inspect_technical, validate_generator
from legal_experiment_core import digest
from legal_review_runtime_isolation import authenticate_runtime, execute_validator
from pack_legal_applicability_selector import CONDITIONS
from pack_legal_pilot_jina import REFERENCE_PIN
from prepare_legal_corpus import sha256
from prepare_legal_rank_responses import KEYS, OPTIONS, capture_code, config_name
from run_legal_dev_experiment import GENERATOR, GENERATOR_DIGEST
from run_legal_neural_rank_comparison import frozen, read

CATALOG_PIN = '7a499f5f92a1d924022efaf30cbf453a0afb62ab061809825e248f0e77366a1c'
RUNTIME_ROOT = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments')
R6_GENERATION_PIN = 'c4e1de56d7e26ed85cd602cbe5b8fe086bafb6d1af2cf8ac26e6999b3cb9ae2c'
R5_GENERATION_PIN = '47c53a98c24341e98bbce388c88e96ee40adb0b05e93c67890868b9fa63b9c90'
R6_EXPORTER_PIN = 'abe6fe7d810cc03878919d0bdd4446f54d1a24f7de9934506ec50eb931c95047'
APPROVED_RUNTIMES = {
    # Complete R756 = unchanged R5 layer + sealed R6 layer, read through a pinned
    # exporter whose code tree is otherwise a byte copy of the R5 runtime.
    'R': ('pilot240-neural-rank-response-r6-export-v1', R6_EXPORTER_PIN),
    'A': ('pilot240-applicability-response-runtime-v4',
          '387c7ff9a809af06515a81e3daf4e56552c0cac0b2dc37932b3d64830ea3655c'),
}


REJECTED_RUNTIME_PINS = {
    '1dd500139991ae4516d3f72add6e7d55c63523a55c6b590278056821675da1c4',
    'c06176bbf0280b8adfee823ab3d06a735b161546bf7a8f26f3be7aaff371c2b1',
    '1ecad90bf948367921b9fe2cd01f034898cc2a8d4231f8ee2e5b868f35ebee7d',
}


def approved_runtime(family):
    directory, pin = APPROVED_RUNTIMES[family]
    if pin in REJECTED_RUNTIME_PINS:
        raise ValueError('Generation runtime rejected by independent audit; fresh approved runtime required')
    return RUNTIME_ROOT / directory, pin


def profile(family):
    if family == 'R':
        return {'module': R6_MODULE, 'arms': [config_name(k) for k in KEYS],
                'metadata': ['rank_config', 'rank_pin', 'pack_pin'], 'jobs': 756}
    if family == 'A':
        return {'module': 'run_legal_applicability_responses_pinned', 'arms': list(CONDITIONS),
                'metadata': ['selector_config', 'selector_pin', 'pack_pin'], 'jobs': 540}
    raise ValueError('Expected R or A response family')


_CONTINUATION_RUNS = set()
_PINNED_A_RUNS = set()
_MULTILAYER_RUNS = set()
MULTILAYER_MODULE = 'continue_legal_rank_responses_multilayer'
MULTILAYER_PROFILE = 'R5_multilayer'
_R6_RUNS = set()
R6_MODULE = 'export_r6_review_matrix'
R6_PROFILE = 'R6_after_user_stop'


def unobserved_problems(problems):
    return problems in (['interrupted_response_unobserved'], ['interrupted_transport_response_unobserved'],
                        ['user_stop_response_unobserved'])


class _BoundGenerationReceipt:
    """In-process proof created only after the isolated runtime validates the matrix."""
    def __init__(self, context, receipt_field, registry):
        self.run_hash = context['run_hash']
        jobs = {(j['case_id'], j['config_id'], j['repetition']): j for j in context['jobs']}
        receipts = {}
        for item in context[receipt_field]:
            key = tuple(item['key'])
            if key not in jobs or key in receipts:
                raise ValueError('Continuation technical receipt identity differs')
            row, job = context['rows'][key], jobs[key]
            if item['row_digest'] != digest(row) or item['job_digest'] != digest(job):
                raise ValueError('Continuation technical receipt binding differs')
            receipts[key] = (digest(row), digest(job), copy.deepcopy(item['inspection']))
        if set(receipts) != set(jobs):
            raise ValueError('Incomplete continuation technical receipts')
        self.rows = MappingProxyType(receipts)
        self.context_digest = digest({k: context[k] for k in ('run_hash', 'manifest', 'counts', 'contract')})
        registry.add(self.run_hash)


class _ContinuationReceipt(_BoundGenerationReceipt):
    def __init__(self, context):
        super().__init__(context, 'continuation_technical_receipts', _CONTINUATION_RUNS)


class _PinnedAReceipt(_BoundGenerationReceipt):
    def __init__(self, context):
        super().__init__(context, 'pinned_technical_receipts', _PINNED_A_RUNS)


class _MultilayerReceipt(_BoundGenerationReceipt):
    def __init__(self, context):
        if context.get('profile') != MULTILAYER_PROFILE or context['contract']['module'] != MULTILAYER_MODULE:
            raise ValueError('Unexpected multilayer validation profile')
        for item in context['multilayer_technical_receipts']:
            row = context['rows'][tuple(item['key'])]
            if (item.get('profile') != MULTILAYER_PROFILE
                    or item.get('origin_digest') != digest(row.get('origin'))
                    or digest(item.get('measurement_states')) != digest(row.get('origin', {}).get('measurement_states'))):
                raise ValueError('Multilayer origin/measurement receipt differs')
        super().__init__(context, 'multilayer_technical_receipts', _MULTILAYER_RUNS)


class _R6Receipt(_BoundGenerationReceipt):
    """Two layers: each row is bound to its own layer run hash and committed file."""
    def __init__(self, context):
        if context.get('profile') != R6_PROFILE or context['contract']['module'] != R6_MODULE:
            raise ValueError('Unexpected R6 validation profile')
        hashes = {'r6': context['run_hash'], 'r5': context.get('r5_run_hash')}
        if not all(isinstance(v, str) and v for v in hashes.values()) or hashes['r5'] == hashes['r6']:
            raise ValueError('R6 layer run hashes differ from contract')
        slots = {tuple(s['key']): s for s in context['slots']}
        if len(slots) != len(context['slots']) or len(slots) != len(context['jobs']):
            raise ValueError('R6 slot index identity differs')
        layers = {}
        for item in context['r6_technical_receipts']:
            key = tuple(item['key'])
            row, slot = context['rows'][key], slots.get(key)
            if (item.get('profile') != R6_PROFILE or item.get('layer') not in hashes
                    or item.get('run_hash') != hashes[item['layer']] or row.get('run_hash') != item['run_hash']
                    or slot is None or (slot['layer'], slot['run_hash']) != (item['layer'], item['run_hash'])
                    or item.get('origin_digest') != digest(row.get('origin'))
                    or digest(item.get('measurement_states')) != digest(row.get('origin', {}).get('measurement_states'))):
                raise ValueError('R6 layer/origin/measurement receipt differs')
            layers[key] = (item['run_hash'], copy.deepcopy(slot))
        super().__init__(context, 'r6_technical_receipts', _R6_RUNS)
        self.r5_run_hash = hashes['r5']
        self.layers = MappingProxyType(layers)
        self.context_digest = digest({k: context[k] for k in ('run_hash', 'manifest', 'counts', 'contract',
                                                              'r5_run_hash', 'slots')})


def r6_row_run_hash(context, job):
    """Run hash of the layer that produced this job's row, only from the authenticated receipt."""
    proof = context.get('_r6_receipt') if isinstance(context, dict) else None
    if not isinstance(proof, _R6Receipt) or proof.run_hash != context['run_hash']:
        raise ValueError('Authenticated R6 context required')
    bound = proof.layers.get((job['case_id'], job['config_id'], job['repetition']))
    if bound is None:
        raise ValueError('R6 slot is not bound')
    return bound[0]


def response_location(context, key, replay):
    """Committed path and digest of a reviewed row; R6 rows may live in either layer's replay."""
    name = f'responses/{key[1]}/{key[0]}-r{key[2]}.json'
    if isinstance(context, dict) and context.get('profile') == R6_PROFILE:
        proof = context.get('_r6_receipt')
        if not isinstance(proof, _R6Receipt) or proof.run_hash != context['run_hash']:
            raise ValueError('Authenticated R6 context required')
        slot = proof.layers[tuple(key)][1]
        if slot['relative_path'] != name:
            raise ValueError('R6 slot path differs')
        return Path(slot['root']) / name, name, slot['sha256']
    return replay / name, name, context['members'][name]


def _bound_inspection(row, job, context, field, receipt_type):
    proof = context.get(field) if isinstance(context, dict) else None
    key = (job['case_id'], job['config_id'], job['repetition'])
    if not isinstance(proof, receipt_type) or proof.run_hash != context['run_hash']:
        raise ValueError('Authenticated continuation context required')
    fields = ('run_hash', 'manifest', 'counts', 'contract') + (
        ('r5_run_hash', 'slots') if receipt_type is _R6Receipt else ())
    if proof.context_digest != digest({k: context[k] for k in fields}):
        raise ValueError('Continuation context changed after validation')
    bound = proof.rows.get(key)
    expected_run = proof.layers[key][0] if receipt_type is _R6Receipt and key in proof.layers else proof.run_hash
    if (bound is None or bound[:2] != (digest(row), digest(job))
            or row.get('run_hash') != expected_run):
        raise ValueError('Continuation response/job changed after validation')
    return copy.deepcopy(bound[2])


def continuation_inspection(row, job, context):
    return _bound_inspection(row, job, context, '_continuation_receipt', _ContinuationReceipt)


def pinned_a_inspection(row, job, context):
    return _bound_inspection(row, job, context, '_pinned_a_receipt', _PinnedAReceipt)


def r6_inspection(row, job, context):
    if not isinstance(context, dict) or context.get('profile') != R6_PROFILE:
        raise ValueError('Authenticated R6 profile required')
    return _bound_inspection(row, job, context, '_r6_receipt', _R6Receipt)


def requires_r6(row, run_hash, context=None):
    origin = row.get('origin')
    return (isinstance(origin, dict) and origin.get('profile') == R6_PROFILE
            or run_hash in _R6_RUNS
            or isinstance(context, dict) and ('_r6_receipt' in context
                or context.get('profile') == R6_PROFILE
                or context.get('contract', {}).get('module') == R6_MODULE))


def multilayer_inspection(row, job, context):
    if not isinstance(context, dict) or context.get('profile') != MULTILAYER_PROFILE:
        raise ValueError('Authenticated multilayer profile required')
    return _bound_inspection(row, job, context, '_multilayer_receipt', _MultilayerReceipt)


def requires_multilayer(row, run_hash, context=None):
    origin = row.get('origin')
    return (isinstance(origin, dict) and origin.get('profile') == MULTILAYER_PROFILE
            or run_hash in _MULTILAYER_RUNS
            or isinstance(context, dict) and ('_multilayer_receipt' in context
                or context.get('contract', {}).get('module') == MULTILAYER_MODULE))


def requires_pinned_a(row, run_hash, context=None):
    origin = row.get('origin')
    return (isinstance(origin, dict) and origin.get('kind') == 'a4_observation'
            or run_hash in _PINNED_A_RUNS
            or isinstance(context, dict) and ('_pinned_a_receipt' in context
                or context.get('contract', {}).get('module') == 'run_legal_applicability_responses_pinned'))


def requires_continuation(row, run_hash, context=None):
    return ('origin' in row and not requires_pinned_a(row, run_hash, context)
                and not requires_multilayer(row, run_hash, context) or run_hash in _CONTINUATION_RUNS
            or isinstance(context, dict) and ('_continuation_receipt' in context
                or context.get('contract', {}).get('module') == 'continue_legal_rank_responses'))


def validate_identity(row, job, run_hash, family, context=None):
    fields = ['case_id', 'config_id', 'repetition', 'seed', 'role', 'bundle_hash',
              'prompt_sha256', 'expected_prompt_tokens', *profile(family)['metadata']]
    r6 = requires_r6(row, run_hash, context)
    if r6:
        if family != 'R' or not isinstance(context, dict) or run_hash != context.get('run_hash'):
            raise ValueError('R6 observation requires its authenticated R context')
        run_hash = r6_row_run_hash(context, job)
    if any(digest(row.get(k)) != digest(job[k]) for k in fields) or row.get('run_hash') != run_hash:
        raise ValueError('Reviewed response belongs to another physical job')
    if r6:
        return r6_inspection(row, job, context)
    if (requires_pinned_a(row, run_hash, context)
            or profile(family)['module'] == 'run_legal_applicability_responses_pinned'):
        if family != 'A':
            raise ValueError('Pinned A observation is restricted to A')
        return pinned_a_inspection(row, job, context)
    if requires_multilayer(row, run_hash, context) or profile(family)['module'] == MULTILAYER_MODULE:
        if family != 'R':
            raise ValueError('Multilayer observation is restricted to R')
        return multilayer_inspection(row, job, context)
    if requires_continuation(row, run_hash, context):
        if family != 'R':
            raise ValueError('Continuation is restricted to R')
        return continuation_inspection(row, job, context)
    validate_generator(row, GENERATOR)
    return inspect_technical(row, job['expected_prompt_tokens'], OPTIONS)


def load_complete(family, preparation, preparation_pin, replay, replay_pin):
    profile(family)
    runtime, pin = approved_runtime(family)
    context = execute_validator(runtime, pin, Path(__file__),
                                [family, preparation, preparation_pin, replay, replay_pin])
    if context.get('continuation_technical_receipts') is not None:
        if family != 'R' or context['contract']['module'] != 'continue_legal_rank_responses':
            raise ValueError('Unexpected continuation validation family')
        context['_continuation_receipt'] = _ContinuationReceipt(context)
    if context.get('pinned_technical_receipts') is not None:
        if family != 'A' or context['contract']['module'] != 'run_legal_applicability_responses_pinned':
            raise ValueError('Unexpected pinned A validation family')
        context['_pinned_a_receipt'] = _PinnedAReceipt(context)
    if context.get('multilayer_technical_receipts') is not None:
        if family != 'R' or context['contract']['module'] != MULTILAYER_MODULE:
            raise ValueError('Unexpected multilayer validation family')
        context['_multilayer_receipt'] = _MultilayerReceipt(context)
    if context.get('r6_technical_receipts') is not None:
        if family != 'R' or context['contract']['module'] != R6_MODULE:
            raise ValueError('Unexpected R6 validation family')
        context['_r6_receipt'] = _R6Receipt(context)
    return context


def _export_continuation(preparation, preparation_pin, replay, replay_pin):
    return _export_pinned('R', 'continue_legal_rank_responses', preparation, preparation_pin, replay, replay_pin)


def _export_pinned(family, module, preparation, preparation_pin, replay, replay_pin):
    allowed = {'R': {'continue_legal_rank_responses', MULTILAYER_MODULE, R6_MODULE},
               'A': {'run_legal_applicability_responses_pinned'}}
    if module not in allowed.get(family, set()) or module != profile(family)['module']:
        raise ValueError('Unexpected isolated generation export module')
    runtime, pin = approved_runtime(family)
    runtime = authenticate_runtime(runtime, pin)
    entry = runtime / 'code/scripts' / (module + '.py')
    arguments = [sys.executable, '-I', '-B', str(entry), 'export-local',
        '--preparation', str(preparation), '--pin', preparation_pin,
        '--replay', str(replay), '--replay-pin', replay_pin]
    if family == 'A' or module in (MULTILAYER_MODULE, R6_MODULE):
        arguments.extend(['--runtime-pin', pin])
    process = subprocess.run(arguments,
        env={**os.environ, 'CUDA_VISIBLE_DEVICES': '', 'HF_HUB_OFFLINE': '1',
             'TRANSFORMERS_OFFLINE': '1', 'OMP_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1'},
        capture_output=True, text=True, timeout=1800, check=False)
    if process.returncode:
        raise ValueError('Isolated generation export failed: ' + process.stderr[-4000:])
    authenticate_runtime(runtime, pin)
    body = json.loads(process.stdout)
    if module == R6_MODULE:
        # The exporter is authenticated above; the replay manifest names the R6 generation runtime.
        if (body['manifest'].get('r6_runtime_pin') != R6_GENERATION_PIN
                or body.get('r6_runtime_pin') != R6_GENERATION_PIN
                or body['manifest'].get('r5_runtime_pin') != R5_GENERATION_PIN):
            raise ValueError('Exported generation runtime differs')
    elif body['manifest'].get('runtime_pin') != pin:
        raise ValueError('Exported generation runtime differs')
    return body


def _r6_fields(checked, keys):
    if checked.get('profile') != R6_PROFILE:
        raise ValueError('Exported R6 profile differs')
    slots = checked['slots']
    if [tuple(s['key']) for s in slots] != keys:
        raise ValueError('Exported R6 slot order differs from the job matrix')
    for slot in slots:
        layer = checked['members'][slot['layer']]
        if (slot['root'] != layer['root'] or layer['files'].get(slot['relative_path']) != slot['sha256']
                or slot['run_hash'] != (checked['run_hash'] if slot['layer'] == 'r6' else checked['r5_run_hash'])):
            raise ValueError('Exported R6 slot differs from its layer membership')
    return {'profile': checked['profile'], 'r5_run_hash': checked['r5_run_hash'], 'slots': slots}


def validate_unobserved_judgment(row):
    if (any(row.get(k) is not None for k in ('conclusion_correct', 'material_error',
            'all_material_claims_supported', 'overall_supported_correct'))
            or row.get('required_claims_covered') != 0 or row.get('citations') != []
            or row.get('material_errors') != []):
        raise ValueError('Unobserved content must retain unknown legal judgments')


def primary(row):
    if unobserved_problems(row.get('technical_problems')):
        validate_unobserved_judgment(row)
        return None
    return historical_primary(row)


def _load_complete_local(family, preparation, preparation_pin, replay, replay_pin):
    """Only the isolated driver selects the generation runtime on production calls."""
    contract = profile(family)
    continuation = contract['module'] == 'continue_legal_rank_responses'
    pinned_a = contract['module'] == 'run_legal_applicability_responses_pinned'
    multilayer = contract['module'] == MULTILAYER_MODULE
    r6 = contract['module'] == R6_MODULE
    isolated_export = continuation or pinned_a or multilayer or r6
    runner = None if isolated_export else importlib.import_module(contract['module'])
    checked = (_export_continuation(preparation, preparation_pin, replay, replay_pin) if continuation
        else _export_pinned(family, contract['module'], preparation, preparation_pin, replay, replay_pin)
        if pinned_a or multilayer or r6 else None)
    design, jobs = (checked['design'], checked['jobs']) if isolated_export else runner.load_jobs(preparation, preparation_pin)
    if len(jobs) != contract['jobs']:
        raise ValueError('Unexpected physical response count')
    case_ids = sorted({j['case_id'] for j in jobs})
    expected = {(cid, arm, rep) for cid in case_ids for arm in contract['arms'] for rep in range(3)}
    keys = [(j['case_id'], j['config_id'], j['repetition']) for j in jobs]
    if len(case_ids) != 36 or len(set(keys)) != len(keys) or set(keys) != expected:
        raise ValueError('Response factorial differs')
    if any(j['role'] != 'tuning_validation' or type(j['seed']) is not int
           or type(j['repetition']) is not int or j['seed'] != 418 + j['repetition'] for j in jobs):
        raise ValueError('Response population or repetition seed differs')
    if isolated_export:
        receipt_field = ('r6_technical_receipts' if r6 else 'multilayer_technical_receipts' if multilayer else
                         'continuation_technical_receipts' if continuation else 'pinned_technical_receipts')
        if (not isinstance(checked[receipt_field], list)
                or len(checked[receipt_field]) != len(jobs)):
            raise ValueError('Exported technical receipt count differs from complete matrix')
        receipts, rows = [], {}
        for job, row, key in zip(jobs, checked['rows'], keys, strict=True):
            item = checked[receipt_field][len(receipts)]
            if (item['key'] != list(key) or item['row_digest'] != digest(row)
                    or item['job_digest'] != digest(job)):
                raise ValueError('Exported continuation technical receipt differs')
            receipts.append(item)
            rows[key] = row
        return {'family': family, 'contract': contract, 'design': design, 'jobs': jobs,
                'manifest': checked['manifest'], 'run_hash': checked['run_hash'],
                'rows': rows, 'members': checked['members'], 'counts': checked['counts'],
                receipt_field: receipts,
                **({'profile': checked['profile']} if multilayer else {}),
                **(_r6_fields(checked, keys) if r6 else {})}
    completion_name = f'completion-{len(jobs):03d}.json'
    required = {'manifest.json', 'attempts.jsonl', completion_name}
    required.update(f'responses/{arm}/{cid}-r{rep}.json' for cid, arm, rep in keys)
    members = frozen(replay, replay_pin, required)
    manifest = read(replay / 'manifest.json')
    expected_fields = {'preparation': str(preparation.resolve()), 'preparation_pin': preparation_pin,
        'preparation_manifest_sha256': sha256(preparation / 'manifest.json'),
        'generator': GENERATOR, 'generator_digest': GENERATOR_DIGEST, 'options': OPTIONS,
        'think': False, 'format': 'json', 'expected_jobs': len(jobs), 'jobs_digest': digest(jobs),
        'held_out': False, 'legal_correctness': None, 'full_online_latency_measured': False}
    if any(digest(manifest.get(k)) != digest(v) for k, v in expected_fields.items()):
        raise ValueError('Physical response manifest differs from frozen preparation')
    if design['jobs_digest'] != manifest['jobs_digest']:
        raise ValueError('Preparation job identity differs')
    code = capture_code(replay, Path(runner.__file__), write=False)
    if code != manifest['code'] or any(members.get('code/' + n) != h for n, h in code.items()):
        raise ValueError('Reviewed generation runtime not pinned or changed')
    run_hash = digest(manifest)
    runner.validate_journal(replay, jobs, run_hash)
    rows, hashes = {}, {}
    for job, key in zip(jobs, keys, strict=True):
        name = f'responses/{key[1]}/{key[0]}-r{key[2]}.json'
        row = read(replay / name)
        runner.validate_saved(row, job, run_hash)
        validate_identity(row, job, run_hash, family)
        rows[key] = row
        hashes[name] = members[name]
    completion = {'status': 'Verified', 'saved_jobs': len(jobs), 'expected_jobs': len(jobs),
        'response_hashes': hashes, 'manifest_sha256': members['manifest.json'],
        'full_online_latency_measured': False}
    if digest(read(replay / completion_name)) != digest(completion):
        raise ValueError('Completion differs from all committed physical responses')
    return {'family': family, 'contract': contract, 'design': design, 'jobs': jobs,
            'manifest': manifest, 'run_hash': run_hash, 'rows': rows, 'members': members}


def load_catalog(root, prepared):
    frozen(root, CATALOG_PIN, ('dataset.json',))
    freeze = read(root / 'freeze.json')
    if not freeze.get('source_copies') or any(sha256(Path(p)) != h for p, h in freeze['source_copies'].items()):
        raise ValueError('Review original source copies changed')
    dataset = read(root / 'dataset.json')
    if (dataset['reference_sha256'] != REFERENCE_PIN
            or sha256(Path(dataset['reference_path'])) != REFERENCE_PIN):
        raise ValueError('Review reference identity differs')
    if (dataset['generation_id'], dataset['evidence_snapshot_id']) != (
            prepared['generation_id'], prepared['snapshot_id']):
        raise ValueError('Review and generator evidence generation differ')
    cases = {c['id']: c for c in dataset['cases']}
    passages = {p['id']: p for p in dataset['passages']}
    if len(cases) != len(dataset['cases']) or len(passages) != len(dataset['passages']):
        raise ValueError('Duplicate review case or passage')
    return dataset, cases, passages
