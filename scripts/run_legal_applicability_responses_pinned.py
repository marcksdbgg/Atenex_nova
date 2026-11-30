"""A4: pinned A540 replay without assembly, tokenizer or checkpoint reads.

Only execute the authenticated overlay of the immutable A3 runtime. Real model
requests are reserved to an explicitly invoked run after independent audit.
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

BASE_PIN = '1ecad90bf948367921b9fe2cd01f034898cc2a8d4231f8ee2e5b868f35ebee7d'
PREPARATION_PIN = '96987c0f6f3a1656a95e9674605ce9cb08ff1c1b8503da4853ee649b45249736'
PACK_PIN = 'e9aef4052cbefe3a7b95631bcdae0c1e2bc5e4d770b85840712a086085bea84c'
ENTRY = 'code/scripts/run_legal_applicability_responses_pinned.py'
TEST = 'code/scripts/tests/test_run_legal_applicability_responses_pinned.py'
IDENTITY = ('case_id', 'config_id', 'repetition', 'seed')
JOB_METADATA = ('case_id', 'config_id', 'role', 'selector_config', 'selector_pin',
                'pack_pin', 'repetition', 'seed', 'bundle_hash', 'prompt_sha256', 'expected_prompt_tokens')
HEX = re.compile(r'[0-9a-f]{64}')
SAFE_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]*')
RESIDENCY_CAP = 7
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
    """Authenticate the A3 overlay before importing any local/backend module."""

    def __init__(self, pin):
        self.root = Path(__file__).absolute().parents[2]
        require(self.root / ENTRY == Path(__file__).absolute(), 'Use authenticated runtime/code/scripts entry')
        require(sys.dont_write_bytecode, 'Use -B to preserve frozen code trees')
        self.pin = pin
        self.members = frozen(self.root, pin, (ENTRY, TEST, 'base-freeze.json', 'origin.json'))
        exact_tree(self.root, self.members)
        require(sha(self.root / 'base-freeze.json') == BASE_PIN, 'Wrong A3 base runtime')
        old = read(self.root / 'base-freeze.json')['files']
        base_code = {n: h for n, h in old.items() if n.startswith('code/')}
        self.code = {n: h for n, h in self.members.items() if n.startswith('code/')}
        require(set(self.code) == set(base_code) | {ENTRY, TEST}
                and all(self.code[n] == h for n, h in base_code.items()), 'A3 code must remain exact')
        self.local_names = {p.stem for p in (self.root / 'code/scripts').glob('*.py')}
        self.backend_package = self.root / 'code/backend/atenex_nova'
        # The frozen A3 root init is empty. Bind its namespace explicitly so an
        # editable installation cannot win import resolution, including under -I.
        require((self.backend_package / '__init__.py').read_bytes() == b'', 'Unexpected nonempty base root init')
        self.check_modules()
        if 'atenex_nova' not in sys.modules:
            package = ModuleType('atenex_nova')
            package.__package__ = 'atenex_nova'
            package.__path__ = [str(self.backend_package)]
            package.__file__ = None
            package.__spec__ = ModuleSpec('atenex_nova', loader=None, is_package=True)
            package.__spec__.submodule_search_locations = package.__path__
            package._a4_namespace_owner = _NAMESPACE_OWNER
            sys.modules['atenex_nova'] = package
        for name in ('scripts', 'backend'):
            sys.path.insert(0, str(self.root / 'code' / name))
        self.base = importlib.import_module('run_legal_applicability_responses')
        self.preparer = importlib.import_module('prepare_legal_applicability_responses')
        self.check()

    def check_modules(self):
        for name, module in list(sys.modules.items()):
            if name not in self.local_names and not (name == 'atenex_nova' or name.startswith('atenex_nova.')):
                continue
            if name == 'atenex_nova':
                require(getattr(module, '_a4_namespace_owner', None) is _NAMESPACE_OWNER
                        and getattr(module, '__file__', None) is None
                        and list(getattr(module, '__path__', [])) == [str(self.backend_package)]
                        and getattr(getattr(module, '__spec__', None), 'origin', None) is None
                        and list(getattr(getattr(module, '__spec__', None), 'submodule_search_locations', []))
                        == [str(self.backend_package)], 'Foreign or altered backend namespace')
                continue
            source = getattr(module, '__file__', None)
            require(source and Path(source).absolute().is_relative_to(self.root / 'code'), 'Foreign runtime module: ' + name)
            relative = Path(source).absolute().relative_to(self.root).as_posix()
            require(self.members.get(relative) == sha(safe_member(self.root, relative)), 'Imported module not frozen: ' + name)
            if hasattr(module, '__path__'):
                require(list(module.__path__) == [str(Path(source).absolute().parent)], 'Foreign package search path: ' + name)

    def check(self):
        require(frozen(self.root, self.pin, (ENTRY, TEST, 'base-freeze.json', 'origin.json')) == self.members,
                'Runtime changed')
        exact_tree(self.root, self.members)
        self.check_modules()


def bundle_name(job):
    key(job)
    return f"bundles/{job['config_id']}/{job['case_id']}.json"


def checked_bundle(prepared, job):
    """Read the same hashed envelope bytes; never call packing or tokenizers."""
    require(prepared['job_digests'].get(key(job)) == digest(job), 'In-memory job changed')
    root, members = prepared['pack_root'], prepared['pack_members']
    name = bundle_name(job)
    require(job['bundle_path'] == str((root / name).resolve())
            and members.get(name) == job['bundle_envelope_sha256'], 'Bundle path or membership differs')
    raw = committed_bytes(root, name, members)
    envelope = loads(raw)
    design = prepared['design']
    require(envelope['query']['id'] == job['case_id'] and envelope['role'] == 'tuning_validation'
            and envelope['condition'] == job['config_id'], 'Bundle query/role/condition differs')
    condition = design['conditions'][job['config_id']]
    require((envelope['arm'], envelope['mode']) == tuple(condition), 'Bundle selector mode differs')
    bundle = envelope['bundle']
    require(digest(bundle) == envelope['bundle_hash'] == job['bundle_hash']
            and bundle['query_id'] == job['case_id']
            and (bundle['snapshot_id'], bundle['generation_id']) == (design['snapshot_id'], design['generation_id']),
            'Bundle content/source identity differs')
    require(type(bundle['passages']) is list
            and len({p['id'] for p in bundle['passages']}) == len(bundle['passages'])
            and all(p['snapshot_id'] == bundle['snapshot_id'] and p['generation_id'] == bundle['generation_id']
                    for p in bundle['passages']), 'Bundle passage generation differs')
    prompt = design['instruction'] + '\n\nPREGUNTA:\n' + envelope['query']['question']
    prompt += '\n\nCONTEXTO DOCUMENTAL Y PASAJES:\n' + envelope['context_rendered']
    require(job['prompt'] == prompt and digest(prompt) == job['prompt_sha256'], 'Prompt differs from original source template')
    require(type(envelope['context_tokens']) is int and envelope['context_tokens'] == job['context_tokens']
            and type(bundle['used_tokens']) is int and bundle['used_tokens'] == job['evidence_tokens'],
            'Published token preflight differs from source metadata')
    return bundle


def load_preparation(root, pin, *, runtime_pin):
    """Published A540 bytes are authority; no A3 load_jobs/assemble is invoked."""
    require(pin == PREPARATION_PIN, 'Only the published A540 preparation is authorized')
    rt = Runtime(runtime_pin)
    members = frozen(root, pin, ('manifest.json', 'jobs.json'))
    exact_tree(root, members)
    design = committed_read(root, 'manifest.json', members)
    jobs = committed_read(root, 'jobs.json', members)
    required = rt.preparer.fixed_protocol()
    require(all(canonical(design.get(k)) == canonical(v) for k, v in required.items()), 'Fixed A3 protocol differs')
    code = design['code']
    require(type(code) is dict and code and all(members.get('code/' + n) == h
            and rt.members.get('code/' + n) == h for n, h in code.items()), 'Preparation code membership differs')
    require(design['pack_pin'] == PACK_PIN, 'Only original source packs authorized')
    pack_root = Path(design['pack_root'])
    pack_members = frozen(pack_root, design['pack_pin'], ('manifest.json',))
    exact_tree(pack_root, pack_members)
    pack_manifest = committed_read(pack_root, 'manifest.json', pack_members)
    require(pack_manifest['reference_read'] is False and pack_manifest['generation_executed'] is False,
            'Source pack scope differs')
    require(type(jobs) is list and len(jobs) == 540 and digest(jobs) == design['jobs_digest'], 'Published jobs digest/count differs')
    names = set(design['conditions'])
    cases = {j['case_id'] for j in jobs}
    keys = [key(j) for j in jobs]
    require(len(cases) == 36 and len(set(keys)) == 540
            and {(j['case_id'], j['config_id'], j['repetition']) for j in jobs}
            == {(qid, name, rep) for qid in cases for name in names for rep in range(3)}, 'A540 factorial differs')
    result = {'root': root, 'pin': pin, 'runtime': rt, 'design': design, 'jobs': jobs, 'members': members,
              'pack_root': pack_root, 'pack_members': pack_members, 'pack_manifest': pack_manifest,
              'job_digests': MappingProxyType({key(j): digest(j) for j in jobs})}
    checked = set()
    for job in jobs:
        require(job['role'] == 'tuning_validation' and job['config_id'] in names, 'No train/teacher jobs allowed')
        arm, mode = design['conditions'][job['config_id']]
        expected = {'arm': arm, 'mode': mode, 'primary': mode == 'warning_only'}
        require(canonical(job['selector_config']) == canonical(expected)
                and job['selector_pin'] == pack_manifest['selector_pin'] and job['pack_pin'] == design['pack_pin'],
                'Job selector/configuration/source differs')
        require(type(job['prompt']) is str and digest(job['prompt']) == job['prompt_sha256']
                and type(job['expected_prompt_tokens']) is int and job['expected_prompt_tokens'] > 0
                and job['expected_prompt_tokens'] + 512 + rt.base.OPTIONS['num_predict'] <= rt.base.OPTIONS['num_ctx']
                and all(type(job[n]) is int and 0 <= job[n] <= 3000 for n in ('context_tokens', 'evidence_tokens'))
                and all(type(job[n]) is str and HEX.fullmatch(job[n])
                        for n in ('selector_pin', 'pack_pin', 'bundle_hash', 'bundle_envelope_sha256', 'prompt_sha256')),
                'Job prompt/preflight/hash types differ')
        name = bundle_name(job)
        # Compare each repeated job prompt as well; do not assume seeds share it.
        bundle = checked_bundle(result, job)
        checked.add(name)
        require(type(bundle['token_budget']) is int and bundle['token_budget'] >= bundle['used_tokens'],
                'Source bundle exceeds declared budget')
    require(len(checked) == 180 and sum(j['selector_config']['primary'] for j in jobs) == 324,
            'Unique sources or primary count differs')
    revalidate_sources(result)
    return result


def revalidate_sources(prepared):
    require(frozen(prepared['root'], prepared['pin'], ('manifest.json', 'jobs.json')) == prepared['members'],
            'Preparation changed during validation')
    exact_tree(prepared['root'], prepared['members'])
    require(frozen(prepared['pack_root'], PACK_PIN, ('manifest.json',)) == prepared['pack_members'],
            'Source packs changed during validation')
    exact_tree(prepared['pack_root'], prepared['pack_members'])
    prepared['runtime'].check()


def new_manifest(prepared):
    rt = prepared['runtime']
    return {'schema_version': 1, 'status': 'Planned', 'producer': 'A4_pinned_preparation',
        'preparation': str(prepared['root'].resolve()), 'preparation_pin': prepared['pin'],
        'preparation_manifest_sha256': prepared['members']['manifest.json'],
        'jobs_digest': prepared['design']['jobs_digest'], 'runtime_root': str(rt.root.resolve()),
        'runtime_pin': rt.pin, 'base_runtime_pin': BASE_PIN, 'code': rt.code,
        'generator': rt.base.GENERATOR, 'generator_digest': rt.base.GENERATOR_DIGEST,
        'options': rt.base.OPTIONS, 'think': False, 'format': 'json', 'planned_outcomes': 540,
        'validation_mechanism': 'published externally pinned jobs/preflight and source bundles; no assemble/tokenizer',
        'retention': {'kind': 'parsed_service_json_not_wire_bytes', 'before_derived_processing': True, 'fsync': True,
            'request_wall_seconds': 'request helper interval including transport/decoding',
            'observation_retention_wall_seconds': 'measured initial validation and capture/fsync interval',
            'wall_seconds': 'request+parse minus measured initial retention interval'},
        'journal_proves_delivery': False, 'held_out': False, 'legal_correctness': None,
        'residency_policy': {'max_new_generation_requests_per_residency': RESIDENCY_CAP,
            'counter': 'new fsynced request intents, not technical successes; any unobserved outcome stops',
            'policy_sha256': 'c18adcaaa0bc21901054b00d6d838bea54a36669410f3a89aac67ef7a189655a',
            'release_only_owned_model': True, 'absence_required_before_next_block': True,
            'release_wall_outside_generation_wall': True, 'ram_limit_guaranteed': False},
        'full_online_latency_measured': False}


def origin(prepared):
    return {'kind': 'a4_observation', 'preparation_sha256': prepared['pin'], 'runtime_pin': prepared['runtime'].pin}


def parse_model(raw):
    """Derive only the original basic structure; strict nonstandard JSON aborts."""
    try:
        if type(raw) is not dict:
            raise TypeError('Service response is not an object')
        body = loads(raw.get('response', ''))
        if type(body) is not dict or type(body.get('answer')) is not str or type(body.get('claims')) is not list:
            raise TypeError('Invalid structured response')
        return body, None
    except NonstandardJSON:
        raise
    except (ValueError, TypeError, RecursionError) as exc:
        return None, f'{type(exc).__name__}: {exc}'


def validate_observation(prepared, row, job, run_hash):
    require(row.get('origin') == origin(prepared), 'Observation origin differs')
    require(type(row.get('raw_response')) is dict, 'No authenticated service object; never a marker exception')
    body, error = parse_model(row['raw_response'])
    require(canonical(row.get('response')) == canonical(body) and row.get('error') == error
            and row.get('status') == ('ok' if error is None else 'failed'), 'Derived response/status differs')
    base = prepared['runtime'].base
    base.validate_saved(row, job, run_hash)
    require(all(type(row.get(n)) in (int, float) and math.isfinite(row[n]) and row[n] >= 0
                for n in ('wall_seconds', 'request_wall_seconds', 'observation_retention_wall_seconds'))
            and row['request_wall_seconds'] <= row['wall_seconds'] + 1e-9
            and row.get('cache_state') in ('cold_load', 'resident')
            and type(row.get('finished_at')) is str and row['finished_at']
            and row.get('cost_usd') is None and row.get('legal_correctness') is None
            and row.get('primary_success') is None, 'Observation timing/cache/unknown fields differ')
    bundle = checked_bundle(prepared, job)
    _, citations, _ = base.inspect_generation_row(row)
    require(canonical(row.get('citation_metrics')) == canonical(base.citation_metrics(citations, bundle['passages'])),
            'Citation metrics differ from source bundle')
    return base.inspect_generation_row(row)


def counts(rows, intents):
    json_objects = sum(type(r.get('raw_response')) is dict and bool(r.get('observation_capture')) for r in rows)
    nonobjects = sum(type(r.get('raw_response')) is not dict and bool(r.get('observation_capture')) for r in rows)
    forensic = sum(bool(r.get('forensic_observation')) for r in rows)
    return {'planned_outcomes': 540, 'outcome_slots_accounted': len(rows),
        'logged_request_intents': len(intents), 'raw_service_responses_observed': json_objects,
        'captured_nonobject_json_values': nonobjects, 'forensic_python_representations_retained': forensic,
        'unobserved_intent_slots': len(intents) - json_objects - nonobjects - forensic,
        'technical_complete_rows': sum(r.get('technical_complete') is True for r in rows),
        'primary_slots_accounted': sum(r['selector_config']['primary'] is True for r in rows),
        'descriptive_slots_accounted': sum(r['selector_config']['primary'] is False for r in rows),
        'journal_confirms_request_delivery_or_inference': False, 'full_online_latency_measured': False}


def model_names(base, response):
    require(type(response) is dict and type(response.get('models')) is list,
            'Model residency response is not observable')
    models = response['models']
    require(len(models) <= 1 and all(type(m) is dict and m.get('name', m.get('model')) == base.GENERATOR
                and ('digest' not in m or m['digest'] == base.GENERATOR_DIGEST) for m in models),
            'Another or changed model became resident; no eviction')
    return [m.get('name', m.get('model')) for m in models]


def release_owned_model(prepared, output, run_hash, first, last, observed, reason):
    """Measure release separately; never evict another resident model."""
    base = prepared['runtime'].base
    started, started_at = time.perf_counter(), base.now()
    before = model_names(base, base.request('/api/ps'))
    if before:
        base.assert_model(base.GENERATOR, base.GENERATOR_DIGEST)
        base.request('/api/generate', {'model': base.GENERATOR, 'keep_alive': 0})
    after = model_names(base, base.request('/api/ps'))
    require(not after, 'Owned model did not unload; stop before the next block')
    value = {'schema_version': 1, 'kind': 'owned_model_release', 'run_hash': run_hash,
        'generator': base.GENERATOR, 'generator_digest': base.GENERATOR_DIGEST,
        'first_intent_ordinal': first, 'last_intent_ordinal': last,
        'logged_request_intents': last - first + 1,
        'observed_service_responses': observed, 'reason': reason,
        'model_names_before': before, 'model_names_after': after,
        'unload_requested': bool(before), 'absence_confirmed': True,
        'started_at': started_at, 'finished_at': base.now(),
        'wall_seconds': time.perf_counter() - started,
        'includes_event_file_io': False, 'ram_limit_guaranteed': False}
    write(output / f'residency/release-{last:03d}.json', value)


def read_residency(prepared, replay, rows, intents, members=None, *, historical_prefix=False):
    events, previous, wall = [], 0, 0.0
    base = prepared['runtime'].base
    for path in sorted((replay / 'residency').glob('*.json')):
        require(re.fullmatch(r'release-[0-9]{3}\.json', path.name), 'Unexpected residency filename')
        event = committed_read(replay, path.relative_to(replay).as_posix(), members)
        last = event.get('last_intent_ordinal')
        require(type(last) is int and path.name == f'release-{last:03d}.json', 'Residency ordinal type/path differs')
        if last > len(intents):
            require(historical_prefix, 'Residency event ahead of request intents')
            continue  # Historical prefix receipts exclude later release events.
        span = last - previous
        expected_keys = {'schema_version', 'kind', 'run_hash', 'generator', 'generator_digest',
            'first_intent_ordinal', 'last_intent_ordinal', 'observed_service_responses', 'reason',
            'logged_request_intents',
            'model_names_before', 'model_names_after', 'unload_requested', 'absence_confirmed',
            'started_at', 'finished_at', 'wall_seconds', 'includes_event_file_io', 'ram_limit_guaranteed'}
        require(set(event) == expected_keys and type(event['schema_version']) is int and event['schema_version'] == 1
                and event['kind'] == 'owned_model_release' and event['run_hash'] == digest(new_manifest(prepared))
                and event['generator'] == base.GENERATOR and event['generator_digest'] == base.GENERATOR_DIGEST,
                'Residency identity differs')
        require(1 <= span <= RESIDENCY_CAP and type(event['first_intent_ordinal']) is int
                and event['first_intent_ordinal'] == previous + 1
                and type(event['logged_request_intents']) is int and event['logged_request_intents'] == span
                and type(event['observed_service_responses']) is int and event['observed_service_responses'] == span
                and event['reason'] in ('request_intent_cap', 'partial_stop', 'complete')
                and (event['reason'] == 'request_intent_cap') == (span == RESIDENCY_CAP)
                and (event['reason'] != 'complete' or last == 540), 'Residency block/count/reason differs')
        require(event['model_names_before'] in ([], [base.GENERATOR])
                and event['model_names_after'] == [] and event['absence_confirmed'] is True
                and type(event['unload_requested']) is bool
                and event['unload_requested'] == bool(event['model_names_before'])
                and event['includes_event_file_io'] is False and event['ram_limit_guaranteed'] is False
                and all(type(event[n]) is str and event[n] for n in ('started_at', 'finished_at'))
                and type(event['wall_seconds']) in (int, float) and math.isfinite(event['wall_seconds'])
                and event['wall_seconds'] >= 0 and rows[previous]['cache_state'] == 'cold_load',
                'Residency timing/absence/cold boundary differs')
        wall += event['wall_seconds']
        events.append(event)
        previous = last
    require(previous == len(intents), 'Unclosed residency block; no automatic continuation')
    return {'owned_model_release_events': len(events),
            'owned_model_unload_requests': sum(e['unload_requested'] for e in events),
            'model_release_wall_seconds': wall}


def completion(prepared, replay, rows, intents):
    return {'status': 'Verified' if len(rows) == 540 else 'Planned',
        'run_hash': digest(new_manifest(prepared)), **counts(rows, intents),
        **read_residency(prepared, replay, rows, intents, historical_prefix=True),
        'response_hashes': {response_path(r): sha(replay / response_path(r)) for r in rows}}


def read_replay(prepared, replay, *, complete=False, members=None):
    for name in ('failure.json', 'rejected-freeze.json', 'cleanup-failure.json'):
        require(not exists(replay / name), 'Failed replay requires separate adjudication, never automatic retry')
    manifest = new_manifest(prepared)
    require(canonical(committed_read(replay, 'manifest.json', members)) == canonical(manifest), 'Replay manifest differs')
    run_hash = digest(manifest)
    intents = []
    if exists(replay / 'attempts.jsonl'):
        intents = [loads(line) for line in committed_bytes(replay, 'attempts.jsonl', members).splitlines()]
    jobs = prepared['jobs']
    require(len(intents) <= len(jobs), 'Too many request intents')
    for entry, job in zip(intents, jobs):
        require(type(entry) is dict and set(entry) == {'job', 'started_at', 'run_hash'}
                and entry['run_hash'] == run_hash and type(entry['started_at']) is str and entry['started_at']
                and canonical(entry['job']) == canonical(identity(job)), 'Journal identity/order differs')
    intended = {key(e['job']) for e in intents}
    rows, names, captures = [], set(), set()
    for job in jobs:
        name = response_path(job)
        path = safe_member(replay, name)
        if not path.is_file():
            continue
        row = committed_read(replay, name, members)
        require(key(job) in intended, 'Observation lacks a prior unique intent')
        captures.add(validate_capture(replay, row, job, run_hash, members))
        validate_observation(prepared, row, job, run_hash)
        names.add(name)
        rows.append(row)
    require({key(r) for r in rows} == intended,
            'Unresolved request intent: preserve and adjudicate; no automatic retry')
    read_residency(prepared, replay, rows, intents, members)
    permitted = names | captures | {'manifest.json', 'attempts.jsonl', 'freeze.json'}
    permitted.update(p.relative_to(replay).as_posix() for p in (replay / 'residency').glob('*.json'))
    for path in replay.glob('completion-*.json'):
        require(re.fullmatch(r'completion-[0-9]{3}\.json', path.name), 'Unexpected completion filename')
        size = int(path.stem.split('-')[-1])
        require(size <= len(intents), 'Completion ahead of intents')
        require(canonical(committed_read(replay, path.name, members))
                == canonical(completion(prepared, replay, rows[:size], intents[:size])), 'Historical completion differs')
        permitted.add(path.name)
    for path in replay.rglob('*'):
        require(not path.is_symlink() and (path.is_dir() or path.is_file()), 'Nonregular replay artifact')
        if path.is_file():
            require(path.relative_to(replay).as_posix() in permitted, 'Unexpected replay artifact')
    if complete:
        require(len(rows) == len(intents) == 540 and counts(rows, intents)['raw_service_responses_observed'] == 540,
                'Incomplete A540 observations; no marker exceptions')
    return manifest, run_hash, rows, intents


def failure_counts(prepared, output):
    """Diagnostic only; a failed run never receives a complete validation seal."""
    rows = []
    for job in prepared['jobs']:
        path = safe_member(output, response_path(job))
        if path.is_file():
            rows.append(read(path))
    journal = output / 'attempts.jsonl'
    intents = [loads(line) for line in journal.read_bytes().splitlines()] if journal.is_file() else []
    result = counts(rows, intents)
    run_hash = digest(new_manifest(prepared))
    intended = {key(e['job']) for e in intents}
    captured, represented = {}, set()
    for path in (output / 'observations').glob('*.json'):
        value = read(safe_member(output, path.relative_to(output).as_posix()))
        job_key = key(value['job'])
        require(job_key in intended and job_key not in captured and value['run_hash'] == run_hash
                and value['kind'] == 'parsed_service_json_not_wire_bytes'
                and path.name == digest(value['job']) + '.json', 'Unbound failed-run capture')
        captured[job_key] = value['raw_response']
    for path in (output / 'forensics').glob('*.json'):
        value = read(safe_member(output, path.relative_to(output).as_posix()))
        job_key = key(value['job'])
        require(job_key in intended and job_key not in represented and job_key not in captured
                and value['run_hash'] == run_hash and value['kind'] == 'python_repr_not_wire_bytes'
                and path.name == digest(value['job']) + '.json', 'Unbound forensic representation')
        represented.add(job_key)
    result.update(raw_service_responses_observed=sum(type(v) is dict for v in captured.values()),
                  captured_nonobject_json_values=sum(type(v) is not dict for v in captured.values()),
                  forensic_python_representations_retained=len(represented),
                  unobserved_intent_slots=len(intents) - len(captured) - len(represented))
    return result


def checked_request_inputs(prepared, job):
    # Hash the small published JSON, never tokenizers/checkpoints. This also
    # detects source changes after initial loading but before a later intent.
    committed_bytes(prepared['root'], 'manifest.json', prepared['members'])
    committed_bytes(prepared['root'], 'jobs.json', prepared['members'])
    prepared['runtime'].check()
    return checked_bundle(prepared, job)


def seal_complete(preparation, pin, output, *, runtime_pin):
    replay_pin = seal(output)
    try:
        load_complete_local(preparation, pin, output, replay_pin, runtime_pin=runtime_pin)
    except BaseException as exc:
        write(output / 'rejected-freeze.json', {'error_type': type(exc).__name__, 'message': str(exc),
            'replay_pin': replay_pin, 'complete_readback_verified': False, 'automatic_retry': False})
        raise


def execute(preparation, pin, output, *, runtime_pin, inspect_only=False, limit=0):
    require(type(limit) is int and limit >= 0, 'Nonnegative integer limit required')
    prepared = load_preparation(preparation, pin, runtime_pin=runtime_pin)
    if inspect_only:
        return {'planned_outcomes': 540, 'unique_source_bundles': 180, 'generation_executed': False,
                'assembly_called': False, 'tokenizer_called': False}
    rt, base = prepared['runtime'], prepared['runtime'].base
    disjoint_output(output, (preparation, rt.root, prepared['pack_root']))
    manifest = new_manifest(prepared)
    run_hash = digest(manifest)
    if exists(output):
        require(output.is_dir() and not output.is_symlink() and not exists(output / 'freeze.json'),
                'Fresh or valid unfinished output required')
        read_replay(prepared, output)
    else:
        require(not base.request('/api/ps').get('models'), 'Another resident model exists; queue without eviction')
        output.mkdir(parents=True, exist_ok=False)
        write(output / 'manifest.json', manifest)
    require(not base.request('/api/ps').get('models'), 'Another resident model exists; queue without eviction')
    executed, owns_model, loop_succeeded = 0, False, False
    prior_intents = [loads(line) for line in (output / 'attempts.jsonl').read_bytes().splitlines()] \
        if (output / 'attempts.jsonl').is_file() else []
    first_ordinal, last_ordinal, block_observed = len(prior_intents) + 1, len(prior_intents), 0
    try:
        with (output / 'attempts.jsonl').open('a') as journal:
            # Published order, no new interleave or policy/seed selection.
            for job in tuple(prepared['jobs']):
                path = output / response_path(job)
                if path.is_file():
                    continue
                resident = model_names(base, base.request('/api/ps'))
                require(block_observed or not resident, 'Next block must start without a resident model')
                # Check exact source before recording the intent or asking the service.
                base.assert_model(base.GENERATOR, base.GENERATOR_DIGEST)
                checked_request_inputs(prepared, job)
                prior = [loads(line) for line in (output / 'attempts.jsonl').read_bytes().splitlines()]
                require(len(prior) < 540 and canonical(identity(job)) == canonical(identity(prepared['jobs'][len(prior)])),
                        'Request order differs from published jobs')
                require(len(prior) - first_ordinal + 2 <= RESIDENCY_CAP, 'Request intent cap before next send')
                require(not any(key(e['job']) == key(job) for e in prior), 'An intent may never be retried')
                entry = {'job': identity(job), 'started_at': base.now(), 'run_hash': run_hash}
                journal.write(canonical(entry) + '\n')
                journal.flush()
                os.fsync(journal.fileno())
                last_ordinal = len(prior) + 1
                # A mutation during fsync creates an unresolved intent, not a
                # request: stop before sending and never retry it silently.
                checked_request_inputs(prepared, job)
                raw, body, error, capture, forensic = None, None, None, None, None
                fatal, request_wall, retention_wall = False, None, 0.0
                started = time.perf_counter()
                try:
                    owns_model = True
                    try:
                        raw = base.request('/api/generate', {'model': base.GENERATOR, 'prompt': job['prompt'],
                            'stream': False, 'think': False, 'format': 'json', 'keep_alive': '5m',
                            'options': {**base.OPTIONS, 'seed': job['seed']}})
                    finally:
                        request_wall = time.perf_counter() - started
                    retention_started = time.perf_counter()
                    try:
                        try:
                            capture = capture_observation(output, raw, job, run_hash, request_wall)
                            block_observed += type(raw) is dict
                        except (ValueError, TypeError, UnicodeError, OverflowError, RecursionError) as exc:
                            forensic = capture_representation(output, raw, job, run_hash, exc)
                            raw = None
                            raise ValueError('Non-JSON Python observation retained as explicit forensic representation') from exc
                    finally:
                        retention_wall = time.perf_counter() - retention_started
                    body, error = parse_model(raw)
                except Exception as exc:  # noqa: BLE001 - do not lose the returned observation
                    fatal = isinstance(exc, NonstandardJSON) or forensic is not None
                    body, error = None, f'{type(exc).__name__}: {exc}'
                row = {n: job[n] for n in JOB_METADATA}
                row.update(status='ok' if error is None else 'failed', error=error, response=body,
                    raw_response=raw, run_hash=run_hash, generator_id=base.GENERATOR,
                    complete_generation=bool(type(raw) is dict and raw.get('done') is True and raw.get('done_reason') == 'stop'),
                    wall_seconds=time.perf_counter() - started - retention_wall, request_wall_seconds=request_wall,
                    observation_retention_wall_seconds=retention_wall, finished_at=base.now(),
                    cache_state=('resident' if resident else 'cold_load') if type(raw) is dict else None,
                    cost_usd=None, legal_correctness=None, primary_success=None, origin=origin(prepared))
                if capture:
                    row['observation_capture'] = capture
                if forensic:
                    row['forensic_observation'] = forensic
                if fatal:
                    citations, problems = [], ['runner_failure', 'nonstandard_model_json' if forensic is None else 'non_json_service_observation']
                else:
                    try:
                        _, citations, problems = base.inspect_generation_row(row)
                    except Exception as exc:
                        row.update(status='failed', response=None, error=f'{type(exc).__name__}: {exc}',
                                   technical_complete=False, technical_problems=['technical_inspection_failed'], citation_metrics=None)
                        write(path, row)
                        raise RuntimeError('Preserved observation whose inspection failed') from exc
                mismatch = base.context_mismatch(raw, job['expected_prompt_tokens'], base.OPTIONS)
                if mismatch:
                    count = raw.get('prompt_eval_count') if type(raw) is dict else None
                    problems.append('prompt_token_preflight_mismatch' if type(count) is int and count > 0
                                    else 'prompt_context_unobservable')
                try:
                    bundle = checked_request_inputs(prepared, job)
                except Exception:
                    row.update(technical_complete=False, technical_problems=problems + ['source_changed_during_request'], citation_metrics=None)
                    write(path, row)
                    raise
                row.update(technical_complete=not problems, technical_problems=problems,
                           citation_metrics=base.citation_metrics(citations, bundle['passages']))
                write(path, row)
                executed += 1
                if fatal:
                    raise RuntimeError('Preserved nonstandard observation; no complete freeze or automatic retry')
                if mismatch:
                    raise RuntimeError('Preserved discrepancy or unobservable context; no automatic retry')
                validate_observation(prepared, row, job, run_hash)
                if last_ordinal - first_ordinal + 1 == RESIDENCY_CAP:
                    release_owned_model(prepared, output, run_hash, first_ordinal, last_ordinal,
                                        block_observed, 'request_intent_cap')
                    owns_model, block_observed, first_ordinal = False, 0, last_ordinal + 1
                if limit and executed >= limit:
                    break
        loop_succeeded = True
    except BaseException as exc:
        diagnostic = {'error_type': type(exc).__name__, 'message': str(exc), 'run_hash': run_hash,
                      'automatic_retry': False, 'unknown_service_cost': None}
        try:
            diagnostic['counts'] = failure_counts(prepared, output)
        except Exception as count_error:  # noqa: BLE001 - failure accounting must not destroy the original diagnostic
            diagnostic['counts'] = None
            diagnostic['count_diagnostic'] = type(count_error).__name__
        write(output / 'failure.json', diagnostic)
        raise
    finally:
        if owns_model:
            try:
                reason = ('complete' if last_ordinal == 540 else 'partial_stop') if loop_succeeded else 'failure_cleanup'
                release_owned_model(prepared, output, run_hash, first_ordinal, last_ordinal, block_observed, reason)
            except BaseException as exc:
                diagnostic = {'error_type': type(exc).__name__, 'message': str(exc), 'run_hash': run_hash,
                              'phase': 'cleanup', 'automatic_retry': False, 'residency_after_failure': None}
                write(output / 'cleanup-failure.json', diagnostic)
                if not exists(output / 'failure.json'):
                    write(output / 'failure.json', diagnostic)
                raise
    _, _, rows, intents = read_replay(prepared, output)
    revalidate_sources(prepared)
    receipt = completion(prepared, output, rows, intents)
    path = output / f'completion-{len(intents):03d}.json'
    if exists(path):
        require(canonical(read(path)) == canonical(receipt), 'Existing completion cannot be rewritten')
    else:
        write(path, receipt)
    if len(rows) == 540:
        seal_complete(preparation, pin, output, runtime_pin=runtime_pin)
    return receipt


class _ValidatedRows:
    def __init__(self, rows, jobs):
        self.rows = MappingProxyType({key(j): (digest(r), digest(j)) for j, r in zip(jobs, rows)})


def load_complete_local(preparation, pin, replay, replay_pin, *, runtime_pin):
    prepared = load_preparation(preparation, pin, runtime_pin=runtime_pin)
    members = frozen(replay, replay_pin, ('manifest.json', 'attempts.jsonl', 'completion-540.json'))
    exact_tree(replay, members)
    require({response_path(j) for j in prepared['jobs']} <= members.keys(), 'Missing complete observations')
    manifest, run_hash, rows, intents = read_replay(prepared, replay, complete=True, members=members)
    require(canonical(committed_read(replay, 'completion-540.json', members))
            == canonical(completion(prepared, replay, rows, intents)), 'Complete counters differ')
    revalidate_sources(prepared)
    require(frozen(replay, replay_pin, ('manifest.json', 'attempts.jsonl', 'completion-540.json')) == members,
            'Replay changed during validation')
    exact_tree(replay, members)
    return {'design': prepared['design'], 'jobs': prepared['jobs'], 'manifest': manifest, 'run_hash': run_hash,
            'rows': rows, 'members': members, 'counts': {**counts(rows, intents),
                **read_residency(prepared, replay, rows, intents, members)},
            '_validated_rows': _ValidatedRows(rows, prepared['jobs']), '_prepared': prepared}


def inspect_technical(row, job, context):
    proof = context.get('_validated_rows')
    require(isinstance(proof, _ValidatedRows) and proof.rows.get(key(job)) == (digest(row), digest(job)),
            'Inspector requires unchanged privately validated row/job')
    return validate_observation(context['_prepared'], row, job, context['run_hash'])


def export_local(context):
    result = {n: context[n] for n in ('design', 'jobs', 'manifest', 'run_hash', 'rows', 'members', 'counts')}
    result['pinned_technical_receipts'] = [
        {'key': [j['case_id'], j['config_id'], j['repetition']], 'row_digest': digest(r),
         'job_digest': digest(j), 'inspection': list(inspect_technical(r, j, context))}
        for j, r in zip(context['jobs'], context['rows'])]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    run = commands.add_parser('run')
    run.add_argument('--output', type=Path, required=True)
    run.add_argument('--inspect-only', action='store_true')
    run.add_argument('--limit', type=int, default=0)
    for command in ('inspect', 'export-local'):
        sub = commands.add_parser(command)
        sub.add_argument('--replay', type=Path, required=True)
        sub.add_argument('--replay-pin', required=True)
    for sub in commands.choices.values():
        sub.add_argument('--preparation', type=Path, required=True)
        sub.add_argument('--pin', required=True)
        sub.add_argument('--runtime-pin', required=True)
    args = parser.parse_args()
    if args.command == 'run':
        value = execute(args.preparation, args.pin, args.output, runtime_pin=args.runtime_pin,
                        inspect_only=args.inspect_only, limit=args.limit)
    else:
        ctx = load_complete_local(args.preparation, args.pin, args.replay, args.replay_pin, runtime_pin=args.runtime_pin)
        value = export_local(ctx) if args.command == 'export-local' else ctx['counts']
    print(json.dumps(value, ensure_ascii=True, allow_nan=False))


if __name__ == '__main__':
    main()
