"""Fresh-only AJ01 four-arm extraction coordinator on authenticated page inputs.

Preparing a plan does not execute a converter. Running requires an explicitly
scheduled CPU slot. Scores concern the common adapted page, never legal truth.
"""

import argparse
import base64
import contextlib
import datetime
import hashlib
import importlib
import importlib.metadata
import io
import itertools
import json
import math
import os
import signal
import subprocess
import sys
import time
import traceback
from pathlib import Path, PurePosixPath

ENGINES = ('poppler', 'tesseract', 'markitdown', 'docling')
TIMEOUT_SECONDS = 180
RENDER_TIMEOUT_SECONDS = 60
MAX_ALIGNMENT_CELLS = 4_000_000
EVALUATOR_MODULES = ('evaluate_legal_extraction_page', 'legal_extraction_metrics',
                     'legal_extraction_critical_units', 'legal_extraction_markdown_projection',
                     'legal_extraction_aggregation', 'markdown_it', 'mdurl')
ROOT = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico')
INTERPRETERS = {
    'adapter': '/home/mark/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3',
    'markitdown': str(ROOT / 'tools/markitdown-env/bin/python'),
    'other': '/mnt/ssd/Atenex/Atenex_nova/backend/.venv-context/bin/python',
}
# Installed in the adapter interpreter after its 2026-11-11 reinstall. The protocol names
# pypdf 6.10.0; the replacement is declared in the manifest before any result exists.
LIBRARY_VERSIONS = {'pypdf': '6.21.4', 'Pillow': '13.0.0'}
PROTOCOL_ADAPTER_VERSIONS = {'pypdf': '6.10.0'}


class IntegrityError(ValueError):
    """Pinned bytes, identity or a typed observation cannot be trusted."""


class UnreapedChildError(IntegrityError):
    """A child may remain alive; stop the whole pipeline without another launch."""


def sha_bytes(value):
    return hashlib.sha256(value).hexdigest()


def file_sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _hex(value):
    return type(value) is str and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


def _identifier(value):
    return (type(value) is str and 0 < len(value) <= 100
            and all(c.isascii() and (c.isalnum() or c in '_-') for c in value))


def strict_json(data):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise IntegrityError('Duplicate JSON key')
            result[key] = value
        return result

    def finite_float(value):
        number = float(value)
        if not math.isfinite(number):
            raise IntegrityError('Nonfinite JSON number')
        return number

    def invalid(value):
        raise IntegrityError('Nonstandard JSON constant: ' + value)

    value = json.loads(data, object_pairs_hook=pairs, parse_float=finite_float, parse_constant=invalid)
    # Scalar Unicode and finite recursive JSON, including numbers hidden in extras.
    json.dumps(value, ensure_ascii=False, allow_nan=False).encode('utf-8', 'strict')
    return value


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=True, allow_nan=False, sort_keys=True, indent=2) + '\n').encode()


def digest(value):
    return sha_bytes(json_bytes(value))


