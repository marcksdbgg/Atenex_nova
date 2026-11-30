"""Explicit R2 continuation of an adjudicated, interrupted R1 response matrix.

Run this file from the authenticated overlay of the fixed R1 runtime, never from
the live checkout. Preparation and tests do not themselves authorize inference.
"""

import argparse
import hashlib
import importlib
import json
import math
import os
import re
import sys
import time
from importlib.machinery import ModuleSpec
from pathlib import Path, PurePosixPath
from types import MappingProxyType, ModuleType

R1_PIN = 'ade841908c1afbc0a9ebe150b64cab3ed7f714aca804c5a5a947cc25f87801ff'
ORIGINAL_PIN = 'c3454099a59f8de22a1dbfccbe9a3cf7d269f050c1d70397b49b675f74fffd7c'
PARENT_PIN = '89557a9c59a29694a5da3724b47d2f921564c5163f7598c8428791ef65726590'
ENTRY = 'code/scripts/continue_legal_rank_responses.py'
TEST = 'code/scripts/tests/test_continue_legal_rank_responses.py'
IDENTITY = ('case_id', 'config_id', 'repetition', 'seed')
JOB_METADATA = ('case_id', 'config_id', 'role', 'rank_config', 'rank_pin', 'pack_pin',
                'repetition', 'seed', 'bundle_hash', 'prompt_sha256', 'expected_prompt_tokens')
NULL_FIELDS = ('raw_response', 'response', 'wall_seconds', 'observed_tokens',
               'prompt_eval_count', 'eval_count', 'cache_state', 'cost_usd', 'legal_correctness')
HEX = re.compile(r'[0-9a-f]{64}')
SAFE_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]*')
_NAMESPACE_OWNER = object()


class NonstandardJSON(ValueError):
    """Nonfinite values, duplicate keys or non-scalar Unicode are not repaired."""


def require(ok, message):
    if not ok:
        raise ValueError(message)


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def json_value(value, active=None):
    """Require finite JSON values without converting Python objects or keys."""
    if type(value) is str:
        try:
            value.encode('utf-8')
        except UnicodeEncodeError as exc:
            raise NonstandardJSON('Unpaired Unicode surrogate') from exc
    elif type(value) is float:
        if not math.isfinite(value):
            raise NonstandardJSON('Nonfinite JSON number')
    elif value is None or type(value) in (int, bool):
        return
    elif type(value) in (list, dict):
        active = set() if active is None else active
        if id(value) in active:
            raise NonstandardJSON('Cyclic Python value is not JSON')
        active.add(id(value))
        try:
            if type(value) is dict:
                for name, item in value.items():
                    if type(name) is not str:
                        raise NonstandardJSON('JSON object keys must be strings')
                    json_value(name, active)
                    json_value(item, active)
            else:
                for item in value:
                    json_value(item, active)
        finally:
            active.remove(id(value))
    else:
        raise NonstandardJSON('Non-JSON Python type: ' + type(value).__qualname__)


def loads(raw):
    def pairs(values):
        result = {}
        for key, value in values:
            if key in result:
                raise NonstandardJSON('Duplicate JSON key')
            result[key] = value
        return result

    def invalid(value):
        raise NonstandardJSON('Nonfinite JSON constant: ' + value)

    value = json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid)
    # parse_constant does not see exponent overflow such as 1e999. Validate
    # the complete parsed tree, including numbers nested outside claims.
    json_value(value)
    return value


def read(path):
    return loads(path.read_bytes())


def committed_bytes(root, name, members=None):
    if members is not None:
        require(name in members, 'Read outside frozen membership: ' + name)
    path = safe_member(root, name)
    require(path.is_file() and path.stat().st_size <= 64_000_000, 'Expected bounded regular input')
    raw = path.read_bytes()
    if members is not None:
        require(hashlib.sha256(raw).hexdigest() == members[name], 'Committed read hash differs: ' + name)
    return raw


def committed_read(root, name, members=None):
    return loads(committed_bytes(root, name, members))


def exact_tree(root, members):
    actual = set()
    for path in root.rglob('*'):
        require(not path.is_symlink() and (path.is_file() or path.is_dir()), 'Nonregular frozen replay member')
        if path.is_file():
            actual.add(path.relative_to(root).as_posix())
    require(actual == set(members) | {'freeze.json'}, 'Frozen replay tree differs from exact membership')


def exists(path):
    return path.exists() or path.is_symlink()


def safe_member(root, name):
    require(type(name) is str and name and '\\' not in name, 'Unsafe member name')
    pure = PurePosixPath(name)
    require(not pure.is_absolute() and pure.as_posix() == name
            and all(part not in ('', '.', '..') for part in name.split('/')), 'Unsafe member path')
    path = root / name
    require(not any(p.is_symlink() for p in (path, *path.parents)), 'Symlink member/root forbidden')
    return path


def frozen(root, pin, required=(), name='freeze.json'):
    require(type(pin) is str and HEX.fullmatch(pin), 'External SHA256 pin required')
    freeze = safe_member(root, name)
    require(freeze.is_file() and sha(freeze) == pin, 'Freeze hash differs')
    envelope = read(freeze)
    require(type(envelope) is dict and type(envelope.get('files')) is dict, 'Freeze files object required')
    members = envelope['files']
    require(set(required) <= members.keys(), 'Required frozen membership missing')
    for member, expected in members.items():
        require(type(expected) is str and HEX.fullmatch(expected), 'Invalid member SHA256')
        path = safe_member(root, member)
        require(path.is_file() and path.stat().st_size <= 64_000_000 and sha(path) == expected,
                'Frozen member missing, too large, or changed: ' + member)
    return members


