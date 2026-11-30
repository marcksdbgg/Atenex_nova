"""Synthetic 756-slot tests; no real response data, load_jobs reconstruction or ML."""

import copy
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1]
R1 = SOURCE.parent.parent
R1_FREEZE = R1 / 'r1-freeze.json'
if not R1_FREEZE.is_file():
    R1 = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/pilot240-neural-rank-response-runtime-v1')
    R1_FREEZE = R1 / 'freeze.json'


class ContinuationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sandbox = tempfile.TemporaryDirectory()
        root = Path(cls.sandbox.name) / 'runtime'
        assert hashlib.sha256(R1_FREEZE.read_bytes()).hexdigest() == 'ade841908c1afbc0a9ebe150b64cab3ed7f714aca804c5a5a947cc25f87801ff'
        r1_freeze = json.loads(R1_FREEZE.read_text())
        for name, expected in r1_freeze['files'].items():
            if name.startswith('code/'):
                raw = (R1 / name).read_bytes()
                assert hashlib.sha256(raw).hexdigest() == expected
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)
        for name in ['continue_legal_rank_responses.py', 'tests/test_continue_legal_rank_responses.py']:
            target = root / 'code/scripts' / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SOURCE / name, target)
        shutil.copyfile(R1_FREEZE, root / 'r1-freeze.json')
        files = {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in root.rglob('*') if p.is_file()}
        (root / 'freeze.json').write_text(json.dumps({'files': files}))
        cls.runtime_pin = hashlib.sha256((root / 'freeze.json').read_bytes()).hexdigest()
        spec = importlib.util.spec_from_file_location('synthetic_frozen_continuation', root / 'code/scripts/continue_legal_rank_responses.py')
        cls.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.m)
        cls.runtime = cls.m.Runtime(cls.runtime_pin)
        cls.runtime_root = root

    @classmethod
    def tearDownClass(cls):
        cls.sandbox.cleanup()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.parent, self.original = self.root / 'parent', self.root / 'original'
        self.continuation, self.output = self.root / 'continuation', self.root / 'replay'
        m, r1 = self.m, self.runtime.r1
        bundle = self.root / 'bundle.json'
        m.write(bundle, {'bundle_hash': 'c' * 64,
                         'bundle': {'passages': [], 'snapshot_id': 'fixture-snapshot', 'generation_id': 'fixture-generation'}})
        names = ['LAYA-ZS'] + [f'{arm}-s{seed}-e8' for seed in (418, 419, 420) for arm in ('BGE-FT', 'LAYA-FT')]
        configs = {self.runtime.preparer.config_name(k): {'arm': k[0], 'training_seed': k[1], 'epoch': k[2],
                                                         'primary_endpoint': True}
                   for k in self.runtime.preparer.KEYS}
        cases = ['PE-P01-A-037'] + [f'FIX-{n:03d}' for n in range(35)]
        self.jobs = []
        for qid in cases:
            for rep in range(3):
                for name in names:
                    self.jobs.append({'case_id': qid, 'config_id': name, 'role': 'tuning_validation',
                        'rank_config': configs[name], 'rank_pin': 'a' * 64, 'pack_pin': 'b' * 64,
                        'repetition': rep, 'seed': 418 + rep, 'bundle_hash': 'c' * 64,
                        'prompt': 'Synthetic question and frozen source-only context',
                        'prompt_sha256': m.digest('Synthetic question and frozen source-only context'),
                        'expected_prompt_tokens': 286, 'evidence_tokens': 12, 'bundle_path': str(bundle),
                        'bundle_envelope_sha256': m.sha(bundle)})
        interrupted = next(j for j in self.jobs if m.key(j) == ('PE-P01-A-037', 'LAYA-FT-s419-e8', 0, 418))
        self.jobs.remove(interrupted)
        self.jobs.insert(44, interrupted)
        self.design = {'jobs_digest': m.digest(self.jobs), 'fixture_only': True,
            'generator': r1.GENERATOR, 'generator_digest': r1.GENERATOR_DIGEST, 'options': r1.OPTIONS,
            'think': False, 'format': 'json', 'instruction': self.runtime.preparer.RESPONSE_INSTRUCTION,
            'split_pin': self.runtime.preparer.SPLIT_PIN, 'expected_questions': 36, 'expected_jobs': 756,
            'snapshot_id': 'fixture-snapshot', 'generation_id': 'fixture-generation',
            'reference_answers_read': False, 'held_out': False, 'generation_executed': False,
            'code': r1.capture_code(Path('.'), Path(self.runtime.preparer.__file__), write=False)}
        for name in self.design['code']:
            target = self.original / 'code' / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(self.runtime_root / 'code' / name, target)
        m.write(self.original / 'manifest.json', self.design)
        m.write(self.original / 'jobs.json', self.jobs)
        original_pin = m.seal(self.original)
        self.addCleanup(patch.stopall)
        patch.object(m, 'ORIGINAL_PIN', original_pin).start()
        # Reconstruction must not be called, even in export/read-only consumption.
        # Real pinned R1 validators, inspector, options, generator and code_closure are used.
        patch.object(r1, 'load_jobs', side_effect=AssertionError('R1 reconstruction forbidden')).start()
        patch.object(m, 'Runtime', return_value=self.runtime).start()
        parent_manifest = m.expected_r1_manifest(self.runtime, self.original, original_pin, self.design)
        m.write(self.parent / 'manifest.json', parent_manifest)
        parent_run_hash = m.digest(parent_manifest)
        for name in parent_manifest['code']:
            target = self.parent / 'code' / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(self.runtime_root / 'code' / name, target)
        self.parent_bytes = {}
        for job in self.jobs[:44]:
            row = self.normal_row(job, parent_run_hash)
            path = self.parent / m.response_path(job)
            m.write(path, row)
            self.parent_bytes[m.response_path(job)] = path.read_bytes()
        attempts = [{'job': m.identity(job), 'started_at': 'synthetic-before-send', 'run_hash': parent_run_hash}
                    for job in self.jobs[:45]]
        journal = ''.join(m.canonical(x) + '\n' for x in attempts).encode()
        m.write_bytes(self.parent / 'attempts.jsonl', journal)
        files = {p.relative_to(self.parent).as_posix(): m.sha(p) for p in self.parent.rglob('*') if p.is_file()}
        m.write(self.parent / 'interruption-freeze-v1.json', {'files': files})
        self.parent_pin = m.sha(self.parent / 'interruption-freeze-v1.json')
        patch.object(m, 'PARENT_PIN', self.parent_pin).start()
        adjudication = {'schema_version': 1, 'review_type': 'automated_technical_adjudication', 'adjudicator': '/root',
            'parent_freeze_sha256': self.parent_pin, 'parent_journal_sha256': hashlib.sha256(journal).hexdigest(),
            'attempt_ordinal': 45, 'job': m.identity(interrupted), 'decision': 'retain_unknown_without_retry',
            'reason': 'Fixture: intention was logged before any service send; outcome unknown.',
            'technical_complete': False, **{field: None for field in m.NULL_FIELDS}}
        self.adjudication = self.root / 'adjudication.json'
        m.write(self.adjudication, adjudication)
        self.adjudication_pin = m.sha(self.adjudication)
        self.calls, self.ps_models, self.endpoints = [], [], []
        self.next_raw = None
        self.fsync_counts = 0
        self.synced_files = set()
        self.synced_journal = None
        self.generate_hook = None
        real_fsync = os.fsync

        def fsync(fd):
            self.fsync_counts += 1
            result = real_fsync(fd)
            self.synced_files.add(os.readlink(f'/proc/self/fd/{fd}'))
            if os.readlink(f'/proc/self/fd/{fd}') == str(self.output / 'attempts.jsonl'):
                self.synced_journal = (self.output / 'attempts.jsonl').read_bytes()
            return result

        def request(endpoint, body=None):
            self.endpoints.append(endpoint)
            if endpoint == '/api/ps':
                return {'models': self.ps_models}
            self.assertEqual(endpoint, '/api/generate')
            self.calls.append(copy.deepcopy(body))
            if body.get('keep_alive') == 0:
                return {}
            self.assertGreater(self.fsync_counts, 0)
            self.assertTrue((self.output / 'attempts.jsonl').read_text().strip())
            self.assertEqual(self.synced_journal, (self.output / 'attempts.jsonl').read_bytes())
            if self.generate_hook:
                self.generate_hook(body)
            return copy.deepcopy(self.next_raw if self.next_raw is not None else self.raw())

        patch.object(m.os, 'fsync', side_effect=fsync).start()
        patch.object(r1, 'request', side_effect=request).start()
        patch.object(r1, 'assert_model', return_value=None).start()

    def raw(self):
        return {'model': self.runtime.r1.GENERATOR, 'response': json.dumps({'answer': 'Synthetic.', 'claims': [], 'insufficiency': None}),
                'done': True, 'done_reason': 'stop', 'prompt_eval_count': 290, 'eval_count': 4}

    def normal_row(self, job, run_hash):
        r1, m = self.runtime.r1, self.m
        raw = self.raw()
        row = {k: job[k] for k in m.JOB_METADATA}
        row.update(status='ok', error=None, response=json.loads(raw['response']), raw_response=raw,
                   complete_generation=True, run_hash=run_hash, generator_id=r1.GENERATOR,
                   wall_seconds=.1, finished_at='synthetic-finished', cache_state='cold_load',
                   cost_usd=None, legal_correctness=None, primary_success=None,
                   technical_complete=True, technical_problems=[], citation_metrics=r1.citation_metrics([], []))
        r1.validate_saved(row, job, run_hash)
        return row

    def prepare(self):
        self.pin = self.m.prepare(self.runtime_pin, self.parent, self.parent_pin, self.original,
            self.m.ORIGINAL_PIN, self.adjudication, self.adjudication_pin, self.continuation)
        return self.pin

    def reseal(self, root):
        (root / 'freeze.json').unlink()
        return self.m.seal(root)

    def test_complete_factorial_legacy_marker_payload_and_inspector(self):
        self.prepare()
        receipt = self.m.execute(self.continuation, self.pin, self.output)
        self.assertEqual(receipt['planned_outcomes'], 756)
        self.assertEqual(receipt['observed_response_rows'], 755)
        self.assertEqual(receipt['logged_request_intents'], 756)
        self.assertEqual(receipt['unobserved_intent_slots'], 1)
        self.assertEqual(len(self.calls), 711)
        self.runtime.r1.load_jobs.assert_not_called()
        context = self.m.load_complete_local(self.continuation, self.pin, self.output, self.m.sha(self.output / 'freeze.json'))
        for job, row in zip(context['jobs'], context['rows']):
            self.m.inspect_technical(row, job, context)
        marker = context['rows'][44]
        self.assertEqual(self.m.inspect_technical(marker, context['jobs'][44], context),
                         (None, [], ['interrupted_response_unobserved']))
        for field in self.m.NULL_FIELDS:
            self.assertIsNone(marker[field])
        exported = self.m.export_local(context)
        self.assertEqual(len(exported['continuation_technical_receipts']), 756)
        self.assertEqual(exported['continuation_technical_receipts'][44]['inspection'],
                         [None, [], ['interrupted_response_unobserved']])
        self.assertEqual(self.m.loads(self.m.canonical(exported))['counts']['observed_response_rows'], 755)
        for name, raw in self.parent_bytes.items():
            self.assertEqual((self.parent / name).read_bytes(), raw)
            self.assertEqual((self.output / 'legacy' / name).read_bytes(), raw)
            original, derived = self.m.loads(raw), self.m.read(self.output / name)
            derived.pop('origin')
            derived['run_hash'] = original['run_hash']
            self.assertEqual(self.m.canonical(derived), self.m.canonical(original))
        for body, job in zip(self.calls, self.jobs[45:]):
            self.assertEqual(body, {'model': self.runtime.r1.GENERATOR, 'prompt': job['prompt'], 'stream': False,
                'think': False, 'format': 'json', 'keep_alive': '5m',
                'options': {**self.runtime.r1.OPTIONS, 'seed': job['seed']}})
        self.assertEqual(self.runtime.r1.assert_model.call_count, 711)
        self.assertTrue(all(call.args == (self.runtime.r1.GENERATOR, self.runtime.r1.GENERATOR_DIGEST)
                            for call in self.runtime.r1.assert_model.call_args_list))
        forged = copy.deepcopy(marker)
        forged['wall_seconds'] = 0
        with self.assertRaisesRegex(ValueError, 'validated local context'):
            self.m.inspect_technical(forged, self.jobs[44], context)
        stripped = copy.deepcopy(context['rows'][0])
        del stripped['origin']
        with self.assertRaisesRegex(ValueError, 'validated local context'):
            self.m.inspect_technical(stripped, self.jobs[0], context)
        # F03: a mathematically valid receipt is still forbidden outside freeze.
        prepared = self.m.load_preparation(self.continuation, self.pin)
        inherited = [row for row in context['rows'] if row['origin']['kind'] != 'continuation_observation']
        extra = self.output / 'completion-000.json'
        baseline_pin = self.m.sha(self.output / 'freeze.json')
        self.m.write(extra, self.m.completion_for(prepared, self.output, inherited, []))
        with self.assertRaisesRegex(ValueError, 'exact membership'):
            self.m.load_complete_local(self.continuation, self.pin, self.output, baseline_pin)
        extra.unlink()
        original_read = self.m.committed_read
        injected = False

        def inject_after_tree(root, name, members=None):
            nonlocal injected
            value = original_read(root, name, members)
            if root == self.output and name == 'manifest.json' and not injected:
                injected = True
                self.m.write(extra, self.m.completion_for(prepared, self.output, inherited, []))
            return value

        with (patch.object(self.m, 'committed_read', side_effect=inject_after_tree),
              self.assertRaisesRegex(ValueError, 'outside frozen membership')):
            self.m.load_complete_local(self.continuation, self.pin, self.output, baseline_pin)
        extra.unlink()
        self.assertEqual(self.m.load_complete_local(self.continuation, self.pin, self.output, baseline_pin)['counts']['observed_response_rows'], 755)

    def test_limit_and_safe_resume_skip_all_inherited_and_existing(self):
        self.prepare()
        first = self.m.execute(self.continuation, self.pin, self.output, limit=1)
        self.assertEqual(first['accounted_outcome_slots'], 46)
        before = (self.output / self.m.response_path(self.jobs[45])).read_bytes()
        self.m.execute(self.continuation, self.pin, self.output, limit=1)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual((self.output / self.m.response_path(self.jobs[45])).read_bytes(), before)

    def test_new_intent_without_row_never_retried(self):
        self.prepare()
        self.m.execute(self.continuation, self.pin, self.output, limit=1)
        (self.output / self.m.response_path(self.jobs[45])).unlink()
        with self.assertRaisesRegex(ValueError, 'Unresolved new intent'):
            self.m.execute(self.continuation, self.pin, self.output)
        self.assertEqual(len(self.calls), 1)

    def test_new_interruption_during_send_retained_not_marker(self):
        self.prepare()
        self.generate_hook = lambda body: (_ for _ in ()).throw(KeyboardInterrupt())
        with self.assertRaises(KeyboardInterrupt):
            self.m.execute(self.continuation, self.pin, self.output)
        self.assertTrue((self.output / 'failure.json').exists())
        self.assertFalse((self.output / self.m.response_path(self.jobs[45])).exists())
        with self.assertRaisesRegex(ValueError, 'Failed replay'):
            self.m.execute(self.continuation, self.pin, self.output)
        self.assertEqual(len(self.calls), 1)

    def test_resident_model_never_evicted(self):
        self.prepare()
        self.ps_models = [{'name': 'unowned'}]
        with self.assertRaisesRegex(ValueError, 'without eviction'):
            self.m.execute(self.continuation, self.pin, self.output)
        self.assertEqual(self.calls, [])
        self.assertFalse(self.output.exists())

    def test_json_failure_with_observed_context_retained_as_normal_failure(self):
        self.prepare()
        self.next_raw = {**self.raw(), 'response': '{truncated', 'done_reason': 'length'}
        receipt = self.m.execute(self.continuation, self.pin, self.output, limit=1)
        row = self.m.read(self.output / self.m.response_path(self.jobs[45]))
        self.assertEqual(row['origin']['kind'], 'continuation_observation')
        self.assertFalse(row['technical_complete'])
        self.assertEqual(row['status'], 'failed')
        self.assertEqual(receipt['new_observed_response_rows'], 1)
        self.assertNotIn('prompt_token_preflight_mismatch', row['technical_problems'])

    def test_actual_context_discrepancy_stops_after_preserving_row(self):
        self.prepare()
        self.next_raw = {**self.raw(), 'prompt_eval_count': 8100}
        with self.assertRaisesRegex(RuntimeError, 'context discrepancy'):
            self.m.execute(self.continuation, self.pin, self.output)
        row = self.m.read(self.output / self.m.response_path(self.jobs[45]))
        self.assertIn('prompt_token_preflight_mismatch', row['technical_problems'])
        self.assertEqual(len(self.calls), 1)
        self.assertFalse((self.output / 'freeze.json').exists())

    def test_unobservable_new_response_is_not_promoted_to_legacy_exception(self):
        self.prepare()
        self.generate_hook = lambda body: (_ for _ in ()).throw(OSError('synthetic transport failure'))
        with self.assertRaises(RuntimeError):
            self.m.execute(self.continuation, self.pin, self.output)
        row = self.m.read(self.output / self.m.response_path(self.jobs[45]))
        self.assertIsNone(row['raw_response'])
        self.assertEqual(row['origin']['kind'], 'continuation_observation')
        self.assertIn('prompt_context_unobservable', row['technical_problems'])
        self.assertNotIn('prompt_token_preflight_mismatch', row['technical_problems'])

    def test_adjudication_requires_exact_unknown_and_external_pin(self):
        for field, value in [('wall_seconds', 0), ('technical_complete', True), ('attempt_ordinal', 45.0),
                             ('decision', 'retry'), ('parent_journal_sha256', '0' * 64)]:
            with self.subTest(field=field):
                v = self.m.read(self.adjudication)
                original = self.adjudication.read_bytes()
                v[field] = value
                self.adjudication.write_text(json.dumps(v))
                pin = self.m.sha(self.adjudication)
                with self.assertRaises(ValueError):
                    self.m.prepare(self.runtime_pin, self.parent, self.parent_pin, self.original,
                        self.m.ORIGINAL_PIN, self.adjudication, pin, self.continuation)
                self.adjudication.write_bytes(original)
                self.assertFalse(self.continuation.exists())

    def test_preparation_membership_before_r1_reconstruction(self):
        original_freeze = self.original / 'freeze.json'
        v = self.m.read(original_freeze)
        del v['files']['jobs.json']
        original_freeze.write_text(json.dumps(v))
        with (patch.object(self.m, 'ORIGINAL_PIN', self.m.sha(original_freeze)),
              self.assertRaisesRegex(ValueError, 'Required frozen membership')):
            self.prepare()
        self.runtime.r1.load_jobs.assert_not_called()

    def test_mutated_legacy_resealed_preparation_rejected(self):
        self.prepare()
        name = self.m.response_path(self.jobs[0])
        path = self.continuation / 'legacy' / name
        path.write_bytes(path.read_bytes() + b' ')
        changed_pin = self.reseal(self.continuation)
        with self.assertRaisesRegex(ValueError, 'Legacy bytes differ'):
            self.m.execute(self.continuation, changed_pin, self.output, inspect_only=True)
        self.assertEqual(self.calls, [])

    def test_resealed_plan_cannot_retry_interruption(self):
        self.prepare()
        path = self.continuation / 'plan.json'
        v = self.m.read(path)
        v[44]['disposition'] = 'new_request'
        path.write_text(json.dumps(v))
        with self.assertRaisesRegex(ValueError, 'Plan not rederived'):
            self.m.execute(self.continuation, self.reseal(self.continuation), self.output)
        self.assertEqual(self.calls, [])

    def test_changed_old_row_raw_or_marker_blocks_resume_before_new_call(self):
        self.prepare()
        self.m.execute(self.continuation, self.pin, self.output, limit=1)
        for index in (0, 44):
            with self.subTest(index=index):
                path = self.output / self.m.response_path(self.jobs[index])
                original = path.read_bytes()
                v = self.m.read(path)
                v['wall_seconds'] = 0
                path.write_text(json.dumps(v))
                with self.assertRaisesRegex(ValueError, 'Inherited transformation'):
                    self.m.execute(self.continuation, self.pin, self.output)
                path.write_bytes(original)
        self.assertEqual(len(self.calls), 1)

    def test_inspection_has_no_requests(self):
        self.prepare()
        self.assertFalse(self.m.execute(self.continuation, self.pin, self.output, inspect_only=True)['generation_executed'])
        self.assertEqual(self.calls, [])
        self.assertFalse(self.output.exists())

    def test_duplicate_json_and_traversal_rejected(self):
        with self.assertRaisesRegex(ValueError, 'Duplicate JSON'):
            self.m.loads('{"files":{},"files":{}}')
        for name in ('../escape', '/absolute', 'a//b', 'a/./b', 'a\\b'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.m.safe_member(self.root, name)

    def test_dangling_failure_marker_blocks_resume(self):
        self.prepare()
        self.m.execute(self.continuation, self.pin, self.output, limit=1)
        (self.output / 'failure.json').symlink_to('absent')
        with self.assertRaisesRegex(ValueError, 'Failed replay'):
            self.m.execute(self.continuation, self.pin, self.output)
        self.assertEqual(len(self.calls), 1)

    def test_runtime_rejects_changed_r1_code_before_import(self):
        # An isolated child cannot reuse this process's deliberate unit-test mocks.
        target = self.runtime_root / 'code/scripts/run_legal_rank_responses.py'
        original = target.read_bytes()
        target.write_bytes(original + b'\n# changed\n')
        try:
            code = ('import importlib.util; from pathlib import Path; '
                    f'p=Path({str(self.runtime_root / self.m.ENTRY)!r}); '
                    's=importlib.util.spec_from_file_location("candidate",p); m=importlib.util.module_from_spec(s); '
                    f's.loader.exec_module(m); m.Runtime({self.runtime_pin!r})')
            result = subprocess.run([sys.executable, '-I', '-B', '-c', code], text=True, capture_output=True, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Frozen member', result.stderr)
        finally:
            target.write_bytes(original)

    def test_isolated_runtime_import_uses_frozen_files_without_ml(self):
        code = ('import importlib.util,sys; from pathlib import Path; '
                f'p=Path({str(self.runtime_root / self.m.ENTRY)!r}); '
                's=importlib.util.spec_from_file_location("candidate",p); m=importlib.util.module_from_spec(s); '
                f's.loader.exec_module(m); r=m.Runtime({self.runtime_pin!r}); '
                'assert Path(r.r1.__file__).is_relative_to(r.root); '
                'backends={n:v for n,v in sys.modules.items() if n=="atenex_nova" or n.startswith("atenex_nova.")}; '
                'assert len(backends)>=10; '
                'assert backends["atenex_nova"].__file__ is None; '
                'assert list(backends["atenex_nova"].__path__)==[str(r.root/"code/backend/atenex_nova")]; '
                'assert all(Path(v.__file__).is_relative_to(r.root/"code/backend") for n,v in backends.items() if n!="atenex_nova"); '
                'assert not {"torch","transformers","numpy"}&sys.modules.keys(); print("isolated R1 import, no ML")')
        result = subprocess.run([sys.executable, '-I', '-B', '-c', code], capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('no ML', result.stdout)

    def test_existing_historical_receipt_cannot_be_rewritten_on_resume(self):
        self.prepare()
        self.m.execute(self.continuation, self.pin, self.output, limit=1)
        path = self.output / 'completion-001.json'
        receipt = self.m.read(path)
        receipt['observed_response_rows'] = 756
        path.write_text(json.dumps(receipt))
        with self.assertRaisesRegex(ValueError, 'Historical completion'):
            self.m.execute(self.continuation, self.pin, self.output)
        self.assertEqual(len(self.calls), 1)

    def test_forged_json_context_does_not_authorize_marker(self):
        self.prepare()
        prepared = self.m.load_preparation(self.continuation, self.pin)
        row = self.m.inherited_row(self.jobs[44], prepared['plan'][44], prepared, 'f' * 64)
        with self.assertRaisesRegex(ValueError, 'validated local context'):
            self.m.inspect_technical(row, self.jobs[44], {'_validated_rows': {'rows': [row]}})

    def test_resealed_completed_marker_is_rejected(self):
        self.prepare()
        self.m.execute(self.continuation, self.pin, self.output)
        path = self.output / self.m.response_path(self.jobs[44])
        row = self.m.read(path)
        row['cache_state'] = 'cold_load'
        path.write_text(json.dumps(row))
        replay_pin = self.reseal(self.output)
        with self.assertRaisesRegex(ValueError, 'Inherited transformation'):
            self.m.load_complete_local(self.continuation, self.pin, self.output, replay_pin)

    def test_bundle_change_before_run_blocks_every_service_call(self):
        self.prepare()
        bundle = Path(self.jobs[45]['bundle_path'])
        bundle.write_bytes(bundle.read_bytes() + b' ')
        with self.assertRaisesRegex(ValueError, 'Bundle source hash changed'):
            self.m.execute(self.continuation, self.pin, self.output)
        self.assertEqual(self.endpoints, [])

    def test_preloaded_foreign_backend_root_cannot_be_reused(self):
        code = ('import importlib.util,sys,types; from pathlib import Path; '
                f'p=Path({str(self.runtime_root / self.m.ENTRY)!r}); '
                's=importlib.util.spec_from_file_location("candidate",p); m=importlib.util.module_from_spec(s); '
                's.loader.exec_module(m); bad=types.ModuleType("atenex_nova"); '
                'bad.__file__="/tmp/foreign/__init__.py"; sys.modules["atenex_nova"]=bad; '
                f'm.Runtime({self.runtime_pin!r})')
        result = subprocess.run([sys.executable, '-I', '-B', '-c', code], capture_output=True, text=True, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Foreign or altered backend namespace', result.stderr)

    def test_post_import_foreign_backend_origin_is_not_ignored(self):
        code = f'''import importlib, importlib.util, sys, types
from pathlib import Path
p=Path({str(self.runtime_root / self.m.ENTRY)!r})
s=importlib.util.spec_from_file_location("candidate",p)
m=importlib.util.module_from_spec(s)
s.loader.exec_module(m)
original=importlib.import_module
def inject(name):
    value=original(name)
    if name=="run_legal_rank_responses":
        bad=types.ModuleType("atenex_nova.foreign_after_import")
        bad.__file__="/tmp/foreign.py"
        sys.modules[bad.__name__]=bad
    return value
importlib.import_module=inject
m.Runtime({self.runtime_pin!r})
'''
        result = subprocess.run([sys.executable, '-I', '-B', '-c', code], capture_output=True, text=True, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Foreign runtime module origin: atenex_nova.foreign_after_import', result.stderr)

    def test_runtime_check_revalidates_namespace_search_path(self):
        package = sys.modules['atenex_nova']
        before = list(package.__path__)
        package.__path__.append('/tmp/foreign-search')
        try:
            with self.assertRaisesRegex(ValueError, 'Foreign or altered backend namespace'):
                self.runtime.check()
        finally:
            package.__path__[:] = before
        self.assertFalse(self.output.exists())

    def test_bundle_change_during_request_keeps_raw_before_stopping(self):
        self.prepare()
        bundle = Path(self.jobs[45]['bundle_path'])
        self.generate_hook = lambda body: bundle.write_bytes(bundle.read_bytes() + b' ')
        with self.assertRaisesRegex(ValueError, 'Bundle source hash changed'):
            self.m.execute(self.continuation, self.pin, self.output)
        row = self.m.read(self.output / self.m.response_path(self.jobs[45]))
        self.assertEqual(row['raw_response'], self.raw())
        self.assertIn('bundle_changed_during_request', row['technical_problems'])
        self.assertTrue((self.output / 'failure.json').exists())
        self.assertFalse((self.output / 'freeze.json').exists())

    def test_resealed_continuation_prompt_cannot_replace_fixed_r1_jobs(self):
        self.prepare()
        path = self.continuation / 'jobs.json'
        jobs = self.m.read(path)
        jobs[45]['prompt'] = 'Changed prompt'
        jobs[45]['prompt_sha256'] = self.m.digest(jobs[45]['prompt'])
        path.write_text(json.dumps(jobs))
        with self.assertRaisesRegex(ValueError, 'Original jobs/manifest bytes changed'):
            self.m.execute(self.continuation, self.reseal(self.continuation), self.output)
        self.assertEqual(self.endpoints, [])

    def test_changed_original_preflight_is_not_silently_rebuilt(self):
        self.prepare()
        path = self.original / 'jobs.json'
        jobs = self.m.read(path)
        jobs[45]['expected_prompt_tokens'] += 1
        path.write_text(json.dumps(jobs))
        with self.assertRaisesRegex(ValueError, 'Frozen member'):
            self.m.execute(self.continuation, self.pin, self.output)
        self.assertEqual(self.endpoints, [])
        self.runtime.r1.load_jobs.assert_not_called()

    def test_raw_generator_mismatch_preserved_and_blocks_completion(self):
        self.prepare()
        self.next_raw = {**self.raw(), 'model': 'unrelated'}
        with self.assertRaisesRegex(ValueError, 'generator identity'):
            self.m.execute(self.continuation, self.pin, self.output)
        self.assertEqual(self.m.read(self.output / self.m.response_path(self.jobs[45]))['raw_response']['model'], 'unrelated')
        self.assertTrue((self.output / 'failure.json').exists())

    def test_stripping_new_origin_never_gets_normal_or_marker_credit(self):
        self.prepare()
        self.m.execute(self.continuation, self.pin, self.output, limit=1)
        path = self.output / self.m.response_path(self.jobs[45])
        row = self.m.read(path)
        del row['origin']
        path.write_text(json.dumps(row))
        with self.assertRaisesRegex(ValueError, 'New observation origin'):
            self.m.execute(self.continuation, self.pin, self.output)
        self.assertEqual(len(self.calls), 1)

    def test_normal_duration_cache_cannot_be_null_like_marker(self):
        self.prepare()
        self.m.execute(self.continuation, self.pin, self.output, limit=1)
        path = self.output / self.m.response_path(self.jobs[45])
        original = path.read_bytes()
        for field in ('wall_seconds', 'cache_state'):
            with self.subTest(field=field):
                row = self.m.loads(original)
                row[field] = None
                path.write_text(json.dumps(row))
                with self.assertRaisesRegex(ValueError, 'Observed duration/cache'):
                    self.m.execute(self.continuation, self.pin, self.output)
        self.assertEqual(len(self.calls), 1)

    def test_dangling_output_or_preparation_symlink_is_not_fresh(self):
        self.prepare()
        self.output.symlink_to('absent')
        with self.assertRaisesRegex(ValueError, 'Symlink output ancestor'):
            self.m.execute(self.continuation, self.pin, self.output)
        self.assertEqual(self.endpoints, [])

    def test_output_cannot_modify_parent_or_preparation_directory(self):
        with self.assertRaisesRegex(ValueError, 'overlap immutable'):
            self.m.prepare(self.runtime_pin, self.parent, self.parent_pin, self.original,
                           self.m.ORIGINAL_PIN, self.adjudication, self.adjudication_pin, self.parent / 'new')
        self.prepare()
        with self.assertRaisesRegex(ValueError, 'overlap immutable'):
            self.m.execute(self.continuation, self.pin, self.continuation / 'new')
        self.assertEqual(self.endpoints, [])

    def test_cleanup_failure_preserves_observation_and_blocks_resume(self):
        self.prepare()
        original_request = self.runtime.r1.request.side_effect
        saw_generation = False

        def request(endpoint, body=None):
            nonlocal saw_generation
            if endpoint == '/api/ps' and saw_generation:
                raise OSError('synthetic cleanup unavailable')
            result = original_request(endpoint, body)
            if endpoint == '/api/generate':
                saw_generation = True
            return result

        self.runtime.r1.request.side_effect = request
        with self.assertRaisesRegex(OSError, 'cleanup unavailable'):
            self.m.execute(self.continuation, self.pin, self.output, limit=1)
        self.assertEqual(self.m.read(self.output / self.m.response_path(self.jobs[45]))['raw_response'], self.raw())
        self.assertTrue((self.output / 'cleanup-failure.json').exists())
        self.assertTrue((self.output / 'failure.json').exists())
        with self.assertRaisesRegex(ValueError, 'Failed replay'):
            self.m.execute(self.continuation, self.pin, self.output)

    def test_nonstandard_model_json_preserves_text_and_stops(self):
        self.prepare()
        normal = self.raw()['response']
        cases = [normal.replace('null', value) for value in ('NaN', 'Infinity', '-Infinity', '1e999', '-1e309')]
        cases += ['{"answer":"one","answer":"two","claims":[],"insufficiency":null}',
                  json.dumps({'answer': chr(0xD800), 'claims': [], 'insufficiency': None}, ensure_ascii=True),
                  '{"answer":"x","claims":[],"extra":{"nested":[1e999]}}',
                  '{"answer":"x","claims":[{"extra":1e999}]}', '[1e999]', '1e999']
        for index, body in enumerate(cases):
            with self.subTest(index=index):
                self.output = self.root / f'nonstandard-{index}'
                self.next_raw = {**self.raw(), 'response': body}
                with self.assertRaisesRegex(RuntimeError, 'nonstandard JSON observation'):
                    self.m.execute(self.continuation, self.pin, self.output)
                row = self.m.read(self.output / self.m.response_path(self.jobs[45]))
                self.assertEqual(row['raw_response']['response'], body)
                self.assertIsNone(row['response'])
                self.assertEqual(row['status'], 'failed')
                self.assertIn('nonstandard_model_json', row['technical_problems'])
                captured = self.m.read(self.output / row['observation_capture']['relative_path'])
                self.assertEqual(captured['raw_response']['response'], body)
                self.assertTrue((self.output / 'failure.json').exists())
                self.assertFalse((self.output / 'freeze.json').exists())
        self.assertEqual(len(self.calls), len(cases))

    def test_finite_numbers_are_preserved_without_rounding_or_repairs(self):
        self.prepare()
        body = '{"answer":"x","claims":[],"insufficiency":{"finite":[1e308,-1e308,1e-999]}}'
        self.next_raw = {**self.raw(), 'response': body}
        self.m.execute(self.continuation, self.pin, self.output, limit=1)
        row = self.m.read(self.output / self.m.response_path(self.jobs[45]))
        self.assertEqual(row['raw_response']['response'], body)
        self.assertEqual(row['response']['insufficiency']['finite'], [1e308, -1e308, 0.0])
        self.assertGreaterEqual(row['wall_seconds'], row['request_wall_seconds'])
        self.assertGreaterEqual(row['observation_retention_wall_seconds'], 0)

    def test_raw_capture_is_synced_before_model_parser_and_timing_excludes_retention(self):
        self.prepare()
        body = self.raw()['response']
        load = self.m.loads
        capture_time = 7.0
        clock = [100.0]

        def parse(raw):
            if raw == body:
                paths = list((self.output / 'observations').glob('*.json'))
                self.assertEqual(len(paths), 1)
                self.assertIn(str(paths[0]), self.synced_files)
                self.assertEqual(load(paths[0].read_bytes())['raw_response'], self.raw())
            return load(raw)

        capture = self.m.capture_observation

        def capture_with_delay(*args):
            result = capture(*args)
            clock[0] += capture_time
            return result

        with (patch.object(self.m, 'loads', side_effect=parse),
              patch.object(self.m, 'capture_observation', side_effect=capture_with_delay),
              patch.object(self.m.time, 'perf_counter', side_effect=lambda: clock[0])):
            self.m.execute(self.continuation, self.pin, self.output, limit=1)
        row = self.m.read(self.output / self.m.response_path(self.jobs[45]))
        self.assertEqual(row['wall_seconds'], 0)
        self.assertEqual(row['request_wall_seconds'], 0)
        self.assertEqual(row['observation_retention_wall_seconds'], capture_time)

    def test_unexpected_derived_failures_preserve_prior_capture_without_freeze(self):
        self.prepare()
        for field in ('context_mismatch', 'citation_metrics'):
            with self.subTest(field=field):
                self.output = self.root / ('derived-failure-' + field)
                original = getattr(self.runtime.r1, field)

                def derived(*args, original=original):
                    if list((self.output / 'observations').glob('*.json')):
                        raise RuntimeError('synthetic failure after raw receipt')
                    return original(*args)

                with (patch.object(self.runtime.r1, field, side_effect=derived),
                      self.assertRaisesRegex(RuntimeError, 'after raw receipt')):
                    self.m.execute(self.continuation, self.pin, self.output)
                captures = list((self.output / 'observations').glob('*.json'))
                self.assertEqual(len(captures), 1)
                self.assertEqual(self.m.read(captures[0])['raw_response'], self.raw())
                self.assertTrue((self.output / 'failure.json').exists())
                self.assertFalse((self.output / 'freeze.json').exists())

    def test_capture_identity_or_values_cannot_be_resealed_to_change_observation(self):
        self.prepare()
        self.m.execute(self.continuation, self.pin, self.output, limit=1)
        path = self.output / self.m.response_path(self.jobs[45])
        row = self.m.read(path)
        capture = self.output / row['observation_capture']['relative_path']
        original = capture.read_bytes()
        value = self.m.loads(original)
        value['raw_response']['response'] = 'different received text'
        capture.unlink()
        self.m.write(capture, value)
        row['observation_capture']['sha256'] = self.m.sha(capture)
        path.unlink()
        self.m.write(path, row)
        with self.assertRaisesRegex(ValueError, 'capture values/identity'):
            self.m.execute(self.continuation, self.pin, self.output)

    def test_three_timing_fields_are_finite_nonnegative_numbers_and_capture_bound(self):
        self.prepare()
        self.m.execute(self.continuation, self.pin, self.output, limit=1)
        path = self.output / self.m.response_path(self.jobs[45])
        valid = self.m.read(path)
        for name in ('wall_seconds', 'request_wall_seconds', 'observation_retention_wall_seconds'):
            for value in (None, True, -1, float('nan'), float('inf')):
                with self.subTest(name=name, value=repr(value)):
                    row = copy.deepcopy(valid)
                    row[name] = value
                    with self.assertRaises(ValueError):
                        self.m.validate_observation(self.runtime, row, self.jobs[45], row['run_hash'])
        row = copy.deepcopy(valid)
        row['request_wall_seconds'] = row['wall_seconds'] + 1
        with self.assertRaisesRegex(ValueError, 'timing'):
            self.m.validate_observation(self.runtime, row, self.jobs[45], row['run_hash'])
        row['request_wall_seconds'] = valid['request_wall_seconds'] + 0.001
        path.unlink()
        self.m.write(path, row)
        with self.assertRaisesRegex(ValueError, 'capture values/identity'):
            self.m.execute(self.continuation, self.pin, self.output)

    def test_unserializable_service_value_has_ascii_forensic_representation(self):
        self.prepare()
        cyclic = {}
        cyclic['self'] = cyclic
        for index, value in enumerate([float('nan'), float('inf'), {1, 2}, cyclic, chr(0xD800),
                                       (1, 2), {1: 'integer key'}]):
            with self.subTest(index=index):
                self.output = self.root / f'non-json-{index}'
                self.next_raw = {**self.raw(), 'unserializable_metadata': value}
                with self.assertRaisesRegex(RuntimeError, 'nonstandard JSON observation'):
                    self.m.execute(self.continuation, self.pin, self.output)
                row = self.m.read(self.output / self.m.response_path(self.jobs[45]))
                self.assertIsNone(row['raw_response'])
                self.assertIn('non_json_service_observation', row['technical_problems'])
                evidence = row['forensic_observation']
                path = self.output / evidence['relative_path']
                path.read_bytes().decode('ascii')
                self.assertEqual(self.m.sha(path), evidence['sha256'])
                forensic = self.m.read(path)
                self.assertEqual(forensic['kind'], 'python_repr_not_wire_bytes')
                self.assertFalse(forensic['wire_bytes_available'])
                self.assertTrue((self.output / 'failure.json').exists())
                self.assertFalse((self.output / 'freeze.json').exists())

    def test_inspector_exception_after_receipt_does_not_lose_raw(self):
        self.prepare()
        original = self.runtime.r1.inspect_generation_row

        def inspect(row):
            if row.get('origin', {}).get('kind') == 'continuation_observation':
                raise RecursionError('synthetic inspection depth')
            return original(row)

        with (patch.object(self.runtime.r1, 'inspect_generation_row', side_effect=inspect),
              self.assertRaisesRegex(RuntimeError, 'technical inspection failed')):
            self.m.execute(self.continuation, self.pin, self.output)
        row = self.m.read(self.output / self.m.response_path(self.jobs[45]))
        self.assertEqual(row['raw_response'], self.raw())
        self.assertIn('technical_inspection_failed', row['technical_problems'])
        self.assertTrue((self.output / 'failure.json').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
