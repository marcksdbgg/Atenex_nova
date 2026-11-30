"""R5: explicit authenticated multilayer continuation of the fixed R756 plan.

No implicit unknown/retry exceptions and no heavy preparation reconstruction.
Run only a complete externally pinned self-contained runtime after audit.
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
R4_PIN = 'e95285b317a36a4d6fb8003bec9886784a341a4ca21c564991cff2e4a08c0a24'
DESIGN_PIN = 'b363d75530834b74430309b14450abd42828212d17c1b4c74654f524ca1c180c'
ORIGINAL_PIN = 'c3454099a59f8de22a1dbfccbe9a3cf7d269f050c1d70397b49b675f74fffd7c'
R4_PREPARATION_PIN = '3750a4a892a75ba401be4683773db6d9579ed8cc8ea78ecd0d176385b2bfe244'
R1_PARENT_PIN = '89557a9c59a29694a5da3724b47d2f921564c5163f7598c8428791ef65726590'
R4_PARENT_PIN = 'd9494f2d6a9d69b237d49d844059ff7bc340564d90671d4c17eaddd5582423ec'
ADJ1_SHA = 'b0863c41ed44865c4d2f47d9b2732082909eeae2b2a4faf46a7c2a057f99b6cc'
ADJ2_SHA = '8bc539cc8f9f29ec7a6f2999ae6d5a7e661591937acb3889d0c56d58a9e635f4'
ADJ2_PIN = '59c9d74cfaec91c7dbbbd3d5d9c3084465bf42cbc8bef6fb0912969e31991df6'
INCIDENT_PIN = 'fa9d733d4ae2b78ef90e4f4b3ed88b5c86fc434faeb3305e3ad4683c2dd1312e'
POLICY_SHA = 'c18adcaaa0bc21901054b00d6d838bea54a36669410f3a89aac67ef7a189655a'
HISTORICAL_RUNTIME_ROOT = '/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/pilot240-neural-rank-response-runtime-v4'
ENTRY = 'code/scripts/continue_legal_rank_responses_multilayer.py'
TEST = 'code/scripts/tests/test_continue_legal_rank_responses_multilayer.py'
PROFILE = 'R5_multilayer'
IDENTITY = ('case_id','config_id','repetition','seed')
JOB_METADATA = ('case_id','config_id','role','rank_config','rank_pin','pack_pin','repetition','seed','bundle_hash','prompt_sha256','expected_prompt_tokens')
NULL_FIELDS = ('raw_response','response','wall_seconds','observed_tokens','prompt_eval_count','eval_count','cache_state','cost_usd','legal_correctness')
HEX = re.compile(r'[0-9a-f]{64}')
SAFE_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]*')
RESIDENCY_CAP = 7
_NAMESPACE_OWNER = object()
SOURCE_ROOTS = {
    'c345': '/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/pilot240-neural-rank-response-preparation-v1',
    'r4_preparation': '/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/pilot240-neural-rank-response-continuation-preparation-v1',
    'r1': '/home/mark/Atenex-juridico-runs/pilot240-neural-rank-responses-qwen-v1',
    'r4': '/home/mark/Atenex-juridico-runs/pilot240-neural-rank-responses-qwen-continuation-v2',
    'adjudication2': '/mnt/ssd/Investigación en Derecho/Atenex-juridico/review/pilot240-r4-unobserved-service-adjudication-v1',
    'incident': '/mnt/ssd/Investigación en Derecho/Atenex-juridico/review/pilot240-r4-transport-failure-observation-v1',
}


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
    require(len(raw) <= 64_000_000, 'Bounded input grew during read')
    if members is not None:
        require(hashlib.sha256(raw).hexdigest() == members[name], 'Committed read hash differs: ' + name)
    return raw


def committed_read(root, name, members=None):
    return loads(committed_bytes(root, name, members))


def exact_tree(root, members, freeze_name="freeze.json"):
    actual = set()
    for path in root.rglob('*'):
        require(not path.is_symlink() and (path.is_file() or path.is_dir()), 'Nonregular frozen replay member')
        if path.is_file():
            actual.add(path.relative_to(root).as_posix())
    require(actual == set(members) | {freeze_name}, 'Frozen replay tree differs from exact membership')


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
    raw = committed_bytes(root, name)
    require(hashlib.sha256(raw).hexdigest() == pin, 'Freeze hash differs')
    envelope = loads(raw)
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


def model_names(base, response):
    require(type(response) is dict and type(response.get('models')) is list,
            'Model residency response is not observable')
    models = response['models']
    require(len(models) <= 1 and all(type(m) is dict and m.get('name', m.get('model')) == base.GENERATOR
                and ('digest' not in m or m['digest'] == base.GENERATOR_DIGEST) for m in models),
            'Another or changed model became resident; no eviction')
    return [m.get('name', m.get('model')) for m in models]


def release_owned_model(prepared, output, run_hash, first, last, observed, reason):
    """Durable lifecycle intent/result, separate from generation observations."""
    base = prepared['runtime'].base
    started, started_at = time.perf_counter(), base.now()
    intent_name = f'residency/release-intent-{last:03d}.json'
    intent = {'schema_version': 1, 'profile': PROFILE, 'kind': 'owned_model_release_intent',
        'run_hash': run_hash, 'generator': base.GENERATOR, 'generator_digest': base.GENERATOR_DIGEST,
        'first_intent_ordinal': first, 'last_intent_ordinal': last,
        'ordered_job_keys': [list(key(j)) for j in prepared['pending'][first-1:last]],
        'release_payload': {'model': base.GENERATOR, 'keep_alive': 0},
        'only_if_owned_resident': True, 'started_at': started_at,
        'intent_proves_delivery': False}
    write(output / intent_name, intent)
    before, after, result, error, requested = None, None, None, None, False
    unload_wall, absence_wall, absence_at = None, None, None
    try:
        before = model_names(base, base.request('/api/ps'))
        if before:
            base.assert_model(base.GENERATOR, base.GENERATOR_DIGEST)
            requested, unload_start = True, time.perf_counter()
            try:
                result = base.request('/api/generate', {'model': base.GENERATOR, 'keep_alive': 0})
            finally:
                unload_wall = time.perf_counter() - unload_start
            json_value(result)
            require(type(result) is dict, 'Unload response must be a JSON object')
        absence_start = time.perf_counter()
        try:
            after = model_names(base, base.request('/api/ps'))
        finally:
            absence_wall, absence_at = time.perf_counter() - absence_start, base.now()
        require(not after, 'Owned model did not unload; stop before the next block')
    except BaseException as exc:  # noqa: BLE001 - persist lifecycle outcome before re-raising the same error
        error = exc
    representation = None
    try:
        json_value(result)
    except (ValueError, TypeError, RecursionError):
        representation, result = ascii(result), None
    value = {'schema_version': 1, 'kind': 'owned_model_release', 'run_hash': run_hash,
        'generator': base.GENERATOR, 'generator_digest': base.GENERATOR_DIGEST,
        'first_intent_ordinal': first, 'last_intent_ordinal': last,
        'logged_request_intents': last - first + 1,
        'observed_service_responses': observed, 'reason': reason,
        'model_names_before': before, 'model_names_after': after,
        'unload_requested': requested, 'absence_confirmed': error is None and after == [],
        'started_at': started_at, 'finished_at': base.now(),
        'wall_seconds': time.perf_counter() - started,
        'includes_event_file_io': False, 'includes_intent_file_io': True, 'ram_limit_guaranteed': False,
        'ordered_job_keys': intent['ordered_job_keys'], 'intent_relative_path': intent_name,
        'intent_sha256': sha(output / intent_name), 'unload_request_wall_seconds': unload_wall,
        'unload_response': result, 'unload_response_representation': representation,
        'absence_check_wall_seconds': absence_wall, 'absence_check_finished_at': absence_at,
        'next_block_admission_allowed': error is None and after == [],
        'error': None if error is None else {'type': type(error).__name__, 'message': str(error)},
        'component_intervals_overlap_release_wall': True}
    write(output / f'residency/release-{last:03d}.json', value)
    if error is not None:
        raise error


def read_residency(prepared, replay, rows, intents, members=None, *, historical_prefix=False):
    events, previous, wall = [], 0, 0.0
    base = prepared['runtime'].base
    permitted = set()
    for path in sorted((replay / 'residency').glob('release-[0-9]*.json')):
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
            'started_at', 'finished_at', 'wall_seconds', 'includes_event_file_io', 'ram_limit_guaranteed', 'ordered_job_keys',
            'intent_relative_path', 'intent_sha256', 'includes_intent_file_io', 'unload_request_wall_seconds',
            'unload_response', 'unload_response_representation', 'absence_check_wall_seconds', 'absence_check_finished_at',
            'next_block_admission_allowed', 'error', 'component_intervals_overlap_release_wall'}
        require(set(event) == expected_keys and type(event['schema_version']) is int and event['schema_version'] == 1
                and event['kind'] == 'owned_model_release' and event['run_hash'] == digest(new_manifest(prepared))
                and event['generator'] == base.GENERATOR and event['generator_digest'] == base.GENERATOR_DIGEST,
                'Residency identity differs')
        intent_name = f'residency/release-intent-{last:03d}.json'
        require(event['intent_relative_path'] == intent_name, 'Residency intent path differs')
        raw = committed_bytes(replay, intent_name, members)
        require(hashlib.sha256(raw).hexdigest() == event['intent_sha256'], 'Residency intent hash differs')
        expected_intent = {'schema_version': 1, 'profile': PROFILE, 'kind': 'owned_model_release_intent',
            'run_hash': event['run_hash'], 'generator': base.GENERATOR, 'generator_digest': base.GENERATOR_DIGEST,
            'first_intent_ordinal': event['first_intent_ordinal'], 'last_intent_ordinal': last,
            'ordered_job_keys': event['ordered_job_keys'], 'release_payload': {'model': base.GENERATOR, 'keep_alive': 0},
            'only_if_owned_resident': True, 'started_at': event['started_at'], 'intent_proves_delivery': False}
        require(canonical(loads(raw)) == canonical(expected_intent), 'Residency intent provenance differs')
        permitted.update((path.relative_to(replay).as_posix(), intent_name))
        require(canonical(event['ordered_job_keys']) == canonical([list(key(j)) for j in prepared['pending'][previous:last]]),
                'Residency job keys differ')
        require(1 <= span <= RESIDENCY_CAP and type(event['first_intent_ordinal']) is int
                and event['first_intent_ordinal'] == previous + 1
                and type(event['logged_request_intents']) is int and event['logged_request_intents'] == span
                and type(event['observed_service_responses']) is int and event['observed_service_responses'] == span
                and event['reason'] in ('request_intent_cap', 'partial_stop', 'complete')
                and (event['reason'] == 'request_intent_cap') == (span == RESIDENCY_CAP)
                and (event['reason'] != 'complete' or last == 641), 'Residency block/count/reason differs')
        require(event['model_names_before'] in ([], [base.GENERATOR])
                and event['model_names_after'] == [] and event['absence_confirmed'] is True
                and type(event['unload_requested']) is bool
                and event['unload_requested'] == bool(event['model_names_before'])
                and event['includes_event_file_io'] is False and event['ram_limit_guaranteed'] is False
                and event['includes_intent_file_io'] is True and event['next_block_admission_allowed'] is True
                and event['component_intervals_overlap_release_wall'] is True and event['error'] is None
                and event['unload_response_representation'] is None
                and (type(event['unload_response']) is dict if event['unload_requested'] else event['unload_response'] is None)
                and (type(event['unload_request_wall_seconds']) in (int, float)
                     and math.isfinite(event['unload_request_wall_seconds']) and event['unload_request_wall_seconds'] >= 0
                     if event['unload_requested'] else event['unload_request_wall_seconds'] is None)
                and type(event['absence_check_wall_seconds']) in (int, float)
                and math.isfinite(event['absence_check_wall_seconds']) and event['absence_check_wall_seconds'] >= 0
                and type(event['absence_check_finished_at']) is str and event['absence_check_finished_at']
                and all(type(event[n]) is str and event[n] for n in ('started_at', 'finished_at'))
                and type(event['wall_seconds']) in (int, float) and math.isfinite(event['wall_seconds'])
                and event['wall_seconds'] >= 0 and rows[previous]['cache_state'] == 'cold_load',
                'Residency timing/absence/cold boundary differs')
        require((event['unload_request_wall_seconds'] or 0) + event['absence_check_wall_seconds']
                <= event['wall_seconds'] + 1e-9, 'Lifecycle component intervals exceed enclosing measured wall')
        wall += event['wall_seconds']
        events.append(event)
        previous = last
    require(previous == len(intents), 'Unclosed residency block; no automatic continuation')
    if not historical_prefix:
        require({p.relative_to(replay).as_posix() for p in (replay / 'residency').glob('*') if p.is_file()} == permitted,
                'Unlisted/orphan residency intent/result')
    return {'owned_model_release_events': len(events),
            'owned_model_unload_requests': sum(e['unload_requested'] for e in events),
            'model_release_wall_seconds': wall}


def seal_complete(preparation, pin, output, *, runtime_pin):
    replay_pin = seal(output)
    try:
        load_complete_local(preparation, pin, output, replay_pin, runtime_pin=runtime_pin)
    except BaseException as exc:
        write(output / 'rejected-freeze.json', {'error_type': type(exc).__name__, 'message': str(exc),
            'replay_pin': replay_pin, 'complete_readback_verified': False, 'automatic_retry': False})
        raise


class Runtime:
    """Own R5 namespace. R4 is an intact authenticated data dependency only."""

    def __init__(self, pin):
        self.root = Path(__file__).absolute().parents[2]
        require(self.root / ENTRY == Path(__file__).absolute() and sys.dont_write_bytecode,
                'Use frozen R5/code entry with -B')
        self.pin = pin
        required = (ENTRY, TEST, 'r1-freeze.json', 'origin.json', 'design-freeze.json',
                    'design.json', 'critical-acceptance-tests.json', 'residency-policy.json', 'r4/freeze.json')
        self.members = frozen(self.root, pin, required)
        exact_tree(self.root, self.members)
        require(self.members['r1-freeze.json'] == R1_PIN and self.members['design-freeze.json'] == DESIGN_PIN
                and self.members['residency-policy.json'] == POLICY_SHA, 'Runtime origin/design/policy pins')
        r1 = committed_read(self.root, 'r1-freeze.json', self.members)['files']
        self.r4_members = frozen(self.root / 'r4', R4_PIN)
        exact_tree(self.root / 'r4', self.r4_members)
        self.r4_code = {n: h for n, h in self.r4_members.items() if n.startswith('code/')}
        old = {n: h for n, h in r1.items() if n.startswith('code/')}
        self.code = {n: h for n, h in self.members.items() if n.startswith('code/')}
        require(set(self.code) == set(old) | {ENTRY, TEST} and all(self.code[n] == h for n, h in old.items())
                and all(self.r4_code[n] == h for n, h in old.items()), 'R5/R4 must retain exact R1 code')
        require(self.r4_members['r1-freeze.json'] == R1_PIN, 'R4 ancestor belongs to another R1')
        design_members = committed_read(self.root, 'design-freeze.json', self.members)['files']
        require(all(self.members[n] == design_members[n] for n in ('design.json', 'critical-acceptance-tests.json')),
                'Prospective design copies differ')
        self.local_names = {p.stem for p in (self.root / 'code/scripts').glob('*.py')}
        self.backend_package = self.root / 'code/backend/atenex_nova'
        self.check_modules()
        if 'atenex_nova' not in sys.modules:
            package = ModuleType('atenex_nova')
            package.__package__, package.__file__ = 'atenex_nova', None
            package.__path__ = [str(self.backend_package)]
            package.__spec__ = ModuleSpec('atenex_nova', loader=None, is_package=True)
            package.__spec__.submodule_search_locations = package.__path__
            package._r5_namespace_owner = _NAMESPACE_OWNER
            sys.modules['atenex_nova'] = package
        for name in ('scripts', 'backend'):
            sys.path.insert(0, str(self.root / 'code' / name))
        self.base = importlib.import_module('run_legal_rank_responses')
        self.preparer = importlib.import_module('prepare_legal_rank_responses')
        self.check()

    def check_modules(self):
        for name, module in list(sys.modules.items()):
            if name not in self.local_names and not (name == 'atenex_nova' or name.startswith('atenex_nova.')):
                continue
            if name == 'atenex_nova':
                require(getattr(module, '_r5_namespace_owner', None) is _NAMESPACE_OWNER
                        and getattr(module, '__file__', None) is None
                        and list(getattr(module, '__path__', [])) == [str(self.backend_package)]
                        and getattr(getattr(module, '__spec__', None), 'origin', None) is None
                        and list(getattr(getattr(module, '__spec__', None), 'submodule_search_locations', []))
                        == [str(self.backend_package)], 'Foreign or changed R5 namespace')
                continue
            source = getattr(module, '__file__', None)
            require(source and Path(source).absolute().is_relative_to(self.root / 'code'), 'Foreign R5 local/backend module: ' + name)
            relative = Path(source).absolute().relative_to(self.root).as_posix()
            require(self.members.get(relative) == sha(safe_member(self.root, relative)), 'Imported R5 module changed')
            if hasattr(module, '__path__'):
                require(list(module.__path__) == [str(Path(source).absolute().parent)], 'Foreign R5 package path')

    def check(self):
        require(frozen(self.root, self.pin) == self.members, 'R5 runtime changed')
        exact_tree(self.root, self.members)
        require(frozen(self.root / 'r4', R4_PIN) == self.r4_members, 'R4 dependency changed')
        exact_tree(self.root / 'r4', self.r4_members)
        self.check_modules()


def source(root, pin, freeze_name='freeze.json'):
    root = root.absolute()
    members = frozen(root, pin, name=freeze_name)
    exact_tree(root, members, freeze_name)
    return {'root': root, 'pin': pin, 'freeze_name': freeze_name, 'members': members}


def source_bytes(item, name):
    return committed_bytes(item['root'], name, item['members'])


def source_read(item, name):
    return loads(source_bytes(item, name))


def revalidate_source(item):
    require(frozen(item['root'], item['pin'], name=item['freeze_name']) == item['members'], 'Source changed')
    exact_tree(item['root'], item['members'], item['freeze_name'])


def validate_observation(rt, row, job, run_hash):
    rt.base.validate_saved(row, job, run_hash)
    parsed, error = parse_model(row['raw_response'])
    require(canonical(parsed) == canonical(row['response']) and row['error'] == error
            and row['status'] == ('ok' if error is None else 'failed'), 'Raw/model derivation differs')
    require(type(row['raw_response']) is dict and type(row.get('wall_seconds')) in (int, float)
            and math.isfinite(row['wall_seconds']) and row['wall_seconds'] >= 0
            and row.get('cache_state') in ('cold_load', 'resident')
            and type(row.get('finished_at')) is str and row['finished_at']
            and row.get('cost_usd') is None and row.get('legal_correctness') is None
            and row.get('primary_success') is None, 'Observed timing/status/unknowns differ')


def checked_bundle(prepared, job):
    require(prepared['job_digests'].get(key(job)) == digest(job), 'In-memory published job changed')
    path = Path(job['bundle_path'])
    matches = [s for s in prepared['packs'] if path.is_relative_to(s['root'])]
    require(len(matches) == 1, 'Bundle outside unique explicit source root')
    src = matches[0]
    name = path.relative_to(src['root']).as_posix()
    require(src['pin'] == job['pack_pin'] and src['members'].get(name) == job['bundle_envelope_sha256'],
            'Bundle pin/membership differs')
    envelope = source_read(src, name)
    bundle = envelope['bundle']
    require(digest(bundle) == envelope['bundle_hash'] == job['bundle_hash']
            and bundle['query_id'] == job['case_id']
            and (bundle['snapshot_id'], bundle['generation_id'])
            == (prepared['design']['snapshot_id'], prepared['design']['generation_id']), 'Bundle/source identity differs')
    require(type(bundle['passages']) is list
            and len({p['id'] for p in bundle['passages']}) == len(bundle['passages'])
            and all(p['snapshot_id'] == bundle['snapshot_id'] and p['generation_id'] == bundle['generation_id']
                    for p in bundle['passages']), 'Passage source identity differs')
    prompt = prepared['design']['instruction'] + '\n\nPREGUNTA:\n' + envelope['query']['question']
    # Match frozen R1 validate_envelope exactly; its prompt hash is the
    # canonical JSON string digest, not a raw UTF-8 byte hash.
    prompt += '\n\nPASAJES:\n' + envelope['evidence_rendered']
    require(prompt == job['prompt'] and digest(prompt) == job['prompt_sha256'], 'Original prompt/source template differs')
    return bundle


def original_jobs(rt, item):
    design, jobs = source_read(item, 'manifest.json'), source_read(item, 'jobs.json')
    fixed = {'generator': rt.base.GENERATOR, 'generator_digest': rt.base.GENERATOR_DIGEST,
        'options': rt.base.OPTIONS, 'think': False, 'format': 'json', 'instruction': rt.preparer.RESPONSE_INSTRUCTION,
        'split_pin': rt.preparer.SPLIT_PIN, 'expected_questions': 36, 'expected_jobs': 756,
        'reference_answers_read': False, 'held_out': False, 'generation_executed': False}
    require(all(canonical(design.get(k)) == canonical(v) for k, v in fixed.items()), 'Original protocol differs')
    code = rt.base.capture_code(Path('.'), Path(rt.preparer.__file__), write=False)
    require(design['code'] == code and all(item['members'].get('code/' + n) == h for n, h in code.items()),
            'Original preparation code closure differs')
    names = {rt.preparer.config_name(k) for k in rt.preparer.KEYS}
    require(type(jobs) is list and len(jobs) == 756 and digest(jobs) == design['jobs_digest'], 'Original jobs digest/count')
    cases = {j['case_id'] for j in jobs}
    require(len(cases) == 36 and len({key(j) for j in jobs}) == 756
            and {(j['case_id'], j['config_id'], j['repetition']) for j in jobs}
            == {(q, n, rep) for q in cases for n in names for rep in range(3)}, 'Original factorial differs')
    packs = [source(Path(p['pack_root']), p['pack_pin']) for p in design['matrix']]
    require(len(packs) == 7 and len({p['root'] for p in packs}) == 7, 'Seven unique source packs required')
    prepared = {'design': design, 'jobs': jobs, 'packs': packs,
                'job_digests': MappingProxyType({key(j): digest(j) for j in jobs})}
    for job in jobs:
        require(job['role'] == 'tuning_validation'
                and rt.preparer.config_name(rt.preparer.config_key(job['rank_config'])) == job['config_id']
                and type(job['prompt']) is str and digest(job['prompt']) == job['prompt_sha256']
                and type(job['expected_prompt_tokens']) is int and job['expected_prompt_tokens'] > 0
                and job['expected_prompt_tokens'] + 512 + rt.base.OPTIONS['num_predict'] <= rt.base.OPTIONS['num_ctx']
                and type(job['evidence_tokens']) is int and 0 <= job['evidence_tokens'] <= 3000,
                'Original endpoint/role/preflight differs')
        require(any(job['pack_pin'] == p['pack_pin'] and job['rank_pin'] == p['rank_pin']
                    and Path(job['bundle_path']).is_relative_to(Path(p['pack_root'])) for p in design['matrix']),
                'Original rank/pack matrix binding differs')
        checked_bundle(prepared, job)
    return prepared


def r1_manifest(rt, original_root, original_members, design, jobs):
    return {'status': 'Planned', 'preparation': original_root, 'preparation_pin': ORIGINAL_PIN,
        'preparation_manifest_sha256': original_members['manifest.json'],
        'generator': rt.base.GENERATOR, 'generator_digest': rt.base.GENERATOR_DIGEST,
        'options': rt.base.OPTIONS, 'think': False, 'format': 'json',
        'code': rt.base.capture_code(Path('.'), Path(rt.base.__file__), write=False),
        'expected_jobs': len(jobs), 'jobs_digest': design['jobs_digest'], 'held_out': False,
        'legal_correctness': None, 'full_online_latency_measured': False}


def unknown1_r4(job, r1root, r1members, r1run, r4run):
    origin = {'kind': 'unobserved_interruption', 'parent_root': r1root,
        'parent_freeze_sha256': R1_PARENT_PIN, 'parent_run_hash': r1run,
        'parent_relative_path': 'attempts.jsonl', 'parent_file_sha256': r1members['attempts.jsonl'],
        'attempt_ordinal': 45, 'adjudication_sha256': ADJ1_SHA}
    return {**{n: job[n] for n in JOB_METADATA}, **{n: None for n in NULL_FIELDS},
        'run_hash': r4run, 'generator_id': 'qwen3:8b', 'status': 'failed',
        'error': 'interrupted_response_unobserved', 'complete_generation': False, 'technical_complete': False,
        'technical_problems': ['interrupted_response_unobserved'], 'primary_success': None,
        'finished_at': None, 'citation_metrics': None, 'origin': origin}


def historical_r4_manifest(rt, prep_root, prep_members, manifest):
    return {'schema_version': 2, 'status': 'Planned', 'producer': 'R2_explicit_continuation',
        'preparation': prep_root, 'preparation_pin': R4_PREPARATION_PIN,
        'preparation_manifest_sha256': prep_members['manifest.json'],
        'runtime_root': HISTORICAL_RUNTIME_ROOT, 'runtime_pin': R4_PIN, 'code': rt.r4_code,
        'original_preparation': manifest['original_preparation'], 'original_preparation_pin': ORIGINAL_PIN,
        'parent_root': manifest['parent_root'], 'parent_pin': R1_PARENT_PIN,
        'parent_run_hash': manifest['parent_run_hash'], 'adjudication_sha256': ADJ1_SHA,
        'generator': rt.base.GENERATOR, 'generator_digest': rt.base.GENERATOR_DIGEST,
        'options': rt.base.OPTIONS, 'think': False, 'format': 'json', 'planned_outcomes': 756,
        'jobs_digest': manifest['jobs_digest'], 'plan_digest': manifest['plan_digest'],
        'observation_retention': {'kind': 'parsed_service_json_not_wire_bytes',
            'before': 'model_parse_inspector_context_and_citation_metrics', 'fsync': True,
            'request_wall_seconds': 'request_helper_including_transport_and_response_decoding',
            'observation_retention_wall_seconds': 'initial_validation_and_capture_io',
            'wall_seconds': 'request_and_model_parse_excluding_measured_initial_retention_io',
            'legacy_wall_changed': False, 'pure_service_latency': False},
        'held_out': False, 'legal_correctness': None, 'full_online_latency_measured': False}


def source_pins():
    return {'c345': ORIGINAL_PIN, 'r4_preparation': R4_PREPARATION_PIN, 'r1': R1_PARENT_PIN,
            'r4': R4_PARENT_PIN, 'adjudication2': ADJ2_PIN, 'incident': INCIDENT_PIN}


def verify_journal(raw, jobs, run_hash, *, r4=False):
    entries = [loads(line) for line in raw.splitlines()]
    require(len(entries) == len(jobs), 'Ancestor journal count differs')
    for ordinal, (entry, job) in enumerate(zip(entries, jobs), 1):
        expected = {'job', 'started_at', 'run_hash'} | ({'new_intent_ordinal'} if r4 else set())
        require(type(entry) is dict and set(entry) == expected and entry['run_hash'] == run_hash
                and canonical(entry['job']) == canonical(identity(job))
                and type(entry['started_at']) is str and entry['started_at'], 'Ancestor journal identity/order')
        if r4:
            require(type(entry['new_intent_ordinal']) is int and entry['new_intent_ordinal'] == ordinal,
                    'R4 local intent ordinal differs')
    return entries


def check_first_adjudication(value, raw, journal, job):
    fields = {'schema_version', 'review_type', 'adjudicator', 'parent_freeze_sha256', 'parent_journal_sha256',
              'attempt_ordinal', 'job', 'decision', 'reason', 'technical_complete', *NULL_FIELDS}
    require(type(value) is dict and set(value) == fields and type(value['schema_version']) is int
            and value['schema_version'] == 1 and value['review_type'] == 'automated_technical_adjudication'
            and value['adjudicator'] == '/root' and value['parent_freeze_sha256'] == R1_PARENT_PIN
            and value['parent_journal_sha256'] == hashlib.sha256(raw).hexdigest()
            and type(value['attempt_ordinal']) is int and value['attempt_ordinal'] == 45
            and canonical(value['job']) == canonical(identity(job))
            and canonical(value['job']) == canonical(journal[44]['job'])
            and value['decision'] == 'retain_unknown_without_retry' and value['technical_complete'] is False
            and type(value['reason']) is str and value['reason'].strip()
            and all(value[n] is None for n in NULL_FIELDS), 'First technical adjudication differs')


def check_second_adjudication(value, src, r4manifest, journal, job, row):
    require(value['schema_version'] == 1 and type(value['schema_version']) is int
            and value['review_type'] == 'automated_technical_adjudication' and value['adjudicator'] == '/root'
            and value['parent_freeze_sha256'] == R4_PARENT_PIN
            and value['parent_manifest_sha256'] == src['members']['manifest.json']
            and value['parent_journal_sha256'] == src['members']['attempts.jsonl']
            and value['parent_row_relative_path'] == response_path(job)
            and value['parent_row_sha256'] == src['members'][response_path(job)]
            and value['parent_run_hash'] == digest(r4manifest)
            and type(value['new_attempt_ordinal']) is int and value['new_attempt_ordinal'] == 70
            and type(value['original_job_ordinal']) is int and value['original_job_ordinal'] == 115
            and canonical(value['job']) == canonical(identity(job)) == canonical(journal[69]['job']),
            'Second adjudication ancestor/ordinal differs')
    require(value['decision'] == 'retain_unknown_without_retry' and value['automatic_retry'] is False
            and value['technical_complete'] is False and value['raw_response'] is None and value['response'] is None
            and all(value[n] is None for n in ('actual_model_duration_seconds', 'actual_model_tokens',
                'actual_inference_cost_usd', 'legal_correctness', 'primary_content_quality'))
            and value['deployment_success'] is False and value['request_delivery_or_inference_confirmed_by_journal'] is False
            and value['source_row_unchanged'] is True and value['human_review'] is False
            and value['legal_adjudication'] is False and value['incident_observation_freeze'] == INCIDENT_PIN,
            'Second adjudication must preserve unknowns')
    measurement = value['observed_helper_measurements']
    require(canonical(measurement) == canonical({'request_wall_seconds': row['request_wall_seconds'],
        'recorded_wall_seconds': row['wall_seconds'], 'cache_state_before_request': row['cache_state'],
        'helper_finished_at': row['finished_at'], 'original_retention_initializer_seconds': 0.0,
        'retention_stage_started': False, 'measured_retention_wall_seconds': None})
        and row['wall_seconds'] == 0.41322581900749356 and row['request_wall_seconds'] == 0.41310446098214015
        and type(row['observation_retention_wall_seconds']) is float and row['observation_retention_wall_seconds'] == 0.0
        and row['cache_state'] == 'resident' and row['finished_at'] == '2026-10-22T14:31:49.507758+00:00'
        and row['raw_response'] is None and row['response'] is None and row['status'] == 'failed'
        and 'RemoteDisconnected' in row['error'] and row['technical_complete'] is False
        and row['complete_generation'] is False and row['primary_success'] is None and row['cost_usd'] is None
        and row['legal_correctness'] is None and 'observation_capture' not in row,
        'Second unknown measurement/source state differs')


def authenticate_history(rt, sources):
    """Rederive R1/R4 preparation and interrupted prefix; no R4 Runtime call."""
    require(set(sources) == set(SOURCE_ROOTS), 'Explicit six-node ancestor allowlist required')
    original, rp, r1, r4 = (sources[n] for n in ('c345', 'r4_preparation', 'r1', 'r4'))
    prepared = original_jobs(rt, original)
    design, jobs = prepared['design'], prepared['jobs']
    require(key(jobs[44]) == ('PE-P01-A-037', 'LAYA-FT-s419-e8', 0, 418)
            and key(jobs[114]) == ('PE-P02-B-007', 'BGE-FT-s418-e8', 1, 419)
            and key(jobs[115]) == ('PE-P02-B-007', 'LAYA-FT-s418-e8', 1, 419), 'Fixed ordinal identities differ')
    expected_r1 = r1_manifest(rt, SOURCE_ROOTS['c345'], original['members'], design, jobs)
    require(canonical(source_read(r1, 'manifest.json')) == canonical(expected_r1), 'R1 source manifest differs')
    require(all(r1['members'].get('code/' + n) == h for n, h in expected_r1['code'].items()), 'R1 code membership differs')
    r1hash = digest(expected_r1)
    j1raw = source_bytes(r1, 'attempts.jsonl')
    j1 = verify_journal(j1raw, jobs[:45], r1hash)
    require({n for n in r1['members'] if n.startswith('responses/')} == {response_path(j) for j in jobs[:44]},
            'R1 observed prefix membership differs')
    adj1raw = source_bytes(rp, 'adjudication.json')
    require(hashlib.sha256(adj1raw).hexdigest() == ADJ1_SHA, 'First adjudication external pin differs')
    check_first_adjudication(loads(adj1raw), j1raw, j1, jobs[44])
    legacy = {}
    for job in jobs[:44]:
        name = response_path(job)
        raw = source_bytes(r1, name)
        require(raw == source_bytes(rp, 'legacy/' + name) == source_bytes(r4, 'legacy/' + name), 'R1/legacy byte lineage differs')
        row = loads(raw)
        require('origin' not in row, 'R1 source unexpectedly derived')
        validate_observation(rt, row, job, r1hash)
        bundle = checked_bundle(prepared, job)
        require(canonical(row['citation_metrics']) == canonical(rt.base.citation_metrics(rt.base.inspect_generation_row(row)[1], bundle['passages'])),
                'R1 source citation metrics differ')
        legacy[name] = raw
    oldplan = [{'job': identity(j), 'disposition': 'r1_observation' if i < 44 else
                'unobserved_interruption' if i == 44 else 'new_request',
                'parent_relative_path': response_path(j) if i < 44 else None,
                'parent_file_sha256': hashlib.sha256(legacy[response_path(j)]).hexdigest() if i < 44 else None}
               for i, j in enumerate(jobs)]
    oldmanifest = {'schema_version': 1, 'status': 'Planned', 'runtime_root': HISTORICAL_RUNTIME_ROOT, 'runtime_pin': R4_PIN,
        'original_preparation': SOURCE_ROOTS['c345'], 'original_preparation_pin': ORIGINAL_PIN,
        'original_manifest_sha256': original['members']['manifest.json'], 'original_jobs_sha256': original['members']['jobs.json'],
        'parent_root': SOURCE_ROOTS['r1'], 'parent_pin': R1_PARENT_PIN, 'parent_run_hash': r1hash,
        'parent_manifest_sha256': r1['members']['manifest.json'], 'parent_journal_sha256': r1['members']['attempts.jsonl'],
        'adjudication_sha256': ADJ1_SHA, 'plan_digest': digest(oldplan), 'jobs_digest': digest(jobs),
        'planned_outcomes': 756, 'imported_observations': 44, 'inherited_logged_request_intents': 45,
        'unobserved_intent_slots': 1, 'new_request_plans': 711, 'held_out': False, 'original_payload_changed': False,
        'automatic_retry': False, 'legal_correctness': None}
    require(canonical(source_read(rp, 'manifest.json')) == canonical(oldmanifest)
            and canonical(source_read(rp, 'plan.json')) == canonical(oldplan), 'Historical R4 preparation not rederived')
    copies = {'jobs.json': (original, 'jobs.json'), 'original-manifest.json': (original, 'manifest.json'),
              'parent-manifest.json': (r1, 'manifest.json'), 'parent-attempts.jsonl': (r1, 'attempts.jsonl')}
    require(all(source_bytes(rp, n) == source_bytes(s, old) for n, (s, old) in copies.items())
            and hashlib.sha256(source_bytes(rp, 'parent-freeze.json')).hexdigest() == R1_PARENT_PIN,
            'Historical preparation copies differ')
    require({n for n in rp['members'] if n.startswith('legacy/')} == {'legacy/' + n for n in legacy}, 'R4 preparation legacy membership')
    r4manifest = historical_r4_manifest(rt, SOURCE_ROOTS['r4_preparation'], rp['members'], oldmanifest)
    require(canonical(source_read(r4, 'manifest.json')) == canonical(r4manifest), 'Historical R4 run identity differs')
    r4hash = digest(r4manifest)
    j4 = verify_journal(source_bytes(r4, 'attempts.jsonl'), jobs[45:115], r4hash, r4=True)
    require({n for n in r4['members'] if n.startswith('responses/')} == {response_path(j) for j in jobs[:115]}
            and {n for n in r4['members'] if n.startswith('legacy/')} == {'legacy/' + n for n in legacy},
            'R4 disposition membership differs')
    captures, inherited = set(), {}
    for index, job in enumerate(jobs[:115]):
        name = response_path(job)
        raw = source_bytes(r4, name)
        row = loads(raw)
        require(row['run_hash'] == r4hash and row['generator_id'] == rt.base.GENERATOR
                and all(canonical(row.get(n)) == canonical(job[n]) for n in JOB_METADATA),
                'Immediate ancestor row/job/run identity differs')
        if index < 44:
            expected = {**loads(legacy[name]), 'run_hash': r4hash, 'origin': {'kind': 'r1_observation',
                'parent_root': SOURCE_ROOTS['r1'], 'parent_freeze_sha256': R1_PARENT_PIN,
                'parent_run_hash': r1hash, 'parent_relative_path': name,
                'parent_file_sha256': r1['members'][name]}}
            require(canonical(row) == canonical(expected), 'R1 to R4 transformation exceeds run_hash/origin')
        elif index == 44:
            require(canonical(row) == canonical(unknown1_r4(job, SOURCE_ROOTS['r1'], r1['members'], r1hash, r4hash)),
                    'First inherited R4 unknown differs')
        elif index < 114:
            require(row['origin'] == {'kind': 'continuation_observation',
                'continuation_preparation_sha256': R4_PREPARATION_PIN, 'runtime_pin': R4_PIN}, 'R4 observation origin differs')
            validate_observation(rt, row, job, r4hash)
            require(all(type(row[n]) in (int, float) and math.isfinite(row[n]) and row[n] >= 0
                        for n in ('request_wall_seconds', 'observation_retention_wall_seconds'))
                    and row['request_wall_seconds'] <= row['wall_seconds'] + 1e-9, 'R4 measured intervals differ')
            capture = validate_capture(r4['root'], row, job, r4hash, r4['members'])
            captures.add(capture)
            require(canonical(row['citation_metrics']) == canonical(rt.base.citation_metrics(rt.base.inspect_generation_row(row)[1],
                    checked_bundle(prepared, job)['passages'])), 'R4 citation metrics differ')
        else:
            require(row['origin'] == {'kind': 'continuation_observation',
                'continuation_preparation_sha256': R4_PREPARATION_PIN, 'runtime_pin': R4_PIN}, 'Unknown R4 source origin differs')
            require(sources['adjudication2']['members']['adjudication.json'] == ADJ2_SHA, 'Second adjudication external hash')
            check_second_adjudication(source_read(sources['adjudication2'], 'adjudication.json'), r4, r4manifest, j4, job, row)
        inherited[key(job)] = {'row': row, 'raw': raw, 'ordinal': index + 1,
            'disposition': ('r5_imported_r1_observation' if index < 44 else 'r5_unobserved_r1_intent' if index == 44
                else 'r5_imported_r4_observation' if index < 114 else 'r5_unobserved_r4_transport')}
    require({n for n in r4['members'] if n.startswith('observations/')} == captures and len(captures) == 69,
            'Inherited R4 capture membership differs')
    require('failure.json' in r4['members'] and 'cleanup-failure.json' in r4['members'], 'Interrupted R4 failure evidence missing')
    prepared.update(runtime=rt, sources=sources, legacy=legacy, inherited=inherited, r4_run_hash=r4hash,
        r1_run_hash=r1hash, pending=jobs[115:], original_plan=oldplan,
        plan=[{'job': identity(j), 'original_ordinal': i + 1,
               'disposition': inherited[key(j)]['disposition'] if i < 115 else 'r5_observation'} for i, j in enumerate(jobs)])
    return prepared


def revalidate_inputs(prepared):
    for item in (*prepared['sources'].values(), *prepared['packs']):
        revalidate_source(item)
    prepared['runtime'].check()


def source_book():
    return {name: {'source_root': str(Path(root).absolute()), 'pin': source_pins()[name],
            'freeze_name': 'interruption-freeze-v1.json' if name in ('r1', 'r4') else 'freeze.json',
            'archive_root': 'ancestors/' + name} for name, root in SOURCE_ROOTS.items()}


def prepare(runtime_pin, output):
    """No model/assembly: copy the authenticated six-node source DAG exactly."""
    rt = Runtime(runtime_pin)
    require(not exists(output), 'Fresh R5 preparation required')
    roots = [Path(p).absolute() for p in SOURCE_ROOTS.values()]
    require(len(set(roots)) == len(roots) and all(not a.is_relative_to(b) for a in roots for b in roots if a != b),
            'Ancestor DAG roots overlap or alias')
    disjoint_output(output, (*roots, rt.root))
    book = source_book()
    sources = {n: source(Path(b['source_root']), b['pin'], b['freeze_name']) for n, b in book.items()}
    prepared = authenticate_history(rt, sources)
    revalidate_inputs(prepared)
    output.mkdir(parents=True, exist_ok=False)
    manifest = {'schema_version': 1, 'profile': PROFILE, 'status': 'Planned',
        'runtime_root': str(rt.root.resolve()), 'runtime_pin': runtime_pin, 'code': rt.code,
        'sources': book, 'original_jobs_sha256': sources['c345']['members']['jobs.json'],
        'original_manifest_sha256': sources['c345']['members']['manifest.json'],
        'jobs_digest': digest(prepared['jobs']), 'plan_digest': digest(prepared['plan']),
        'future_order_digest': digest([identity(j) for j in prepared['pending']]),
        'planned_outcomes': 756, 'imported_raw_objects': 113, 'adjudicated_unknowns': 2,
        'inherited_logged_request_intents': 115, 'new_request_plans': 641,
        'original_payload_changed': False, 'automatic_retry': False, 'held_out': False, 'legal_correctness': None,
        'residency_policy_sha256': POLICY_SHA}
    write(output / 'manifest.json', manifest)
    write(output / 'plan.json', prepared['plan'])
    write_bytes(output / 'jobs.json', source_bytes(sources['c345'], 'jobs.json'))
    write_bytes(output / 'original-manifest.json', source_bytes(sources['c345'], 'manifest.json'))
    for name, item in sources.items():
        for member in (*item['members'], item['freeze_name']):
            raw = source_bytes(item, member) if member in item['members'] else committed_bytes(item['root'], member)
            write_bytes(output / book[name]['archive_root'] / member, raw)
    revalidate_inputs(prepared)
    pin = seal(output)
    try:
        load_preparation(output, pin, runtime_pin=runtime_pin)
    except BaseException as exc:
        write(output / 'rejected-freeze.json', {'error_type': type(exc).__name__, 'message': str(exc),
                                              'complete_readback_verified': False, 'automatic_retry': False})
        raise
    return pin


def load_preparation(root, pin, *, runtime_pin):
    rt = Runtime(runtime_pin)
    members = frozen(root, pin, ('manifest.json', 'plan.json', 'jobs.json', 'original-manifest.json'))
    exact_tree(root, members)
    manifest = committed_read(root, 'manifest.json', members)
    require(manifest['profile'] == PROFILE and manifest['runtime_pin'] == runtime_pin
            and manifest['runtime_root'] == str(rt.root.resolve()) and manifest['code'] == rt.code
            and canonical(manifest['sources']) == canonical(source_book()), 'R5 preparation runtime/DAG differs')
    sources = {name: source(root / item['archive_root'], item['pin'], item['freeze_name'])
               for name, item in source_book().items()}
    prepared = authenticate_history(rt, sources)
    original = sources['c345']
    require(committed_bytes(root, 'jobs.json', members) == source_bytes(original, 'jobs.json')
            and committed_bytes(root, 'original-manifest.json', members) == source_bytes(original, 'manifest.json')
            and manifest['original_jobs_sha256'] == original['members']['jobs.json']
            and manifest['original_manifest_sha256'] == original['members']['manifest.json'], 'R5 original bytes differ')
    fixed = {'schema_version': 1, 'profile': PROFILE, 'status': 'Planned', 'planned_outcomes': 756,
        'imported_raw_objects': 113, 'adjudicated_unknowns': 2, 'inherited_logged_request_intents': 115,
        'new_request_plans': 641, 'original_payload_changed': False, 'automatic_retry': False,
        'held_out': False, 'legal_correctness': None, 'residency_policy_sha256': POLICY_SHA}
    require(all(canonical(manifest.get(k)) == canonical(v) for k, v in fixed.items())
            and manifest['jobs_digest'] == digest(prepared['jobs']) and manifest['plan_digest'] == digest(prepared['plan'])
            and manifest['future_order_digest'] == digest([identity(j) for j in prepared['pending']])
            and canonical(committed_read(root, 'plan.json', members)) == canonical(prepared['plan']), 'R5 plan/counts not rederived')
    expected = {'manifest.json', 'plan.json', 'jobs.json', 'original-manifest.json'}
    for name, item in sources.items():
        expected.update('ancestors/' + name + '/' + n for n in (*item['members'], item['freeze_name']))
    require(set(members) == expected, 'R5 preparation contains unlisted ancestor/artifact')
    prepared.update(root=root, pin=pin, members=members, manifest=manifest)
    revalidate_inputs(prepared)
    require(frozen(root, pin) == members, 'R5 preparation changed while reading')
    exact_tree(root, members)
    return prepared


def measurement_states(kind):
    return {'recorded_generation_wall_seconds': 'unknown' if kind == 'r5_unobserved_r1_intent' else 'measured',
        'request_wall_seconds': 'not_recorded' if kind == 'r5_imported_r1_observation' else
            'unknown' if kind == 'r5_unobserved_r1_intent' else 'measured',
        'observation_retention_wall_seconds': 'not_recorded' if kind == 'r5_imported_r1_observation' else
            'unknown' if kind == 'r5_unobserved_r1_intent' else
            'not_started' if kind == 'r5_unobserved_r4_transport' else 'measured'}


def lineage_origin(prepared, job, item):
    sources, disposition = prepared['sources'], item['disposition']
    r4, r1 = sources['r4'], sources['r1']
    name = response_path(job)
    immediate = {'root': SOURCE_ROOTS['r4'], 'pin': R4_PARENT_PIN,
        'relative_path': name, 'sha256': r4['members'][name], 'run_hash': prepared['r4_run_hash']}
    ultimate = {'root': SOURCE_ROOTS['r1'], 'pin': R1_PARENT_PIN,
        'relative_path': name if disposition == 'r5_imported_r1_observation' else 'attempts.jsonl',
        'sha256': r1['members'][name] if disposition == 'r5_imported_r1_observation' else r1['members']['attempts.jsonl'],
        'run_hash': prepared['r1_run_hash']} if item['ordinal'] <= 45 else immediate
    result = {'kind': disposition, 'profile': PROFILE, 'original_ordinal': item['ordinal'],
        'immediate_ancestor': immediate, 'ultimate_origin': ultimate, 'measurement_states': measurement_states(disposition)}
    if disposition == 'r5_imported_r4_observation':
        result['capture_source'] = {'root': SOURCE_ROOTS['r4'], 'pin': R4_PARENT_PIN,
            **item['row']['observation_capture'], 'run_hash': prepared['r4_run_hash'],
            'request_wall_seconds': item['row']['request_wall_seconds']}
    elif disposition == 'r5_unobserved_r1_intent':
        result['adjudication_sha256'] = ADJ1_SHA
    elif disposition == 'r5_unobserved_r4_transport':
        result.update(adjudication_sha256=ADJ2_SHA, retention_original_initializer_seconds=0.0,
            source_technical_problems=item['row']['technical_problems'], observation_state='unobserved',
            timestamp_semantics='helper finalization, not model completion', cache_semantics='pre-request residence, not prompt cache hit')
    return result


def inherited_row(prepared, job, run_hash):
    item = prepared['inherited'][key(job)]
    source_row, kind = item['row'], item['disposition']
    origin = lineage_origin(prepared, job, item)
    if kind in ('r5_imported_r1_observation', 'r5_imported_r4_observation'):
        return {**source_row, 'run_hash': run_hash, 'origin': origin}
    second = kind == 'r5_unobserved_r4_transport'
    reason = 'interrupted_transport_response_unobserved' if second else 'interrupted_response_unobserved'
    return {**{n: job[n] for n in JOB_METADATA}, **{n: None for n in NULL_FIELDS},
        'run_hash': run_hash, 'generator_id': prepared['runtime'].base.GENERATOR,
        'status': 'failed', 'error': reason, 'complete_generation': False, 'technical_complete': False,
        'technical_problems': [reason], 'primary_success': None, 'deployment_success': False,
        'finished_at': source_row['finished_at'] if second else None,
        'cache_state': source_row['cache_state'] if second else None,
        'wall_seconds': source_row['wall_seconds'] if second else None,
        'request_wall_seconds': source_row['request_wall_seconds'] if second else None,
        'observation_retention_wall_seconds': None, 'citation_metrics': None, 'origin': origin}


def new_origin(prepared, *, retention_started=True):
    states = measurement_states('r5_observation')
    if not retention_started:
        states['observation_retention_wall_seconds'] = 'not_started'
    return {'kind': 'r5_observation', 'profile': PROFILE,
        'continuation_preparation_sha256': prepared['pin'], 'runtime_pin': prepared['runtime'].pin,
        'measurement_states': states, 'residency_policy_sha256': POLICY_SHA}


def new_manifest(prepared):
    rt = prepared['runtime']
    return {'schema_version': 1, 'status': 'Planned', 'producer': PROFILE, 'profile': PROFILE,
        'preparation': str(prepared['root'].resolve()), 'preparation_pin': prepared['pin'],
        'preparation_manifest_sha256': prepared['members']['manifest.json'],
        'runtime_root': str(rt.root.resolve()), 'runtime_pin': rt.pin, 'code': rt.code,
        'ancestor_sources': source_book(), 'original_jobs_digest': digest(prepared['jobs']),
        'plan_digest': digest(prepared['plan']), 'planned_outcomes': 756,
        'imported_raw_objects': 113, 'adjudicated_unknowns': 2, 'new_request_plans': 641,
        'generator': rt.base.GENERATOR, 'generator_digest': rt.base.GENERATOR_DIGEST,
        'options': rt.base.OPTIONS, 'think': False, 'format': 'json',
        'retention_boundary': 'request helper; measured capture/fsync before parse; row wall subtracts measured retention',
        'residency_policy': {'sha256': POLICY_SHA, 'maximum_new_generation_intents_per_residence': 7,
            'historical_observation_policy_changed': False, 'release_wall_outside_generation_wall': True,
            'ram_limit_guaranteed': False}, 'held_out': False, 'legal_correctness': None,
        'full_online_latency_measured': False, 'journal_proves_delivery_or_inference': False}


def inspect_row(prepared, row, job, run_hash):
    if key(job) in prepared['inherited']:
        expected = inherited_row(prepared, job, run_hash)
        require(canonical(row) == canonical(expected), 'Inherited projection/source measurements differ')
        if row['raw_response'] is None:
            return None, [], row['technical_problems']
    else:
        require(row.get('origin') == new_origin(prepared), 'New R5 origin/measurement state differs')
        require(all(type(row.get(n)) in (int, float) and math.isfinite(row[n]) and row[n] >= 0
                    for n in ('request_wall_seconds', 'observation_retention_wall_seconds'))
                and row['request_wall_seconds'] <= row['wall_seconds'] + 1e-9, 'R5 new measured intervals differ')
    validate_observation(prepared['runtime'], row, job, run_hash)
    result = prepared['runtime'].base.inspect_generation_row(row)
    require(canonical(row['citation_metrics']) == canonical(prepared['runtime'].base.citation_metrics(
        result[1], checked_bundle(prepared, job)['passages'])), 'R5 row citation metrics differ')
    return result


def accounting(prepared, rows, intents):
    groups = {}
    unknown_kinds = {'r5_unobserved_r1_intent', 'r5_unobserved_r4_transport'}
    fields = {'recorded_generation_wall_seconds': 'wall_seconds', 'request_wall_seconds': 'request_wall_seconds',
              'measured_initial_retention_wall_seconds': 'observation_retention_wall_seconds'}
    totals = {n: {'known_count': 0, 'unknown_count': 0, 'sum_seconds': 0.0} for n in fields}
    for row in rows:
        kind = row['origin']['kind']
        group = groups.setdefault(kind, {'slots': 0, 'raw_service_objects_observed': 0,
            **{n: {'known_count': 0, 'unknown_count': 0, 'sum_seconds': 0.0} for n in fields}})
        group['slots'] += 1
        group['raw_service_objects_observed'] += type(row.get('raw_response')) is dict
        states = row['origin']['measurement_states']
        for name, field in fields.items():
            state_name = 'observation_retention_wall_seconds' if name == 'measured_initial_retention_wall_seconds' else name
            value = row.get(field)
            known = states[state_name] == 'measured' and type(value) in (int, float) and math.isfinite(value) and value >= 0
            for bucket in (group[name], totals[name]):
                bucket['known_count' if known else 'unknown_count'] += 1
                if known:
                    bucket['sum_seconds'] += value
    imported = [r for r in rows if r['origin']['kind'] != 'r5_observation']
    new = [r for r in rows if r['origin']['kind'] == 'r5_observation']
    return {'profile': PROFILE, 'planned_outcomes': 756, 'accounted_outcome_slots': len(rows),
        'raw_service_objects_observed': sum(type(r.get('raw_response')) is dict for r in rows),
        'imported_raw_objects': sum(type(r.get('raw_response')) is dict for r in imported),
        'new_raw_objects': sum(type(r.get('raw_response')) is dict for r in new),
        'unknown_response_slots': sum(r['origin']['kind'] in unknown_kinds for r in rows),
        'inherited_logged_request_intents': 115, 'new_logged_request_intents': len(intents),
        'logged_request_intents': 115 + len(intents), 'by_observation_origin': groups, 'measurement_fields': totals,
        'request_delivery_or_inference_confirmed_by_journal': False, 'actual_service_calls_or_inference_count': None,
        'overlapping_time_fields_must_not_be_added': True, 'full_online_latency_measured': False}


def completion(prepared, replay, rows, intents):
    newrows = [r for r in rows if r['origin']['kind'] == 'r5_observation']
    return {'status': 'Verified' if len(rows) == 756 else 'Planned', 'run_hash': digest(new_manifest(prepared)),
        **accounting(prepared, rows, intents),
        **read_residency(prepared, replay, newrows, intents, historical_prefix=True),
        'response_hashes': {response_path(r): sha(replay / response_path(r)) for r in rows}}


def validate_replay_archives(prepared, replay, members=None):
    expected = set()
    for name, item in prepared['sources'].items():
        for relative in (*item['members'], item['freeze_name']):
            target = 'ancestors/' + name + '/' + relative
            original = source_bytes(item, relative) if relative in item['members'] else committed_bytes(item['root'], relative)
            require(committed_bytes(replay, target, members) == original, 'Replay ancestor copy differs')
            expected.add(target)
    return expected


def read_replay(prepared, replay, *, complete=False, members=None):
    for name in ('failure.json', 'cleanup-failure.json', 'rejected-freeze.json'):
        require(not exists(replay / name), 'Failed R5 replay requires explicit new continuation/adjudication')
    manifest = new_manifest(prepared)
    require(canonical(committed_read(replay, 'manifest.json', members)) == canonical(manifest), 'R5 replay manifest differs')
    run_hash = digest(manifest)
    intents = [loads(line) for line in committed_bytes(replay, 'attempts.jsonl', members).splitlines()] \
        if exists(replay / 'attempts.jsonl') else []
    require(len(intents) <= 641, 'Too many new R5 intents')
    for index, (entry, job) in enumerate(zip(intents, prepared['pending']), 1):
        require(type(entry) is dict and set(entry) == {'job', 'started_at', 'run_hash', 'new_intent_ordinal', 'original_ordinal'}
                and entry['run_hash'] == run_hash and type(entry['started_at']) is str and entry['started_at']
                and type(entry['new_intent_ordinal']) is int and entry['new_intent_ordinal'] == index
                and type(entry['original_ordinal']) is int and entry['original_ordinal'] == 115 + index
                and canonical(entry['job']) == canonical(identity(job)), 'R5 journal original/new order differs')
    permitted = validate_replay_archives(prepared, replay, members) | {'manifest.json', 'attempts.jsonl', 'freeze.json'}
    intended = {key(e['job']) for e in intents}
    observed, rows, newrows = set(), [], []
    for job in prepared['jobs']:
        name = response_path(job)
        path = safe_member(replay, name)
        if not path.is_file():
            require(key(job) not in prepared['inherited'], 'Inherited R5 slot missing')
            continue
        row = committed_read(replay, name, members)
        if key(job) not in prepared['inherited']:
            require(key(job) in intended, 'New R5 row lacks unique prior intent')
            permitted.add(validate_capture(replay, row, job, run_hash, members))
            observed.add(key(job))
            newrows.append(row)
        inspect_row(prepared, row, job, run_hash)
        rows.append(row)
        permitted.add(name)
    require(observed == intended, 'Unresolved new R5 intent/capture; no automatic retry')
    read_residency(prepared, replay, newrows, intents, members)
    permitted.update(p.relative_to(replay).as_posix() for p in (replay / 'residency').glob('*.json'))
    for path in replay.glob('completion-*.json'):
        require(re.fullmatch(r'completion-[0-9]{3}\.json', path.name), 'Unexpected completion filename')
        count = int(path.stem.split('-')[-1])
        require(count <= len(intents), 'Historical completion ahead of R5 intents')
        prefix = {key(j) for j in prepared['pending'][:count]}
        historical = [r for r in rows if key(r) in prepared['inherited'] or key(r) in prefix]
        require(canonical(committed_read(replay, path.name, members))
                == canonical(completion(prepared, replay, historical, intents[:count])), 'Historical R5 completion differs')
        permitted.add(path.name)
    for path in replay.rglob('*'):
        require(not path.is_symlink() and (path.is_dir() or path.is_file()), 'Nonregular replay member')
        if path.is_file():
            require(path.relative_to(replay).as_posix() in permitted, 'Unexpected R5 replay artifact')
    if complete:
        counts = accounting(prepared, rows, intents)
        require(len(rows) == 756 and len(intents) == 641 and counts['raw_service_objects_observed'] == 754
                and counts['imported_raw_objects'] == 113 and counts['unknown_response_slots'] == 2,
                'R5 conditional complete exposure counts differ')
        require({n: v['known_count'] for n, v in counts['measurement_fields'].items()} == {
            'recorded_generation_wall_seconds': 755, 'request_wall_seconds': 711,
            'measured_initial_retention_wall_seconds': 710}, 'R5 conditional measurement denominators differ')
    return manifest, run_hash, rows, intents


def checked_request_inputs(prepared, job):
    for name in ('manifest.json', 'jobs.json', 'plan.json', 'original-manifest.json'):
        committed_bytes(prepared['root'], name, prepared['members'])
    prepared['runtime'].check()
    return checked_bundle(prepared, job)


def copy_replay_ancestors(prepared, output):
    for name, item in prepared['sources'].items():
        for relative in (*item['members'], item['freeze_name']):
            raw = source_bytes(item, relative) if relative in item['members'] else committed_bytes(item['root'], relative)
            write_bytes(output / 'ancestors' / name / relative, raw)


def failure_counts(prepared, output):
    rows, intents = [], []
    for job in prepared['jobs']:
        path = output / response_path(job)
        if path.is_file():
            rows.append(read(path))
    if (output / 'attempts.jsonl').is_file():
        intents = [loads(line) for line in (output / 'attempts.jsonl').read_bytes().splitlines()]
    result = accounting(prepared, rows, intents)
    raw_retained = {key(r) for r in rows if r['origin']['kind'] == 'r5_observation' and type(r.get('raw_response')) is dict}
    captured, nonobjects, forensic = set(), set(), set()
    intended = {key(e['job']) for e in intents}
    for path in (output / 'observations').glob('*.json'):
        value = read(path)
        require(key(value['job']) in intended and value['run_hash'] == digest(new_manifest(prepared))
                and path.name == digest(value['job']) + '.json', 'Unbound failed R5 observation')
        if type(value['raw_response']) is dict:
            captured.add(key(value['job']))
        else:
            nonobjects.add(key(value['job']))
    for path in (output / 'forensics').glob('*.json'):
        value = read(path)
        require(key(value['job']) in intended and value['run_hash'] == digest(new_manifest(prepared))
                and path.name == digest(value['job']) + '.json', 'Unbound failed R5 forensic representation')
        forensic.add(key(value['job']))
    observed = raw_retained | captured
    require(observed <= intended and not observed & nonobjects and not (observed | nonobjects) & forensic,
            'Failed R5 observation classes overlap or lack intents')
    result.update(raw_service_objects_observed=113 + len(observed), new_raw_objects=len(observed),
                  forensic_python_representations_retained=len(forensic),
                  captured_nonobject_json_values=len(nonobjects),
                  unobserved_new_intent_slots=len(intents) - len(observed) - len(forensic) - len(nonobjects),
                  dedicated_pre_derivation_raw_captures=len(captured),
                  unmaterialized_raw_captures=len(captured - raw_retained),
                  measurement_fields_scope='persisted rows only; separate captures can contain further direct measurements',
                  further_unknown_automatically_adjudicated=False)
    return result



def execute(preparation, pin, output, *, runtime_pin, inspect_only=False, limit=0):
    require(type(limit) is int and limit >= 0, 'Nonnegative integer limit required')
    prepared = load_preparation(preparation, pin, runtime_pin=runtime_pin)
    if inspect_only:
        return {'planned_outcomes': 756, 'imported_raw_objects': 113, 'adjudicated_unknowns': 2, 'new_request_plans': 641, 'generation_executed': False,
                'assembly_called': False, 'tokenizer_called': False}
    rt, base = prepared['runtime'], prepared['runtime'].base
    disjoint_output(output, (preparation, rt.root, *[Path(s) for s in SOURCE_ROOTS.values()], *[s['root'] for s in prepared['packs']]))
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
        copy_replay_ancestors(prepared, output)
        for inherited_job in prepared['jobs'][:115]:
            write(output / response_path(inherited_job), inherited_row(prepared, inherited_job, run_hash))
    require(not base.request('/api/ps').get('models'), 'Another resident model exists; queue without eviction')
    executed, owns_model, loop_succeeded = 0, False, False
    prior_intents = [loads(line) for line in (output / 'attempts.jsonl').read_bytes().splitlines()] \
        if (output / 'attempts.jsonl').is_file() else []
    first_ordinal, last_ordinal, block_observed = len(prior_intents) + 1, len(prior_intents), 0
    try:
        with (output / 'attempts.jsonl').open('a') as journal:
            # Published order, no new interleave or policy/seed selection.
            for job in tuple(prepared['pending']):
                path = output / response_path(job)
                if path.is_file():
                    continue
                resident = model_names(base, base.request('/api/ps'))
                require(block_observed or not resident, 'Next block must start without a resident model')
                # Check exact source before recording the intent or asking the service.
                base.assert_model(base.GENERATOR, base.GENERATOR_DIGEST)
                checked_request_inputs(prepared, job)
                prior = [loads(line) for line in (output / 'attempts.jsonl').read_bytes().splitlines()]
                require(len(prior) < 641 and canonical(identity(job)) == canonical(identity(prepared['pending'][len(prior)])),
                        'Request order differs from published jobs')
                require(len(prior) - first_ordinal + 2 <= RESIDENCY_CAP, 'Request intent cap before next send')
                require(not any(key(e['job']) == key(job) for e in prior), 'An intent may never be retried')
                entry = {'job': identity(job), 'started_at': base.now(), 'run_hash': run_hash,
                         'new_intent_ordinal': len(prior) + 1, 'original_ordinal': len(prior) + 116}
                journal.write(canonical(entry) + '\n')
                journal.flush()
                os.fsync(journal.fileno())
                last_ordinal = len(prior) + 1
                # A mutation during fsync creates an unresolved intent, not a
                # request: stop before sending and never retry it silently.
                checked_request_inputs(prepared, job)
                raw, body, error, capture, forensic = None, None, None, None, None
                fatal, request_wall, retention_wall, retention_entered = False, None, 0.0, False
                started = time.perf_counter()
                try:
                    owns_model = True
                    try:
                        raw = base.request('/api/generate', {'model': base.GENERATOR, 'prompt': job['prompt'],
                            'stream': False, 'think': False, 'format': 'json', 'keep_alive': '5m',
                            'options': {**base.OPTIONS, 'seed': job['seed']}})
                    finally:
                        request_wall = time.perf_counter() - started
                    retention_entered, retention_started = True, time.perf_counter()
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
                    observation_retention_wall_seconds=retention_wall if retention_entered else None, finished_at=base.now(),
                    cache_state='resident' if resident else 'cold_load',
                    cost_usd=None, legal_correctness=None, primary_success=None, origin=new_origin(prepared, retention_started=retention_entered))
                if capture:
                    row['observation_capture'] = capture
                if forensic:
                    row['forensic_observation'] = forensic
                if not retention_entered:
                    # The helper returned no object. Do not describe an absent
                    # model response as observed malformed JSON or adjudicate it.
                    citations, problems = [], ['runner_failure', 'service_response_unobserved']
                elif fatal:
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
                inspect_row(prepared, row, job, run_hash)
                if last_ordinal - first_ordinal + 1 == RESIDENCY_CAP:
                    owns_model = False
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
                reason = ('complete' if last_ordinal == 641 else 'partial_stop') if loop_succeeded else 'failure_cleanup'
                release_owned_model(prepared, output, run_hash, first_ordinal, last_ordinal, block_observed, reason)
            except BaseException as exc:
                diagnostic = {'error_type': type(exc).__name__, 'message': str(exc), 'run_hash': run_hash,
                              'phase': 'cleanup', 'automatic_retry': False, 'residency_after_failure': None}
                write(output / 'cleanup-failure.json', diagnostic)
                if not exists(output / 'failure.json'):
                    write(output / 'failure.json', diagnostic)
                raise
    _, _, rows, intents = read_replay(prepared, output)
    revalidate_inputs(prepared)
    receipt = completion(prepared, output, rows, intents)
    path = output / f'completion-{len(intents):03d}.json'
    if exists(path):
        require(canonical(read(path)) == canonical(receipt), 'Existing completion cannot be rewritten')
    else:
        write(path, receipt)
    if len(rows) == 756:
        seal_complete(preparation, pin, output, runtime_pin=runtime_pin)
    return receipt


class _ValidatedRows:
    def __init__(self, rows, jobs, run_hash):
        self.rows = MappingProxyType({key(j): (digest(r), digest(j)) for j, r in zip(jobs, rows)})
        self.run_hash = run_hash


def load_complete_local(preparation, pin, replay, replay_pin, *, runtime_pin):
    prepared = load_preparation(preparation, pin, runtime_pin=runtime_pin)
    members = frozen(replay, replay_pin, ('manifest.json', 'attempts.jsonl', 'completion-641.json'))
    exact_tree(replay, members)
    require({response_path(j) for j in prepared['jobs']} <= members.keys(), 'Missing R5 complete slot membership')
    manifest, run_hash, rows, intents = read_replay(prepared, replay, complete=True, members=members)
    require(canonical(committed_read(replay, 'completion-641.json', members))
            == canonical(completion(prepared, replay, rows, intents)), 'R5 complete receipt differs')
    revalidate_inputs(prepared)
    require(frozen(preparation, pin) == prepared['members'], 'Preparation changed during complete read')
    exact_tree(preparation, prepared['members'])
    require(frozen(replay, replay_pin) == members, 'R5 replay changed during complete read')
    exact_tree(replay, members)
    newrows = [r for r in rows if r['origin']['kind'] == 'r5_observation']
    return {'profile': PROFILE, 'design': prepared['design'], 'jobs': prepared['jobs'], 'manifest': manifest,
        'run_hash': run_hash, 'rows': rows, 'members': members,
        'counts': {**accounting(prepared, rows, intents), **read_residency(prepared, replay, newrows, intents, members)},
        '_validated_rows': _ValidatedRows(rows, prepared['jobs'], run_hash), '_prepared': prepared}


def inspect_technical(row, job, context):
    require(type(context) is dict and context.get('profile') == PROFILE, 'Private R5 context/profile required')
    proof = context.get('_validated_rows')
    require(isinstance(proof, _ValidatedRows) and proof.run_hash == context['run_hash']
            and proof.rows.get(key(job)) == (digest(row), digest(job)), 'Unchanged privately authenticated R5 row/job required')
    return inspect_row(context['_prepared'], row, job, context['run_hash'])


def export_local(context):
    require(type(context) is dict and context.get('profile') == PROFILE
            and type(context.get('jobs')) is list and type(context.get('rows')) is list
            and len(context['jobs']) == len(context['rows']) == 756, 'R5 export exact lists/cardinality')
    result = {n: context[n] for n in ('profile', 'design', 'jobs', 'manifest', 'run_hash', 'rows', 'members', 'counts')}
    result['multilayer_technical_receipts'] = [{'key': [j['case_id'], j['config_id'], j['repetition']],
        'row_digest': digest(r), 'job_digest': digest(j), 'profile': PROFILE, 'origin_digest': digest(r['origin']),
        'measurement_states': r['origin']['measurement_states'], 'inspection': list(inspect_technical(r, j, context))}
        for j, r in zip(context['jobs'], context['rows'])]
    require(len({tuple(r['key']) for r in result['multilayer_technical_receipts']}) == 756, 'R5 receipt identities differ')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    prep = commands.add_parser('prepare')
    prep.add_argument('--output', type=Path, required=True)
    prep.add_argument('--runtime-pin', required=True)
    run = commands.add_parser('run')
    run.add_argument('--output', type=Path, required=True)
    run.add_argument('--inspect-only', action='store_true')
    run.add_argument('--limit', type=int, default=0)
    for name in ('inspect', 'export-local'):
        sub = commands.add_parser(name)
        sub.add_argument('--replay', type=Path, required=True)
        sub.add_argument('--replay-pin', required=True)
    for name, sub in commands.choices.items():
        if name != 'prepare':
            sub.add_argument('--preparation', type=Path, required=True)
            sub.add_argument('--pin', required=True)
            sub.add_argument('--runtime-pin', required=True)
    args = parser.parse_args()
    if args.command == 'prepare':
        value = {'preparation_pin': prepare(args.runtime_pin, args.output), 'generation_executed': False}
    elif args.command == 'run':
        value = execute(args.preparation, args.pin, args.output, runtime_pin=args.runtime_pin,
                        inspect_only=args.inspect_only, limit=args.limit)
    else:
        ctx = load_complete_local(args.preparation, args.pin, args.replay, args.replay_pin, runtime_pin=args.runtime_pin)
        value = export_local(ctx) if args.command == 'export-local' else ctx['counts']
    print(json.dumps(value, ensure_ascii=True, allow_nan=False))


if __name__ == '__main__':
    main()