def write_bytes(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    require(not path.is_symlink(), 'Symlink output forbidden')
    with path.open('xb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())


def write(path, value):
    # ASCII escaping changes serialization only, never the preserved values.
    write_bytes(path, (json.dumps(value, ensure_ascii=True, indent=2, allow_nan=False) + '\n').encode('ascii'))


def capture_representation(output, raw, job, run_hash, error):
    try:
        representation = repr(raw)
    except Exception as exc:  # noqa: BLE001 - representation itself is only best-effort forensic data
        representation = f'<repr unavailable: {type(exc).__name__}>'
    name = 'forensics/' + digest(identity(job)) + '.json'
    value = {'schema_version': 1, 'kind': 'python_repr_not_wire_bytes', 'job': identity(job),
             'run_hash': run_hash, 'python_type': type(raw).__module__ + '.' + type(raw).__qualname__,
             'representation': representation, 'serialization_error': type(error).__name__ + ': ' + str(error),
             'wire_bytes_available': False, 'raw_json_available': False}
    write(output / name, value)
    return {'relative_path': name, 'sha256': sha(output / name), 'kind': value['kind']}


def capture_observation(output, raw, job, run_hash, request_wall_seconds):
    """Persist the received parsed value before any derived model processing.

    The request helper supplies a Python object, not original wire bytes. The
    fsynced ASCII JSON preserves its JSON values, including the exact model
    response string; no parsing or normalization of that string occurs here.
    """
    json_value(raw)
    name = 'observations/' + digest(identity(job)) + '.json'
    value = {'schema_version': 1, 'kind': 'parsed_service_json_not_wire_bytes',
             'job': identity(job), 'run_hash': run_hash, 'raw_response': raw,
             'request_wall_seconds': request_wall_seconds, 'wire_bytes_available': False}
    write(output / name, value)
    return {'relative_path': name, 'sha256': sha(output / name), 'kind': value['kind']}


def validate_capture(root, row, job, run_hash, members=None):
    expected = {'relative_path': 'observations/' + digest(identity(job)) + '.json',
                'kind': 'parsed_service_json_not_wire_bytes'}
    ref = row.get('observation_capture')
    require(type(ref) is dict and set(ref) == {'relative_path', 'sha256', 'kind'}
            and ref['relative_path'] == expected['relative_path'] and ref['kind'] == expected['kind']
            and type(ref['sha256']) is str and HEX.fullmatch(ref['sha256']), 'Observation capture reference differs')
    raw = committed_bytes(root, ref['relative_path'], members)
    require(hashlib.sha256(raw).hexdigest() == ref['sha256'], 'Observation capture hash differs')
    captured = loads(raw)
    value = {'schema_version': 1, 'kind': expected['kind'], 'job': identity(job),
             'run_hash': run_hash, 'raw_response': row['raw_response'],
             'request_wall_seconds': row['request_wall_seconds'], 'wire_bytes_available': False}
    require(canonical(captured) == canonical(value), 'Observation capture values/identity differ')
    return ref['relative_path']


def seal(root):
    require(not exists(root / 'freeze.json'), 'Do not reseal a frozen directory')
    files = {}
    for path in sorted(root.rglob('*')):
        require(not path.is_symlink(), 'Symlink in output tree')
        if path.is_file():
            files[path.relative_to(root).as_posix()] = sha(path)
    write(root / 'freeze.json', {'files': files})
    return sha(root / 'freeze.json')


def key(job):
    require(type(job) is dict and all(k in job for k in IDENTITY), 'Job identity required')
    require(all(type(job[k]) is str and SAFE_ID.fullmatch(job[k]) for k in ('case_id', 'config_id'))
            and type(job['repetition']) is int and 0 <= job['repetition'] < 3
            and type(job['seed']) is int and job['seed'] == 418 + job['repetition'], 'Job identity types')
    return tuple(job[k] for k in IDENTITY)


def identity(job):
    key(job)
    return {name: job[name] for name in IDENTITY}


def response_path(job):
    key(job)
    return f"responses/{job['config_id']}/{job['case_id']}-r{job['repetition']}.json"


def disjoint_output(output, roots):
    require(not any(p.is_symlink() for p in (output, *output.parents)), 'Symlink output ancestor')
    target = output.resolve()
    require(all(not target.is_relative_to(root.resolve()) and not root.resolve().is_relative_to(target)
                for root in roots), 'Output must not overlap immutable inputs/runtime')


class Runtime:
    """Authenticate all code before importing R1; reject live-checkout fallbacks."""
    def __init__(self, pin):
        self.root = Path(__file__).absolute().parents[2]
        require(self.root / ENTRY == Path(__file__).absolute(), 'Use the frozen runtime/code/scripts entry')
        self.pin = pin
        self.members = frozen(self.root, pin, (ENTRY, TEST, 'r1-freeze.json'))
        require(sha(self.root / 'r1-freeze.json') == R1_PIN, 'Wrong R1 runtime origin')
        r1 = read(self.root / 'r1-freeze.json')['files']
        old_code = {name: value for name, value in r1.items() if name.startswith('code/')}
        actual_code = {name: value for name, value in self.members.items() if name.startswith('code/')}
        require(set(actual_code) == set(old_code) | {ENTRY, TEST}
                and all(actual_code[name] == value for name, value in old_code.items()), 'R2 must preserve exact R1 code')
        physical = {p.relative_to(self.root).as_posix() for p in (self.root / 'code').rglob('*') if p.is_file()}
        require(physical == set(actual_code), 'Unexpected runtime code files')
        self.code = actual_code
        scripts = self.root / 'code/scripts'
        self.local_names = {p.stem for p in scripts.glob('*.py')}
        self.backend_package = self.root / 'code/backend/atenex_nova'
        self.check_modules()
        # R1 has no atenex_nova/__init__.py. A namespace directory alone loses
        # against an installed regular/editable root package, even under -I.
        # Bind only that namespace, without adding or executing any R1 source.
        if 'atenex_nova' not in sys.modules:
            package = ModuleType('atenex_nova')
            package.__package__ = 'atenex_nova'
            package.__path__ = [str(self.backend_package)]
            package.__file__ = None
            package.__spec__ = ModuleSpec('atenex_nova', loader=None, is_package=True)
            package.__spec__.submodule_search_locations = package.__path__
            package._r2_namespace_owner = _NAMESPACE_OWNER
            sys.modules['atenex_nova'] = package
        for name in ('scripts', 'backend'):
            sys.path.insert(0, str(self.root / 'code' / name))
        self.r1 = importlib.import_module('run_legal_rank_responses')
        self.preparer = importlib.import_module('prepare_legal_rank_responses')
        self.check_modules()

    def check_modules(self):
        for module_name, module in list(sys.modules.items()):
            if module_name not in self.local_names and not (module_name == 'atenex_nova' or module_name.startswith('atenex_nova.')):
                continue
            if module_name == 'atenex_nova':
                require(getattr(module, '_r2_namespace_owner', None) is _NAMESPACE_OWNER
                        and getattr(module, '__file__', None) is None
                        and list(getattr(module, '__path__', [])) == [str(self.backend_package)]
                        and getattr(getattr(module, '__spec__', None), 'origin', None) is None
                        and list(getattr(getattr(module, '__spec__', None), 'submodule_search_locations', []))
                        == [str(self.backend_package)], 'Foreign or altered backend namespace')
                continue
            source = getattr(module, '__file__', None)
            require(source and Path(source).absolute().is_relative_to(self.root / 'code'), 'Foreign runtime module origin: ' + module_name)
            relative = Path(source).absolute().relative_to(self.root).as_posix()
            require(self.members.get(relative) == sha(safe_member(self.root, relative)), 'Imported code is not frozen: ' + module_name)
            if hasattr(module, '__path__'):
                require(list(module.__path__) == [str(Path(source).absolute().parent)], 'Foreign package search path: ' + module_name)

    def check(self):
        require(sha(self.root / 'freeze.json') == self.pin, 'Runtime freeze changed')
        for name, expected in self.code.items():
            require(sha(safe_member(self.root, name)) == expected, 'Runtime code changed')
        self.check_modules()


def original_jobs(rt, root, pin):
    require(pin == ORIGINAL_PIN, 'Only the original R1 preparation is authorized')
    members = frozen(root, pin, ('manifest.json', 'jobs.json'))
    # Explicit R2 mechanism: use externally pinned, already published R1 bytes.
    # Never call R1 load_jobs/assemble, tokenize or revisit trained checkpoints.
    design, jobs = read(root / 'manifest.json'), read(root / 'jobs.json')
    require(digest(jobs) == design['jobs_digest'], 'R1 jobs/file binding')
    required = {'generator': rt.r1.GENERATOR, 'generator_digest': rt.r1.GENERATOR_DIGEST,
        'options': rt.r1.OPTIONS, 'think': False, 'format': 'json', 'instruction': rt.preparer.RESPONSE_INSTRUCTION,
        'split_pin': rt.preparer.SPLIT_PIN, 'expected_questions': 36, 'expected_jobs': 756,
        'reference_answers_read': False, 'held_out': False, 'generation_executed': False}
    require(all(canonical(design.get(k)) == canonical(v) for k, v in required.items()), 'Fixed R1 contract differs')
    code = rt.r1.capture_code(Path('.'), Path(rt.preparer.__file__), write=False)
    require(design['code'] == code and all(members.get('code/' + n) == h for n, h in code.items()),
            'Original preparation code closure/membership differs')
    require(len(jobs) == 756 and len({key(j) for j in jobs}) == 756
            and len({j['case_id'] for j in jobs}) == 36
            and all(j['role'] == 'tuning_validation' for j in jobs), 'Fixed 756 tuning-only plans')
    names = {rt.preparer.config_name(k) for k in rt.preparer.KEYS}
    cases = {job['case_id'] for job in jobs}
    require({(j['case_id'], j['config_id'], j['repetition']) for j in jobs}
            == {(qid, name, rep) for qid in cases for name in names for rep in range(3)}, 'Fixed endpoint/repetition factorial')
    checked = set()
    for job in jobs:
        require(rt.preparer.config_name(rt.preparer.config_key(job['rank_config'])) == job['config_id'], 'Training endpoint changed')
        require(type(job['prompt']) is str and digest(job['prompt']) == job['prompt_sha256']
                and type(job['expected_prompt_tokens']) is int and job['expected_prompt_tokens'] > 0
                and job['expected_prompt_tokens'] + 512 + rt.r1.OPTIONS['num_predict'] <= rt.r1.OPTIONS['num_ctx']
                and type(job['evidence_tokens']) is int and 0 <= job['evidence_tokens'] <= 3000
                and all(type(job[k]) is str and HEX.fullmatch(job[k]) for k in ('rank_pin', 'pack_pin', 'bundle_hash')),
                'Prompt hash/preflight/source identities changed')
        source = (job['bundle_path'], job['bundle_envelope_sha256'], job['bundle_hash'])
        if source not in checked:
            bundle = checked_bundle(job)
            require((bundle['snapshot_id'], bundle['generation_id']) == (design['snapshot_id'], design['generation_id']),
                    'Bundle source snapshot/generation changed')
            checked.add(source)
    rt.check()
    return design, jobs, members


def checked_bundle(job):
    path = Path(job['bundle_path'])
    require(not any(p.is_symlink() for p in (path, *path.parents)) and path.is_file() and path.stat().st_size <= 64_000_000
            and sha(path) == job['bundle_envelope_sha256'], 'Bundle source hash changed')
    envelope = read(path)
    require(type(envelope) is dict and envelope.get('bundle_hash') == job['bundle_hash']
            and type(envelope.get('bundle')) is dict and type(envelope['bundle'].get('passages')) is list,
            'Bundle envelope identity differs')
    return envelope['bundle']


def expected_r1_manifest(rt, original, original_pin, design):
    return {'status': 'Planned', 'preparation': str(original.resolve()), 'preparation_pin': original_pin,
        'preparation_manifest_sha256': sha(original / 'manifest.json'),
        'generator': rt.r1.GENERATOR, 'generator_digest': rt.r1.GENERATOR_DIGEST,
        'options': rt.r1.OPTIONS, 'think': False, 'format': 'json',
        'code': rt.r1.capture_code(Path('.'), Path(rt.r1.__file__), write=False),
        'expected_jobs': len(read(original / 'jobs.json')), 'jobs_digest': design['jobs_digest'],
        'held_out': False, 'legal_correctness': None, 'full_online_latency_measured': False}


def adjudicate(value, journal_raw, attempts, missing, parent_pin):
    fields = {'schema_version', 'review_type', 'adjudicator', 'parent_freeze_sha256', 'parent_journal_sha256',
              'attempt_ordinal', 'job', 'decision', 'reason', 'technical_complete', *NULL_FIELDS}
    require(type(value) is dict and set(value) == fields and type(value['schema_version']) is int
            and value['schema_version'] == 1, 'Adjudication exact schema')
    require(value['review_type'] == 'automated_technical_adjudication' and value['adjudicator'] == '/root'
            and value['parent_freeze_sha256'] == parent_pin
            and value['parent_journal_sha256'] == hashlib.sha256(journal_raw).hexdigest(), 'Adjudication provenance')
    require(type(value['attempt_ordinal']) is int and value['attempt_ordinal'] == 45
            and len(attempts) == 45 and key(value['job']) == missing
            and canonical(value['job']) == canonical(attempts[44]['job']), 'Adjudication ordinal/job')
    require(value['decision'] == 'retain_unknown_without_retry' and type(value['reason']) is str
            and value['reason'].strip() and value['technical_complete'] is False
            and all(value[field] is None for field in NULL_FIELDS), 'Unknown intent must not become observed/zero')


def partition(rt, jobs, parent_manifest, journal_raw, legacy, adjudication, parent_pin):
    run_hash = digest(parent_manifest)
    attempts = [loads(line) for line in journal_raw.splitlines()]
    require(len(attempts) == 45 and len(legacy) == 44, 'Expected 45 inherited intents and 44 observations')
    requested = []
    expected_jobs = {key(job): job for job in jobs}
    for attempt in attempts:
        require(type(attempt) is dict and set(attempt) == {'job', 'started_at', 'run_hash'}
                and type(attempt['started_at']) is str and attempt['started_at']
                and attempt['run_hash'] == run_hash, 'Parent journal identity')
        request_key = key(attempt['job'])
        require(set(attempt['job']) == set(IDENTITY) and request_key in expected_jobs
                and request_key not in requested, 'Parent journal duplicate/unknown identity')
        requested.append(request_key)
    require(requested == [key(job) for job in jobs[:45]], 'Parent intents must be original ordered prefix')
    observed = {}
    for job in jobs:
        name = response_path(job)
        if name in legacy:
            row = loads(legacy[name])
            require('origin' not in row and key(job) in requested, 'Legacy source has no unique parent request')
            validate_observation(rt, row, job, run_hash)
            observed[key(job)] = name
    require(len(observed) == 44 and set(observed) == set(requested[:44]), 'Legacy observation prefix differs')
    missing = requested[44]
    require(missing == ('PE-P01-A-037', 'LAYA-FT-s419-e8', 0, 418), 'Unexpected interrupted intent')
    adjudicate(adjudication, journal_raw, attempts, missing, parent_pin)
    plan = []
    for job in jobs:
        k = key(job)
        name = observed.get(k)
        plan.append({'job': identity(job), 'disposition': 'r1_observation' if name else
                     'unobserved_interruption' if k == missing else 'new_request',
                     'parent_relative_path': name,
                     'parent_file_sha256': hashlib.sha256(legacy[name]).hexdigest() if name else None})
    require(sum(p['disposition'] == 'new_request' for p in plan) == 711, 'Continuation pending count')
    return plan


def prepare(runtime_pin, parent, parent_pin, original, original_pin, adjudication, adjudication_pin, output):
    require(not exists(output), 'Fresh continuation preparation required')
    require(parent_pin == PARENT_PIN, 'Only the explicitly adjudicated parent incident is authorized')
    rt = Runtime(runtime_pin)
    disjoint_output(output, (parent, original, rt.root))
    design, jobs, original_members = original_jobs(rt, original, original_pin)
    parent_members = frozen(parent, parent_pin, ('manifest.json', 'attempts.jsonl'), name='interruption-freeze-v1.json')
    parent_manifest = read(parent / 'manifest.json')
    require(canonical(parent_manifest) == canonical(expected_r1_manifest(rt, original, original_pin, design)),
            'Parent manifest differs from fixed R1 protocol/code')
    require(all(parent_members.get('code/' + name) == value for name, value in parent_manifest['code'].items()),
            'Parent R1 code membership missing')
    names = {name for name in parent_members if name.startswith('responses/')}
    require({p.relative_to(parent).as_posix() for p in (parent / 'responses').glob('*/*.json')} == names,
            'Parent response membership differs')
    legacy = {name: safe_member(parent, name).read_bytes() for name in names}
    require(type(adjudication_pin) is str and HEX.fullmatch(adjudication_pin)
            and not adjudication.is_symlink() and sha(adjudication) == adjudication_pin, 'Adjudication external hash')
    adjudication_raw = adjudication.read_bytes()
    journal = (parent / 'attempts.jsonl').read_bytes()
    plan = partition(rt, jobs, parent_manifest, journal, legacy, loads(adjudication_raw), parent_pin)
    manifest = {'schema_version': 1, 'status': 'Planned', 'runtime_root': str(rt.root.resolve()), 'runtime_pin': runtime_pin,
        'original_preparation': str(original.resolve()), 'original_preparation_pin': original_pin,
        'original_manifest_sha256': original_members['manifest.json'], 'original_jobs_sha256': original_members['jobs.json'],
        'parent_root': str(parent.resolve()), 'parent_pin': parent_pin, 'parent_run_hash': digest(parent_manifest),
        'parent_manifest_sha256': parent_members['manifest.json'], 'parent_journal_sha256': parent_members['attempts.jsonl'],
        'adjudication_sha256': adjudication_pin, 'plan_digest': digest(plan), 'jobs_digest': digest(jobs),
        'planned_outcomes': 756, 'imported_observations': 44, 'inherited_logged_request_intents': 45,
        'unobserved_intent_slots': 1, 'new_request_plans': 711, 'held_out': False,
        'original_payload_changed': False, 'automatic_retry': False, 'legal_correctness': None}
    rt.check()
    require(sha(parent / 'interruption-freeze-v1.json') == parent_pin and sha(adjudication) == adjudication_pin,
            'Source changed while preparing')
    output.mkdir(parents=True, exist_ok=False)
    write(output / 'manifest.json', manifest)
    write(output / 'plan.json', plan)
    for name, raw in [('jobs.json', (original / 'jobs.json').read_bytes()),
                      ('original-manifest.json', (original / 'manifest.json').read_bytes()),
                      ('parent-manifest.json', (parent / 'manifest.json').read_bytes()),
                      ('parent-attempts.jsonl', journal),
                      ('parent-freeze.json', (parent / 'interruption-freeze-v1.json').read_bytes()),
                      ('adjudication.json', adjudication_raw)]:
        write_bytes(output / name, raw)
    for name, raw in legacy.items():
        write_bytes(output / 'legacy' / name, raw)
    return seal(output)


def load_preparation(root, pin):
    members = frozen(root, pin, ('manifest.json', 'jobs.json', 'original-manifest.json', 'plan.json',
                                'parent-manifest.json', 'parent-attempts.jsonl', 'parent-freeze.json', 'adjudication.json'))
    manifest = read(root / 'manifest.json')
    require(manifest.get('schema_version') == 1 and type(manifest['schema_version']) is int
            and manifest['parent_pin'] == PARENT_PIN and manifest['original_preparation_pin'] == ORIGINAL_PIN,
            'Continuation preparation incident/schema')
    rt = Runtime(manifest['runtime_pin'])
    require(Path(manifest['runtime_root']) == rt.root.resolve(), 'Another runtime location')
    original = Path(manifest['original_preparation'])
    design, jobs, original_members = original_jobs(rt, original, ORIGINAL_PIN)
    require(sha(root / 'jobs.json') == original_members['jobs.json'] == manifest['original_jobs_sha256']
            and sha(root / 'original-manifest.json') == original_members['manifest.json'] == manifest['original_manifest_sha256'],
            'Original jobs/manifest bytes changed')
    require(sha(root / 'parent-freeze.json') == PARENT_PIN, 'Copied parent freeze changed')
    parent_members = read(root / 'parent-freeze.json')['files']
    require(sha(root / 'parent-manifest.json') == parent_members['manifest.json'] == manifest['parent_manifest_sha256']
            and sha(root / 'parent-attempts.jsonl') == parent_members['attempts.jsonl'] == manifest['parent_journal_sha256']
            and sha(root / 'adjudication.json') == manifest['adjudication_sha256'], 'Source-copy hashes')
    parent_manifest = read(root / 'parent-manifest.json')
    require(canonical(parent_manifest) == canonical(expected_r1_manifest(rt, original, ORIGINAL_PIN, design)), 'Parent R1 identity')
    require(all(parent_members.get('code/' + name) == value for name, value in parent_manifest['code'].items()),
            'Copied parent lacks R1 code membership')
    legacy_names = {name for name in parent_members if name.startswith('responses/')}
    require({name[7:] for name in members if name.startswith('legacy/')} == legacy_names, 'Legacy frozen membership')
    legacy = {}
    for name in legacy_names:
        require(members['legacy/' + name] == parent_members[name], 'Legacy bytes differ from parent freeze')
        legacy[name] = (root / 'legacy' / name).read_bytes()
    adjudication = read(root / 'adjudication.json')
    plan = partition(rt, jobs, parent_manifest, (root / 'parent-attempts.jsonl').read_bytes(), legacy, adjudication, PARENT_PIN)
    require(canonical(read(root / 'plan.json')) == canonical(plan) and digest(plan) == manifest['plan_digest']
            and digest(jobs) == manifest['jobs_digest'] and manifest['parent_run_hash'] == digest(parent_manifest), 'Plan not rederived')
    constants = {'status': 'Planned', 'planned_outcomes': 756, 'imported_observations': 44,
                 'inherited_logged_request_intents': 45, 'unobserved_intent_slots': 1, 'new_request_plans': 711,
                 'held_out': False, 'original_payload_changed': False, 'automatic_retry': False, 'legal_correctness': None}
    require(all(canonical(manifest.get(k)) == canonical(v) for k, v in constants.items()), 'Plan constants changed')
    rt.check()
    return {'manifest': manifest, 'design': design, 'jobs': jobs, 'plan': plan, 'legacy': legacy,
            'adjudication': adjudication, 'members': members, 'runtime': rt, 'root': root, 'pin': pin}


def new_manifest(prepared):
    rt, source = prepared['runtime'], prepared['manifest']
    return {'schema_version': 2, 'status': 'Planned', 'producer': 'R2_explicit_continuation',
        'preparation': str(prepared['root'].resolve()), 'preparation_pin': prepared['pin'],
        'preparation_manifest_sha256': sha(prepared['root'] / 'manifest.json'),
        'runtime_root': str(rt.root.resolve()), 'runtime_pin': rt.pin, 'code': rt.code,
        'original_preparation': source['original_preparation'], 'original_preparation_pin': ORIGINAL_PIN,
        'parent_root': source['parent_root'], 'parent_pin': PARENT_PIN, 'parent_run_hash': source['parent_run_hash'],
        'adjudication_sha256': source['adjudication_sha256'], 'generator': rt.r1.GENERATOR,
        'generator_digest': rt.r1.GENERATOR_DIGEST, 'options': rt.r1.OPTIONS, 'think': False, 'format': 'json',
        'planned_outcomes': 756, 'jobs_digest': source['jobs_digest'], 'plan_digest': source['plan_digest'],
        'observation_retention': {'kind': 'parsed_service_json_not_wire_bytes',
            'before': 'model_parse_inspector_context_and_citation_metrics', 'fsync': True,
            'request_wall_seconds': 'request_helper_including_transport_and_response_decoding',
            'observation_retention_wall_seconds': 'initial_validation_and_capture_io',
            'wall_seconds': 'request_and_model_parse_excluding_measured_initial_retention_io',
            'legacy_wall_changed': False, 'pure_service_latency': False},
        'held_out': False, 'legal_correctness': None, 'full_online_latency_measured': False}


def inherited_row(job, item, prepared, run_hash):
    source = prepared['manifest']
    origin = {'kind': item['disposition'], 'parent_root': source['parent_root'], 'parent_freeze_sha256': PARENT_PIN,
              'parent_run_hash': source['parent_run_hash'], 'parent_relative_path': item['parent_relative_path'],
              'parent_file_sha256': item['parent_file_sha256']}
    if item['disposition'] == 'r1_observation':
        row = loads(prepared['legacy'][item['parent_relative_path']])
        return {**row, 'run_hash': run_hash, 'origin': origin}
    require(item['disposition'] == 'unobserved_interruption', 'Not an inherited slot')
    origin.update(parent_relative_path='attempts.jsonl', parent_file_sha256=source['parent_journal_sha256'],
                  attempt_ordinal=45, adjudication_sha256=source['adjudication_sha256'])
    return {**{k: job[k] for k in JOB_METADATA}, **{k: None for k in NULL_FIELDS},
        'run_hash': run_hash, 'generator_id': prepared['runtime'].r1.GENERATOR,
        'status': 'failed', 'error': 'interrupted_response_unobserved', 'complete_generation': False,
        'technical_complete': False, 'technical_problems': ['interrupted_response_unobserved'],
        'primary_success': None, 'finished_at': None, 'citation_metrics': None, 'origin': origin}


def new_origin(prepared):
    return {'kind': 'continuation_observation', 'continuation_preparation_sha256': prepared['pin'],
            'runtime_pin': prepared['runtime'].pin}


def inspect_row(row, job, prepared, run_hash, item):
    if item['disposition'] != 'new_request':
        expected = inherited_row(job, item, prepared, run_hash)
        require(canonical(row) == canonical(expected), 'Inherited transformation differs beyond run_hash/origin or marker')
        if item['disposition'] == 'unobserved_interruption':
            return None, [], ['interrupted_response_unobserved']
    else:
        require(row.get('origin') == new_origin(prepared), 'New observation origin differs')
    validate_observation(prepared['runtime'], row, job, run_hash)
    return prepared['runtime'].r1.inspect_generation_row(row)


def validate_observation(rt, row, job, run_hash):
    rt.r1.validate_saved(row, job, run_hash)
    require(type(row.get('wall_seconds')) in (int, float) and math.isfinite(row['wall_seconds'])
            and row['wall_seconds'] >= 0 and row.get('cache_state') in ('cold_load', 'resident')
            and type(row.get('finished_at')) is str and row['finished_at']
            and row.get('status') in ('ok', 'failed') and row.get('cost_usd') is None
            and row.get('legal_correctness') is None and row.get('primary_success') is None,
            'Observed duration/cache/status/cost differs')
    if row.get('origin', {}).get('kind') == 'continuation_observation':
        require(all(type(row.get(name)) in (int, float) and math.isfinite(row[name]) and row[name] >= 0
                    for name in ('request_wall_seconds', 'observation_retention_wall_seconds'))
                and row['request_wall_seconds'] <= row['wall_seconds'] + 1e-9,
                'Request/retention timing must be finite and distinct')
    bundle = checked_bundle(job)
    _, citations, _ = rt.r1.inspect_generation_row(row)
    require(canonical(row.get('citation_metrics')) == canonical(rt.r1.citation_metrics(citations, bundle['passages'])),
            'Citation metrics differ from pinned bundle')


def counts(prepared, rows, intents):
    marker_count = sum(row.get('origin', {}).get('kind') == 'unobserved_interruption' for row in rows)
    return {'planned_outcomes': 756, 'accounted_outcome_slots': len(rows),
        'observed_response_rows': sum(row.get('raw_response') is not None for row in rows),
        'imported_observed_response_rows': sum(row.get('origin', {}).get('kind') == 'r1_observation' for row in rows),
        'new_observed_response_rows': sum(row.get('origin', {}).get('kind') == 'continuation_observation'
                                         and row.get('raw_response') is not None for row in rows),
        'inherited_logged_request_intents': 45, 'new_logged_request_intents': len(intents),
        'logged_request_intents': 45 + len(intents), 'unobserved_intent_slots': marker_count,
        'request_delivery_or_inference_confirmed_by_journal': False,
        'interrupted_intent_cost_wall_tokens_cache': None, 'full_online_latency_measured': False}


def completion_for(prepared, replay, rows, intents):
    return {'status': 'Verified' if len(rows) == 756 else 'Planned',
            'run_hash': digest(new_manifest(prepared)), **counts(prepared, rows, intents),
            'response_hashes': {response_path(row): sha(replay / response_path(row)) for row in rows}}


def read_replay(prepared, replay, *, complete=False, members=None):
    for name in ('failure.json', 'rejected-freeze.json'):
        require(not exists(replay / name), 'Failed replay requires separate adjudication, never retry')
    manifest = new_manifest(prepared)
    require(canonical(committed_read(replay, 'manifest.json', members)) == canonical(manifest), 'Replay identity differs')
    run_hash = digest(manifest)
    expected_names, captures, rows, intents = set(), set(), [], []
    journal = replay / 'attempts.jsonl'
    if exists(journal):
        require(not journal.is_symlink(), 'Symlink journal')
        intents = [loads(line) for line in committed_bytes(replay, 'attempts.jsonl', members).splitlines()]
    pending = [job for job, item in zip(prepared['jobs'], prepared['plan']) if item['disposition'] == 'new_request']
    require(len(intents) <= len(pending), 'Too many new intents')
    for index, (entry, job) in enumerate(zip(intents, pending)):
        require(type(entry) is dict and set(entry) == {'job', 'started_at', 'run_hash', 'new_intent_ordinal'}
                and type(entry['started_at']) is str and entry['started_at'] and entry['run_hash'] == run_hash
                and type(entry['new_intent_ordinal']) is int and entry['new_intent_ordinal'] == index + 1
                and canonical(entry['job']) == canonical(identity(job)), 'New journal order/identity')
    intended = {key(entry['job']) for entry in intents}
    observed_new = set()
    for job, item in zip(prepared['jobs'], prepared['plan']):
        name = response_path(job)
        path = safe_member(replay, name)
        if item['disposition'] == 'r1_observation':
            legacy_name = 'legacy/' + name
            require(committed_bytes(replay, legacy_name, members) == prepared['legacy'][name], 'Replay legacy bytes changed')
        if path.is_file():
            row = committed_read(replay, name, members)
            if item['disposition'] == 'new_request':
                captures.add(validate_capture(replay, row, job, run_hash, members))
            inspect_row(row, job, prepared, run_hash, item)
            if item['disposition'] == 'new_request':
                require(key(job) in intended, 'New row lacks prior committed intent')
                observed_new.add(key(job))
            expected_names.add(name)
            rows.append(row)
        else:
            require(item['disposition'] == 'new_request', 'Inherited slot missing')
    actual = {p.relative_to(replay).as_posix() for p in (replay / 'responses').glob('*/*.json')}
    require(actual == expected_names, 'Unexpected replay response files')
    require(observed_new == intended, 'Unresolved new intent: separate adjudication required; no automatic retry')
    if complete:
        require(len(rows) == 756 and len(intents) == 711, 'Incomplete continuation')
    permitted = expected_names | captures | {'legacy/' + name for name in prepared['legacy']}
    permitted |= {'manifest.json', 'attempts.jsonl', 'freeze.json'}
    for path in replay.glob('completion-*.json'):
        require(re.fullmatch(r'completion-[0-9]{3}\.json', path.name), 'Unexpected completion filename')
        number = int(path.stem.split('-')[-1])
        require(number <= len(intents), 'Completion ahead of journal')
        prefix = {key(entry['job']) for entry in intents[:number]}
        historical = [row for row in rows if row['origin']['kind'] != 'continuation_observation' or key(row) in prefix]
        require(canonical(committed_read(replay, path.name, members)) == canonical(completion_for(prepared, replay, historical, intents[:number])),
                'Historical completion changed or detached from its observations')
        permitted.add(path.name)
    for path in replay.rglob('*'):
        require(not path.is_symlink(), 'Symlink in replay')
        if path.is_file():
            require(path.relative_to(replay).as_posix() in permitted, 'Unexpected replay artifact')
    return manifest, run_hash, rows, intents


def execute(preparation, pin, output, *, inspect_only=False, limit=0):
    require(type(limit) is int and limit >= 0, 'Nonnegative integer limit')
    prepared = load_preparation(preparation, pin)
    if inspect_only:
        return {'planned_outcomes': 756, 'imported_observations': 44, 'unobserved_intent_slots': 1,
                'new_request_plans': 711, 'generation_executed': False}
    rt, r1 = prepared['runtime'], prepared['runtime'].r1
    disjoint_output(output, (preparation, rt.root, Path(prepared['manifest']['original_preparation']),
                             Path(prepared['manifest']['parent_root'])))
    manifest = new_manifest(prepared)
    run_hash = digest(manifest)
    if exists(output):
        require(output.is_dir() and not output.is_symlink() and not exists(output / 'freeze.json'), 'Fresh or valid unfinished replay required')
        read_replay(prepared, output)
    else:
        # No partial output directory until all input validation and occupancy checks pass.
        require(not r1.request('/api/ps').get('models'), 'Another resident model exists; queue without eviction')
        output.mkdir(parents=True, exist_ok=False)
        write(output / 'manifest.json', manifest)
        for job, item in zip(prepared['jobs'], prepared['plan']):
            if item['disposition'] == 'new_request':
                continue
            if item['disposition'] == 'r1_observation':
                name = item['parent_relative_path']
                write_bytes(output / 'legacy' / name, prepared['legacy'][name])
            write(output / response_path(job), inherited_row(job, item, prepared, run_hash))
    require(not r1.request('/api/ps').get('models'), 'Another resident model exists; queue without eviction')
    executed, owns_model = 0, False
    try:
        with (output / 'attempts.jsonl').open('a') as journal:
            for job, item in zip(prepared['jobs'], prepared['plan']):
                path = output / response_path(job)
                if item['disposition'] != 'new_request' or path.is_file():
                    continue
                resident = r1.request('/api/ps').get('models', [])
                require(not resident or all(m.get('name', m.get('model')) == r1.GENERATOR for m in resident),
                        'Another model became resident')
                r1.assert_model(r1.GENERATOR, r1.GENERATOR_DIGEST)
                require(type(job['prompt']) is str and digest(job['prompt']) == job['prompt_sha256'], 'Prompt changed before request')
                checked_bundle(job)
                prior = [loads(line) for line in (output / 'attempts.jsonl').read_bytes().splitlines()]
                require(not any(key(entry['job']) == key(job) for entry in prior), 'New intent may never be retried')
                entry = {'job': identity(job), 'started_at': r1.now(), 'run_hash': run_hash,
                         'new_intent_ordinal': len(prior) + 1}
                journal.write(canonical(entry) + '\n')
                journal.flush()
                os.fsync(journal.fileno())
                raw, response, error = None, None, None
                fatal_model_json, forensic, capture = False, None, None
                request_wall_seconds, retention_wall_seconds = None, 0.0
                started = time.perf_counter()
                try:
                    owns_model = True
                    try:
                        raw = r1.request('/api/generate', {'model': r1.GENERATOR, 'prompt': job['prompt'],
                            'stream': False, 'think': False, 'format': 'json', 'keep_alive': '5m',
                            'options': {**r1.OPTIONS, 'seed': job['seed']}})
                    finally:
                        request_wall_seconds = time.perf_counter() - started
                    retention_started = time.perf_counter()
                    try:
                        try:
                            capture = capture_observation(output, raw, job, run_hash, request_wall_seconds)
                        except (ValueError, TypeError, UnicodeError, OverflowError, RecursionError) as exc:
                            forensic = capture_representation(output, raw, job, run_hash, exc)
                            raw = None
                            raise ValueError('Received Python value cannot be retained as finite JSON; see forensic representation') from exc
                    finally:
                        retention_wall_seconds = time.perf_counter() - retention_started
                    if not isinstance(raw, dict):
                        raise TypeError('Service response is not an object')
                    response = loads(raw.get('response', ''))
                    if (not isinstance(response, dict) or not isinstance(response.get('answer'), str)
                            or not isinstance(response.get('claims'), list)):
                        raise TypeError('Invalid structured response')
                except Exception as exc:  # noqa: BLE001 - keep the original error and raw observation
                    fatal_model_json = isinstance(exc, NonstandardJSON)
                    response, error = None, f'{type(exc).__name__}: {exc}'
                row = {k: job[k] for k in JOB_METADATA}
                row.update(status='ok' if error is None else 'failed', error=error, response=response,
                    raw_response=raw, complete_generation=bool(isinstance(raw, dict) and raw.get('done') is True
                    and raw.get('done_reason') == 'stop'), run_hash=run_hash, generator_id=r1.GENERATOR,
                    # Preserve the prior request+parse wall definition without
                    # adding the new retention I/O; record both components.
                    wall_seconds=time.perf_counter() - started - retention_wall_seconds,
                    request_wall_seconds=request_wall_seconds,
                    observation_retention_wall_seconds=retention_wall_seconds, finished_at=r1.now(),
                    cache_state='resident' if resident else 'cold_load', cost_usd=None,
                    legal_correctness=None, primary_success=None, origin=new_origin(prepared))
                if forensic:
                    row['forensic_observation'] = forensic
                if capture:
                    row['observation_capture'] = capture
                if fatal_model_json or forensic:
                    # Do not ask the permissive R1 parser to construct a partial
                    # body from rejected JSON. This slot stops, never completes.
                    citations = []
                    problems = ['runner_failure', 'nonstandard_model_json' if fatal_model_json
                                else 'non_json_service_observation']
                else:
                    try:
                        _, citations, problems = r1.inspect_generation_row(row)
                    except Exception as exc:
                        row.update(status='failed', response=None, error=f'{type(exc).__name__}: {exc}',
                                   technical_complete=False, technical_problems=['technical_inspection_failed'],
                                   citation_metrics=None)
                        write(path, row)
                        raise RuntimeError('Preserved observation whose technical inspection failed') from exc
                mismatch = r1.context_mismatch(raw, job['expected_prompt_tokens'], r1.OPTIONS)
                # Absence of a response/count is not an observed numeric discrepancy.
                count = raw.get('prompt_eval_count') if isinstance(raw, dict) else None
                if mismatch:
                    problems.append('prompt_token_preflight_mismatch' if type(count) is int and count > 0
                                    else 'prompt_context_unobservable')
                try:
                    bundle = checked_bundle(job)
                except ValueError:
                    row.update(technical_complete=False, technical_problems=problems + ['bundle_changed_during_request'],
                               citation_metrics=None)
                    write(path, row)
                    raise
                row.update(technical_complete=not problems, technical_problems=problems,
                           citation_metrics=r1.citation_metrics(citations, bundle['passages']))
                write(path, row)
                executed += 1
                if fatal_model_json or forensic:
                    raise RuntimeError('Preserved nonstandard JSON observation; separate adjudication required')
                if mismatch:
                    raise RuntimeError('Preserved context discrepancy or unavailable context; separate adjudication required')
                validate_observation(rt, row, job, run_hash)
                if limit and executed >= limit:
                    break
    except BaseException as exc:
        write(output / 'failure.json', {'error_type': type(exc).__name__, 'message': str(exc),
            'run_hash': run_hash, 'automatic_retry': False, 'actual_interrupted_request_cost': None})
        raise
    finally:
        if owns_model:
            try:
                resident = r1.request('/api/ps').get('models', [])
                if resident and all(m.get('name', m.get('model')) == r1.GENERATOR for m in resident):
                    r1.request('/api/generate', {'model': r1.GENERATOR, 'keep_alive': 0})
            except BaseException as exc:
                diagnostic = {'error_type': type(exc).__name__, 'message': str(exc), 'run_hash': run_hash,
                              'phase': 'cleanup', 'automatic_retry': False, 'residency_after_failure': None}
                write(output / 'cleanup-failure.json', diagnostic)
                if not exists(output / 'failure.json'):
                    write(output / 'failure.json', diagnostic)
                raise
    _, _, rows, intents = read_replay(prepared, output)
    rt.check()
    receipt = completion_for(prepared, output, rows, intents)
    receipt_path = output / f'completion-{len(intents):03d}.json'
    if exists(receipt_path):
        require(canonical(read(receipt_path)) == canonical(receipt), 'Existing completion differs')
    else:
        write(receipt_path, receipt)
    if len(rows) == 756:
        seal(output)
    return receipt


class _ValidatedRows:
    """In-process receipt; untrusted JSON cannot construct a validated marker."""
    def __init__(self, rows, jobs):
        self.rows = MappingProxyType({key(job): (digest(row), digest(job)) for job, row in zip(jobs, rows)})


def load_complete_local(preparation, pin, replay, replay_pin):
    members = frozen(replay, replay_pin, ('manifest.json', 'attempts.jsonl', 'completion-711.json'))
    exact_tree(replay, members)
    prepared = load_preparation(preparation, pin)
    required = {response_path(job) for job in prepared['jobs']}
    required |= {'legacy/' + item['parent_relative_path'] for item in prepared['plan'] if item['disposition'] == 'r1_observation'}
    require(required <= members.keys(), 'Completed replay lacks required outcome/legacy members')
    manifest, run_hash, rows, intents = read_replay(prepared, replay, complete=True, members=members)
    receipt = committed_read(replay, 'completion-711.json', members)
    expected = {'status': 'Verified', 'run_hash': run_hash, **counts(prepared, rows, intents),
                'response_hashes': {response_path(job): members[response_path(job)] for job in prepared['jobs']}}
    require(canonical(receipt) == canonical(expected), 'Completion counters/outcomes differ')
    prepared['runtime'].check()
    require(frozen(replay, replay_pin, ('manifest.json', 'attempts.jsonl', 'completion-711.json')) == members,
            'Completed replay changed during validation')
    exact_tree(replay, members)
    return {'design': prepared['design'], 'jobs': prepared['jobs'], 'manifest': manifest,
            'run_hash': run_hash, 'rows': rows, 'members': members, 'counts': counts(prepared, rows, intents),
            '_validated_rows': _ValidatedRows(rows, prepared['jobs']), '_runtime': prepared['runtime']}


def inspect_technical(row, job, context):
    proof = context.get('_validated_rows')
    require(isinstance(proof, _ValidatedRows) and proof.rows.get(key(job)) == (digest(row), digest(job)),
            'Technical inspector requires the unchanged validated local context')
    if row['origin']['kind'] == 'unobserved_interruption':
        return None, [], ['interrupted_response_unobserved']
    validate_observation(context['_runtime'], row, job, context['run_hash'])
    return context['_runtime'].r1.inspect_generation_row(row)


def export_local(context):
    keys = ('design', 'jobs', 'manifest', 'run_hash', 'rows', 'members', 'counts')
    result = {name: context[name] for name in keys}
    result['continuation_technical_receipts'] = [
        {'key': [job['case_id'], job['config_id'], job['repetition']], 'row_digest': digest(row),
         'job_digest': digest(job), 'inspection': list(inspect_technical(row, job, context))}
        for job, row in zip(context['jobs'], context['rows'])]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    prep = commands.add_parser('prepare')
    for name in ('parent', 'original', 'adjudication', 'output'):
        prep.add_argument('--' + name, type=Path, required=True)
    for name in ('runtime-pin', 'parent-pin', 'original-pin', 'adjudication-pin'):
        prep.add_argument('--' + name, required=True)
    run = commands.add_parser('run')
    run.add_argument('--preparation', type=Path, required=True)
    run.add_argument('--pin', required=True)
    run.add_argument('--output', type=Path, required=True)
    run.add_argument('--inspect-only', action='store_true')
    run.add_argument('--limit', type=int, default=0)
    for command in ('inspect', 'export-local'):
        inspect = commands.add_parser(command)
        for name in ('preparation', 'replay'):
            inspect.add_argument('--' + name, type=Path, required=True)
        for name in ('pin', 'replay-pin'):
            inspect.add_argument('--' + name, required=True)
    args = parser.parse_args()
    if args.command == 'prepare':
        print(prepare(args.runtime_pin, args.parent, args.parent_pin, args.original, args.original_pin,
                      args.adjudication, args.adjudication_pin, args.output))
    elif args.command == 'run':
        print(canonical(execute(args.preparation, args.pin, args.output, inspect_only=args.inspect_only, limit=args.limit)))
    else:
        context = load_complete_local(args.preparation, args.pin, args.replay, args.replay_pin)
        print(canonical(export_local(context) if args.command == 'export-local' else context['counts']))


if __name__ == '__main__':
    main()
