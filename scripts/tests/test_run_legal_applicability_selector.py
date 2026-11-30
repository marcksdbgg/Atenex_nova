"""Synthetic CPU tests; no weights, CUDA, service, network or pilot outcomes."""
import copy
import importlib.util
import math
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1]


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    sys.modules[name] = value
    spec.loader.exec_module(value)
    return value


r = module('selector_runner_under_test', SCRIPTS / 'run_legal_applicability_selector.py')
a = module('selector_preparer_for_runner_test', SCRIPTS / 'prepare_legal_applicability_selector.py')


def seal(root):
    files = {p.relative_to(root).as_posix(): r.sha(p) for p in sorted(root.rglob('*'))
             if p.is_file() and p.name != 'freeze.json'}
    a.write(root / 'freeze.json', {'files': files})
    return r.sha(root / 'freeze.json')


def gpu_snapshot_fixture(rows):
    processes = ''.join(f'<process_info><pid>{pid}</pid><type>{kind}</type>'
                        '<process_name>cosmic-files</process_name></process_info>' for pid, kind in rows)
    return {'xml_stdout': '<nvidia_smi_log><gpu><uuid>GPU-00000000-0000-0000-0000-000000000001</uuid>'
            '<processes>' + processes + '</processes></gpu></nvidia_smi_log>', 'xml_stderr': '',
            'stdout': ''.join(str(pid) + '\n' for pid, kind in rows if kind in ('C', 'C+G')), 'stderr': ''}


def desktop_fixture(pid, exe=None):
    exe = exe or next(iter(r.DESKTOP_BACKGROUND_EXECUTABLES))
    return {'pid': pid, 'starttime_ticks': 12345, 'exe': exe, 'uid': os.getuid(), 'exe_device': 36,
            'exe_inode': 456, 'executable_sha256': r.DESKTOP_BACKGROUND_EXECUTABLES[exe]}


class ToyTokenizer:
    def sequences(self, text):
        return {head: [3, 3, index, *[ord(c) for c in text], 2] for index, head in enumerate(a.HEADS)}


