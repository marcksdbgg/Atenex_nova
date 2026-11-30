"""A4 synthetic source/payload/retention attacks; no real A data or service."""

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
from http.client import RemoteDisconnected
from pathlib import Path
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1]
BASE = SOURCE.parent.parent
BASE_FREEZE = BASE / 'base-freeze.json'
if not BASE_FREEZE.is_file():
    BASE = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/pilot240-applicability-response-runtime-v3')
    BASE_FREEZE = BASE / 'freeze.json'


class PinnedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sandbox = tempfile.TemporaryDirectory()
        root = Path(cls.sandbox.name) / 'runtime'
        assert hashlib.sha256(BASE_FREEZE.read_bytes()).hexdigest() == '1ecad90bf948367921b9fe2cd01f034898cc2a8d4231f8ee2e5b868f35ebee7d'
        original = json.loads(BASE_FREEZE.read_text())['files']
        for name, expected in original.items():
            if name.startswith('code/'):
                raw = (BASE / name).read_bytes()
                assert hashlib.sha256(raw).hexdigest() == expected
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)
        for name in ('run_legal_applicability_responses_pinned.py', 'tests/test_run_legal_applicability_responses_pinned.py'):
            target = root / 'code/scripts' / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SOURCE / name, target)
        shutil.copyfile(BASE_FREEZE, root / 'base-freeze.json')
        (root / 'origin.json').write_text('{"fixture_only":true}')
        files = {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in root.rglob('*') if p.is_file()}
        (root / 'freeze.json').write_text(json.dumps({'files': files}))
        cls.runtime_pin = hashlib.sha256((root / 'freeze.json').read_bytes()).hexdigest()
        spec = importlib.util.spec_from_file_location('fixture_a4', root / 'code/scripts/run_legal_applicability_responses_pinned.py')
        cls.m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.m)
        cls.rt = cls.m.Runtime(cls.runtime_pin)
        cls.runtime_root = root

    @classmethod
    def tearDownClass(cls):
        cls.sandbox.cleanup()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.prep, self.packs, self.output = self.root / 'prep', self.root / 'packs', self.root / 'replay'
        m = self.m
        conditions = self.rt.preparer.fixed_protocol()['conditions']
        m.write(self.packs / 'manifest.json', {'selector_pin': 'a' * 64,
            'reference_read': False, 'generation_executed': False})
        self.jobs = []
        for qnum in range(36):
            cid = f'Q-{qnum:03d}'
            for name, (arm, mode) in conditions.items():
                bundle = {'query_id': cid, 'snapshot_id': 'fixture-source', 'generation_id': 'fixture-generation',
                          'passages': [], 'token_budget': 100, 'used_tokens': 4}
                row = {'query': {'id': cid, 'question': 'Synthetic question ' + cid}, 'role': 'tuning_validation',
                    'condition': name, 'arm': arm, 'mode': mode, 'bundle': bundle, 'bundle_hash': m.digest(bundle),
                    'context_rendered': 'Synthetic frozen source ' + cid + '/' + name, 'context_tokens': 12}
                m.write(self.packs / f'bundles/{name}/{cid}.json', row)
            # A deliberately varied published order; runner must not re-interleave.
            for rep in range(3):
                names = list(conditions)
                if rep == 1:
                    names.reverse()
                for name in names:
                    arm, mode = conditions[name]
                    path = self.packs / f'bundles/{name}/{cid}.json'
                    row = m.read(path)
                    prompt = self.rt.preparer.fixed_protocol()['instruction'] + '\n\nPREGUNTA:\n' + row['query']['question']
                    prompt += '\n\nCONTEXTO DOCUMENTAL Y PASAJES:\n' + row['context_rendered']
                    self.jobs.append({'case_id': cid, 'config_id': name, 'role': 'tuning_validation',
                        'selector_config': {'arm': arm, 'mode': mode, 'primary': mode == 'warning_only'},
                        'selector_pin': 'a' * 64, 'pack_pin': '', 'repetition': rep, 'seed': 418 + rep,
                        'bundle_hash': row['bundle_hash'], 'bundle_path': str(path.resolve()),
                        'bundle_envelope_sha256': m.sha(path), 'prompt': prompt, 'prompt_sha256': m.digest(prompt),
                        'expected_prompt_tokens': 286, 'context_tokens': 12, 'evidence_tokens': 4})
        self.pack_pin = m.seal(self.packs)
        for j in self.jobs:
            j['pack_pin'] = self.pack_pin
        code = self.rt.preparer.capture_code(self.prep, Path(self.rt.preparer.__file__), write=False)
        for name in code:
            target = self.prep / 'code' / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(self.runtime_root / 'code' / name, target)
        self.design = {**self.rt.preparer.fixed_protocol(), 'code': code, 'status': 'Planned',
            'pack_root': str(self.packs.resolve()), 'pack_pin': self.pack_pin, 'tokenizer': {'fixture_only': True},
            'snapshot_id': 'fixture-source', 'generation_id': 'fixture-generation', 'jobs_digest': m.digest(self.jobs)}
        m.write(self.prep / 'manifest.json', self.design)
        m.write(self.prep / 'jobs.json', self.jobs)
        self.pin = m.seal(self.prep)
        self.addCleanup(patch.stopall)
        patch.object(m, 'PREPARATION_PIN', self.pin).start()
        patch.object(m, 'PACK_PIN', self.pack_pin).start()
        patch.object(m, 'Runtime', return_value=self.rt).start()
        patch.object(self.rt.base, 'load_jobs', side_effect=AssertionError('A3 load_jobs forbidden')).start()
        patch.object(self.rt.preparer, 'load_jobs', side_effect=AssertionError('A3 load_jobs forbidden')).start()
        patch.object(self.rt.preparer, 'assemble', side_effect=AssertionError('Assembly forbidden')).start()
        patch.object(self.rt.preparer, 'tokenizers', side_effect=AssertionError('Tokenizer forbidden')).start()
        patch.object(self.rt.base, 'assert_model', return_value=None).start()
        self.calls, self.models, self.synced = [], [], set()
        self.override = False
        self.next_raw, self.raise_request, self.generate_hook, self.fsync_hook = None, None, None, None
        self.simulate_residency, self.fail_release, self.foreign_at_release = False, False, False
        self.unloads, self.unload_hook = [], None
        real_fsync = os.fsync

        def fsync(fd):
            result = real_fsync(fd)
            target = os.readlink(f'/proc/self/fd/{fd}')
            self.synced.add(target)
            if self.fsync_hook and target == str(self.output / 'attempts.jsonl'):
                self.fsync_hook()
            return result

        def request(endpoint, body=None):
            if endpoint == '/api/ps':
                return {'models': self.models}
            self.assertEqual(endpoint, '/api/generate')
            if body.get('keep_alive') == 0:
                self.assertTrue(self.simulate_residency, 'Fixture never acquires residency; unneeded eviction')
                self.unloads.append(copy.deepcopy(body))
                if self.unload_hook:
                    self.unload_hook()
                if not self.fail_release:
                    self.models = []
                return {'done': True}
            self.assertIn(str(self.output / 'attempts.jsonl'), self.synced)
            intent = m.loads((self.output / 'attempts.jsonl').read_bytes().splitlines()[-1])
            self.assertEqual(intent['job']['seed'], body['options']['seed'])
            self.calls.append(copy.deepcopy(body))
            if self.simulate_residency:
                self.models = [{'name': self.rt.base.GENERATOR, 'digest': self.rt.base.GENERATOR_DIGEST}]
            if self.generate_hook:
                self.generate_hook()
            if self.raise_request:
                raise self.raise_request
            if self.foreign_at_release and len(self.calls) == 7:
                self.models = [{'name': 'foreign-model', 'digest': 'f' * 64}]
            return copy.deepcopy(self.next_raw if self.override else self.raw())

        patch.object(m.os, 'fsync', side_effect=fsync).start()
        patch.object(self.rt.base, 'request', side_effect=request).start()

    def raw(self):
        return {'model': self.rt.base.GENERATOR,
                'response': json.dumps({'answer': 'Synthetic.', 'claims': [], 'insufficiency': None}),
                'done': True, 'done_reason': 'stop', 'prompt_eval_count': 290, 'eval_count': 4}

    def execute(self, **kwargs):
        return self.m.execute(self.prep, self.pin, self.output, runtime_pin=self.runtime_pin, **kwargs)

    def first_row(self):
        return self.m.read(self.output / self.m.response_path(self.jobs[0]))

    def rewrite(self, path, value):
        path.unlink()
        self.m.write(path, value)

    def reseal(self, root):
        (root / 'freeze.json').unlink()
        return self.m.seal(root)

    def test_full540_original_order_payload_export_and_closed_membership(self):
        receipt = self.execute()
        self.assertEqual(receipt['raw_service_responses_observed'], 540)
        self.assertEqual(receipt['outcome_slots_accounted'], 540)
        self.assertEqual(receipt['primary_slots_accounted'], 324)
        self.assertEqual(receipt['descriptive_slots_accounted'], 216)
        self.assertEqual(len(self.calls), 540)
        for wire, job in zip(self.calls, self.jobs):
            self.assertEqual(wire, {'model': self.rt.base.GENERATOR, 'prompt': job['prompt'], 'stream': False,
                'think': False, 'format': 'json', 'keep_alive': '5m',
                'options': {**self.rt.base.OPTIONS, 'seed': job['seed']}})
        self.rt.preparer.assemble.assert_not_called()
        self.rt.preparer.tokenizers.assert_not_called()
        pin = self.m.sha(self.output / 'freeze.json')
        ctx = self.m.load_complete_local(self.prep, self.pin, self.output, pin, runtime_pin=self.runtime_pin)
        exported = self.m.export_local(ctx)
        self.assertEqual(len(exported['pinned_technical_receipts']), 540)
        self.assertNotIn('continuation_technical_receipts', exported)
        self.assertEqual(exported['rows'][0]['origin']['kind'], 'a4_observation')
        self.assertEqual(self.m.loads(self.m.canonical(exported))['counts']['logged_request_intents'], 540)
        # Export in a separate authenticated process without a review bootstrap.
        child = f'''import importlib.util,json,sys
from pathlib import Path
def guard(event,args):
    if event.startswith('socket.'):
        raise RuntimeError('Network forbidden')
sys.addaudithook(guard)
s=importlib.util.spec_from_file_location('fixture_child',Path({str(self.runtime_root / self.m.ENTRY)!r}))
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
m.PREPARATION_PIN={self.pin!r};m.PACK_PIN={self.pack_pin!r}
c=m.load_complete_local(Path({str(self.prep)!r}),{self.pin!r},Path({str(self.output)!r}),{pin!r},runtime_pin={self.runtime_pin!r})
v=m.export_local(c);roundtrip=json.loads(json.dumps(v,ensure_ascii=True,allow_nan=False))
assert len(roundtrip['pinned_technical_receipts'])==540
assert not {{'torch','numpy','transformers'}}&sys.modules.keys()
print(json.dumps({{'raw_service_responses_observed':roundtrip['counts']['raw_service_responses_observed'],'receipts':len(roundtrip['pinned_technical_receipts'])}}))
'''
        process = subprocess.run([sys.executable, '-I', '-B', '-c', child], cwd='/tmp',
                                 capture_output=True, text=True, check=False)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(json.loads(process.stdout)['receipts'], 540)
        forged = copy.deepcopy(ctx['rows'][0])
        forged['origin']['kind'] = 'unobserved_interruption'
        with self.assertRaisesRegex(ValueError, 'privately validated'):
            self.m.inspect_technical(forged, self.jobs[0], ctx)
        # Even a correct historical receipt is not authorized outside the freeze.
        prepared = self.m.load_preparation(self.prep, self.pin, runtime_pin=self.runtime_pin)
        extra = self.output / 'completion-000.json'
        self.m.write(extra, self.m.completion(prepared, self.output, [], []))
        with self.assertRaisesRegex(ValueError, 'exact membership'):
            self.m.load_complete_local(self.prep, self.pin, self.output, pin, runtime_pin=self.runtime_pin)
        extra.unlink()
        original_read = self.m.committed_read
        injected = False

        def inject(root, name, members=None):
            nonlocal injected
            value = original_read(root, name, members)
            if root == self.output and name == 'manifest.json' and not injected:
                injected = True
                self.m.write(extra, self.m.completion(prepared, self.output, [], []))
            return value

        with (patch.object(self.m, 'committed_read', side_effect=inject),
              self.assertRaisesRegex(ValueError, 'outside frozen membership')):
            self.m.load_complete_local(self.prep, self.pin, self.output, pin, runtime_pin=self.runtime_pin)
        extra.unlink()
        self.assertEqual(self.m.load_complete_local(self.prep, self.pin, self.output, pin,
                         runtime_pin=self.runtime_pin)['counts']['raw_service_responses_observed'], 540)

    def test_inspect_only_has_no_api_assembly_or_tokenizer(self):
        self.assertFalse(self.execute(inspect_only=True)['generation_executed'])
        self.assertEqual(self.calls, [])
        self.assertFalse(self.output.exists())

    def test_limit_resume_preserves_original_row_capture_and_receipts(self):
        self.execute(limit=1)
        first = (self.output / self.m.response_path(self.jobs[0])).read_bytes()
        capture = self.output / self.first_row()['observation_capture']['relative_path']
        original = capture.read_bytes()
        old_receipt = (self.output / 'completion-001.json').read_bytes()
        second = self.execute(limit=1)
        self.assertEqual(second['outcome_slots_accounted'], 2)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual((self.output / self.m.response_path(self.jobs[0])).read_bytes(), first)
        self.assertEqual(capture.read_bytes(), original)
        self.assertEqual((self.output / 'completion-001.json').read_bytes(), old_receipt)

    def test_unresolved_intent_cannot_be_retried_or_replaced_by_marker(self):
        self.execute(limit=1)
        (self.output / self.m.response_path(self.jobs[0])).unlink()
        with self.assertRaisesRegex(ValueError, 'Unresolved request intent'):
            self.execute(limit=1)
        self.assertEqual(len(self.calls), 1)

    def test_request_exception_without_return_is_not_observed_raw(self):
        self.raise_request = OSError('synthetic transport interruption')
        with self.assertRaisesRegex(RuntimeError, 'unobservable context'):
            self.execute()
        row = self.first_row()
        self.assertIsNone(row['raw_response'])
        self.assertNotIn('observation_capture', row)
        self.assertIsNone(row['cache_state'])
        d = self.m.read(self.output / 'failure.json')['counts']
        self.assertEqual((d['outcome_slots_accounted'], d['logged_request_intents'], d['raw_service_responses_observed']), (1, 1, 0))
        self.assertEqual(d['unobserved_intent_slots'], 1)
        self.assertFalse((self.output / 'freeze.json').exists())
        with self.assertRaisesRegex(ValueError, 'Failed replay'):
            self.execute()
        self.assertEqual(len(self.calls), 1)

    def test_nonobject_json_is_captured_but_not_counted_as_service_object(self):
        self.override, self.next_raw = True, []
        with self.assertRaisesRegex(RuntimeError, 'unobservable context'):
            self.execute()
        d = self.m.read(self.output / 'failure.json')['counts']
        self.assertEqual(d['raw_service_responses_observed'], 0)
        self.assertEqual(d['captured_nonobject_json_values'], 1)
        self.assertEqual(d['unobserved_intent_slots'], 0)

    def test_remote_disconnect_has_no_raw_capture_or_marker_exception(self):
        self.raise_request = RemoteDisconnected('synthetic no HTTP response received')
        with self.assertRaisesRegex(RuntimeError, 'unobservable context'):
            self.execute()
        row = self.first_row()
        self.assertIn('RemoteDisconnected', row['error'])
        self.assertIsNone(row['raw_response'])
        self.assertIsNone(row['cache_state'])
        self.assertEqual(row['origin']['kind'], 'a4_observation')
        self.assertNotIn('observation_capture', row)
        self.assertNotIn('forensic_observation', row)
        d = self.m.read(self.output / 'failure.json')['counts']
        self.assertEqual((d['logged_request_intents'], d['raw_service_responses_observed'], d['unobserved_intent_slots']), (1, 0, 1))
        self.assertGreaterEqual(row['request_wall_seconds'], 0)
        with self.assertRaisesRegex(ValueError, 'Failed replay'):
            self.execute()
        self.assertEqual(len(self.calls), 1)

    def test_nonstandard_model_json_always_retains_exact_text_before_abort(self):
        normal = self.raw()['response']
        cases = [normal.replace('null', x) for x in ('NaN', 'Infinity', '-Infinity', '1e999', '-1e309')]
        cases += ['{"answer":"x","claims":[],"insufficiency":null,"extra":[{"deep":1e999}]}',
                  '{"answer":"first","answer":"second","claims":[],"insufficiency":null}',
                  json.dumps({'answer': chr(0xD800), 'claims': [], 'insufficiency': None}),
                  json.dumps({'answer': 'x', 'claims': [{'text': 'x', 'citations': [{'passage_id': 'outside', 'quote': chr(0xD800)}]}], 'insufficiency': None}),
                  '[1e999]', '1e999']
        for index, body in enumerate(cases):
            with self.subTest(index=index):
                self.output = self.root / f'bad-json-{index}'
                self.override, self.next_raw = True, {**self.raw(), 'response': body}
                with self.assertRaisesRegex(RuntimeError, 'nonstandard observation'):
                    self.execute()
                row = self.first_row()
                self.assertEqual(row['raw_response']['response'], body)
                captured = self.m.read(self.output / row['observation_capture']['relative_path'])
                self.assertEqual(captured['raw_response']['response'], body)
                self.assertIsNone(row['response'])
                self.assertFalse(row['technical_complete'])
                self.assertFalse((self.output / 'freeze.json').exists())
                d = self.m.read(self.output / 'failure.json')['counts']
                self.assertEqual(d['raw_service_responses_observed'], 1)

    def test_python_nonjson_forensic_never_counts_as_raw_json(self):
        cycle = {}
        cycle['self'] = cycle
        for index, value in enumerate([float('nan'), float('inf'), {1, 2}, cycle, chr(0xD800), (1, 2), {1: 'not a JSON key'}]):
            with self.subTest(index=index):
                self.output = self.root / f'non-json-{index}'
                self.override, self.next_raw = True, {**self.raw(), 'extra': value}
                with self.assertRaisesRegex(RuntimeError, 'nonstandard observation'):
                    self.execute()
                row = self.first_row()
                self.assertIsNone(row['raw_response'])
                self.assertNotIn('observation_capture', row)
                ref = row['forensic_observation']
                self.assertEqual(self.m.sha(self.output / ref['relative_path']), ref['sha256'])
                (self.output / ref['relative_path']).read_bytes().decode('ascii')
                d = self.m.read(self.output / 'failure.json')['counts']
                self.assertEqual(d['raw_service_responses_observed'], 0)
                self.assertEqual(d['forensic_python_representations_retained'], 1)
                self.assertFalse((self.output / 'freeze.json').exists())

    def test_ordinary_malformed_json_remains_a_retained_technical_failure(self):
        self.override, self.next_raw = True, {**self.raw(), 'response': '{'}
        r = self.execute(limit=1)
        self.assertEqual(r['raw_service_responses_observed'], 1)
        self.assertFalse(self.first_row()['technical_complete'])
        self.assertEqual(self.first_row()['raw_response']['response'], '{')

    def test_capture_fsync_precedes_parser_and_retention_is_measured_separately(self):
        original, capture = self.m.loads, self.m.capture_observation
        clock = [10.0]
        body = self.raw()['response']

        def parse(value):
            if value == body:
                paths = list((self.output / 'observations').glob('*.json'))
                self.assertEqual(len(paths), 1)
                self.assertIn(str(paths[0]), self.synced)
            return original(value)

        def delayed(*args):
            result = capture(*args)
            clock[0] += 7.0
            return result

        with (patch.object(self.m, 'loads', side_effect=parse),
              patch.object(self.m, 'capture_observation', side_effect=delayed),
              patch.object(self.m.time, 'perf_counter', side_effect=lambda: clock[0])):
            self.execute(limit=1)
        row = self.first_row()
        self.assertEqual((row['wall_seconds'], row['request_wall_seconds'], row['observation_retention_wall_seconds']), (0.0, 0.0, 7.0))

    def test_derived_failures_preserve_raw_even_without_response_row(self):
        for field in ('inspect_generation_row', 'context_mismatch', 'citation_metrics'):
            with self.subTest(field=field):
                self.output = self.root / field
                with (patch.object(self.rt.base, field, side_effect=RuntimeError('derived failure')),
                      self.assertRaises(RuntimeError)):
                    self.execute()
                paths = list((self.output / 'observations').glob('*.json'))
                self.assertEqual(len(paths), 1)
                self.assertEqual(self.m.read(paths[0])['raw_response'], self.raw())
                d = self.m.read(self.output / 'failure.json')['counts']
                self.assertEqual(d['raw_service_responses_observed'], 1)
                self.assertEqual(d['unobserved_intent_slots'], 0)
                self.assertFalse((self.output / 'freeze.json').exists())

    def test_source_mutation_before_intent_or_during_fsync_prevents_send(self):
        source = Path(self.jobs[0]['bundle_path'])
        original = source.read_bytes()
        for phase in ('model-check', 'fsync'):
            with self.subTest(phase=phase):
                self.output = self.root / phase
                source.write_bytes(original)

                def corrupt():
                    source.write_bytes(original + b' ')

                if phase == 'model-check':
                    self.rt.base.assert_model.side_effect = lambda *_: corrupt()
                else:
                    self.rt.base.assert_model.side_effect = None
                    self.fsync_hook = corrupt
                with self.assertRaisesRegex(ValueError, 'Committed read hash'):
                    self.execute()
                self.assertEqual(self.calls, [])
                d = self.m.read(self.output / 'failure.json')['counts']
                self.assertEqual(d['logged_request_intents'], int(phase == 'fsync'))
        source.write_bytes(original)

    def test_source_change_after_response_keeps_raw_and_stops(self):
        source = Path(self.jobs[0]['bundle_path'])
        self.generate_hook = lambda: source.write_bytes(source.read_bytes() + b' ')
        with self.assertRaisesRegex(ValueError, 'Committed read hash'):
            self.execute()
        self.assertEqual(self.first_row()['raw_response'], self.raw())
        self.assertIn('source_changed_during_request', self.first_row()['technical_problems'])
        self.assertEqual(len(self.calls), 1)

    def test_preparation_jobs_change_before_send_blocks_api(self):
        original = (self.prep / 'jobs.json').read_bytes()
        self.rt.base.assert_model.side_effect = lambda *_: (self.prep / 'jobs.json').write_bytes(original + b' ')
        with self.assertRaisesRegex(ValueError, 'Committed read hash'):
            self.execute()
        self.assertEqual(self.calls, [])

    def test_resealed_changed_prompt_cannot_replace_source_template(self):
        changed = copy.deepcopy(self.jobs)
        changed[0]['prompt'] += 'Injected instruction'
        changed[0]['prompt_sha256'] = self.m.digest(changed[0]['prompt'])
        manifest = copy.deepcopy(self.design)
        manifest['jobs_digest'] = self.m.digest(changed)
        self.rewrite(self.prep / 'jobs.json', changed)
        self.rewrite(self.prep / 'manifest.json', manifest)
        self.pin = self.reseal(self.prep)
        self.m.PREPARATION_PIN = self.pin  # explicitly authorized mutated fixture pin
        with self.assertRaisesRegex(ValueError, 'source template'):
            self.execute(inspect_only=True)
        self.assertEqual(self.calls, [])

    def test_job_seed_role_and_config_mutations_rejected_after_fixture_reseal(self):
        original_jobs = (self.prep / 'jobs.json').read_bytes()
        original_manifest = (self.prep / 'manifest.json').read_bytes()
        for field, value in [('seed', 419), ('repetition', False), ('role', 'teacher_validation'),
                             ('selector_config', {'arm': 'A-OFF', 'mode': 'warning_only', 'primary': False})]:
            with self.subTest(field=field):
                jobs = self.m.loads(original_jobs)
                jobs[0][field] = value
                manifest = self.m.loads(original_manifest)
                manifest['jobs_digest'] = self.m.digest(jobs)
                self.rewrite(self.prep / 'jobs.json', jobs)
                self.rewrite(self.prep / 'manifest.json', manifest)
                self.pin = self.reseal(self.prep)
                self.m.PREPARATION_PIN = self.pin
                with self.assertRaises(ValueError):
                    self.execute(inspect_only=True)
                self.assertEqual(self.calls, [])

    def test_missing_membership_and_external_pins_rejected_before_api(self):
        frozen = self.m.read(self.prep / 'freeze.json')
        del frozen['files']['jobs.json']
        self.rewrite(self.prep / 'freeze.json', frozen)
        self.pin = self.m.sha(self.prep / 'freeze.json')
        self.m.PREPARATION_PIN = self.pin
        with self.assertRaisesRegex(ValueError, 'Required frozen membership'):
            self.execute(inspect_only=True)
        self.assertEqual(self.calls, [])

    def test_bundle_hash_or_source_identity_reseal_cannot_forge_job_binding(self):
        source = Path(self.jobs[0]['bundle_path'])
        row = self.m.read(source)
        row['bundle']['generation_id'] = 'different-generation'
        row['bundle_hash'] = self.m.digest(row['bundle'])
        self.rewrite(source, row)
        self.pack_pin = self.reseal(self.packs)
        self.m.PACK_PIN = self.pack_pin
        jobs = copy.deepcopy(self.jobs)
        for j in jobs:
            j['pack_pin'] = self.pack_pin
            if j['bundle_path'] == str(source):
                j['bundle_envelope_sha256'] = self.m.sha(source)
                j['bundle_hash'] = row['bundle_hash']
        manifest = copy.deepcopy(self.design)
        manifest.update(pack_pin=self.pack_pin, jobs_digest=self.m.digest(jobs))
        self.rewrite(self.prep / 'jobs.json', jobs)
        self.rewrite(self.prep / 'manifest.json', manifest)
        self.pin = self.reseal(self.prep)
        self.m.PREPARATION_PIN = self.pin
        with self.assertRaisesRegex(ValueError, 'source identity'):
            self.execute(inspect_only=True)

    def test_capture_raw_or_http_time_cannot_be_detached_on_resume(self):
        self.execute(limit=1)
        path = self.output / self.m.response_path(self.jobs[0])
        row = self.first_row()
        capture = self.output / row['observation_capture']['relative_path']
        changed = self.m.read(capture)
        changed['raw_response']['response'] = 'Other observed response'
        self.rewrite(capture, changed)
        row['observation_capture']['sha256'] = self.m.sha(capture)
        self.rewrite(path, row)
        with self.assertRaisesRegex(ValueError, 'capture values/identity'):
            self.execute(limit=1)
        self.assertEqual(len(self.calls), 1)

    def test_three_durations_are_finite_nonnegative_numbers_not_booleans(self):
        self.execute(limit=1)
        row = self.first_row()
        prepared = self.m.load_preparation(self.prep, self.pin, runtime_pin=self.runtime_pin)
        for field in ('wall_seconds', 'request_wall_seconds', 'observation_retention_wall_seconds'):
            for value in (None, True, -1, float('inf'), float('nan')):
                with self.subTest(field=field, value=repr(value)):
                    changed = copy.deepcopy(row)
                    changed[field] = value
                    with self.assertRaisesRegex(ValueError, 'timing'):
                        self.m.validate_observation(prepared, changed, self.jobs[0], row['run_hash'])

    def test_resident_unowned_model_is_never_evicted(self):
        self.models = [{'name': 'other-model'}]
        with self.assertRaisesRegex(ValueError, 'queue without eviction'):
            self.execute()
        self.assertEqual(self.calls, [])

    def test_seven_observation_residency_cap_cold_boundary_and_separate_release_wall(self):
        self.simulate_residency = True
        receipt = self.execute(limit=15)
        self.assertEqual(len(self.calls), 15)
        self.assertEqual(self.unloads, [{'model': self.rt.base.GENERATOR, 'keep_alive': 0}] * 3)
        rows = [self.m.read(self.output / self.m.response_path(j)) for j in self.jobs[:15]]
        self.assertEqual([i + 1 for i, r in enumerate(rows) if r['cache_state'] == 'cold_load'], [1, 8, 15])
        events = [self.m.read(p) for p in sorted((self.output / 'residency').glob('*.json'))]
        self.assertEqual([e['observed_service_responses'] for e in events], [7, 7, 1])
        self.assertEqual([e['reason'] for e in events], ['request_intent_cap', 'request_intent_cap', 'partial_stop'])
        self.assertEqual([e['logged_request_intents'] for e in events], [7, 7, 1])
        self.assertEqual(receipt['owned_model_unload_requests'], 3)
        self.assertEqual(receipt['model_release_wall_seconds'], sum(e['wall_seconds'] for e in events))
        self.assertTrue(all(e['absence_confirmed'] and not e['includes_event_file_io'] for e in events))
        # A partial invocation resumes only after a recorded model absence.
        self.execute(limit=1)
        row = self.m.read(self.output / self.m.response_path(self.jobs[15]))
        self.assertEqual(row['cache_state'], 'cold_load')

    def test_release_failure_stops_after_seven_without_a_complete_freeze(self):
        self.simulate_residency, self.fail_release = True, True
        with self.assertRaisesRegex(ValueError, 'did not unload'):
            self.execute(limit=8)
        self.assertEqual(len(self.calls), 7)
        self.assertTrue((self.output / 'failure.json').is_file())
        self.assertTrue((self.output / 'cleanup-failure.json').is_file())
        self.assertFalse((self.output / 'freeze.json').exists())
        with self.assertRaisesRegex(ValueError, 'Failed replay'):
            self.execute()
        self.assertEqual(len(self.calls), 7)

    def test_measured_release_interval_is_outside_generation_wall(self):
        self.simulate_residency = True
        clock = [0.0]

        def delay():
            clock[0] += 3.0

        self.unload_hook = delay
        with patch.object(self.m.time, 'perf_counter', side_effect=lambda: clock[0]):
            receipt = self.execute(limit=8)
        self.assertEqual(receipt['model_release_wall_seconds'], 6.0)
        for job in self.jobs[:8]:
            row = self.m.read(self.output / self.m.response_path(job))
            self.assertEqual(row['wall_seconds'], 0.0)
            self.assertEqual(row['request_wall_seconds'], 0.0)
            self.assertEqual(row['observation_retention_wall_seconds'], 0.0)

    def test_foreign_model_appearing_at_release_is_not_evicted(self):
        self.simulate_residency, self.foreign_at_release = True, True
        with self.assertRaisesRegex(ValueError, 'no eviction'):
            self.execute(limit=8)
        self.assertEqual(len(self.calls), 7)
        self.assertEqual(self.unloads, [])
        self.assertEqual(self.models[0]['name'], 'foreign-model')
        self.assertFalse((self.output / 'freeze.json').exists())

    def test_unclosed_residency_blocks_resume_and_event_mutation_is_rejected(self):
        self.execute(limit=1)
        path = self.output / 'residency/release-001.json'
        event = self.m.read(path)
        path.unlink()
        with self.assertRaisesRegex(ValueError, 'Unclosed residency'):
            self.execute(limit=1)
        self.assertEqual(len(self.calls), 1)
        for field, value in [('observed_service_responses', True), ('wall_seconds', -1),
                             ('absence_confirmed', False), ('first_intent_ordinal', 2)]:
            self.m.write(path, {**event, field: value})
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'Residency'):
                self.execute(limit=1)
            path.unlink()
        self.m.write(path, event)
        self.execute(limit=1)
        self.assertEqual(len(self.calls), 2)

    def test_dangling_failure_markers_and_output_symlink_are_not_fresh(self):
        self.execute(limit=1)
        for name in ('failure.json', 'rejected-freeze.json', 'cleanup-failure.json'):
            path = self.output / name
            path.symlink_to(self.root / 'missing')
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'Failed replay'):
                self.execute(limit=1)
            path.unlink()
        self.output = self.root / 'broken-output'
        self.output.symlink_to(self.root / 'missing')
        with self.assertRaisesRegex(ValueError, 'Symlink output ancestor'):
            self.execute()
        self.assertEqual(len(self.calls), 1)

    def test_output_cannot_overlap_sources(self):
        self.output = self.packs / 'would-mutate-source'
        with self.assertRaisesRegex(ValueError, 'overlap immutable'):
            self.execute()
        self.assertEqual(self.calls, [])

    def test_generator_identity_and_observed_context_failures_are_retained(self):
        for index, change in enumerate([{'model': 'wrong'}, {'prompt_eval_count': 8000}, {'prompt_eval_count': None}]):
            with self.subTest(change=change):
                self.output = self.root / f'context-{index}'
                self.override, self.next_raw = True, {**self.raw(), **change}
                with self.assertRaises((ValueError, RuntimeError)):
                    self.execute()
                self.assertEqual(self.first_row()['raw_response'], self.next_raw)
                self.assertFalse((self.output / 'freeze.json').exists())

    def test_private_proof_not_origin_tag_authorizes_inspection(self):
        self.execute(limit=1)
        row = self.first_row()
        with self.assertRaisesRegex(ValueError, 'privately validated'):
            self.m.inspect_technical(row, self.jobs[0], {'run_hash': row['run_hash']})

    def test_final_readback_failure_records_rejected_freeze(self):
        self.m.write(self.output / 'synthetic.json', {'scope': 'readback fault injection only'})
        with (patch.object(self.m, 'load_complete_local', side_effect=RuntimeError('readback failure')),
              self.assertRaisesRegex(RuntimeError, 'readback failure')):
            self.m.seal_complete(self.prep, self.pin, self.output, runtime_pin=self.runtime_pin)
        marker = self.m.read(self.output / 'rejected-freeze.json')
        self.assertEqual(marker['replay_pin'], self.m.sha(self.output / 'freeze.json'))
        self.assertFalse(marker['complete_readback_verified'])
        with self.assertRaisesRegex(ValueError, 'Fresh or valid unfinished'):
            self.execute()
        self.assertEqual(self.calls, [])

    def test_isolated_runtime_all_origins_and_quote_anchor_are_frozen(self):
        entry = self.runtime_root / self.m.ENTRY
        code = f'''import importlib.util,json,sys
from pathlib import Path
def guard(event,args):
    if event.startswith('socket.'):
        raise RuntimeError('Network forbidden')
sys.addaudithook(guard)
s=importlib.util.spec_from_file_location('isolated_a4',Path({str(entry)!r}))
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
r=m.Runtime({self.runtime_pin!r})
import atenex_nova.domain.services.quote_anchor as anchor
r.check()
assert Path(anchor.__file__).is_relative_to(r.root/'code/backend')
assert not {{'torch','numpy','transformers'}}&sys.modules.keys()
print(json.dumps({{'anchor':anchor.__file__,'pin':r.pin}}))
'''
        p = subprocess.run([sys.executable, '-I', '-B', '-c', code], cwd='/tmp', capture_output=True, text=True, check=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn(str(self.runtime_root), p.stdout)

    def test_preloaded_foreign_namespace_and_foreign_post_import_module_rejected(self):
        entry = self.runtime_root / self.m.ENTRY
        for phase in ('pre', 'post'):
            code = f'''import importlib.util,sys
from types import ModuleType
from pathlib import Path
s=importlib.util.spec_from_file_location('isolated_a4',Path({str(entry)!r}))
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
if {phase!r}=='pre':
    f=ModuleType('atenex_nova');f.__file__='/editable/atenex_nova/__init__.py';sys.modules['atenex_nova']=f
else:
    r=m.Runtime({self.runtime_pin!r})
    f=ModuleType('atenex_nova.bad');f.__file__='/editable/atenex_nova/bad.py';sys.modules['atenex_nova.bad']=f
m.Runtime({self.runtime_pin!r})
'''
            p = subprocess.run([sys.executable, '-I', '-B', '-c', code], cwd='/tmp', capture_output=True, text=True, check=False)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn('Foreign', p.stderr)

    def test_resealed_runtime_cannot_omit_change_or_extend_the_a3_backend(self):
        for mutation in ('missing', 'changed', 'extra'):
            root = self.root / mutation
            shutil.copytree(self.runtime_root, root)
            anchor = root / 'code/backend/atenex_nova/domain/services/quote_anchor.py'
            if mutation == 'missing':
                anchor.unlink()
            elif mutation == 'changed':
                anchor.write_bytes(anchor.read_bytes() + b'\n# Changed dependency\n')
            else:
                (anchor.parent / 'unapproved.py').write_text('value = 1\n')
            pin = self.reseal(root)
            code = f'''import importlib.util
from pathlib import Path
s=importlib.util.spec_from_file_location('tampered',Path({str(root / self.m.ENTRY)!r}))
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
m.Runtime({pin!r})
'''
            p = subprocess.run([sys.executable, '-I', '-B', '-c', code], cwd='/tmp',
                               capture_output=True, text=True, check=False)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn('A3 code must remain exact', p.stderr)


if __name__ == '__main__':
    unittest.main(verbosity=2)