def write_bytes(path, data):
    path = Path(path)
    with path.open('xb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def write_json(path, value):
    write_bytes(path, json_bytes(value))


def _relative(value):
    if type(value) is not str:
        raise IntegrityError('Member path must be a string')
    path = PurePosixPath(value)
    if (not value or path.is_absolute() or '..' in path.parts or '.' in path.parts
            or path.as_posix() != value or '\\' in value):
        raise IntegrityError('Unsafe frozen member path')
    return path


def member_path(root, name):
    path = Path(root) / _relative(name)
    cursor = path
    while cursor != Path(root):
        if cursor.is_symlink():
            raise IntegrityError('Symlink in frozen member')
        cursor = cursor.parent
    if not path.resolve().is_relative_to(Path(root).resolve()):
        raise IntegrityError('Member escapes root')
    return path


def authenticate(root, pin, *, required=(), complete=True):
    root = Path(root).absolute()
    if root.is_symlink() or not root.is_dir() or not _hex(pin):
        raise IntegrityError('Invalid frozen root or pin')
    freeze_path = member_path(root, 'freeze.json')
    raw = freeze_path.read_bytes()
    if sha_bytes(raw) != pin:
        raise IntegrityError('Freeze pin differs')
    freeze = strict_json(raw)
    files = freeze.get('files') if type(freeze) is dict else None
    if type(files) is not dict or not files:
        raise IntegrityError('Frozen member map required')
    for name, expected in files.items():
        _relative(name)
        if name == 'freeze.json' or not _hex(expected):
            raise IntegrityError('Invalid frozen member identity')
    if not set(required) <= set(files):
        raise IntegrityError('Required member is not frozen')
    actual = set()
    for path in root.rglob('*'):
        if path.is_symlink():
            raise IntegrityError('Frozen tree contains a symlink')
        if path.is_file():
            actual.add(path.relative_to(root).as_posix())
    if actual != set(files) | {'freeze.json'}:
        raise IntegrityError('Frozen tree has missing or additional files')
    checked = set(files) if complete else set(required)
    for name in checked:
        if file_sha(member_path(root, name)) != files[name]:
            raise IntegrityError('Frozen member hash differs: ' + name)
    return {'root': str(root), 'pin': pin, 'files': files,
            'required': list(required), 'complete_hash_validation': complete}


def read_member(binding, name):
    if name not in binding['files']:
        raise IntegrityError('Read outside authenticated member map')
    raw = member_path(binding['root'], name).read_bytes()
    if sha_bytes(raw) != binding['files'][name]:
        raise IntegrityError('Member changed before parsing')
    return raw


def read_json(binding, name):
    return strict_json(read_member(binding, name))


def reauthenticate(binding):
    current = authenticate(binding['root'], binding['pin'], required=binding['required'],
                           complete=binding['complete_hash_validation'])
    if current != binding:
        raise IntegrityError('Dependency binding changed')


def freeze_tree(root):
    root = Path(root)
    if (root / 'freeze.json').exists() or (root / 'freeze.json').is_symlink():
        raise IntegrityError('Refusing to overwrite a freeze')
    if any(p.is_symlink() for p in root.rglob('*')):
        raise IntegrityError('Cannot freeze a symlink')
    files = {p.relative_to(root).as_posix(): file_sha(p) for p in sorted(root.rglob('*')) if p.is_file()}
    write_json(root / 'freeze.json', {'files': files})
    return file_sha(root / 'freeze.json')


def _fresh_output(output, protected):
    output = Path(output).absolute()
    if output.exists() or output.is_symlink():
        raise IntegrityError('Output must be fresh; no automatic resume/retry')
    for root in protected:
        root = Path(root).resolve()
        target = output.resolve()
        if target == root or target.is_relative_to(root) or root.is_relative_to(target):
            raise IntegrityError('Output overlaps an input')
    cursor = output.parent
    while cursor != cursor.parent:
        if cursor.is_symlink():
            raise IntegrityError('Output parent is a symlink')
        cursor = cursor.parent
    output.mkdir(parents=True, exist_ok=False)
    return output


def library_fingerprints():
    result = {}
    for name, expected in LIBRARY_VERSIONS.items():
        dist = importlib.metadata.distribution(name)
        if dist.version != expected:
            raise IntegrityError('Unpinned adapter library: ' + name)
        files = {}
        for relative in dist.files or []:
            if str(relative).endswith(('.py', '.so')):
                path = Path(dist.locate_file(relative)).resolve()
                if not path.is_relative_to(Path(sys.prefix).resolve()):
                    raise IntegrityError('Adapter library outside its interpreter prefix')
                files[str(path)] = file_sha(path)
        if not files:
            raise IntegrityError('Adapter library code fingerprint unavailable')
        result[name] = {'version': expected, 'files': files}
    return result


def check_fingerprints(libraries):
    for record in libraries.values():
        for path, expected in record['files'].items():
            if file_sha(path) != expected:
                raise IntegrityError('Installed adapter library changed')


def worker_fingerprints(binding):
    sources = read_json(binding, 'installed-api-sources.json')['files']
    tools = read_json(binding, 'native-tools.json')
    result = dict(sources)
    for name, record in tools.items():
        if str(Path(name).resolve()) != record['resolved']:
            raise IntegrityError('Native executable resolution differs')
        result[record['resolved']] = record['sha256']
    for path, expected in result.items():
        if not _hex(expected) or file_sha(path) != expected:
            raise IntegrityError('Installed worker/native fingerprint differs')
    return result


@contextlib.contextmanager
def evaluator(binding):
    """No editable module or installed Markdown fallback is accepted."""
    root = Path(binding['root']).resolve()
    previous_path = list(sys.path)
    names_before = set(sys.modules)

    def selected(name):
        return any(name == prefix or name.startswith(prefix + '.') for prefix in EVALUATOR_MODULES)

    def check_origins():
        origins = {}
        for name, module in tuple(sys.modules.items()):
            if not selected(name):
                continue
            location = getattr(module, '__file__', None)
            if not location or not Path(location).resolve().is_relative_to(root):
                raise IntegrityError('Evaluator import outside authenticated runtime: ' + name)
            relative = Path(location).resolve().relative_to(root).as_posix()
            if relative not in binding['files'] or file_sha(location) != binding['files'][relative]:
                raise IntegrityError('Evaluator import is not a frozen member: ' + name)
            origins[name] = {'path': str(Path(location).resolve()), 'sha256': binding['files'][relative]}
        return origins

    try:
        check_origins()
        sys.path[:0] = [str(root / 'code/scripts'), str(root / 'code/vendor')]
        api = importlib.import_module('evaluate_legal_extraction_page')
        aggregation = importlib.import_module('legal_extraction_aggregation')
        check_origins()
        yield api.evaluate_extraction_page, aggregation.aggregate_extraction_counts, check_origins
        check_origins()
        reauthenticate(binding)
    finally:
        sys.path[:] = previous_path
        for name in set(sys.modules) - names_before:
            if selected(name):
                del sys.modules[name]


def build_pages(reference, source_key, selection):
    if type(reference.get('pages')) is not list or not reference['pages']:
        raise IntegrityError('Explicit nonempty reference page list required')
    if type(source_key) is not list or len({k['page_id'] for k in source_key}) != len(source_key):
        raise IntegrityError('Duplicate/invalid source key')
    keyed = {k['page_id']: k for k in source_key}
    chosen = selection['selected_pages']
    if len({p['anchor_id'] for p in chosen}) != len(chosen):
        raise IntegrityError('Selection has duplicate anchors')
    by_anchor = {p['anchor_id']: p for p in chosen}
    pages = []
    for ref in reference['pages']:
        if not _identifier(ref['page_id']):
            raise IntegrityError('Unsafe page identifier')
        key = keyed.get(ref['page_id'])
        if key is None or ref['anchor_id'] not in by_anchor:
            raise IntegrityError('Reference missing from source key/selection')
        selected = by_anchor[ref['anchor_id']]
        for field in ('page_id', 'anchor_id', 'source_path', 'source_sha256', 'physical_pdf_page'):
            if ref[field] != key[field]:
                raise IntegrityError('Reference/source-key identity differs: ' + field)
        if (not _hex(ref['anchor_id']) or not _hex(ref['source_sha256'])
                or type(ref['physical_pdf_page']) is not int or ref['physical_pdf_page'] < 1
                or type(ref['source_path']) is not str or not Path(ref['source_path']).is_absolute()):
            raise IntegrityError('Invalid source page locator')
        expected = {'document_id': key['document_id'], 'anchor_id': key['anchor_id'],
                    'source_path': key['source_path'], 'source_sha256': key['source_sha256'],
                    'page': key['physical_pdf_page'], 'partition': key['partition'],
                    'confirmed_stratum': key['stratum']}
        if any(selected.get(k) != v for k, v in expected.items()):
            raise IntegrityError('Selection/source-key fields differ')
        minimal_ref = {k: ref[k] for k in ('page_id', 'source_sha256', 'canonical_text',
                                         'whole_page_primary_text_eligible', 'evaluation_critical_units')}
        if type(minimal_ref['whole_page_primary_text_eligible']) is not bool:
            raise IntegrityError('Reference eligibility must remain explicitly boolean')
        pages.append({'page_id': key['page_id'], 'anchor_id': key['anchor_id'],
                      'document_id': key['document_id'], 'source_path': key['source_path'],
                      'source_sha256': key['source_sha256'], 'physical_pdf_page': key['physical_pdf_page'],
                      'partition': key['partition'], 'stratum': key['stratum'], 'reference': minimal_ref})
    if len({p['page_id'] for p in pages}) != len(pages) or set(keyed) != {p['page_id'] for p in pages}:
        raise IntegrityError('Page IDs/source key are not a complete unique reference binding')
    return pages


def build_jobs(pages):
    jobs = []
    for index, page in enumerate(pages):
        ordered = ENGINES[index % 4:] + ENGINES[:index % 4]
        for engine in ordered:
            jobs.append({'ordinal': len(jobs) + 1, 'page_id': page['page_id'], 'engine': engine,
                         'anchor_id': page['anchor_id'], 'source_sha256': page['source_sha256'],
                         'physical_pdf_page': page['physical_pdf_page']})
    return jobs


def prepare(*, reference_root, reference_pin, selection_root, selection_pin,
            source_key_root, source_key_pin, protocol_root, protocol_pin,
            worker_root, worker_pin, evaluator_root, evaluator_pin, output,
            interpreters=None):
    """Freeze a full source-only schedule; never open a checkpoint or run an arm."""
    specifications = {
        'reference': (reference_root, reference_pin, ('annotations.json',), False),
        'selection': (selection_root, selection_pin, ('selection.json',), False),
        'source_key': (source_key_root, source_key_pin, ('coordinator-key.json',), True),
        'protocol': (protocol_root, protocol_pin, ('protocol.json', 'metrics-contract.json'), False),
        'worker': (worker_root, worker_pin, ('code/scripts/run_legal_extraction_arm.py',
                    'installed-api-sources.json', 'native-tools.json', 'manifest.json',
                    'protocol-deviation.json'), True),
        'evaluator': (evaluator_root, evaluator_pin, ('code/scripts/evaluate_legal_extraction_page.py',
                       'code/scripts/legal_extraction_aggregation.py', 'metrics-contract.json'), True),
    }
    bindings = {name: authenticate(root, pin, required=required, complete=complete)
                for name, (root, pin, required, complete) in specifications.items()}
    protocol = read_json(bindings['protocol'], 'protocol.json')
    if protocol['protocol_id'] != 'AJ01-60-FOUR-NATIVE-PAGES-v1':
        raise IntegrityError('Unsupported extraction protocol')
    if (read_member(bindings['protocol'], 'metrics-contract.json')
            != read_member(bindings['evaluator'], 'metrics-contract.json')):
        raise IntegrityError('Evaluator and protocol scoring contracts differ')
    worker_manifest = read_json(bindings['worker'], 'manifest.json')
    if (type(worker_manifest.get('coordinator_contract_version')) is not int
            or worker_manifest['coordinator_contract_version'] != 2
            or type(worker_manifest.get('threads')) is not int or worker_manifest['threads'] != 1):
        raise IntegrityError('Worker lacks the approved ready/identity protocol')
    pages = build_pages(read_json(bindings['reference'], 'annotations.json'),
                        read_json(bindings['source_key'], 'coordinator-key.json'),
                        read_json(bindings['selection'], 'selection.json'))
    with evaluator(bindings['evaluator']) as (evaluate, aggregate, check_origins):
        planned = [evaluate(p['reference'], None, engine=engine, technical_outcome='not_run',
                            partition=p['partition'], stratum=p['stratum'],
                            max_alignment_cells=MAX_ALIGNMENT_CELLS)
                   for p in pages for engine in ENGINES]
        aggregate([planned[4 * i]['page_plan'] for i in range(len(pages))],
                  [p['aggregation_record'] for p in planned])
        evaluator_origins = check_origins()
    configured = dict(interpreters or INTERPRETERS)
    if set(configured) != set(INTERPRETERS):
        raise IntegrityError('All fixed interpreter roles required')
    interpreter_bindings = {name: {'path': str(Path(path).absolute()),
                                  'resolved': str(Path(path).resolve()), 'sha256': file_sha(Path(path))}
                            for name, path in configured.items()}
    libraries = library_fingerprints()
    native = worker_fingerprints(bindings['worker'])
    manifest = {
        'schema_version': 1, 'profile': 'AJ01_FIXED_FOUR_ARMS_V1', 'bindings': bindings,
        'coordinator_sha256': file_sha(__file__), 'interpreters': interpreter_bindings,
        'adapter_libraries': libraries, 'worker_installed_fingerprints': native,
        'max_alignment_cells': MAX_ALIGNMENT_CELLS,
        'watchdogs': {'initialization_seconds': TIMEOUT_SECONDS, 'post_ready_seconds': TIMEOUT_SECONDS,
                      'render_seconds': RENDER_TIMEOUT_SECONDS},
        'engine_order_policy': 'Page index rotates the same fixed four arms; no outcome/stratum routing',
        'worker_lifecycle': 'Fresh process per engine/page cell; no cold-OS-cache claim',
        'protocol_deviations_declared_before_results': [
            'Fresh worker per cell replaces persistent per-arm reuse; initialization is measured separately.',
            'Deterministic page-index rotation replaces the original fixed arm order.',
            'Adapter libraries ' + ', '.join(f'{n} {v}' for n, v in LIBRARY_VERSIONS.items())
            + ' replace protocol ' + ', '.join(f'{n} {v}' for n, v in PROTOCOL_ADAPTER_VERSIONS.items())
            + '; complete RGB identity at 144 and 216 DPI remains the acceptance check.',
            ('Native executables are the ones fingerprinted by the bound worker runtime (native-tools.json); '
             'where they differ from the protocol version strings the worker runtime protocol-deviation.json says so.')],
        'worker_protocol_deviation': read_json(bindings['worker'], 'protocol-deviation.json'),
        'adapter_recipe': 'pypdf' + LIBRARY_VERSIONS['pypdf'] + ' PdfReader(BytesIO(original)).pages[physical-1]; PdfWriter.add_page; write(BytesIO)',
        'adapter_validation': 'Complete RGB identity at 144 and 216 DPI, no crop/resize; original immutable',
        'actual_comparators_executed': False, 'structure_and_order_assessment': 'Planned',
        'scope': 'Fixed adapted single-page engineering extraction; no legal correctness or document-level semantic equivalence',
    }
    for binding in bindings.values():
        reauthenticate(binding)
    check_fingerprints(libraries)
    if worker_fingerprints(bindings['worker']) != native:
        raise IntegrityError('Native dependencies changed during preparation')
    protected = [b['root'] for b in bindings.values()] + [p['source_path'] for p in pages]
    output = _fresh_output(output, protected)
    write_json(output / 'manifest.json', manifest)
    write_json(output / 'pages.json', pages)
    write_json(output / 'jobs.json', build_jobs(pages))
    write_json(output / 'evaluator-import-origins.json', evaluator_origins)
    return freeze_tree(output)


def load_preparation(root, pin):
    binding = authenticate(root, pin, required=('manifest.json', 'pages.json', 'jobs.json'))
    manifest = read_json(binding, 'manifest.json')
    if (type(manifest['schema_version']) is not int or manifest['schema_version'] != 1
            or manifest['profile'] != 'AJ01_FIXED_FOUR_ARMS_V1'
            or manifest['coordinator_sha256'] != file_sha(__file__)
            or manifest['max_alignment_cells'] != MAX_ALIGNMENT_CELLS
            or digest(manifest['watchdogs']) != digest({'initialization_seconds': TIMEOUT_SECONDS,
                                                       'post_ready_seconds': TIMEOUT_SECONDS,
                                                       'render_seconds': RENDER_TIMEOUT_SECONDS})):
        raise IntegrityError('Preparation/profile/code contract differs')
    for dependency in manifest['bindings'].values():
        reauthenticate(dependency)
    pages = build_pages(read_json(manifest['bindings']['reference'], 'annotations.json'),
                        read_json(manifest['bindings']['source_key'], 'coordinator-key.json'),
                        read_json(manifest['bindings']['selection'], 'selection.json'))
    if digest(read_json(binding, 'pages.json')) != digest(pages):
        raise IntegrityError('Prepared pages differ from authenticated inputs')
    jobs = build_jobs(pages)
    if digest(read_json(binding, 'jobs.json')) != digest(jobs):
        raise IntegrityError('Prepared schedule differs')
    for interpreter in manifest['interpreters'].values():
        if (str(Path(interpreter['path']).resolve()) != interpreter['resolved']
                or file_sha(interpreter['path']) != interpreter['sha256']):
            raise IntegrityError('Interpreter identity changed')
    check_fingerprints(manifest['adapter_libraries'])
    if worker_fingerprints(manifest['bindings']['worker']) != manifest['worker_installed_fingerprints']:
        raise IntegrityError('Worker installed fingerprint contract differs')
    reauthenticate(binding)
    return {'binding': binding, 'manifest': manifest, 'pages': pages, 'jobs': jobs}


def process_identity(pid):
    """Linux PID start time plus session/group; no name-based process ownership."""
    text = Path(f'/proc/{pid}/stat').read_text()
    tail = text[text.rfind(')') + 2:].split()
    return {'pid': pid, 'start_ticks': int(tail[19]),
            'pgid': os.getpgid(pid), 'sid': os.getsid(pid)}


def _duration(start, end):
    value = end - start
    if not math.isfinite(value) or value < 0:
        raise IntegrityError('Invalid measured duration')
    return value


def _measurements(value):
    """No absent duration becomes zero; numeric metrics must be finite."""
    if type(value) is dict:
        for key, item in value.items():
            if (key.endswith(('_seconds', '_kib', '_bytes')) and item is not None
                    and (type(item) not in (int, float) or not math.isfinite(item) or item < 0)):
                raise IntegrityError('Invalid measured field: ' + key)
            _measurements(item)
    elif type(value) is list:
        for item in value:
            _measurements(item)


def memory_stdin(payload):
    """Complete child input in an anonymous memory file positioned at zero.

    A stdin pipe fed by communicate(input=..., timeout=...) is not resumed by the retried
    call: bytes beyond the pipe buffer are never written and the child never sees EOF.
    """
    stream = os.fdopen(os.memfd_create('aj01-child-stdin'), 'w+b')
    try:
        stream.write(payload)
        stream.flush()
        stream.seek(0)
    except BaseException:
        stream.close()
        raise
    return stream


class ChildRunner:
    """One child/session at a time; raw streams pre-exist but are never inferred text."""

    def __init__(self, journal, *, popen=None, identity=None, killpg=None,
                 clock_ns=None, environment=None):
        self.journal = journal
        self.popen = popen or subprocess.Popen
        self.identity = identity or process_identity
        self.killpg = killpg or os.killpg
        self.clock_ns = clock_ns or time.monotonic_ns
        self.environment = dict(environment or os.environ)
        self.intents = []

    def _intent(self, record):
        value = {**record, 'ordinal': len(self.intents) + 1,
                 'logged_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                 'logged_monotonic_ns': self.clock_ns(),
                 'meaning': 'Durable intent before Popen; does not prove spawn or conversion.'}
        self.journal.write(json_bytes(value).rstrip(b'\n').replace(b'\n', b' ') + b'\n')
        self.journal.flush()
        os.fsync(self.journal.fileno())
        self.intents.append(value)

    def _stop_owned(self, child, launch_identity, result):
        if child.poll() is not None:
            child.wait()
            result['killpg_sent'] = False
            result['termination_verified'] = True
            return
        try:
            current = self.identity(child.pid)
        except (OSError, ValueError, KeyError) as exc:
            if child.poll() is not None:
                child.wait()
                result['termination_verified'] = True
                return
            raise UnreapedChildError('Child identity unavailable; no group was killed') from exc
        if child.poll() is not None:
            child.wait()
            result['termination_verified'] = True
            return
        if (current != launch_identity or current['pgid'] != child.pid
                or current['sid'] != child.pid):
            raise UnreapedChildError('Child process identity changed; no unproven group will be killed')
        try:
            self.killpg(child.pid, signal.SIGKILL)
        except OSError as exc:
            if child.poll() is not None:
                child.wait()
                result['termination_verified'] = True
                return
            raise UnreapedChildError('Owned child could not be stopped; no new launch is safe') from exc
        result['killpg_sent'] = True
        try:
            child.wait(timeout=10)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise UnreapedChildError('Owned child could not be reaped; no further process may start') from exc
        if child.poll() is None:
            raise UnreapedChildError('Child termination is still unverified')
        result['termination_verified'] = True

    def _ready(self, output, result, child, started, engine, expected_input):
        if result['ready'] is not None:
            return
        path = output / 'worker' / 'ready.json'
        if path.is_symlink():
            raise IntegrityError('Symlink ready receipt')
        if not path.is_file():
            return
        try:
            ready = strict_json(path.read_bytes())
        except (ValueError, UnicodeError):
            result['ready_parse_attempts'] += 1
            return
        if (type(ready) is not dict
                or set(ready) != {'schema_version', 'engine', 'input_pdf_sha256', 'pid', 'ready_monotonic_ns'}
                or type(ready['schema_version']) is not int or ready['schema_version'] != 1
                or ready['engine'] != engine or ready['input_pdf_sha256'] != expected_input
                or type(ready['pid']) is not int or ready['pid'] != child.pid
                or type(ready['ready_monotonic_ns']) is not int
                or not started <= ready['ready_monotonic_ns'] <= self.clock_ns()):
            raise IntegrityError('Ready receipt identity/clock differs')
        result['ready'] = ready
        result['initialization_wall_seconds'] = _duration(started, ready['ready_monotonic_ns']) / 1e9

    def execute(self, argv, payload, output, *, phase, page_id, engine=None,
                expected_input=None):
        output = Path(output)
        output.mkdir(parents=True, exist_ok=False)
        stdout_path, stderr_path = output / 'stdout.bin', output / 'stderr.bin'
        result = {'argv': list(argv), 'phase': phase, 'page_id': page_id, 'engine': engine,
                  'input_sha256': sha_bytes(payload), 'spawn_confirmed': False,
                  'pid': None, 'process_identity': None, 'ready': None,
                  'ready_parse_attempts': 0, 'timeout_stage': None, 'aborted': False,
                  'killpg_sent': False, 'exit_code': None, 'exception': None,
                  'termination_verified': False,
                  'initialization_wall_seconds': None, 'post_ready_wall_seconds': None,
                  'supervisor_wall_seconds': None, 'automatic_retry': False}
        self._intent({k: result[k] for k in ('argv', 'phase', 'page_id', 'engine', 'input_sha256')})
        result['intent_ordinal'] = len(self.intents)
        started = self.clock_ns()
        result['started_monotonic_ns'] = started
        child = None
        identity = None
        try:
            with (stdout_path.open('xb') as stdout, stderr_path.open('xb') as stderr,
                  memory_stdin(payload) as stdin):
                try:
                    child = self.popen(argv, stdin=stdin, stdout=stdout, stderr=stderr,
                                       env=self.environment, start_new_session=True, shell=False)
                    result.update(spawn_confirmed=True, pid=child.pid)
                    identity = self.identity(child.pid)
                    if identity['pgid'] != child.pid or identity['sid'] != child.pid:
                        raise IntegrityError('New child is not leader of its private session/group')
                    result['process_identity'] = identity
                    while True:
                        if phase == 'worker':
                            self._ready(output, result, child, started, engine, expected_input)
                        now = self.clock_ns()
                        origin = result['ready']['ready_monotonic_ns'] if result['ready'] else started
                        limit = TIMEOUT_SECONDS if phase == 'worker' else RENDER_TIMEOUT_SECONDS
                        remaining = limit - _duration(origin, now) / 1e9
                        if remaining <= 0:
                            result['timeout_stage'] = ('post_ready' if result['ready'] else 'initialization') if phase == 'worker' else 'render'
                            self._stop_owned(child, identity, result)
                            break
                        try:
                            child.communicate(timeout=min(.05, remaining))
                            if phase == 'worker':
                                self._ready(output, result, child, started, engine, expected_input)
                            break
                        except subprocess.TimeoutExpired:
                            continue
                    result['exit_code'] = child.returncode
                    result['termination_verified'] = child.poll() is not None
                except (KeyboardInterrupt, SystemExit) as exc:
                    result['aborted'] = True
                    result['exception'] = {'type': type(exc).__name__, 'message': str(exc)}
                    if child is not None:
                        self._stop_owned(child, identity, result)
                        result['exit_code'] = child.returncode
                except Exception as exc:  # preserve every supervised failure before scoring
                    result['exception'] = {'type': type(exc).__name__, 'message': str(exc),
                                           'traceback': traceback.format_exc()}
                    if isinstance(exc, UnreapedChildError):
                        raise
                    if child is not None:
                        self._stop_owned(child, identity, result)
                        result['exit_code'] = child.returncode
                finally:
                    stdout.flush()
                    stderr.flush()
                    os.fsync(stdout.fileno())
                    os.fsync(stderr.fileno())
        finally:
            ended = self.clock_ns()
            result['ended_monotonic_ns'] = ended
            result['supervisor_wall_seconds'] = _duration(started, ended) / 1e9
            if result['ready']:
                result['post_ready_wall_seconds'] = _duration(result['ready']['ready_monotonic_ns'], ended) / 1e9
            result['stdout_sha256'] = file_sha(stdout_path) if stdout_path.is_file() else None
            result['stderr_sha256'] = file_sha(stderr_path) if stderr_path.is_file() else None
            _measurements(result)
            write_json(output / 'command.json', result)
        return result


def check_adapter_origins(libraries):
    allowed = {path: pin for record in libraries.values() for path, pin in record['files'].items()}
    origins = {}
    for name, module in tuple(sys.modules.items()):
        if name in ('pypdf', 'PIL') or name.startswith(('pypdf.', 'PIL.')):
            path = getattr(module, '__file__', None)
            if path is None or str(Path(path).resolve()) not in allowed or file_sha(path) != allowed[str(Path(path).resolve())]:
                raise IntegrityError('Adapter import outside pinned package files')
            origins[name] = {'path': str(Path(path).resolve()), 'sha256': file_sha(path)}
    return origins


def adapt_page(page, libraries):
    from pypdf import PdfReader, PdfWriter

    check_adapter_origins(libraries)
    source = Path(page['source_path'])
    if source.is_symlink():
        raise IntegrityError('Source PDF is a symlink')
    started = time.perf_counter()
    original = source.read_bytes()
    if sha_bytes(original) != page['source_sha256']:
        raise IntegrityError('Original PDF SHA differs')
    source_auth_wall = _duration(started, time.perf_counter())
    started = time.perf_counter()
    reader = PdfReader(io.BytesIO(original))
    physical = page['physical_pdf_page']
    if not 1 <= physical <= len(reader.pages):
        raise IntegrityError('Physical page outside original PDF')
    writer = PdfWriter()
    writer.add_page(reader.pages[physical - 1])
    buffer = io.BytesIO()
    writer.write(buffer)
    payload = buffer.getvalue()
    if not payload.startswith(b'%PDF-') or len(PdfReader(io.BytesIO(payload)).pages) != 1:
        raise IntegrityError('Adaptation is not a single-page PDF')
    adapter_wall = _duration(started, time.perf_counter())
    check_adapter_origins(libraries)
    if file_sha(source) != page['source_sha256']:
        raise IntegrityError('Original changed during adaptation')
    return original, payload, {'source_auth_wall_seconds': source_auth_wall,
                               'adapter_wall_seconds': adapter_wall}


def validate_pixels(page, original, payload, runner, output, libraries):
    checks = []
    started = time.perf_counter()
    for dpi in (144, 216):
        results = []
        for kind, data, physical in [('original', original, page['physical_pdf_page']), ('virtual', payload, 1)]:
            directory = output / f'{dpi}-{kind}'
            command = runner.execute(['/usr/bin/pdftoppm', '-f', str(physical), '-l', str(physical),
                                      '-r', str(dpi), '-singlefile', '-png', '-'], data, directory,
                                     phase='adapter_render', page_id=page['page_id'])
            if command['aborted']:
                raise KeyboardInterrupt('Adapter renderer interrupted; no engine observation exists')
            if (not command['spawn_confirmed'] or command['exit_code'] != 0
                    or command['timeout_stage'] or command['aborted'] or command['exception']):
                raise IntegrityError('Adapter validation renderer did not complete')
            results.append(rgb_identity((directory / 'stdout.bin').read_bytes(), libraries))
        if results[0] != results[1]:
            raise IntegrityError('Original/adapted complete RGB page differs')
        checks.append({'dpi': dpi, 'original': results[0], 'virtual': results[1], 'pixel_identical': True})
    check_adapter_origins(libraries)
    return {'checks': checks, 'adapter_validation_render_wall_seconds': _duration(started, time.perf_counter()),
            'scope': 'Complete RGB equality at two resolutions; not PDF object/document semantic equivalence.'}


def rgb_identity(raw, libraries):
    from PIL import Image

    check_adapter_origins(libraries)
    with Image.open(io.BytesIO(raw)) as image:
        rgb = image.convert('RGB')
        result = {'size': list(rgb.size), 'rgb_sha256': sha_bytes(rgb.tobytes())}
    check_adapter_origins(libraries)
    return result


def _output_json(root, name, binding=None):
    return read_json(binding, name) if binding else strict_json(member_path(root, name).read_bytes())


def _output_bytes(root, name, binding=None):
    return read_member(binding, name) if binding else member_path(root, name).read_bytes()


def retained_input(root, page, binding=None):
    value = _output_json(root, 'pages/' + page['page_id'] + '/input.json', binding)
    for key in ('page_id', 'anchor_id', 'source_sha256', 'physical_pdf_page'):
        if digest(value[key]) != digest(page[key]):
            raise IntegrityError('Persisted input/source identity differs')
    payload = base64.b64decode(value['virtual_pdf_base64'], validate=True)
    if not payload.startswith(b'%PDF-') or sha_bytes(payload) != value['virtual_pdf_sha256']:
        raise IntegrityError('Persisted virtual PDF differs')
    _measurements(value)
    return value, payload


def verify_adapter_receipt(root, page, libraries, binding=None):
    base = 'pages/' + page['page_id']
    receipt = _output_json(root, base + '/adapter-validation.json', binding)
    if type(receipt.get('checks')) is not list or len(receipt['checks']) != 2:
        raise IntegrityError('Both complete-page render comparisons required')
    for check, dpi in zip(receipt['checks'], (144, 216), strict=True):
        original = rgb_identity(_output_bytes(root, f'{base}/{dpi}-original/stdout.bin', binding), libraries)
        virtual = rgb_identity(_output_bytes(root, f'{base}/{dpi}-virtual/stdout.bin', binding), libraries)
        if (type(check.get('dpi')) is not int or check['dpi'] != dpi
                or check.get('pixel_identical') is not True or original != virtual
                or digest(check['original']) != digest(original) or digest(check['virtual']) != digest(virtual)):
            raise IntegrityError('Retained adapter RGB identity differs')
    _measurements(receipt)


def verify_commands(root, prepared, binding=None):
    """Every direct child has exactly one durable intent and authenticated raw streams."""
    root = Path(root)
    raw_journal = _output_bytes(root, 'journal.jsonl', binding)
    if raw_journal and not raw_journal.endswith(b'\n'):
        raise IntegrityError('Interrupted journal line')
    intents = [strict_json(line) for line in raw_journal.splitlines()]
    commands = []
    command_names = [p.relative_to(root).as_posix() for p in root.rglob('command.json')
                     if '/worker/' not in p.relative_to(root).as_posix()]
    pages = {p['page_id']: p for p in prepared['pages']}
    jobs = {(j['page_id'], j['engine']): j for j in prepared['jobs']}
    seen_workers = set()
    for name in command_names:
        command = _output_json(root, name, binding)
        if type(command.get('intent_ordinal')) is not int or not 1 <= command['intent_ordinal'] <= len(intents):
            raise IntegrityError('Command has no exact journal ordinal')
        intent = intents[command['intent_ordinal'] - 1]
        if type(intent.get('ordinal')) is not int or intent['ordinal'] != command['intent_ordinal']:
            raise IntegrityError('Journal ordinal differs')
        fields = ('argv', 'phase', 'page_id', 'engine', 'input_sha256')
        if digest({k: intent[k] for k in fields}) != digest({k: command[k] for k in fields}):
            raise IntegrityError('Command and durable intent differ')
        if command['page_id'] not in pages:
            raise IntegrityError('Unplanned command page')
        page = pages[command['page_id']]
        input_record, _ = retained_input(root, page, binding)
        if command['phase'] == 'worker':
            key = (page['page_id'], command['engine'])
            if key not in jobs or key in seen_workers:
                raise IntegrityError('Unplanned/repeated worker invocation')
            seen_workers.add(key)
            job = jobs[key]
            expected_name = f"cells/{job['ordinal']:04d}-{job['engine']}/command.json"
            role = 'markitdown' if job['engine'] == 'markitdown' else 'other'
            expected_argv = [prepared['manifest']['interpreters'][role]['path'], '-I', '-B',
                             str(Path(prepared['manifest']['bindings']['worker']['root']) / 'code/scripts/run_legal_extraction_arm.py'),
                             '--engine', job['engine'], '--input-sha256', input_record['virtual_pdf_sha256'],
                             '--anchor-id', job['anchor_id'], '--output', str(root / Path(expected_name).parent / 'worker')]
            expected_sha = input_record['virtual_pdf_sha256']
        elif command['phase'] == 'adapter_render' and command['engine'] is None:
            directory = PurePosixPath(name).parent
            label = directory.name
            if label not in ('144-original', '144-virtual', '216-original', '216-virtual'):
                raise IntegrityError('Unexpected adapter render')
            dpi, kind = label.split('-')
            expected_name = f"pages/{page['page_id']}/{label}/command.json"
            physical = page['physical_pdf_page'] if kind == 'original' else 1
            expected_argv = ['/usr/bin/pdftoppm', '-f', str(physical), '-l', str(physical),
                             '-r', dpi, '-singlefile', '-png', '-']
            expected_sha = page['source_sha256'] if kind == 'original' else input_record['virtual_pdf_sha256']
        else:
            raise IntegrityError('Unexpected subprocess phase')
        if name != expected_name or command['argv'] != expected_argv or command['input_sha256'] != expected_sha:
            raise IntegrityError('Invocation differs from the frozen input/schedule')
        for flag in ('spawn_confirmed', 'aborted', 'killpg_sent', 'termination_verified'):
            if type(command[flag]) is not bool:
                raise IntegrityError('Invalid process state type')
        if command['spawn_confirmed'] and not command['termination_verified']:
            raise IntegrityError('A complete run cannot retain an unreaped direct child')
        for clock in ('started_monotonic_ns', 'ended_monotonic_ns'):
            if type(command[clock]) is not int:
                raise IntegrityError('Invalid process clock type')
        if (type(intent['logged_monotonic_ns']) is not int
                or intent['logged_monotonic_ns'] > command['started_monotonic_ns']
                or command['supervisor_wall_seconds'] != _duration(command['started_monotonic_ns'], command['ended_monotonic_ns']) / 1e9):
            raise IntegrityError('Process timing/intention boundary differs')
        for stream in ('stdout', 'stderr'):
            data = _output_bytes(root, str(PurePosixPath(name).parent / (stream + '.bin')), binding)
            if sha_bytes(data) != command[stream + '_sha256']:
                raise IntegrityError('Raw subprocess stream differs')
        _measurements(command)
        commands.append(command)
    if len(commands) != len(intents) or len({c['intent_ordinal'] for c in commands}) != len(intents):
        raise IntegrityError('Orphan/repeated process intent or command')
    commands.sort(key=lambda c: c['intent_ordinal'])
    for before, after in itertools.pairwise(commands):
        if before['ended_monotonic_ns'] > after['started_monotonic_ns']:
            raise IntegrityError('Overlapping direct children violate the resource contract')
    worker_order = [jobs[c['page_id'], c['engine']]['ordinal'] for c in commands if c['phase'] == 'worker']
    if worker_order != sorted(worker_order):
        raise IntegrityError('Worker order differs from the predeclared schedule')
    for index, command in enumerate(commands):
        if command['aborted'] and index != len(commands) - 1:
            raise IntegrityError('A new request followed an explicit abort')
    return commands


def completion_counts(prepared, records, commands, abort):
    return {'planned_slots': len(prepared['jobs']), 'accounted_slots': len(records),
            'logged_process_intents': len(commands),
            'logged_worker_intents': sum(c['phase'] == 'worker' for c in commands),
            'logged_render_intents': sum(c['phase'] == 'adapter_render' for c in commands),
            'worker_spawns_confirmed': sum(c['phase'] == 'worker' and c['spawn_confirmed'] for c in commands),
            'usable_native_serializations': sum(r['serialization_usable'] for r in records),
            'outcomes': {status: sum(r['technical_outcome'] == status for r in records)
                         for status in ('ok', 'ok_empty', 'partial', 'timeout', 'exception', 'aborted',
                                        'not_run', 'invalid_serialization', 'input_integrity_failure')},
            'source_reference_eligible_pages': sum(p['reference']['whole_page_primary_text_eligible'] for p in prepared['pages']),
            'planned_pages': len(prepared['pages']), 'aborted_or_boundary_stop': abort,
            'structure_reading_order_assessed': False, 'no_retries': True}


def inspect_worker(cell, command, job, payload_sha):
    """Authenticate the worker's final stdout pin before reading its outputs."""
    if not command['spawn_confirmed']:
        return None, 'input_integrity_failure', None, 'Required worker interpreter was not observed to spawn'
    if command['aborted']:
        return None, 'aborted', None, 'Coordinator interrupted its own worker'
    if command['timeout_stage']:
        return None, 'timeout', None, 'Worker watchdog expired; partial bytes remain forensic, not promoted'
    if command['exception']:
        return None, 'input_integrity_failure', None, 'Supervisor could not authenticate process/ready boundary'
    try:
        lines = (cell / 'stdout.bin').read_bytes().splitlines()
        if not lines:
            raise IntegrityError('Worker final summary absent')
        summary = strict_json(lines[-1])
        if type(summary) is not dict or set(summary) != {'outcome', 'freeze'} or not _hex(summary['freeze']):
            raise IntegrityError('Invalid worker final stdout summary')
        binding = authenticate(cell / 'worker', summary['freeze'], required=('observation.json',))
        observation = read_json(binding, 'observation.json')
        if (type(observation) is not dict or type(observation['schema_version']) is not int
                or observation['schema_version'] != 2 or observation['engine'] != job['engine']
                or observation['anchor_id'] != job['anchor_id']
                or observation['stream_name'] != job['anchor_id'] + '.pdf'
                or observation['input_pdf_sha256'] != payload_sha or observation['expected_pdf_sha256'] != payload_sha
                or type(observation['serialization_usable']) is not bool
                or observation['technical_outcome'] != summary['outcome']
                or observation['technical_outcome'] not in {'ok', 'ok_empty', 'partial', 'timeout', 'exception',
                                                          'aborted', 'invalid_serialization', 'input_integrity_failure'}
                or observation['automatic_retry'] is not False
                or observation['stratum_or_reference_routing'] is not False):
            raise IntegrityError('Worker observation identity/status differs')
        outcome = observation['technical_outcome']
        if (command['exit_code'] == 0) != (outcome in {'ok', 'ok_empty'}):
            raise IntegrityError('Worker exit status and observation disagree')
        _measurements(observation)
        expected_name = 'native.md' if job['engine'] in {'markitdown', 'docling'} else 'native.txt'
        raw = None
        if observation['native_file'] is not None:
            if observation['native_file'] != expected_name:
                raise IntegrityError('Unexpected native export descriptor')
            raw = read_member(binding, expected_name)
            if sha_bytes(raw) != observation['native_sha256']:
                raise IntegrityError('Native bytes differ from worker descriptor')
        elif observation['native_sha256'] is not None:
            raise IntegrityError('Native hash without an export')
        if command['ready'] is not None:
            ready = read_json(binding, 'ready.json')
            if (digest(ready) != digest(command['ready']) or ready['pid'] != command['pid']
                    or ready['engine'] != job['engine'] or ready['input_pdf_sha256'] != payload_sha
                    or type(ready['ready_monotonic_ns']) is not int
                    or not command['started_monotonic_ns'] <= ready['ready_monotonic_ns'] <= command['ended_monotonic_ns']
                    or command['initialization_wall_seconds'] != _duration(command['started_monotonic_ns'], ready['ready_monotonic_ns']) / 1e9
                    or command['post_ready_wall_seconds'] != _duration(ready['ready_monotonic_ns'], command['ended_monotonic_ns']) / 1e9):
                raise IntegrityError('Retained ready/process timing differs')
        native = None
        if observation['serialization_usable']:
            if command['ready'] is None or outcome in {'input_integrity_failure', 'invalid_serialization'}:
                raise IntegrityError('No authenticated ready/usable serialization boundary')
            if observation['native_file'] != expected_name or raw is None:
                raise IntegrityError('Native text is not the fixed frozen export')
            if job['engine'] in {'poppler', 'tesseract'}:
                command_name = job['engine'] + '-command.json'
                native_command = read_json(binding, command_name)
                if native_command.get('spawn_confirmed') is not True or not (native_command.get('exit_code') == 0 or raw):
                    raise IntegrityError('Precreated native file is not an observed serialization')
                if job['engine'] == 'tesseract' and outcome in {'ok', 'ok_empty'} and 'native.tsv' not in binding['files']:
                    raise IntegrityError('Successful Tesseract observation lacks its fixed TSV export')
            # CRLF and other native bytes survive. No universal-newline read_text.
            native = raw.decode('utf-8', 'strict')
        elif outcome in {'ok', 'ok_empty'}:
            raise IntegrityError('Success cannot lack usable serialization')
        reauthenticate(binding)
        return native, outcome, {'binding': binding, 'observation': observation}, None
    except (OSError, ValueError, TypeError, KeyError, UnicodeError) as exc:
        return None, 'input_integrity_failure', None, 'Untrusted worker receipt: ' + type(exc).__name__ + ': ' + str(exc)


def _environment():
    return {**os.environ, 'CUDA_VISIBLE_DEVICES': '', 'OMP_NUM_THREADS': '1', 'OMP_THREAD_LIMIT': '1',
            'MKL_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1', 'NUMEXPR_NUM_THREADS': '1',
            'HF_HUB_OFFLINE': '1', 'TRANSFORMERS_OFFLINE': '1', 'HF_DATASETS_OFFLINE': '1',
            'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONNOUSERSITE': '1',
            'LD_LIBRARY_PATH': '/mnt/ssd/Atenex/Atenex_nova/backend/.venv-context-runtime/usr/lib'}


def run(preparation, pin, output, *, runner_factory=ChildRunner, adapter=adapt_page,
        pixel_validator=validate_pixels):
    """Attempt the frozen matrix once. Injectable boundaries are for synthetic tests."""
    prepared = load_preparation(preparation, pin)
    manifest, pages, jobs = prepared['manifest'], prepared['pages'], prepared['jobs']
    expected_python = Path(manifest['interpreters']['adapter']['resolved'])
    if Path(sys.executable).resolve() != expected_python:
        raise IntegrityError('Run the coordinator with its pinned adapter interpreter')
    output = _fresh_output(output, [preparation, *(b['root'] for b in manifest['bindings'].values())])
    run_manifest = {'schema_version': 1, 'preparation_root': str(Path(preparation).absolute()),
                    'preparation_pin': pin, 'coordinator_sha256': file_sha(__file__),
                    'scope': manifest['scope'], 'planned_cells': len(jobs),
                    'worker_lifecycle': manifest['worker_lifecycle'], 'engine_order': jobs,
                    'automatic_resume': False, 'automatic_retry': False,
                    'started_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat()}
    write_json(output / 'manifest.json', run_manifest)
    (output / 'pages').mkdir()
    (output / 'cells').mkdir()
    outcomes = {}
    inputs = {}
    abort = False
    with (output / 'journal.jsonl').open('xb') as journal, evaluator(manifest['bindings']['evaluator']) as (evaluate, aggregate, origins):
        runner = runner_factory(journal, environment=_environment())
        for page in pages:
            if abort:
                break
            page_dir = output / 'pages' / page['page_id']
            page_dir.mkdir()
            try:
                check_fingerprints(manifest['adapter_libraries'])
                reauthenticate(manifest['bindings']['worker'])
                if worker_fingerprints(manifest['bindings']['worker']) != manifest['worker_installed_fingerprints']:
                    raise IntegrityError('Installed worker dependencies changed')
                original, payload, measurements = adapter(page, manifest['adapter_libraries'])
                if type(original) is not bytes or type(payload) is not bytes or sha_bytes(original) != page['source_sha256']:
                    raise IntegrityError('Adapter did not return original pinned bytes')
                input_record = {'page_id': page['page_id'], 'anchor_id': page['anchor_id'],
                                'source_sha256': page['source_sha256'], 'physical_pdf_page': page['physical_pdf_page'],
                                'virtual_pdf_sha256': sha_bytes(payload),
                                'virtual_pdf_base64': base64.b64encode(payload).decode('ascii'), **measurements}
                write_json(page_dir / 'input.json', input_record)
                validation = pixel_validator(page, original, payload, runner, page_dir,
                                             manifest['adapter_libraries'])
                write_json(page_dir / 'adapter-validation.json', validation)
                inputs[page['page_id']] = input_record
            except UnreapedChildError as exc:
                write_json(output / 'unreaped-child.json', {'page_id': page['page_id'],
                                                           'message': str(exc), 'completion_frozen': False})
                raise
            except Exception as exc:  # noqa: BLE001 - page-integrity failure cannot become OCR error
                write_json(page_dir / 'failure.json', {'type': type(exc).__name__, 'message': str(exc),
                                                       'traceback': traceback.format_exc()})
                for job in (j for j in jobs if j['page_id'] == page['page_id']):
                    outcomes[(job['page_id'], job['engine'])] = {
                        'technical_outcome': 'input_integrity_failure', 'native': None,
                        'receipt': None, 'reason': 'Source/adaptation validation failed; no engine was routed or retried',
                        'command': None}
                continue
            except KeyboardInterrupt:
                write_json(page_dir / 'aborted.json', {'stage': 'adapter_validation',
                                                       'engine_text_observed': False})
                abort = True
                break
            for job in (j for j in jobs if j['page_id'] == page['page_id']):
                cell = output / 'cells' / f"{job['ordinal']:04d}-{job['engine']}"
                try:
                    for binding in manifest['bindings'].values():
                        reauthenticate(binding)
                    if worker_fingerprints(manifest['bindings']['worker']) != manifest['worker_installed_fingerprints']:
                        raise IntegrityError('Worker dependency changed before invocation')
                    worker = Path(manifest['bindings']['worker']['root']) / 'code/scripts/run_legal_extraction_arm.py'
                    role = 'markitdown' if job['engine'] == 'markitdown' else 'other'
                    interpreter = manifest['interpreters'][role]
                    if file_sha(interpreter['path']) != interpreter['sha256']:
                        raise IntegrityError('Worker interpreter changed before invocation')
                    argv = [interpreter['path'], '-I', '-B', str(worker), '--engine', job['engine'],
                            '--input-sha256', sha_bytes(payload), '--anchor-id', job['anchor_id'],
                            '--output', str(cell / 'worker')]
                    command = runner.execute(argv, payload, cell, phase='worker', page_id=job['page_id'],
                                             engine=job['engine'], expected_input=sha_bytes(payload))
                    if worker_fingerprints(manifest['bindings']['worker']) != manifest['worker_installed_fingerprints']:
                        raise IntegrityError('Worker dependency changed during invocation')
                    native, status, receipt, reason = inspect_worker(cell, command, job, sha_bytes(payload))
                    outcomes[(job['page_id'], job['engine'])] = {
                        'technical_outcome': status, 'native': native, 'receipt': receipt,
                        'reason': reason, 'command': command}
                    abort = command['aborted']
                    if abort:
                        break
                except Exception as exc:  # retain failed boundary and stop new attempts
                    if isinstance(exc, UnreapedChildError):
                        write_json(output / 'unreaped-child.json', {'job': job, 'message': str(exc),
                                                                   'completion_frozen': False})
                        raise
                    write_json(output / 'boundary-failure.json', {'job': job, 'type': type(exc).__name__,
                                                                  'message': str(exc), 'traceback': traceback.format_exc()})
                    outcomes[(job['page_id'], job['engine'])] = {
                        'technical_outcome': 'input_integrity_failure', 'native': None,
                        'receipt': None, 'reason': str(exc), 'command': None}
                    abort = True
                    break
        page_plans, records = [], []
        for page in pages:
            for engine in ENGINES:
                key = (page['page_id'], engine)
                value = outcomes.get(key, {'technical_outcome': 'not_run', 'native': None, 'receipt': None,
                                           'reason': 'No attempt after explicit abort/boundary failure', 'command': None})
                evaluated = evaluate(page['reference'], value['native'], engine=engine,
                                     technical_outcome=value['technical_outcome'], partition=page['partition'],
                                     stratum=page['stratum'], max_alignment_cells=manifest['max_alignment_cells'])
                if engine == ENGINES[0]:
                    page_plans.append(evaluated['page_plan'])
                records.append(evaluated['aggregation_record'])
                write_json(output / 'cells' / (page['page_id'] + '-' + engine + '-evaluation.json'), {
                    'page_id': page['page_id'], 'engine': engine, 'source_sha256': page['source_sha256'],
                    'reference_digest': digest(page['reference']), 'native_observation': value,
                    'evaluation': evaluated})
        write_json(output / 'page-plan.json', page_plans)
        write_json(output / 'matrix.json', records)
        write_json(output / 'aggregate.json', aggregate(page_plans, records))
        write_json(output / 'evaluator-import-origins.json', origins())
        commands = verify_commands(output, prepared)
        counts = completion_counts(prepared, records, commands, abort)
        write_json(output / 'completion.json', counts)
    load_preparation(preparation, pin)
    for input_record in inputs.values():
        if sha_bytes(base64.b64decode(input_record['virtual_pdf_base64'], validate=True)) != input_record['virtual_pdf_sha256']:
            raise IntegrityError('Persisted virtual input differs')
    return freeze_tree(output)


def load_complete(root, pin):
    """Authenticate all retained files and rederive every page score and matrix."""
    binding = authenticate(root, pin, required=('manifest.json', 'completion.json', 'matrix.json', 'page-plan.json', 'aggregate.json'))
    manifest = read_json(binding, 'manifest.json')
    prepared = load_preparation(manifest['preparation_root'], manifest['preparation_pin'])
    if (type(manifest.get('schema_version')) is not int or manifest['schema_version'] != 1
            or manifest['coordinator_sha256'] != file_sha(__file__)
            or type(manifest['planned_cells']) is not int or manifest['planned_cells'] != len(prepared['jobs'])
            or digest(manifest['engine_order']) != digest(prepared['jobs'])
            or manifest['scope'] != prepared['manifest']['scope']
            or manifest['worker_lifecycle'] != prepared['manifest']['worker_lifecycle']
            or manifest['automatic_resume'] is not False or manifest['automatic_retry'] is not False):
        raise IntegrityError('Run manifest differs from the authenticated preparation')
    commands = verify_commands(root, prepared, binding)
    abort = any(c['aborted'] for c in commands) or 'boundary-failure.json' in binding['files'] or any(
        name.endswith('/aborted.json') for name in binding['files'])
    pages, records = [], []
    verified_pages = set()
    with evaluator(prepared['manifest']['bindings']['evaluator']) as (evaluate, aggregate, origins):
        for page in prepared['pages']:
            for engine in ENGINES:
                name = 'cells/' + page['page_id'] + '-' + engine + '-evaluation.json'
                saved = read_json(binding, name)
                if (saved['page_id'] != page['page_id'] or saved['engine'] != engine
                        or saved['source_sha256'] != page['source_sha256']):
                    raise IntegrityError('Saved evaluation identity differs')
                observed = saved['native_observation']
                job = next(j for j in prepared['jobs'] if j['page_id'] == page['page_id'] and j['engine'] == engine)
                if observed['command'] is not None:
                    cell = Path(root) / 'cells' / f"{job['ordinal']:04d}-{engine}"
                    input_record, _ = retained_input(root, page, binding)
                    if page['page_id'] not in verified_pages:
                        verify_adapter_receipt(root, page, prepared['manifest']['adapter_libraries'], binding)
                        verified_pages.add(page['page_id'])
                    command = read_json(binding, cell.relative_to(Path(root)).as_posix() + '/command.json')
                    native, status, receipt, reason = inspect_worker(cell, command, job, input_record['virtual_pdf_sha256'])
                    if digest(observed) != digest({'native': native, 'technical_outcome': status,
                                                  'receipt': receipt, 'reason': reason, 'command': command}):
                        raise IntegrityError('Retained observation differs from authenticated raw')
                elif observed['native'] is not None or observed['technical_outcome'] not in {'not_run', 'input_integrity_failure'}:
                    raise IntegrityError('Unattempted cell acquired observed text/status')
                elif observed['technical_outcome'] == 'not_run' and not abort:
                    raise IntegrityError('Unattempted cell has no explicit abort/boundary evidence')
                elif observed['technical_outcome'] == 'input_integrity_failure':
                    failure_name = 'pages/' + page['page_id'] + '/failure.json'
                    if failure_name not in binding['files']:
                        failure = read_json(binding, 'boundary-failure.json')
                        if digest(failure['job']) != digest(job):
                            raise IntegrityError('Missing page/cell integrity-failure evidence')
                current = evaluate(page['reference'], observed['native'], engine=engine,
                                   technical_outcome=observed['technical_outcome'], partition=page['partition'],
                                   stratum=page['stratum'], max_alignment_cells=MAX_ALIGNMENT_CELLS)
                if digest(current) != digest(saved['evaluation']) or saved['reference_digest'] != digest(page['reference']):
                    raise IntegrityError('Derived page evaluation differs')
                if engine == ENGINES[0]:
                    pages.append(current['page_plan'])
                records.append(current['aggregation_record'])
        if (digest(pages) != digest(read_json(binding, 'page-plan.json'))
                or digest(records) != digest(read_json(binding, 'matrix.json'))
                or digest(aggregate(pages, records)) != digest(read_json(binding, 'aggregate.json'))):
            raise IntegrityError('Complete matrix/aggregation differs')
        if digest(origins()) != digest(read_json(binding, 'evaluator-import-origins.json')):
            raise IntegrityError('Recorded evaluator import origins differ')
    completion = read_json(binding, 'completion.json')
    if digest(completion) != digest(completion_counts(prepared, records, commands, abort)):
        raise IntegrityError('Completion counts differ from authenticated observations/intents')
    for page in prepared['pages']:
        if file_sha(page['source_path']) != page['source_sha256']:
            raise IntegrityError('Original PDF changed')
    reauthenticate(binding)
    return {'manifest': manifest, 'prepared': prepared, 'matrix': records,
            'completion': completion, 'members': binding['files']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    prep = sub.add_parser('prepare')
    for name in ('reference', 'selection', 'source-key', 'protocol', 'worker', 'evaluator'):
        prep.add_argument('--' + name + '-root', type=Path, required=True)
        prep.add_argument('--' + name + '-pin', required=True)
    prep.add_argument('--output', type=Path, required=True)
    for action in ('run', 'inspect'):
        command = sub.add_parser(action)
        command.add_argument('--root', type=Path, required=True)
        command.add_argument('--pin', required=True)
        if action == 'run':
            command.add_argument('--output', type=Path, required=True)
    args = vars(parser.parse_args())
    action = args.pop('action')
    if action == 'prepare':
        print(json.dumps({'preparation_pin': prepare(**args)}))
    elif action == 'run':
        print(json.dumps({'run_pin': run(args['root'], args['pin'], args['output'])}))
    else:
        context = load_complete(args['root'], args['pin'])
        print(json.dumps({'completion': context['completion'], 'verified_members': len(context['members'])}))


if __name__ == '__main__':
    main()