class FakeRuntime:
    def __init__(self, prepared, output, *, fail_at=None, bad_raw=None, fail_close=False, trace=None):
        self.prepared, self.output = prepared, output
        self.fail_at, self.bad_raw, self.fail_close, self.trace = fail_at, bad_raw, fail_close, trace
        self.calls, self.closed = 0, False
        if trace is not None:
            trace.append('runtime_init')

    def score(self, job, ids, markers):
        self.calls += 1
        last = r.loads((self.output / 'attempts.jsonl').read_text().splitlines()[-1])
        assert last['job_id'] == job['job_id'] and last['state'] == 'requested'
        assert r.digest(ids) == job['input_ids_sha256'] and len(markers) == 2
        if self.fail_at == self.calls:
            raise RuntimeError('explicit synthetic forward failure')
        result = {'logits': [0.0, 0.0], 'probability': 0.5, 'input_tokens': len(ids),
                  'batch_size': 1, 'truncated': False, 'wall_seconds': 0.0}
        return self.bad_raw(result) if self.bad_raw else result

    def usage(self):
        return {'peak_cuda_allocated_bytes': 0, 'peak_cuda_reserved_bytes': 0, 'peak_process_rss_bytes': 0,
                'model_load_seconds': 0.0, 'device': 'synthetic-no-GPU', 'parameters_dtype': 'float32',
                'attention': 'sdpa', 'compiled': False, 'synthetic_fixture': True}

    def close(self):
        self.closed = True
        if self.fail_close:
            raise RuntimeError('synthetic cleanup failure')


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.preparation = self.root / 'prepared'
        self.preparation.mkdir()
        a.write(self.preparation / 'manifest.json', {'explicit_synthetic_preparation': True})
        passages = {}
        for i in range(100):
            text = f'Regla textual sintética {i}; excepción conservada.'
            body = {'document_id': 'synthetic-source', 'source_sha256': 'a' * 64, 'extraction_sha256': 'b' * 64,
                'version_id': 'a' * 64, 'start': i * 100, 'end': i * 100 + len(text), 'text': text,
                'page_start': 1, 'page_end': 1}
            p = {'id': 'p-' + a.digest(body)[:20], **body}
            passages[p['id']] = p
        ids = list(passages)
        inputs = {'questions': {'Q-FAKE': '¿Qué condición expresa el texto hipotético?'}, 'passages': passages,
                  'ranks': {'Q-FAKE': {'ordered_ids': ids, 'candidate_pool_hash': 'd' * 64}},
                  'assignments': {'Q-FAKE': 'train'}, 'checkpoint_manifest': {'root': 'synthetic-only', 'files': {}}}
        commons, panels, jobs, _ = a.make_jobs(inputs, ToyTokenizer())
        self.prepared = {'manifest': {'checkpoint_manifest_sha256': a.digest(inputs['checkpoint_manifest']),
            'future_execution_contract': a.EXECUTION_CONTRACT, 'summary': a.preparation_summary(commons, panels, jobs)},
            'inputs': inputs, 'common_inputs': commons, 'panels': panels, 'jobs': jobs}
        self.bootstrap = mock.patch.object(r, 'import_preparer', return_value=(a, self.prepared))
        self.auth = mock.patch.object(a, 'load_preparation', return_value=self.prepared)
        self.bootstrap.start()
        self.auth.start()
        self.pin = 'e' * 64
        self.runtime = None

    def tearDown(self):
        self.auth.stop()
        self.bootstrap.stop()
        self.temp.cleanup()

    def sequence_factory(self, producer, prepared):
        tok = ToyTokenizer()
        for job in prepared['jobs']:
            common = prepared['common_inputs'][job['case_id']]
            panel = prepared['panels'][job['panel_id']]
            if job['status'] == 'ready':
                yield job, tok.sequences(a.model_state(common, panel))[job['head']], [0, 1]
            else:
                yield job, None, None

    def run_fake(self, name='run', **kwargs):
        output = self.root / name
        def factory(producer, prepared, destination):
            self.runtime = FakeRuntime(prepared, destination, **kwargs)
            return self.runtime
        pin = r.run(self.preparation, self.pin, output, runtime_factory=factory, sequence_factory=self.sequence_factory)
        return output, pin

    def accepted(self):
        output, pin = self.run_fake()
        value = r.load_run(output, pin, allow_synthetic=True)
        self.assertEqual(len(value['bundles']['Q-FAKE']), 20)
        self.assertEqual(len(value['decisions']['Q-FAKE']), 20)
        return output, pin, value

    def test_complete_readback_costs_and_no_unknown_promotion(self):
        _, _, value = self.accepted()
        cost = value['costs']
        self.assertEqual(cost['physical_requested_heads'], 60)
        self.assertEqual(cost['physical_forwarded_heads'], 60)
        self.assertEqual(cost['logical_requested_heads_sum'], 90)
        self.assertEqual(cost['by_arm']['A-LAYA-10']['forwarded_heads'], 30)
        self.assertEqual(cost['by_arm']['A-LAYA-20']['forwarded_heads'], 60)
        self.assertEqual(cost['by_arm']['A-OFF']['forward_tokens'], 0)
        self.assertIsNone(cost['money_usd'])
        self.assertFalse(cost['online_latency_measured'])
        self.assertTrue(self.runtime.closed)
        self.assertTrue(all(d['applicability']['status'] == 'unresolved' and d['indispensable']['status'] == 'unknown'
                            and not d['direct_removal'] for d in value['decisions']['Q-FAKE']))

    def test_synthetic_default_rejected_and_fresh_only(self):
        output, pin, _ = self.accepted()
        with self.assertRaisesRegex(ValueError, 'Synthetic'):
            r.load_run(output, pin)
        with self.assertRaisesRegex(ValueError, 'Fresh'):
            r.run(self.preparation, self.pin, output)

    def test_all_tokenizer_rows_before_runtime_construction(self):
        trace = []
        def sequences(producer, prepared):
            for row in self.sequence_factory(producer, prepared):
                trace.append('token')
                yield row
        factory = lambda producer, prepared, output: FakeRuntime(prepared, output, trace=trace)
        r.run(self.preparation, self.pin, self.root / 'ordered', runtime_factory=factory, sequence_factory=sequences)
        self.assertEqual(trace, ['token'] * 60 + ['runtime_init'])

    def test_sequence_mismatch_stops_before_runtime(self):
        def changed(producer, prepared):
            values = list(self.sequence_factory(producer, prepared))
            job, ids, markers = values[0]
            values[0] = (job, [*ids, 9], markers)
            return values
        factory = mock.Mock()
        output = self.root / 'bad-token'
        with self.assertRaisesRegex(ValueError, 'sequence differs'):
            r.run(self.preparation, self.pin, output, runtime_factory=factory, sequence_factory=changed)
        factory.assert_not_called()
        self.assertTrue((output / 'failure.json').exists())
        self.assertFalse((output / 'freeze.json').exists())

    def test_journal_fsync_before_every_forward(self):
        actual = r.os.fsync
        seen = []
        def observed(fd):
            seen.append(fd)
            return actual(fd)
        with mock.patch.object(r.os, 'fsync', side_effect=observed):
            output, _, _ = self.accepted()
        self.assertEqual(len((output / 'attempts.jsonl').read_text().splitlines()), 60)
        self.assertGreaterEqual(len(seen), 60)
        self.assertEqual(self.runtime.calls, 60)

    def test_explicit_failure_keeps_unattempted_and_no_retry(self):
        output = self.root / 'failed'
        with self.assertRaisesRegex(RuntimeError, 'forward failure'):
            self.run_fake('failed', fail_at=3)
        self.assertEqual(self.runtime.calls, 3)
        self.assertTrue(self.runtime.closed)
        states = r.read(output / 'head-states.json')
        self.assertEqual(sum(v == 'ok' for v in states.values()), 2)
        self.assertEqual(sum(v == 'failed' for v in states.values()), 1)
        self.assertEqual(sum(v == 'not_evaluated' for v in states.values()), 57)
        self.assertFalse((output / 'freeze.json').exists())
        with self.assertRaisesRegex(ValueError, 'Failed'):
            r.load_run(output, seal(output), allow_synthetic=True)

    def test_malformed_raw_preserved_without_record_repair(self):
        for i, mutate in enumerate([lambda raw: None, lambda raw: {**raw, 'probability': 0.9},
                                   lambda raw: {**raw, 'logits': [math.nan, 0.0]},
                                   lambda raw: {**raw, 'input_tokens': float(raw['input_tokens'])}]):
            name = 'bad-raw-' + str(i)
            with self.subTest(i=i), self.assertRaises(ValueError):
                self.run_fake(name, bad_raw=mutate)
            output = self.root / name
            self.assertEqual(self.runtime.calls, 1)
            observed = list((output / 'observations').glob('*.json'))
            self.assertEqual(len(observed), 1)
            self.assertIsInstance(r.read(observed[0])['raw_repr'], str)
            self.assertFalse((output / 'records').exists())
            self.assertFalse((output / 'freeze.json').exists())

    def test_cleanup_failure_not_frozen_as_success(self):
        with self.assertRaisesRegex(RuntimeError, 'cleanup failure'):
            self.run_fake('bad-close', fail_close=True)
        self.assertFalse((self.root / 'bad-close/freeze.json').exists())
        self.assertTrue((self.root / 'bad-close/failure.json').exists())

    def test_no_success_freeze_visible_before_readback(self):
        def readback_failure(root, pin, **kwargs):
            self.assertFalse((root / 'freeze.json').exists())
            self.assertTrue((root / 'readback-membership.json').exists())
            raise ValueError('explicit synthetic readback failure')
        with mock.patch.object(r, '_load_run', side_effect=readback_failure), \
                self.assertRaisesRegex(ValueError, 'readback failure'):
            self.run_fake('readback-failed')
        output = self.root / 'readback-failed'
        self.assertFalse((output / 'freeze.json').exists())
        self.assertTrue((output / 'failure.json').exists())

    def test_unavailable_inputs_not_forwarded_or_dropped(self):
        job = self.prepared['jobs'][0]
        job['status'], job['input_tokens'] = 'input_over_cap', 2049
        job['job_id'] = a.digest({k: v for k, v in job.items() if k != 'job_id'})
        output, pin = self.run_fake('overcap')
        value = r.load_run(output, pin, allow_synthetic=True)
        self.assertEqual(self.runtime.calls, 59)
        self.assertEqual(value['costs']['physical_requested_heads'], 60)
        self.assertEqual(value['costs']['physical_forwarded_heads'], 59)
        self.assertEqual(value['decisions']['Q-FAKE'][0]['technical_status'], 'input_over_cap')
        self.assertIsNone(value['decisions']['Q-FAKE'][0]['relevance_probability'])

    def mutate_file(self, output, name, change):
        original = r.read(output / name)
        changed = copy.deepcopy(original)
        change(changed)
        a.write(output / name, changed)
        pin = seal(output)
        try:
            with self.assertRaises((ValueError, KeyError, TypeError)):
                r.load_run(output, pin, allow_synthetic=True)
        finally:
            a.write(output / name, original)

    def test_resealed_decision_cost_usage_completion_mutations(self):
        output, _, _ = self.accepted()
        changes = [('decisions.json', lambda d: d['Q-FAKE'][0].update(relevance_probability=0.9)),
                   ('costs.json', lambda d: d.update(money_usd=0)),
                   ('costs.json', lambda d: d.update(physical_forwarded_heads=60.0)),
                   ('usage.json', lambda d: d.update(peak_cuda_allocated_bytes=False)),
                   ('usage.json', lambda d: d.update(model_load_seconds=100000)),
                   ('completion.json', lambda d: d.update(attempts=True)),
                   ('completion.json', lambda d: d.update(physical_forward_tokens=0)),
                   ('manifest.json', lambda d: d.update(gold_read=True)),
                   ('manifest.json', lambda d: d.update(inference_seed=419))]
        for name, change in changes:
            with self.subTest(name=name):
                self.mutate_file(output, name, change)

    def test_raw_record_association_and_canonical_types(self):
        output, _, _ = self.accepted()
        job = self.prepared['jobs'][0]
        name = 'records/' + job['job_id'] + '.json'
        self.mutate_file(output, name, lambda d: d.update(candidate_id='invented'))
        self.mutate_file(output, name, lambda d: d.update(input_tokens=float(d['input_tokens'])))
        observation = 'observations/' + job['job_id'] + '.json'
        self.mutate_file(output, observation, lambda d: d['raw_json'].update(probability=0.9))
        self.mutate_file(output, observation, lambda d: d.update(raw_repr='repaired representation'))

    def test_missing_member_extra_record_and_failed_marker(self):
        output, _, _ = self.accepted()
        f = r.read(output / 'freeze.json')
        name = 'records/' + self.prepared['jobs'][0]['job_id'] + '.json'
        del f['files'][name]
        a.write(output / 'freeze.json', f)
        with self.assertRaisesRegex(ValueError, 'frozen member'):
            r.load_run(output, r.sha(output / 'freeze.json'), allow_synthetic=True)
        extra = output / 'records/extra.json'
        a.write(extra, {})
        with self.assertRaisesRegex(ValueError, 'Unexpected'):
            r.load_run(output, seal(output), allow_synthetic=True)
        extra.unlink()
        a.write(output / 'failure.json', {'message': 'explicit failure marker'})
        with self.assertRaisesRegex(ValueError, 'Failed'):
            r.load_run(output, seal(output), allow_synthetic=True)

    def test_journal_identity_types_duplicates_and_missing_attempt(self):
        output, _, _ = self.accepted()
        path = output / 'attempts.jsonl'
        original = path.read_text()
        for mode in ('float', 'wrong_id', 'duplicate', 'missing'):
            lines = original.splitlines()
            if mode == 'missing':
                lines.pop()
            elif mode == 'duplicate':
                lines[0] = lines[0][:-1] + ',"head":"relevance"}'
            else:
                row = r.loads(lines[0])
                row.update(attempt_index=0.0) if mode == 'float' else row.update(job_id='invented')
                lines[0] = r.canonical(row)
            path.write_text('\n'.join(lines) + '\n')
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                r.load_run(output, seal(output), allow_synthetic=True)
        path.write_text(original)

    def test_dangling_failure_markers_reject_unchanged_valid_freeze(self):
        output, pin, _ = self.accepted()
        for name in ('failure.json', 'rejected-freeze.json'):
            with self.subTest(marker=name):
                marker = output / name
                marker.symlink_to(output / 'absent-marker-target')
                self.assertFalse(marker.exists())
                self.assertTrue(marker.is_symlink())
                self.assertEqual(r.sha(output / 'freeze.json'), pin)
                with self.assertRaisesRegex(ValueError, 'Failed run'):
                    r.load_run(output, pin, allow_synthetic=True)
                marker.unlink()
                r.load_run(output, pin, allow_synthetic=True)

    def test_gpu_preflight_does_not_take_other_process(self):
        unknown = {**desktop_fixture(12345), 'exe': '/usr/bin/python3'}
        with mock.patch.object(r, 'gpu_snapshot', return_value=gpu_snapshot_fixture([(12345, 'C')])), \
                mock.patch.object(r, 'proc_identity', return_value=unknown), \
                mock.patch.object(r, 'sha') as hashing, \
                self.assertRaisesRegex(ValueError, 'Unknown desktop'):
            r.gpu_preflight()
        hashing.assert_not_called()
        with mock.patch.object(r, 'gpu_snapshot', return_value=gpu_snapshot_fixture([])):
            self.assertEqual(r.gpu_preflight()['identities'], [])
        malformed = gpu_snapshot_fixture([])
        malformed['stdout'] = 'unknown\n'
        with mock.patch.object(r, 'gpu_snapshot', return_value=malformed), \
                self.assertRaisesRegex(ValueError, 'Unknown'):
            r.gpu_preflight()

    def test_gpu_preflight_records_exact_stable_desktop_identity(self):
        identity = desktop_fixture(12345)
        plain = {k: v for k, v in identity.items() if k != 'executable_sha256'}
        with mock.patch.object(r, 'gpu_snapshot', return_value=gpu_snapshot_fixture([(12345, 'C+G'), (12346, 'G')])), \
                mock.patch.object(r, 'desktop_identity', return_value=identity), \
                mock.patch.object(r, 'proc_identity', return_value=plain):
            receipt = r.gpu_preflight()
        self.assertEqual(receipt['identities'][0]['exe'], identity['exe'])
        self.assertEqual(receipt['identities'][0]['starttime_ticks'], 12345)
        self.assertEqual(len(receipt['snapshots']), 2)
        r.validate_gpu_preflight(receipt)

    def test_gpu_preflight_blocks_unknown_processes_and_snapshot_races(self):
        snapshot = gpu_snapshot_fixture([(12345, 'C+G')])
        identity = desktop_fixture(12345)
        plain = {k: v for k, v in identity.items() if k != 'executable_sha256'}
        unknown = {**plain, 'exe': '/tmp/cosmic-files'}
        with mock.patch.object(r, 'gpu_snapshot', return_value=snapshot), \
                mock.patch.object(r, 'proc_identity', return_value=unknown), \
                mock.patch.object(r, 'sha') as hashing, self.assertRaisesRegex(ValueError, 'Unknown desktop'):
            r.gpu_preflight()
        hashing.assert_not_called()
        with mock.patch.object(r, 'gpu_snapshot', side_effect=[snapshot, gpu_snapshot_fixture([(12346, 'C+G')])]), \
                mock.patch.object(r, 'desktop_identity', return_value=identity), \
                self.assertRaisesRegex(ValueError, 'processes changed'):
            r.gpu_preflight()
        with mock.patch.object(r, 'gpu_snapshot', return_value=snapshot), \
                mock.patch.object(r, 'desktop_identity', return_value=identity), \
                mock.patch.object(r, 'proc_identity', return_value={**plain, 'starttime_ticks': 12346}), \
                self.assertRaisesRegex(ValueError, 'PID/executable changed'):
            r.gpu_preflight()

    def test_desktop_identity_requires_actual_path_hash_user_and_stable_pid(self):
        identity = desktop_fixture(12345)
        plain = {k: v for k, v in identity.items() if k != 'executable_sha256'}
        with mock.patch.object(r, 'proc_identity', return_value=plain), \
                mock.patch.object(r, 'sha', return_value=identity['executable_sha256']):
            self.assertEqual(r.desktop_identity(12345), identity)
        attacks = [({**plain, 'exe': '/tmp/cosmic-files'}, identity['executable_sha256'], plain),
                   ({**plain, 'uid': os.getuid() + 1}, identity['executable_sha256'], plain),
                   (plain, 'a' * 64, plain), (plain, identity['executable_sha256'], {**plain, 'starttime_ticks': 99}),
                   (plain, identity['executable_sha256'], {**plain, 'exe_inode': 999})]
        for before, fingerprint, after in attacks:
            with self.subTest(before=before, after=after), \
                    mock.patch.object(r, 'proc_identity', side_effect=[before, after]), \
                    mock.patch.object(r, 'sha', return_value=fingerprint), self.assertRaises(ValueError):
                r.desktop_identity(12345)
        with mock.patch.object(r, 'proc_identity', side_effect=FileNotFoundError('synthetic exited process')), \
                self.assertRaisesRegex(ValueError, 'identity unavailable'):
            r.desktop_identity(12345)

    def test_gpu_receipt_rederives_types_ids_policy_and_background_only(self):
        identity = desktop_fixture(12345)
        plain = {k: v for k, v in identity.items() if k != 'executable_sha256'}
        with mock.patch.object(r, 'gpu_snapshot', return_value=gpu_snapshot_fixture([(12345, 'C+G')])), \
                mock.patch.object(r, 'desktop_identity', return_value=identity), \
                mock.patch.object(r, 'proc_identity', return_value=plain):
            baseline = r.gpu_preflight()
        r.validate_gpu_preflight(baseline)
        changes = [lambda v: v.update(policy='ignore-every-C+G'), lambda v: v.update(runner_uid=float(os.getuid())),
                   lambda v: v.update(schema_version=True), lambda v: v.update(boot_id='unknown'),
                   lambda v: v['identities'][0].update(starttime_ticks=1.0),
                   lambda v: v['identities'][0].update(pid=12345.0),
                   lambda v: v['identities'][0].update(exe='/tmp/cosmic-files'),
                   lambda v: v['identities'][0].update(executable_sha256='a' * 64),
                   lambda v: v.update(identities=[]), lambda v: v.update(desktop_allowlist={}),
                   lambda v: v.update(snapshots=[gpu_snapshot_fixture([(12345, 'C')])] * 2)]
        for change in changes:
            value = copy.deepcopy(baseline)
            change(value)
            with self.subTest(value=value), self.assertRaises(ValueError):
                r.validate_gpu_preflight(value)

    def test_gpu_snapshot_requires_matching_explicit_complete_process_views(self):
        baseline = gpu_snapshot_fixture([(12345, 'C+G')])
        self.assertEqual(r.gpu_compute_rows(baseline)[0]['pid'], 12345)
        for value in [gpu_snapshot_fixture([(12345, 'unknown')]), gpu_snapshot_fixture([(12345, 'C+G')] * 2),
                      {**baseline, 'stdout': ''}, {**baseline, 'stdout': '12345\n12345\n'},
                      {**baseline, 'xml_stdout': '<nvidia_smi_log/>'}, {**baseline, 'xml_stdout': 'malformed'},
                      {**baseline, 'xml_stdout': baseline['xml_stdout'].replace('<type>C+G</type>', '<type>C+G</type><type>C</type>')},
                      {**baseline, 'xml_stdout': baseline['xml_stdout'].replace('</processes>', '<unknown/></processes>')},
                      {**baseline, 'xml_stdout': baseline['xml_stdout'].replace('<processes>', '<unknown>').replace('</processes>', '</unknown>')}]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                r.gpu_compute_rows(value)

    def test_desktop_v2_accepts_only_explicit_orca_cg_and_rustdesk_c(self):
        rows = [(12345, 'C+G'), (12346, 'C')]
        identities = {12345: desktop_fixture(12345, '/opt/stably-orca/orca-ide'),
                      12346: desktop_fixture(12346, '/usr/share/rustdesk/rustdesk')}
        plain = lambda pid: {k: v for k, v in identities[pid].items() if k != 'executable_sha256'}
        with mock.patch.object(r, 'gpu_snapshot', return_value=gpu_snapshot_fixture(rows)), \
                mock.patch.object(r, 'desktop_identity', side_effect=lambda pid: identities[pid]), \
                mock.patch.object(r, 'proc_identity', side_effect=plain):
            receipt = r.gpu_preflight()
        self.assertEqual(receipt['schema_version'], 2)
        self.assertEqual(receipt['policy'], 'exact-observed-desktop-by-executable-v2')
        self.assertEqual(receipt['desktop_profiles'], r.DESKTOP_BACKGROUND_PROFILES)
        self.assertEqual([p['type'] for p in receipt['identities']], ['C+G', 'C'])
        self.assertEqual(receipt['desktop_profiles']['/usr/share/rustdesk/rustdesk']['allowed_types'], ['C'])
        r.validate_gpu_preflight(receipt)

    def test_desktop_v2_rejects_every_other_compute_profile_even_known_hash(self):
        for exe in r.DESKTOP_BACKGROUND_EXECUTABLES:
            unauthorized = 'C+G' if exe == '/usr/share/rustdesk/rustdesk' else 'C'
            with self.subTest(exe=exe, kind=unauthorized), \
                    mock.patch.object(r, 'gpu_snapshot', return_value=gpu_snapshot_fixture([(12345, unauthorized)])), \
                    mock.patch.object(r, 'desktop_identity', return_value=desktop_fixture(12345, exe)), \
                    self.assertRaisesRegex(ValueError, 'type not authorized'):
                r.gpu_preflight()

    def test_rustdesk_compute_still_requires_exact_path_hash_uid_and_pid(self):
        identity = desktop_fixture(12345, '/usr/share/rustdesk/rustdesk')
        plain = {k: v for k, v in identity.items() if k != 'executable_sha256'}
        attacks = [({**plain, 'exe': '/tmp/rustdesk'}, identity['executable_sha256'], plain),
                   ({**plain, 'exe': '/usr/bin/python3'}, identity['executable_sha256'], plain),
                   ({**plain, 'exe': '/usr/bin/ollama'}, identity['executable_sha256'], plain),
                   ({**plain, 'uid': os.getuid() + 1}, identity['executable_sha256'], plain),
                   (plain, 'a' * 64, plain),
                   (plain, identity['executable_sha256'], {**plain, 'starttime_ticks': 99}),
                   (plain, identity['executable_sha256'], {**plain, 'exe_inode': 999})]
        for before, fingerprint, after in attacks:
            with self.subTest(before=before, after=after), \
                    mock.patch.object(r, 'gpu_snapshot', return_value=gpu_snapshot_fixture([(12345, 'C')])), \
                    mock.patch.object(r, 'proc_identity', side_effect=[before, after]), \
                    mock.patch.object(r, 'sha', return_value=fingerprint), self.assertRaises(ValueError):
                r.gpu_preflight()

    def test_desktop_v2_receipt_profiles_and_types_cannot_be_widened(self):
        identity = desktop_fixture(12345, '/usr/share/rustdesk/rustdesk')
        plain = {k: v for k, v in identity.items() if k != 'executable_sha256'}
        with mock.patch.object(r, 'gpu_snapshot', return_value=gpu_snapshot_fixture([(12345, 'C')])), \
                mock.patch.object(r, 'desktop_identity', return_value=identity), \
                mock.patch.object(r, 'proc_identity', return_value=plain):
            baseline = r.gpu_preflight()
        r.validate_gpu_preflight(baseline)
        changes = [lambda v: v.update(schema_version=1),
                   lambda v: v.update(policy='exact-observed-desktop-C+G-v1'),
                   lambda v: v.pop('desktop_profiles'),
                   lambda v: v['desktop_profiles']['/usr/share/rustdesk/rustdesk'].update(allowed_types=['C', 'C+G']),
                   lambda v: v['desktop_profiles']['/opt/stably-orca/orca-ide'].update(allowed_types=['C']),
                   lambda v: v['desktop_profiles']['/usr/share/rustdesk/rustdesk'].update(sha256='a' * 64),
                   lambda v: v['identities'][0].update(exe='/usr/bin/python3'),
                   lambda v: v.update(snapshots=[gpu_snapshot_fixture([(12345, 'C+G')])] * 2)]
        for change in changes:
            value = copy.deepcopy(baseline)
            change(value)
            with self.subTest(value=value), self.assertRaises(ValueError):
                r.validate_gpu_preflight(value)

    def test_rustdesk_compute_snapshot_and_starttime_races_reject(self):
        identity = desktop_fixture(12345, '/usr/share/rustdesk/rustdesk')
        plain = {k: v for k, v in identity.items() if k != 'executable_sha256'}
        first = gpu_snapshot_fixture([(12345, 'C')])
        with mock.patch.object(r, 'gpu_snapshot', side_effect=[first, gpu_snapshot_fixture([(12345, 'C+G')])]), \
                mock.patch.object(r, 'desktop_identity', return_value=identity), \
                self.assertRaisesRegex(ValueError, 'processes changed'):
            r.gpu_preflight()
        with mock.patch.object(r, 'gpu_snapshot', return_value=first), \
                mock.patch.object(r, 'desktop_identity', return_value=identity), \
                mock.patch.object(r, 'proc_identity', return_value={**plain, 'starttime_ticks': 99}), \
                self.assertRaisesRegex(ValueError, 'PID/executable changed'):
            r.gpu_preflight()

    def test_proc_identity_handles_comm_spaces_and_does_not_use_name_as_exe(self):
        proc = self.root / 'proc-fixture/12345'
        proc.mkdir(parents=True)
        executable = self.root / 'actual-executable'
        executable.write_text('synthetic executable bytes; never executed')
        (proc / 'exe').symlink_to(executable)
        fields = ['S', *['0'] * 18, '123456', '0']
        (proc / 'stat').write_text('12345 (cosmic-files ) arbitrary) ' + ' '.join(fields))
        def path(value):
            return self.root / 'proc-fixture' if str(value) == '/proc' else Path(value)
        with mock.patch.object(r, 'Path', side_effect=path):
            value = r.proc_identity(12345)
        self.assertEqual(value['starttime_ticks'], 123456)
        self.assertEqual(value['exe'], str(executable))
        self.assertNotEqual(Path(value['exe']).name, 'cosmic-files')

    def test_private_checkpoint_normalization_is_exactly_scoped(self):
        before = {'model.safetensors': 'a' * 64, 'tokenizer/tokenizer_config.json': 'b' * 64}
        after = {**before, 'tokenizer/tokenizer_config.json': 'c' * 64}
        config = {'tokenizer_class': 'TokenizersBackend', 'backend': 'tokenizers', 'is_local': True,
                  'extra_special_tokens': ['<extra>']}
        expected = {'tokenizer_class': 'PreTrainedTokenizerFast', 'extra_special_tokens': {'extra_0': '<extra>'}}
        self.assertEqual(r.validate_normalization(before, after, config, expected), ['tokenizer/tokenizer_config.json'])
        self.assertEqual(r.validate_normalization(before, before, expected, expected), [])
        for changed_after, changed_config in [({**after, 'model.safetensors': 'd' * 64}, expected),
                ({**after, 'extra.py': 'e' * 64}, expected), (after, {**expected, 'new_untrusted_field': True}),
                (after, {**expected, 'tokenizer_class': 'AnotherTokenizer'}), (before, config)]:
            with self.subTest(changed_config=changed_config), self.assertRaises(ValueError):
                r.validate_normalization(before, changed_after, config if changed_after != before else expected, changed_config)

    def test_native_tokenizer_and_cpu_model_load_before_cuda_initialization(self):
        trace, state = [], {'cuda': False}
        checkpoint = self.root / 'native-stub-checkpoint'
        a.write(checkpoint / 'tokenizer/tokenizer_config.json', {'tokenizer_class': 'PreTrainedTokenizerFast'})
        (checkpoint / 'model.safetensors').write_text('dummy bytes, never parsed')
        prepared = copy.deepcopy(self.prepared)
        prepared['inputs']['checkpoint_manifest'] = {'root': str(checkpoint), 'files': r.file_map(checkpoint)}
        def reset():
            trace.append('cuda_init')
            state['cuda'] = True
        parameter = types.SimpleNamespace(dtype='float32', device=types.SimpleNamespace(type='cpu'))
        class Model:
            encoder = types.SimpleNamespace(config=types.SimpleNamespace(_attn_implementation='sdpa'))
            def parameters(self):
                return [parameter]
            def to(self, device):
                trace.append('model_to_cuda')
                return self
            def eval(self):
                return self
        def native_load(path):
            self.assertFalse(state['cuda'])
            trace.append('native_tokenizer_and_CPU_model')
            return Model(), object(), {'option_layout': 'sequential'}
        torch = types.SimpleNamespace(float32='float32', set_num_threads=lambda n: None, manual_seed=lambda n: None,
            device=lambda name: types.SimpleNamespace(type=name), cuda=types.SimpleNamespace(
                is_initialized=lambda: state['cuda'], is_available=lambda: True, reset_peak_memory_stats=reset,
                synchronize=lambda: None, empty_cache=lambda: trace.append('close_cache')))
        output = self.root / 'native-stub-output'
        output.mkdir()
        with mock.patch.dict(sys.modules, {'torch': torch}), \
                mock.patch.object(r, 'gpu_preflight', return_value={'compute_pids': [], 'stdout': '', 'stderr': ''}), \
                mock.patch.object(r, 'import_laya', return_value=(object(), types.SimpleNamespace(load_checkpoint=native_load), lambda path: None)):
            runtime = r.CudaRuntime(a, prepared, output)
            runtime.close()
        self.assertEqual(trace, ['native_tokenizer_and_CPU_model', 'cuda_init', 'model_to_cuda', 'close_cache'])
        self.assertEqual(r.file_map(checkpoint), prepared['inputs']['checkpoint_manifest']['files'])

    def test_bootstrap_requires_membership_and_known_code_before_import(self):
        self.bootstrap.stop()
        self.bootstrap = mock.patch.object(r, 'import_preparer', wraps=r.import_preparer)
        self.bootstrap.start()
        root = self.root / 'counterfeit'
        root.mkdir()
        a.write(root / 'manifest.json', {})
        pin = seal(root)
        with mock.patch.object(r, 'PREPARATION_PIN', pin), mock.patch.object(r.importlib.util, 'spec_from_file_location') as execute:
            with self.assertRaisesRegex(ValueError, 'Mandatory'):
                r.import_preparer(root, pin)
            execute.assert_not_called()
        for name in [r.PREPARER, 'jobs.json', 'common-inputs.json', 'panels.json']:
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('{}')
        pin = seal(root)
        with mock.patch.object(r, 'PREPARATION_PIN', pin), mock.patch.object(r.importlib.util, 'spec_from_file_location') as execute:
            with self.assertRaisesRegex(ValueError, 'Unsupported preparer'):
                r.import_preparer(root, pin)
            execute.assert_not_called()

    def test_isolated_help_has_no_gpu_side_effect(self):
        result = subprocess.run([sys.executable, '-I', '-B', str(SCRIPTS / 'run_legal_applicability_selector.py'), '--help'],
                                capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('inspect-preparation', result.stdout)


if __name__ == '__main__':
    unittest.main()
