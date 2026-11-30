"""Weight-free coordinator fixtures. Every process and image decoder is a stub."""

import importlib.metadata
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
import run_legal_extraction_arm as worker
import run_legal_extraction_comparison as c

EVALUATOR_PIN = 'd247b49b2cf6a1dde808c01417f410e48d794e7b6fd7a7639e71e695095e6232'
DEFAULT_EVALUATOR = c.ROOT / 'experiments/extraction-page-evaluator-runtime-v2'


def freeze(root, files):
    root.mkdir(parents=True)
    for name, value in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        c.write_bytes(path, value if type(value) is bytes else c.json_bytes(value))
    return c.freeze_tree(root)


def reseal(root):
    (root / 'freeze.json').unlink()
    return c.freeze_tree(root)


def replace_json(path, value):
    path.write_bytes(c.json_bytes(value))


def small_pdf(label='25-A no', page_count=2):
    """A valid tiny PDF generated with standard-library bytes and exact xref."""
    objects = [b'<< /Type /Catalog /Pages 2 0 R >>', b'']
    page_ids = []
    for index in range(page_count):
        pid, cid = len(objects) + 1, len(objects) + 2
        page_ids.append(pid)
        objects.append(f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 100 100] /Resources << /Font << /F1 {3 + 2 * page_count} 0 R >> >> /Contents {cid} 0 R >>'.encode())
        stream = f'BT /F1 10 Tf 5 50 Td ({label}{index}) Tj ET'.encode()
        objects.append(b'<< /Length ' + str(len(stream)).encode() + b' >>\nstream\n' + stream + b'\nendstream')
    objects[1] = b'<< /Type /Pages /Count ' + str(page_count).encode() + b' /Kids [' + b' '.join(f'{n} 0 R'.encode() for n in page_ids) + b'] >>'
    objects.append(b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>')
    result = b'%PDF-1.4\n'
    offsets = [0]
    for number, item in enumerate(objects, 1):
        offsets.append(len(result))
        result += f'{number} 0 obj\n'.encode() + item + b'\nendobj\n'
    xref = len(result)
    result += f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode()
    result += b''.join(f'{offset:010d} 00000 n \n'.encode() for offset in offsets[1:])
    result += f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode()
    return result


@pytest.fixture
def setup(tmp_path, monkeypatch):
    evaluator_source = Path(__file__).resolve().parents[3] / 'dependencies/evaluator'
    if not evaluator_source.is_dir():
        evaluator_source = DEFAULT_EVALUATOR
    assert c.file_sha(evaluator_source / 'freeze.json') == EVALUATOR_PIN
    evaluator_root = tmp_path / 'evaluator'
    shutil.copytree(evaluator_source, evaluator_root)
    api_source = tmp_path / 'fixture-api.py'
    api_source.write_bytes(b'# synthetic installed API fingerprint\n')
    executable = tmp_path / 'fixture-executable'
    executable.write_bytes(b'synthetic native executable, never launched\n')
    model_fingerprints = {'synthetic_adapter': {'version': 'fixture', 'files': {str(api_source): c.file_sha(api_source)}}}
    monkeypatch.setattr(c, 'library_fingerprints', lambda: model_fingerprints)
    monkeypatch.setattr(c, 'rgb_identity', lambda raw, libraries: {'size': [1, 1], 'rgb_sha256': c.sha_bytes(raw)})
    originals = [tmp_path / 'original-A.pdf', tmp_path / 'original-B.pdf']
    originals[0].write_bytes(small_pdf())
    originals[1].write_bytes(small_pdf('different', 1))
    refs, keys, selected = [], [], []
    for index in range(3):
        source = originals[index == 2]
        document = 'D2' if index == 2 else 'D1'
        physical = 2 if index == 1 else 1
        page_id = f'P{index + 1:03d}'
        anchor = c.sha_bytes(('anchor-' + page_id).encode())
        common = {'page_id': page_id, 'anchor_id': anchor, 'source_path': str(source),
                  'source_sha256': c.file_sha(source), 'physical_pdf_page': physical}
        refs.append({**common, 'canonical_text': '25-A no',
                     'whole_page_primary_text_eligible': index == 0,
                     'evaluation_critical_units': [{
                         'unit_id': 'u1', 'type': 'legal_reference_or_ordinal', 'block_id': 'b1',
                         'raw_char_start': 0, 'raw_char_end': 4, 'quote': '25-A',
                         'context_before': '', 'context_after': ' no', 'scorable': True, 'uncertainty': None}]})
        keys.append({**common, 'document_id': document, 'stratum': 'scanned' if index == 2 else 'digital_simple',
                     'partition': 'adjustment'})
        selected.append({'anchor_id': anchor, 'document_id': document, 'source_path': str(source),
                         'source_sha256': common['source_sha256'], 'page': physical,
                         'partition': 'adjustment', 'confirmed_stratum': keys[-1]['stratum']})
    roots = {name: tmp_path / name for name in ('reference', 'selection', 'source_key', 'protocol', 'worker')}
    metrics = (evaluator_root / 'metrics-contract.json').read_bytes()
    pins = {
        'reference': freeze(roots['reference'], {'annotations.json': {'pages': refs}}),
        'selection': freeze(roots['selection'], {'selection.json': {'selected_pages': selected}}),
        'source_key': freeze(roots['source_key'], {'coordinator-key.json': keys}),
        'protocol': freeze(roots['protocol'], {'protocol.json': {'protocol_id': 'AJ01-60-FOUR-NATIVE-PAGES-v1'},
                                             'metrics-contract.json': metrics}),
        'worker': freeze(roots['worker'], {
            'code/scripts/run_legal_extraction_arm.py': b'# frozen synthetic worker; never executed\n',
            'manifest.json': {'coordinator_contract_version': 2, 'threads': 1},
            'protocol-deviation.json': {'status': 'Planned', 'fixture': 'synthetic declared deviation'},
            'installed-api-sources.json': {'files': {str(api_source): c.file_sha(api_source)}},
            'native-tools.json': {str(executable): {'resolved': str(executable), 'sha256': c.file_sha(executable)}}}),
    }
    kwargs = {key + suffix: value for key in roots for suffix, value in [('_root', roots[key]), ('_pin', pins[key])]}
    kwargs.update(evaluator_root=evaluator_root, evaluator_pin=EVALUATOR_PIN,
                  interpreters={name: sys.executable for name in c.INTERPRETERS})
    plan = tmp_path / 'preparation'
    pin = c.prepare(**kwargs, output=plan)
    prepared = c.load_preparation(plan, pin)
    return SimpleNamespace(root=tmp_path, roots=roots, pins=pins, kwargs=kwargs, plan=plan, pin=pin,
                           prepared=prepared, originals=originals, api_source=api_source)


class FakeProcesses:
    """Implements the declared worker protocol without importing any converter."""

    def __init__(self, prepared, mode=None):
        self.prepared = prepared
        self.mode = mode or {}
        self.calls = []
        self.processes = {}
        self.kills = []
        self.pids = 9000
        self.active = 0
        self.maximum_active = 0
        self.before_popen_intents = []
        self.clock = time.monotonic_ns

    def factory(self, journal, environment):
        self.journal_path = Path(journal.name)
        return c.ChildRunner(journal, popen=self.popen, identity=self.identity,
                             killpg=self.killpg, environment=environment, clock_ns=self.clock)

    def identity(self, pid):
        return {'pid': pid, 'pgid': pid, 'sid': pid, 'start_ticks': pid + 100}

    def killpg(self, pid, sig):
        self.kills.append((pid, sig))
        self.processes[pid].returncode = -9
        self.active -= 1

    def popen(self, argv, **kwargs):
        assert kwargs['start_new_session'] is True and kwargs['shell'] is False
        intents = [c.strict_json(line) for line in self.journal_path.read_bytes().splitlines()]
        assert intents[-1]['argv'] == argv
        self.before_popen_intents.append(intents[-1])
        self.pids += 1
        process = FakeProcess(self, self.pids, argv, kwargs)
        self.processes[process.pid] = process
        self.active += 1
        self.maximum_active = max(self.active, self.maximum_active)
        return process

    def adapter(self, page, libraries):
        return Path(page['source_path']).read_bytes(), small_pdf('virtual', 1), {
            'source_auth_wall_seconds': .001, 'adapter_wall_seconds': .002}


class FakeProcess:
    def __init__(self, owner, pid, argv, kwargs):
        self.owner, self.pid, self.argv, self.kwargs = owner, pid, argv, kwargs
        self.returncode = None
        self.done = False

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        return self.returncode

    def communicate(self, input=None, timeout=None):
        assert not self.done and input is None
        self.done = True
        # The supervisor hands over the complete input as the child's stdin file.
        assert self.kwargs['stdin'].tell() == 0
        input = self.kwargs['stdin'].read()
        if '--engine' not in self.argv:
            self.kwargs['stdout'].write(b'SYNTHETIC_RGB_BYTES')
            self.returncode = 0
        else:
            args = dict(zip(self.argv[4::2], self.argv[5::2], strict=True))
            engine = args['--engine']
            output = Path(args['--output'])
            job = next(j for j in self.owner.prepared['jobs'] if j['ordinal'] == int(output.parent.name.split('-')[0]))
            mode = self.owner.mode.get((job['page_id'], engine), 'ok')
            self.owner.calls.append({'job': job, 'payload': input, 'argv': self.argv})
            output.mkdir()
            if mode == 'abort':
                self.done = False
                raise KeyboardInterrupt('synthetic operator abort')
            if mode == 'missing':
                self.kwargs['stdout'].write(b'no final worker receipt\n')
                self.returncode = 1
            else:
                ready = {'schema_version': 1, 'engine': engine, 'input_pdf_sha256': c.sha_bytes(input),
                         'pid': self.pid, 'ready_monotonic_ns': self.owner.clock()}
                c.write_json(output / 'ready.json', ready)
                native = b'**25-A** no\r\n' if engine in ('docling', 'markitdown') else b'25-A no\r\n'
                outcome, usable = 'ok', True
                if mode == 'invalid_utf8':
                    native, outcome, usable = b'\xff', 'invalid_serialization', False
                if mode == 'precreated':
                    native, outcome = b'', 'exception'
                name = 'native.md' if engine in ('docling', 'markitdown') else 'native.txt'
                c.write_bytes(output / name, native)
                if engine == 'tesseract':
                    c.write_bytes(output / 'native.tsv', b'level\ttext\r\n1\tfixture\r\n')
                if engine in ('poppler', 'tesseract'):
                    c.write_json(output / (engine + '-command.json'), {
                        'spawn_confirmed': mode != 'precreated', 'exit_code': None if mode == 'precreated' else 0})
                observation = {
                    'schema_version': 1 if mode == 'schema1' else 2,
                    'engine': 'different' if mode == 'identity' else engine,
                    'anchor_id': args['--anchor-id'], 'stream_name': args['--anchor-id'] + '.pdf',
                    'input_pdf_sha256': c.sha_bytes(input), 'expected_pdf_sha256': args['--input-sha256'],
                    'technical_outcome': outcome, 'serialization_usable': usable,
                    'native_file': name, 'native_sha256': c.sha_bytes(native),
                    'worker_wall_seconds_including_imports': .01, 'worker_peak_rss_kib': 123,
                    'maximum_native_child_rss_kib': 45, 'automatic_retry': False,
                    'stratum_or_reference_routing': False,
                }
                c.write_json(output / 'observation.json', observation)
                pin = c.freeze_tree(output)
                self.kwargs['stdout'].write(c.json_bytes({'outcome': outcome, 'freeze': pin}).replace(b'\n', b' ') + b'\n')
                self.returncode = 0 if outcome in ('ok', 'ok_empty') else 1
        self.owner.active -= 1
        return None, None


def execute(setup, mode=None):
    fake = FakeProcesses(setup.prepared, mode)
    output = setup.root / 'run'
    pin = c.run(setup.plan, setup.pin, output, runner_factory=fake.factory, adapter=fake.adapter)
    context = c.load_complete(output, pin)
    return fake, output, pin, context


def test_matrix_attempts_both_unknown_references_and_preserves_native_bytes(setup):
    fake, output, pin, context = execute(setup)
    assert len(fake.calls) == 12 and fake.maximum_active == 1
    assert len(fake.before_popen_intents) == 24  # four renders plus four engine children/page
    assert [v['job'] for v in fake.calls] == setup.prepared['jobs']
    for page in setup.prepared['pages']:
        calls = [v for v in fake.calls if v['job']['page_id'] == page['page_id']]
        assert len(calls) == 4 and len({c.sha_bytes(v['payload']) for v in calls}) == 1
        for call in calls:
            assert page['stratum'] not in call['argv'] and page['partition'] not in call['argv']
    assert context['completion']['planned_slots'] == context['completion']['accounted_slots'] == 12
    assert context['completion']['usable_native_serializations'] == 12
    assert context['completion']['source_reference_eligible_pages'] == 1
    for record in context['matrix']:
        if record['page_id'] in ('P002', 'P003'):
            assert record['content_primary'] is record['native_literal'] is None
    saved = c.strict_json((output / 'cells/P001-poppler-evaluation.json').read_bytes())
    assert saved['native_observation']['native'] == '25-A no\r\n'
    assert c.file_sha(output / 'freeze.json') == pin


@pytest.mark.parametrize('mode', ['schema1', 'identity', 'missing', 'precreated'])
def test_invalid_worker_evidence_never_becomes_observed_text_or_success(setup, mode):
    _, output, _, context = execute(setup, {('P001', 'poppler'): mode})
    first = next(r for r in context['matrix'] if r['page_id'] == 'P001' and r['engine'] == 'poppler')
    assert first['technical_outcome'] == 'input_integrity_failure'
    assert first['serialization_usable'] is False
    assert first['content_primary'] is first['native_literal'] is None
    assert (output / 'cells/0001-poppler/stdout.bin').is_file()


def test_invalid_utf8_is_retained_without_replacement_characters(setup):
    _, output, _, context = execute(setup, {('P001', 'poppler'): 'invalid_utf8'})
    assert (output / 'cells/0001-poppler/worker/native.txt').read_bytes() == b'\xff'
    first = context['matrix'][0]
    assert first['technical_outcome'] == 'invalid_serialization' and first['serialization_usable'] is False


def test_abort_accounts_unknown_slots_without_retry(setup):
    fake, _, _, context = execute(setup, {('P001', 'tesseract'): 'abort'})
    assert len(fake.calls) == 2 and len(fake.kills) == 1
    assert context['completion']['logged_worker_intents'] == 2
    assert context['completion']['outcomes']['aborted'] == 1
    assert context['completion']['outcomes']['not_run'] == 10
    assert context['completion']['accounted_slots'] == 12


@pytest.mark.parametrize('mutation', ['matrix', 'completion', 'journal', 'payload', 'identity'])
def test_complete_reader_rejects_resealed_cross_binding_mutations(setup, mutation):
    _, output, _, _ = execute(setup)
    if mutation == 'matrix':
        path = output / 'matrix.json'
        value = c.strict_json(path.read_bytes()); value[0]['content_primary']['character_edits'] = 9
    elif mutation == 'completion':
        path = output / 'completion.json'
        value = c.strict_json(path.read_bytes()); value['usable_native_serializations'] = 99
    elif mutation == 'payload':
        path = output / 'pages/P001/input.json'
        value = c.strict_json(path.read_bytes()); value['virtual_pdf_base64'] = 'JVBERi1mYWtl'
    elif mutation == 'identity':
        path = output / 'cells/P001-poppler-evaluation.json'
        value = c.strict_json(path.read_bytes()); value['page_id'] = 'P003'
    else:
        with (output / 'journal.jsonl').open('ab') as stream:
            stream.write(b'{"ordinal":999}\n')
        with pytest.raises((ValueError, KeyError)):
            c.load_complete(output, reseal(output))
        return
    replace_json(path, value)
    with pytest.raises((ValueError, KeyError)):
        c.load_complete(output, reseal(output))


def test_no_resume_or_overlapping_destination_and_no_original_mutation(setup):
    hashes = [c.file_sha(p) for p in setup.originals]
    _, output, _, _ = execute(setup)
    with pytest.raises(c.IntegrityError, match='fresh'):
        c.run(setup.plan, setup.pin, output)
    assert hashes == [c.file_sha(p) for p in setup.originals]
    with pytest.raises(c.IntegrityError, match='overlap'):
        c._fresh_output(setup.plan / 'nested', [setup.plan])


def test_pinned_membership_and_source_anchor_are_checked_before_execution(setup):
    original = setup.kwargs['selection_root']
    value = c.strict_json((original / 'selection.json').read_bytes())
    value['selected_pages'][0]['anchor_id'] = '0' * 64
    replace_json(original / 'selection.json', value)
    kwargs = {**setup.kwargs, 'selection_pin': reseal(original)}
    with pytest.raises(c.IntegrityError):
        c.prepare(**kwargs, output=setup.root / 'bad-plan')
    assert not (setup.root / 'bad-plan').exists()


def test_extra_unfrozen_member_and_symlink_are_rejected(setup):
    root = setup.kwargs['worker_root']
    (root / 'injected.py').write_bytes(b'pass')
    with pytest.raises(c.IntegrityError, match='additional'):
        c.load_preparation(setup.plan, setup.pin)
    (root / 'injected.py').unlink()
    (root / 'dangling').symlink_to(root / 'absent')
    with pytest.raises(c.IntegrityError, match='symlink'):
        c.load_preparation(setup.plan, setup.pin)


def test_no_editable_evaluator_fallback(setup, monkeypatch):
    monkeypatch.setitem(sys.modules, 'legal_extraction_metrics', SimpleNamespace(__file__=str(setup.api_source)))
    with pytest.raises(c.IntegrityError, match='outside'), \
            c.evaluator(setup.prepared['manifest']['bindings']['evaluator']):
        pytest.fail('Imported an editable evaluator')


@pytest.mark.parametrize('raw', [b'{"a":NaN}', b'{"a":1e999}', b'{"a":1,"a":2}', b'{"a":"\\ud800"}'])
def test_strict_noncanonical_json_is_not_repaired(raw):
    with pytest.raises((ValueError, UnicodeError)):
        c.strict_json(raw)


def test_watchdog_kills_only_owned_group_and_never_retries(tmp_path):
    class Hung:
        pid = 771
        returncode = None

        def communicate(self, **kwargs):
            raise subprocess.TimeoutExpired(['stub'], kwargs['timeout'])

        def poll(self):
            return self.returncode

        def wait(self, **kwargs):
            return self.returncode

    child = Hung()
    kills = []
    clock = iter(i * 1_000_000_000 for i in range(1000))
    identity = {'pid': child.pid, 'pgid': child.pid, 'sid': child.pid, 'start_ticks': 99}

    def kill(pid, sig):
        kills.append((pid, sig)); child.returncode = -9

    with (tmp_path / 'journal').open('xb') as journal:
        runner = c.ChildRunner(journal, popen=lambda *a, **k: child,
                               identity=lambda pid: dict(identity), killpg=kill,
                               clock_ns=lambda: next(clock))
        result = runner.execute(['stub'], b'%PDF-fixture', tmp_path / 'cell', phase='worker',
                                page_id='P001', engine='poppler', expected_input=c.sha_bytes(b'%PDF-fixture'))
    assert len(kills) == 1 and kills[0][0] == 771
    assert result['timeout_stage'] == 'initialization' and result['spawn_confirmed'] is True
    assert len(runner.intents) == 1


def test_spawn_failure_keeps_logs_and_does_not_report_empty_text(tmp_path):
    def failure(*args, **kwargs):
        raise FileNotFoundError('synthetic missing interpreter')

    with (tmp_path / 'journal').open('xb') as journal:
        runner = c.ChildRunner(journal, popen=failure)
        result = runner.execute(['missing'], b'%PDF-fixture', tmp_path / 'cell', phase='worker',
                                page_id='P001', engine='poppler', expected_input='1' * 64)
    assert result['spawn_confirmed'] is False and result['exception']['type'] == 'FileNotFoundError'
    assert (tmp_path / 'cell/stdout.bin').read_bytes() == b''
    native, status, _, _ = c.inspect_worker(tmp_path / 'cell', result,
                                           {'engine': 'poppler', 'anchor_id': '2' * 64}, '1' * 64)
    # An interpreter that never spawned is an environment fault, not an engine extraction error.
    assert native is None and status == 'input_integrity_failure'


def test_declared_deviations_are_frozen_in_the_preparation_before_any_run(setup):
    manifest = setup.prepared['manifest']
    assert manifest['actual_comparators_executed'] is False
    assert manifest['worker_protocol_deviation'] == {'status': 'Planned', 'fixture': 'synthetic declared deviation'}
    declared = ' '.join(manifest['protocol_deviations_declared_before_results'])
    for name, version in c.LIBRARY_VERSIONS.items():
        assert f'{name} {version}' in declared
    assert 'pypdf 6.10.0' in declared and 'native-tools.json' in declared
    assert manifest['adapter_recipe'].startswith('pypdf' + c.LIBRARY_VERSIONS['pypdf'] + ' ')


def test_worker_runtime_without_deviation_record_is_rejected(setup):
    root = setup.kwargs['worker_root']
    (root / 'protocol-deviation.json').unlink()
    kwargs = {**setup.kwargs, 'worker_pin': reseal(root)}
    with pytest.raises(c.IntegrityError, match='Required member'):
        c.prepare(**kwargs, output=setup.root / 'no-deviation-plan')
    assert not (setup.root / 'no-deviation-plan').exists()


@pytest.mark.parametrize('name', ['pypdf', 'Pillow'])
def test_adapter_library_other_than_declared_version_is_rejected(monkeypatch, name):
    real = importlib.metadata.distribution

    def distribution(requested):
        if requested == name:
            return SimpleNamespace(version='0.0.0-not-declared', files=[])
        return real(requested)
    monkeypatch.setattr(c.importlib.metadata, 'distribution', distribution)
    monkeypatch.setattr(c, 'LIBRARY_VERSIONS', {name: c.LIBRARY_VERSIONS[name]})
    with pytest.raises(c.IntegrityError, match='Unpinned adapter library'):
        c.library_fingerprints()


def real_worker_cell(tmp_path, monkeypatch, *, expected=None, stdout=b'25-A no\r\n'):
    """The real worker module writes the cell; only its native child is a stub."""
    pdf = small_pdf('contract', 1)
    pdf_sha, anchor = c.sha_bytes(pdf), '5' * 64
    monkeypatch.setattr(worker, 'RESEARCH_ROOT', tmp_path)
    monkeypatch.setattr(worker, '_verify_bindings', lambda engine: [])

    def native(argv, *, input, stdout, stderr, **kwargs):
        stdout.write(native.data)
        return SimpleNamespace(returncode=0)
    native.data = stdout
    monkeypatch.setattr(worker.subprocess, 'run', native)
    cell = tmp_path / 'cell'
    cell.mkdir()
    started = time.monotonic_ns()
    record = worker.run_arm('poppler', pdf, expected or pdf_sha, cell / 'worker', anchor_id=anchor)
    ended = time.monotonic_ns()
    c.write_bytes(cell / 'stdout.bin', json.dumps({'outcome': record['technical_outcome'],
                                                  'freeze': c.file_sha(cell / 'worker/freeze.json')}).encode() + b'\n')
    ready = record['ready']
    command = {'spawn_confirmed': True, 'aborted': False, 'timeout_stage': None, 'exception': None,
               'exit_code': 0 if record['technical_outcome'] in ('ok', 'ok_empty') else 1,
               'pid': os.getpid(), 'ready': ready, 'started_monotonic_ns': started, 'ended_monotonic_ns': ended,
               'initialization_wall_seconds': None if ready is None else (ready['ready_monotonic_ns'] - started) / 1e9,
               'post_ready_wall_seconds': None if ready is None else (ended - ready['ready_monotonic_ns']) / 1e9}
    return cell, command, {'engine': 'poppler', 'anchor_id': anchor}, pdf_sha, record


def test_real_worker_receipt_schema_is_accepted_by_coordinator_inspection(tmp_path, monkeypatch):
    cell, command, job, pdf_sha, record = real_worker_cell(tmp_path, monkeypatch)
    native, status, receipt, reason = c.inspect_worker(cell, command, job, pdf_sha)
    assert reason is None and status == 'ok' and native == '25-A no\r\n'
    assert receipt['observation']['schema_version'] == 2 and receipt['observation']['timings'] == record['timings']
    assert {'observation.json', 'ready.json', 'native.txt', 'poppler-command.json'} <= set(receipt['binding']['files'])
    c._measurements(receipt['observation'])


def test_real_worker_integrity_failure_never_becomes_text_in_the_coordinator(tmp_path, monkeypatch):
    cell, command, job, pdf_sha, record = real_worker_cell(tmp_path, monkeypatch, expected='0' * 64)
    assert record['technical_outcome'] == 'input_integrity_failure' and record['ready'] is None
    native, status, _, reason = c.inspect_worker(cell, command, job, pdf_sha)
    # The worker was told another input pin, so its receipt cannot be bound to this cell.
    assert native is None and status == 'input_integrity_failure' and 'Untrusted worker receipt' in reason


def test_real_worker_receipt_from_another_process_or_clock_is_rejected(tmp_path, monkeypatch):
    cell, command, job, pdf_sha, _ = real_worker_cell(tmp_path, monkeypatch)
    native, status, _, reason = c.inspect_worker(cell, {**command, 'pid': os.getpid() + 1}, job, pdf_sha)
    assert native is None and status == 'input_integrity_failure' and 'ready/process timing' in reason


def real_child(tmp_path, script, payload, *, phase='adapter_render'):
    with (tmp_path / 'journal').open('xb') as journal:
        runner = c.ChildRunner(journal)
        return runner.execute([sys.executable, '-I', '-B', '-c', script], payload, tmp_path / 'cell',
                              phase=phase, page_id='P001')


def test_input_larger_than_a_pipe_buffer_reaches_a_slow_real_child_completely(tmp_path):
    # Pilot failure: 124839 adapted bytes, a child that starts reading late, and a retried
    # communicate() that never sent the remainder nor closed stdin.
    payload = b'%PDF-' + bytes(range(256)) * 4096
    assert len(payload) > 16 * 65536
    script = ('import hashlib,sys,time;time.sleep(.4);data=sys.stdin.buffer.read();'
              'sys.stdout.write(hashlib.sha256(data).hexdigest()+" "+str(len(data)))')
    started = time.monotonic()
    result = real_child(tmp_path, script, payload)
    assert time.monotonic() - started < 20
    assert result['exit_code'] == 0 and result['timeout_stage'] is None and result['exception'] is None
    assert result['spawn_confirmed'] and result['termination_verified'] and not result['killpg_sent']
    assert (tmp_path / 'cell/stdout.bin').read_bytes() == f'{c.sha_bytes(payload)} {len(payload)}'.encode()
    assert result['input_sha256'] == c.sha_bytes(payload)


def test_real_child_that_never_reads_input_still_ends_and_empty_input_is_eof(tmp_path):
    result = real_child(tmp_path, 'import sys;sys.stdout.write("done")', b'x' * 300000)
    assert result['exit_code'] == 0 and (tmp_path / 'cell/stdout.bin').read_bytes() == b'done'
    with (tmp_path / 'journal-2').open('xb') as journal:
        empty = c.ChildRunner(journal).execute(
            [sys.executable, '-I', '-B', '-c', 'import sys;sys.stdout.write(str(len(sys.stdin.buffer.read())))'],
            b'', tmp_path / 'cell-2', phase='adapter_render', page_id='P001')
    assert empty['exit_code'] == 0 and (tmp_path / 'cell-2/stdout.bin').read_bytes() == b'0'


def test_memory_stdin_is_complete_positioned_at_zero_and_not_a_named_file(tmp_path):
    payload = b'%PDF-' + b'\x00\xff' * 70000
    with c.memory_stdin(payload) as stream:
        assert stream.tell() == 0 and stream.read() == payload
        assert not Path(f'/proc/self/fd/{stream.fileno()}').resolve().exists()
    assert list(tmp_path.iterdir()) == []
