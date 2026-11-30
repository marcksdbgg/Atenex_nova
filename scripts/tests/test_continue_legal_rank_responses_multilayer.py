"""R5 synthetic ancestry, strict retention and immutable 756-slot integration."""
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
R4 = SOURCE.parent.parent / 'r4'
if not R4.is_dir():
    R4 = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/pilot240-neural-rank-response-runtime-v4')
DESIGN = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico/review/pilot240-r5-multilayer-continuation-design-audit-b-v1')
POLICY = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico/review/pilot240-residency-cycle-policy-v1/policy.json')


class FixedCountFake:
    """Only satisfy the frozen pure validator API; no tokenizer is loaded."""

    def encode(self, text, **kwargs):
        return [1] * 12

    def apply_chat_template(self, messages, **kwargs):
        return [1] * 286


class MultilayerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sandbox = tempfile.TemporaryDirectory()
        root = Path(cls.sandbox.name) / 'runtime'
        old = json.loads((R4 / 'freeze.json').read_text())['files']
        assert hashlib.sha256((R4 / 'freeze.json').read_bytes()).hexdigest() == 'e95285b317a36a4d6fb8003bec9886784a341a4ca21c564991cff2e4a08c0a24'
        for name in (*old, 'freeze.json'):
            raw = (R4 / name).read_bytes()
            if name in old:
                assert hashlib.sha256(raw).hexdigest() == old[name]
            p = root / 'r4' / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(raw)
        r1 = json.loads((R4 / 'r1-freeze.json').read_text())['files']
        for name, expected in r1.items():
            if name.startswith('code/'):
                raw = (R4 / name).read_bytes()
                assert hashlib.sha256(raw).hexdigest() == expected
                p = root / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(raw)
        for name in ('continue_legal_rank_responses_multilayer.py', 'tests/test_continue_legal_rank_responses_multilayer.py'):
            p = root / 'code/scripts' / name
            p.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SOURCE / name, p)
        shutil.copyfile(R4 / 'r1-freeze.json', root / 'r1-freeze.json')
        source_runtime = SOURCE.parent.parent
        for name in ('design-freeze.json', 'design.json', 'critical-acceptance-tests.json', 'residency-policy.json'):
            if (source_runtime / name).is_file():
                shutil.copyfile(source_runtime / name, root / name)
            else:
                original = POLICY if name == 'residency-policy.json' else DESIGN / ('freeze.json' if name == 'design-freeze.json' else name)
                shutil.copyfile(original, root / name)
        (root / 'origin.json').write_text('{"fixture_only":true}')
        files = {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in root.rglob('*') if p.is_file()}
        (root / 'freeze.json').write_text(json.dumps({'files': files}))
        cls.runtime_pin = hashlib.sha256((root / 'freeze.json').read_bytes()).hexdigest()
        spec = importlib.util.spec_from_file_location('fixture_r5', root / 'code/scripts/continue_legal_rank_responses_multilayer.py')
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
        self.addCleanup(patch.stopall)
        self.root = Path(self.temp.name)
        self.sources = {n: self.root / n for n in ('c345', 'r4_preparation', 'r1', 'r4', 'adjudication2', 'incident')}
        self.preparation, self.output = self.root / 'r5-preparation', self.root / 'replay'
        self.mRuntime = patch.object(self.m, 'Runtime', return_value=self.rt).start()
        patch.object(self.m, 'SOURCE_ROOTS', {n: str(p) for n, p in self.sources.items()}).start()
        patch.object(self.m, 'HISTORICAL_RUNTIME_ROOT', str(self.root / 'historical-r4-runtime')).start()
        patch.object(self.rt.base, 'load_jobs', side_effect=AssertionError('R1 load_jobs forbidden')).start()
        patch.object(self.rt.preparer, 'assemble', side_effect=AssertionError('Assembly forbidden')).start()
        patch.object(self.rt.preparer, 'tokenizers', side_effect=AssertionError('Tokenizer forbidden')).start()
        self.make_history()
        self.calls, self.unloads, self.models, self.synced = [], [], [], set()
        self.override, self.raw_override, self.raise_request, self.hook = False, None, None, None
        self.simulate_residency, self.fail_release = False, False
        self.fsync_hook, self.unload_hook = None, None
        real_fsync = os.fsync

        def fsync(fd):
            result = real_fsync(fd)
            name = os.readlink(f'/proc/self/fd/{fd}')
            self.synced.add(name)
            if name == str(self.output / 'attempts.jsonl') and self.fsync_hook:
                self.fsync_hook()
            return result

        def request(endpoint, body=None):
            if endpoint == '/api/ps':
                return {'models': self.models}
            self.assertEqual(endpoint, '/api/generate')
            if body.get('keep_alive') == 0:
                self.assertIn(str(self.output / f'residency/release-intent-{len(self.calls):03d}.json'), self.synced)
                self.unloads.append(copy.deepcopy(body))
                if self.unload_hook:
                    self.unload_hook()
                if not self.fail_release:
                    self.models = []
                return {'done': True}
            self.assertIn(str(self.output / 'attempts.jsonl'), self.synced)
            ordinal = len(self.calls)
            expected = self.jobs[115 + ordinal]
            self.assertEqual(body, {'model': self.rt.base.GENERATOR, 'prompt': expected['prompt'],
                'stream': False, 'think': False, 'format': 'json', 'keep_alive': '5m',
                'options': {**self.rt.base.OPTIONS, 'seed': expected['seed']}})
            self.calls.append(copy.deepcopy(body))
            if self.simulate_residency:
                self.models = [{'name': self.rt.base.GENERATOR, 'digest': self.rt.base.GENERATOR_DIGEST}]
            if self.hook:
                self.hook()
            if self.raise_request:
                raise self.raise_request
            return copy.deepcopy(self.raw_override if self.override else self.raw())

        patch.object(self.m.os, 'fsync', side_effect=fsync).start()
        patch.object(self.rt.base, 'request', side_effect=request).start()
        patch.object(self.rt.base, 'assert_model', return_value=None).start()

    def raw(self):
        return {'model': self.rt.base.GENERATOR, 'response': json.dumps({'answer': 'Synthetic.', 'claims': [], 'insufficiency': None}),
                'done': True, 'done_reason': 'stop', 'prompt_eval_count': 290, 'eval_count': 4}

    def normal_row(self, job, run_hash):
        m = self.m
        return {**{n: job[n] for n in m.JOB_METADATA}, 'status': 'ok', 'error': None,
            'raw_response': self.raw(), 'response': json.loads(self.raw()['response']), 'run_hash': run_hash,
            'generator_id': self.rt.base.GENERATOR, 'complete_generation': True, 'wall_seconds': .3,
            'finished_at': 'synthetic-helper-finished', 'cache_state': 'cold_load', 'cost_usd': None,
            'legal_correctness': None, 'primary_success': None, 'technical_complete': True,
            'technical_problems': [], 'citation_metrics': self.rt.base.citation_metrics([], [])}

    def interruption_seal(self, root):
        files = {p.relative_to(root).as_posix(): self.m.sha(p) for p in root.rglob('*') if p.is_file()}
        self.m.write(root / 'interruption-freeze-v1.json', {'files': files})
        return self.m.sha(root / 'interruption-freeze-v1.json')

    def make_history(self):
        m, rt = self.m, self.rt
        names = [rt.preparer.config_name(k) for k in rt.preparer.KEYS]
        configs = {rt.preparer.config_name(k): {'arm': k[0], 'training_seed': k[1], 'epoch': k[2], 'primary_endpoint': True}
                   for k in rt.preparer.KEYS}
        cases = ['PE-P01-A-037', 'PE-P02-B-007'] + [f'FIX-{n:03d}' for n in range(34)]
        matrix, prepared = [], {}
        for name in names:
            packs = self.root / 'packs' / name
            for qid in cases:
                passage = {'id': 'synthetic-' + qid, 'snapshot_id': 'fixture-snapshot',
                    'generation_id': 'fixture-generation', 'version': {'source_sha256': m.digest(name)},
                    'page_start': 1, 'page_end': 1, 'text': 'Origen "sintético" café: ' + name}
                bundle = {'query_id': qid, 'snapshot_id': 'fixture-snapshot', 'generation_id': 'fixture-generation',
                          'passages': [passage], 'used_tokens': 12, 'token_budget': 3000}
                envelope = {'query': {'id': qid, 'question': 'Synthetic question ' + qid}, 'arm': name,
                    'bundle': bundle, 'bundle_hash': m.digest(bundle),
                    'evidence_rendered': f"[{passage['id']}] fuente={passage['version']['source_sha256']} páginas=1-1\n{passage['text']}"}
                path = packs / 'bundles' / f'{qid}.json'
                m.write(path, envelope)
                # The fixture obtains its prompt from the untouched R1
                # producer's validator, not the R5 reconstruction under test.
                prompt, tokens, evidence_tokens = rt.preparer.validate_envelope(
                    envelope, qid, name, FixedCountFake(), FixedCountFake())
                prepared[qid, name] = {'case_id': qid, 'config_id': name, 'role': 'tuning_validation',
                    'rank_config': configs[name], 'rank_pin': m.digest(name), 'bundle_path': str(path),
                    'bundle_hash': envelope['bundle_hash'], 'bundle_envelope_sha256': m.sha(path),
                    'prompt': prompt, 'prompt_sha256': rt.preparer.digest(prompt),
                    'expected_prompt_tokens': tokens, 'evidence_tokens': evidence_tokens}
            m.write(packs / 'manifest.json', {'fixture_only': True})
            pin = m.seal(packs)
            for qid in cases:
                prepared[qid, name]['pack_pin'] = pin
            matrix.append({'rank_root': str(self.root / 'ranks' / name), 'rank_pin': m.digest(name), 'pack_root': str(packs), 'pack_pin': pin})
        alljobs = [{**prepared[qid, name], 'repetition': rep, 'seed': 418 + rep}
                   for qid in cases for rep in range(3) for name in names]
        identities = [('PE-P01-A-037', 'LAYA-FT-s419-e8', 0, 418),
                      ('PE-P02-B-007', 'BGE-FT-s418-e8', 1, 419),
                      ('PE-P02-B-007', 'LAYA-FT-s418-e8', 1, 419)]
        special = {m.key(j): j for j in alljobs if m.key(j) in identities}
        remainder = iter([j for j in alljobs if m.key(j) not in identities])
        self.jobs = [special[identities[0]] if i == 44 else special[identities[1]] if i == 114 else
                     special[identities[2]] if i == 115 else next(remainder) for i in range(756)]
        design = {'status': 'Planned', 'matrix': matrix, 'jobs_digest': m.digest(self.jobs),
            'generator': rt.base.GENERATOR, 'generator_digest': rt.base.GENERATOR_DIGEST, 'options': rt.base.OPTIONS,
            'think': False, 'format': 'json', 'instruction': rt.preparer.RESPONSE_INSTRUCTION,
            'split_pin': rt.preparer.SPLIT_PIN, 'expected_questions': 36, 'expected_jobs': 756,
            'snapshot_id': 'fixture-snapshot', 'generation_id': 'fixture-generation',
            'reference_answers_read': False, 'held_out': False, 'generation_executed': False,
            'code': rt.base.capture_code(Path('.'), Path(rt.preparer.__file__), write=False)}
        original, r1, rp, r4 = (self.sources[n] for n in ('c345', 'r1', 'r4_preparation', 'r4'))
        for name in design['code']:
            p = original / 'code' / name
            p.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(self.runtime_root / 'code' / name, p)
        m.write(original / 'manifest.json', design)
        m.write(original / 'jobs.json', self.jobs)
        patch.object(m, 'ORIGINAL_PIN', m.seal(original)).start()
        r1members = json.loads((original / 'freeze.json').read_text())['files']
        parent_manifest = m.r1_manifest(rt, str(original), r1members, design, self.jobs)
        m.write(r1 / 'manifest.json', parent_manifest)
        r1hash = m.digest(parent_manifest)
        for name in parent_manifest['code']:
            p = r1 / 'code' / name
            p.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(self.runtime_root / 'code' / name, p)
        legacy = {}
        for job in self.jobs[:44]:
            m.write(r1 / m.response_path(job), self.normal_row(job, r1hash))
            legacy[m.response_path(job)] = (r1 / m.response_path(job)).read_bytes()
        entries = [{'job': m.identity(j), 'started_at': 'synthetic-intent', 'run_hash': r1hash} for j in self.jobs[:45]]
        m.write_bytes(r1 / 'attempts.jsonl', ''.join(m.canonical(e) + '\n' for e in entries).encode())
        patch.object(m, 'R1_PARENT_PIN', self.interruption_seal(r1)).start()
        adj1 = {'schema_version': 1, 'review_type': 'automated_technical_adjudication', 'adjudicator': '/root',
            'parent_freeze_sha256': m.R1_PARENT_PIN, 'parent_journal_sha256': m.sha(r1 / 'attempts.jsonl'),
            'attempt_ordinal': 45, 'job': m.identity(self.jobs[44]), 'decision': 'retain_unknown_without_retry',
            'reason': 'Synthetic external technical unknown.', 'technical_complete': False,
            **{n: None for n in m.NULL_FIELDS}}
        m.write(rp / 'adjudication.json', adj1)
        patch.object(m, 'ADJ1_SHA', m.sha(rp / 'adjudication.json')).start()
        oldplan = [{'job': m.identity(j), 'disposition': 'r1_observation' if i < 44 else 'unobserved_interruption' if i == 44 else 'new_request',
                    'parent_relative_path': m.response_path(j) if i < 44 else None,
                    'parent_file_sha256': hashlib.sha256(legacy[m.response_path(j)]).hexdigest() if i < 44 else None}
                   for i, j in enumerate(self.jobs)]
        parentmembers = json.loads((r1 / 'interruption-freeze-v1.json').read_text())['files']
        oldmanifest = {'schema_version': 1, 'status': 'Planned', 'runtime_root': m.HISTORICAL_RUNTIME_ROOT, 'runtime_pin': m.R4_PIN,
            'original_preparation': str(original), 'original_preparation_pin': m.ORIGINAL_PIN,
            'original_manifest_sha256': r1members['manifest.json'], 'original_jobs_sha256': r1members['jobs.json'],
            'parent_root': str(r1), 'parent_pin': m.R1_PARENT_PIN, 'parent_run_hash': r1hash,
            'parent_manifest_sha256': parentmembers['manifest.json'], 'parent_journal_sha256': parentmembers['attempts.jsonl'],
            'adjudication_sha256': m.ADJ1_SHA, 'plan_digest': m.digest(oldplan), 'jobs_digest': m.digest(self.jobs),
            'planned_outcomes': 756, 'imported_observations': 44, 'inherited_logged_request_intents': 45,
            'unobserved_intent_slots': 1, 'new_request_plans': 711, 'held_out': False, 'original_payload_changed': False,
            'automatic_retry': False, 'legal_correctness': None}
        m.write(rp / 'manifest.json', oldmanifest)
        m.write(rp / 'plan.json', oldplan)
        for target, path in {'jobs.json': original / 'jobs.json', 'original-manifest.json': original / 'manifest.json',
                            'parent-manifest.json': r1 / 'manifest.json', 'parent-attempts.jsonl': r1 / 'attempts.jsonl',
                            'parent-freeze.json': r1 / 'interruption-freeze-v1.json'}.items():
            m.write_bytes(rp / target, path.read_bytes())
        for name, raw in legacy.items():
            m.write_bytes(rp / 'legacy' / name, raw)
            m.write_bytes(r4 / 'legacy' / name, raw)
        patch.object(m, 'R4_PREPARATION_PIN', m.seal(rp)).start()
        rp_members = json.loads((rp / 'freeze.json').read_text())['files']
        r4manifest = m.historical_r4_manifest(rt, str(rp), rp_members, oldmanifest)
        r4hash = m.digest(r4manifest)
        m.write(r4 / 'manifest.json', r4manifest)
        for index, job in enumerate(self.jobs[:115]):
            name = m.response_path(job)
            if index < 44:
                row = {**m.loads(legacy[name]), 'run_hash': r4hash, 'origin': {'kind': 'r1_observation',
                    'parent_root': str(r1), 'parent_freeze_sha256': m.R1_PARENT_PIN, 'parent_run_hash': r1hash,
                    'parent_relative_path': name, 'parent_file_sha256': parentmembers[name]}}
            elif index == 44:
                row = m.unknown1_r4(job, str(r1), parentmembers, r1hash, r4hash)
            else:
                row = self.normal_row(job, r4hash)
                row.update(request_wall_seconds=.1, observation_retention_wall_seconds=.2,
                    origin={'kind': 'continuation_observation', 'continuation_preparation_sha256': m.R4_PREPARATION_PIN, 'runtime_pin': m.R4_PIN})
                if index < 114:
                    row['observation_capture'] = m.capture_observation(r4, row['raw_response'], job, r4hash, .1)
                else:
                    row.update(status='failed', error='RemoteDisconnected: Synthetic missing response', raw_response=None,
                        response=None, complete_generation=False, technical_complete=False,
                        technical_problems=['runner_failure', 'generation_not_complete', 'invalid_json', 'response_not_object', 'prompt_context_unobservable'],
                        wall_seconds=.41322581900749356, request_wall_seconds=.41310446098214015,
                        observation_retention_wall_seconds=0.0, cache_state='resident', finished_at='2026-10-22T14:31:49.507758+00:00')
            m.write(r4 / name, row)
        entries = [{'job': m.identity(j), 'started_at': 'synthetic-r4-intent', 'run_hash': r4hash, 'new_intent_ordinal': i}
                   for i, j in enumerate(self.jobs[45:115], 1)]
        m.write_bytes(r4 / 'attempts.jsonl', ''.join(m.canonical(e) + '\n' for e in entries).encode())
        m.write(r4 / 'failure.json', {'synthetic': True, 'automatic_retry': False})
        m.write(r4 / 'cleanup-failure.json', {'synthetic': True, 'automatic_retry': False})
        patch.object(m, 'R4_PARENT_PIN', self.interruption_seal(r4)).start()
        m.write(self.sources['incident'] / 'observation.json', {'synthetic_only': True})
        patch.object(m, 'INCIDENT_PIN', m.seal(self.sources['incident'])).start()
        r4members = json.loads((r4 / 'interruption-freeze-v1.json').read_text())['files']
        adj2 = {'schema_version': 1, 'review_type': 'automated_technical_adjudication', 'adjudicator': '/root',
            'parent_freeze_sha256': m.R4_PARENT_PIN, 'parent_manifest_sha256': r4members['manifest.json'],
            'parent_journal_sha256': r4members['attempts.jsonl'], 'parent_row_relative_path': m.response_path(self.jobs[114]),
            'parent_row_sha256': r4members[m.response_path(self.jobs[114])], 'parent_run_hash': r4hash,
            'new_attempt_ordinal': 70, 'original_job_ordinal': 115, 'job': m.identity(self.jobs[114]),
            'decision': 'retain_unknown_without_retry', 'reason': 'Synthetic transport unknown.', 'technical_complete': False,
            'raw_response': None, 'response': None, 'observed_helper_measurements': {
                'request_wall_seconds': .41310446098214015, 'recorded_wall_seconds': .41322581900749356,
                'cache_state_before_request': 'resident', 'helper_finished_at': '2026-10-22T14:31:49.507758+00:00',
                'original_retention_initializer_seconds': 0.0, 'retention_stage_started': False, 'measured_retention_wall_seconds': None},
            'actual_model_duration_seconds': None, 'actual_model_tokens': None, 'actual_inference_cost_usd': None,
            'legal_correctness': None, 'primary_content_quality': None, 'deployment_success': False,
            'request_delivery_or_inference_confirmed_by_journal': False, 'automatic_retry': False, 'source_row_unchanged': True,
            'human_review': False, 'legal_adjudication': False, 'incident_observation_freeze': m.INCIDENT_PIN}
        m.write(self.sources['adjudication2'] / 'adjudication.json', adj2)
        patch.object(m, 'ADJ2_SHA', m.sha(self.sources['adjudication2'] / 'adjudication.json')).start()
        patch.object(m, 'ADJ2_PIN', m.seal(self.sources['adjudication2'])).start()

    def prepare(self):
        self.pin = self.m.prepare(self.runtime_pin, self.preparation)
        return self.pin

    def execute(self, **kwargs):
        return self.m.execute(self.preparation, self.pin, self.output, runtime_pin=self.runtime_pin, **kwargs)

    def rewrite(self, path, value):
        path.unlink()
        self.m.write(path, value)

    def test_prepare_inspect_no_reconstruction_or_requests(self):
        self.prepare()
        self.assertEqual((self.preparation / 'jobs.json').read_bytes(), (self.sources['c345'] / 'jobs.json').read_bytes())
        value = self.execute(inspect_only=True)
        self.assertEqual(value['new_request_plans'], 641)
        self.assertEqual(self.calls, [])
        self.assertFalse(self.output.exists())
        self.rt.base.load_jobs.assert_not_called()
        self.rt.preparer.assemble.assert_not_called()
        self.rt.preparer.tokenizers.assert_not_called()

    def test_native_r1_prompt_separator_and_json_digest_not_raw_sha(self):
        self.prepare()
        prepared = self.m.load_preparation(self.preparation, self.pin, runtime_pin=self.runtime_pin)
        job = self.jobs[0]
        envelope = self.m.read(Path(job['bundle_path']))
        native, _, _ = self.rt.preparer.validate_envelope(
            envelope, job['case_id'], job['config_id'], FixedCountFake(), FixedCountFake())
        self.assertEqual(native, job['prompt'])
        self.assertIn('\n\nPASAJES:\n', native)
        self.assertNotIn('\n\nCONTEXTO DOCUMENTAL Y PASAJES:\n', native)
        raw_sha = hashlib.sha256(native.encode('utf-8')).hexdigest()
        self.assertEqual(self.rt.preparer.digest(native), job['prompt_sha256'])
        self.assertNotEqual(raw_sha, job['prompt_sha256'])
        self.m.checked_bundle(prepared, job)
        for field, value in (('prompt', native.replace('\n\nPASAJES:\n', '\n\nCONTEXTO DOCUMENTAL Y PASAJES:\n')),
                             ('prompt_sha256', raw_sha)):
            changed = {**job, field: value}
            # Permit this changed in-memory fixture identity deliberately so
            # the source-template/hash check itself must reject the mutation.
            context = {**prepared, 'job_digests': {self.m.key(changed): self.m.digest(changed)}}
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'prompt/source template'):
                self.m.checked_bundle(context, changed)
        self.assertEqual(self.calls, [])

    def test_full756_lineage_unknowns_counts_and_private_export(self):
        self.prepare()
        receipt = self.execute()
        self.assertEqual(len(self.calls), 641)
        self.assertEqual((receipt['accounted_outcome_slots'], receipt['raw_service_objects_observed'], receipt['unknown_response_slots']), (756, 754, 2))
        self.assertEqual({n: v['known_count'] for n, v in receipt['measurement_fields'].items()}, {
            'recorded_generation_wall_seconds': 755, 'request_wall_seconds': 711, 'measured_initial_retention_wall_seconds': 710})
        ctx = self.m.load_complete_local(self.preparation, self.pin, self.output, self.m.sha(self.output / 'freeze.json'), runtime_pin=self.runtime_pin)
        export = self.m.export_local(ctx)
        self.assertEqual(len(export['multilayer_technical_receipts']), 756)
        self.assertNotIn('continuation_technical_receipts', export)
        self.assertNotIn('pinned_technical_receipts', export)
        for index in (44, 114):
            row = ctx['rows'][index]
            self.assertIsNone(row['raw_response'])
            self.assertIsNone(row['response'])
            self.assertFalse(row['technical_complete'])
            self.assertIsNone(row['primary_success'])
            self.assertFalse(row['deployment_success'])
            self.assertIsNone(row['observation_retention_wall_seconds'])
            self.assertIsNone(self.m.inspect_technical(row, ctx['jobs'][index], ctx)[0])
        self.assertIsNone(ctx['rows'][44]['wall_seconds'])
        self.assertEqual(ctx['rows'][44]['origin']['measurement_states']['observation_retention_wall_seconds'], 'unknown')
        self.assertEqual(ctx['rows'][114]['wall_seconds'], .41322581900749356)
        self.assertEqual(ctx['rows'][114]['request_wall_seconds'], .41310446098214015)
        for index in list(range(44)) + list(range(45, 114)):
            original = self.m.read(self.sources['r4'] / self.m.response_path(self.jobs[index]))
            derived = copy.deepcopy(ctx['rows'][index])
            derived['origin'], derived['run_hash'] = original['origin'], original['run_hash']
            self.assertEqual(self.m.canonical(derived), self.m.canonical(original))
        for path in (self.sources['r4'] / 'observations').glob('*.json'):
            self.assertEqual(path.read_bytes(), (self.output / 'ancestors/r4/observations' / path.name).read_bytes())
        for field in ('origin', 'raw_response'):
            row = copy.deepcopy(ctx['rows'][114])
            row.pop(field)
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.m.inspect_technical(row, self.jobs[114], ctx)
        for value in (None, {}, {'profile': 'A4'}, {'profile': self.m.PROFILE}):
            with self.subTest(context=value), self.assertRaises(ValueError):
                self.m.inspect_technical(ctx['rows'][114], self.jobs[114], value)
        for key in ('rows', 'jobs'):
            changed = {**ctx, key: ctx[key][:-1]}
            with self.assertRaises(ValueError):
                self.m.export_local(changed)
        # A complete R5 export in a fresh process cannot rely on a live review
        # namespace or an in-memory parent registry. Fixture pins only are
        # substituted; production source remains frozen and unchanged.
        constants = {n: getattr(self.m, n) for n in ('ORIGINAL_PIN', 'R4_PREPARATION_PIN', 'R1_PARENT_PIN',
            'R4_PARENT_PIN', 'ADJ1_SHA', 'ADJ2_SHA', 'ADJ2_PIN', 'INCIDENT_PIN', 'HISTORICAL_RUNTIME_ROOT', 'SOURCE_ROOTS')}
        code = f'''import importlib.util,json,sys
from pathlib import Path
def guard(event,args):
    if event.startswith('socket.'):
        raise RuntimeError('Network forbidden')
sys.addaudithook(guard)
s=importlib.util.spec_from_file_location('isolated_r5',Path({str(self.runtime_root / self.m.ENTRY)!r}))
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
for k,v in {constants!r}.items():setattr(m,k,v)
c=m.load_complete_local(Path({str(self.preparation)!r}),{self.pin!r},Path({str(self.output)!r}),{self.m.sha(self.output / 'freeze.json')!r},runtime_pin={self.runtime_pin!r})
v=m.export_local(c);assert len(v['multilayer_technical_receipts'])==756
assert not {{'torch','numpy','transformers','tokenizers','continue_legal_rank_responses'}} & sys.modules.keys()
print(json.dumps({{'receipts':len(v['multilayer_technical_receipts']),'raw':v['counts']['raw_service_objects_observed']}}))
'''
        child = subprocess.run([sys.executable, '-I', '-B', '-c', code], cwd='/tmp', capture_output=True, text=True, check=False)
        self.assertEqual(child.returncode, 0, child.stderr)
        self.assertEqual(json.loads(child.stdout), {'receipts': 756, 'raw': 754})
        extra = self.output / 'completion-000.json'
        prepared = self.m.load_preparation(self.preparation, self.pin, runtime_pin=self.runtime_pin)
        self.m.write(extra, self.m.completion(prepared, self.output, ctx['rows'][:115], []))
        with self.assertRaisesRegex(ValueError, 'exact membership'):
            self.m.load_complete_local(self.preparation, self.pin, self.output,
                self.m.sha(self.output / 'freeze.json'), runtime_pin=self.runtime_pin)
        extra.unlink()

    def test_ancestor_tamper_and_wrong_root_rejected_before_helper(self):
        for relative in ('legacy/' + self.m.response_path(self.jobs[0]),
                         self.m.response_path(self.jobs[45]),
                         'observations/' + self.m.digest(self.m.identity(self.jobs[45])) + '.json'):
            path = self.sources['r4'] / relative
            original = path.read_bytes()
            path.write_bytes(original + b' ')
            with self.subTest(relative=relative), self.assertRaises(ValueError):
                self.prepare()
            path.write_bytes(original)
            self.assertEqual(self.calls, [])
        with (patch.dict(self.m.SOURCE_ROOTS, {'r1': str(self.sources['r4'])}), self.assertRaises(ValueError)):
            self.prepare()
        self.prepare()

    def test_plan_and_original_bytes_reseal_cannot_change_slots_or_retry_unknowns(self):
        self.prepare()
        p = self.preparation / 'plan.json'
        original, oldfreeze = p.read_bytes(), (self.preparation / 'freeze.json').read_bytes()
        for mutation in ('unknown45', 'unknown115', 'order'):
            plan = self.m.loads(original)
            if mutation == 'order':
                plan[115], plan[116] = plan[116], plan[115]
            else:
                plan[44 if mutation == 'unknown45' else 114]['disposition'] = 'r5_observation'
            self.rewrite(p, plan)
            (self.preparation / 'freeze.json').unlink()
            pin = self.m.seal(self.preparation)
            with self.subTest(mutation=mutation), self.assertRaisesRegex(ValueError, 'not rederived'):
                self.m.load_preparation(self.preparation, pin, runtime_pin=self.runtime_pin)
            p.write_bytes(original)
            (self.preparation / 'freeze.json').write_bytes(oldfreeze)
        self.assertEqual(self.calls, [])

    def test_inherited_projection_cannot_rebind_capture_or_erase_failure_measurements(self):
        self.prepare()
        prepared = self.m.load_preparation(self.preparation, self.pin, runtime_pin=self.runtime_pin)
        run_hash = self.m.digest(self.m.new_manifest(prepared))
        for index, field, value in [(45, 'observation_capture', {'relative_path': 'unlisted/capture.json'}),
                                  (114, 'request_wall_seconds', None), (114, 'wall_seconds', 0),
                                  (114, 'observation_retention_wall_seconds', 0.0),
                                  (44, 'wall_seconds', .41322581900749356), (44, 'primary_success', False)]:
            row = self.m.inherited_row(prepared, self.jobs[index], run_hash)
            row[field] = value
            with self.subTest(index=index, field=field), self.assertRaisesRegex(ValueError, 'projection'):
                self.m.inspect_row(prepared, row, self.jobs[index], run_hash)
        row = self.m.inherited_row(prepared, self.jobs[45], run_hash)
        self.assertEqual(row['observation_capture'], prepared['inherited'][self.m.key(self.jobs[45])]['row']['observation_capture'])
        self.assertEqual(row['origin']['capture_source']['run_hash'], prepared['r4_run_hash'])
        self.assertNotEqual(row['run_hash'], prepared['r4_run_hash'])

    def test_unknown_source_flags_do_not_become_invalid_model_json_or_false_legal_answers(self):
        self.prepare()
        prepared = self.m.load_preparation(self.preparation, self.pin, runtime_pin=self.runtime_pin)
        run_hash = self.m.digest(self.m.new_manifest(prepared))
        row = self.m.inherited_row(prepared, self.jobs[114], run_hash)
        self.assertNotIn('invalid_json', row['technical_problems'])
        self.assertIn('invalid_json', row['origin']['source_technical_problems'])
        self.assertIsNone(row['response'])
        self.assertIsNone(row['legal_correctness'])
        self.assertIsNone(row['primary_success'])
        self.assertFalse(row['deployment_success'])
        self.assertEqual(row['origin']['measurement_states']['observation_retention_wall_seconds'], 'not_started')

    def test_partial_resume_is_ordered_and_never_repeats_imports(self):
        self.prepare()
        self.execute(limit=1)
        p = self.output / self.m.response_path(self.jobs[115])
        original = p.read_bytes()
        self.execute(limit=1)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(p.read_bytes(), original)
        self.assertEqual(self.calls[1]['prompt'], self.jobs[116]['prompt'])

    def test_orphan_row_capture_or_intent_prevents_next_request(self):
        self.prepare()
        self.execute(limit=1)
        path = self.output / self.m.response_path(self.jobs[115])
        path.unlink()
        with self.assertRaisesRegex(ValueError, 'Unresolved'):
            self.execute(limit=1)
        self.assertEqual(len(self.calls), 1)

    def test_nonstandard_pipeline_retains_raw_before_stopping(self):
        self.prepare()
        for number, text in enumerate(['{"answer":"x","claims":[],"insufficiency":1e999}',
            '{"answer":"x","claims":[],"extra":[{"deep":NaN}]}',
            '{"answer":"x","answer":"other","claims":[]}',
            json.dumps({'answer': chr(0xD800), 'claims': []})]):
            self.output = self.root / f'nonstandard-{number}'
            self.override, self.raw_override = True, {**self.raw(), 'response': text}
            with self.subTest(number=number), self.assertRaisesRegex(RuntimeError, 'nonstandard observation'):
                self.execute()
            row = self.m.read(self.output / self.m.response_path(self.jobs[115]))
            self.assertEqual(row['raw_response']['response'], text)
            self.assertIsNone(row['response'])
            self.assertFalse((self.output / 'freeze.json').exists())
            self.assertEqual(self.m.read(self.output / 'failure.json')['counts']['raw_service_objects_observed'], 114)
            self.calls.clear()

    def test_transport_exception_is_not_a_third_adjudicated_marker(self):
        self.prepare()
        self.raise_request = RemoteDisconnected('synthetic no response')
        with self.assertRaisesRegex(RuntimeError, 'unobservable context'):
            self.execute()
        row = self.m.read(self.output / self.m.response_path(self.jobs[115]))
        self.assertIsNone(row['raw_response'])
        self.assertIsNone(row['response'])
        self.assertNotIn('observation_capture', row)
        self.assertIsNone(row['observation_retention_wall_seconds'])
        self.assertEqual(row['origin']['kind'], 'r5_observation')
        self.assertNotIn('invalid_json', row['technical_problems'])
        self.assertGreaterEqual(row['request_wall_seconds'], 0)
        counts = self.m.read(self.output / 'failure.json')['counts']
        self.assertEqual(counts['unknown_response_slots'], 2)
        self.assertEqual(counts['raw_service_objects_observed'], 113)
        self.assertEqual(counts['unobserved_new_intent_slots'], 1)
        with self.assertRaisesRegex(ValueError, 'Failed R5 replay'):
            self.execute()
        self.assertEqual(len(self.calls), 1)

    def test_seven_intents_then_unload_absence_and_cold_next_block(self):
        self.prepare()
        self.simulate_residency = True
        result = self.execute(limit=15)
        self.assertEqual(len(self.calls), 15)
        self.assertEqual(len(self.unloads), 3)
        rows = [self.m.read(self.output / self.m.response_path(j)) for j in self.jobs[115:130]]
        self.assertEqual([i + 1 for i, r in enumerate(rows) if r['cache_state'] == 'cold_load'], [1, 8, 15])
        self.assertEqual(result['owned_model_release_events'], 3)
        self.assertEqual(result['new_raw_objects'], 15)
        self.assertEqual(result['unknown_response_slots'], 2)

    def test_nonconforming_observations_count_toward_seven_intent_cap(self):
        self.prepare()
        self.simulate_residency = True
        self.override, self.raw_override = True, {**self.raw(), 'response': '{'}
        self.execute(limit=8)
        self.assertEqual((len(self.calls), len(self.unloads)), (8, 2))
        event = self.m.read(self.output / 'residency/release-007.json')
        self.assertEqual(event['logged_request_intents'], 7)
        self.assertTrue(all(self.m.read(self.output / self.m.response_path(j))['technical_complete'] is False
                            for j in self.jobs[115:123]))

    def test_nonjson_python_observation_is_forensic_not_raw_or_automatic_unknown(self):
        self.prepare()
        self.override, self.raw_override = True, {**self.raw(), 'extra': float('inf')}
        with self.assertRaisesRegex(RuntimeError, 'nonstandard observation'):
            self.execute()
        row = self.m.read(self.output / self.m.response_path(self.jobs[115]))
        self.assertIsNone(row['raw_response'])
        self.assertIn('forensic_observation', row)
        counts = self.m.read(self.output / 'failure.json')['counts']
        self.assertEqual(counts['raw_service_objects_observed'], 113)
        self.assertEqual(counts['forensic_python_representations_retained'], 1)
        self.assertFalse(counts['further_unknown_automatically_adjudicated'])

    def test_foreign_model_appearing_at_release_is_never_evicted(self):
        self.prepare()
        self.simulate_residency = True

        def appear():
            if len(self.calls) == 7:
                self.models = [{'name': 'foreign'}]

        self.hook = appear
        with self.assertRaisesRegex(ValueError, 'no eviction'):
            self.execute(limit=8)
        self.assertEqual((len(self.calls), len(self.unloads)), (7, 0))
        self.assertEqual(self.models, [{'name': 'foreign'}])

    def test_failed_release_records_error_and_prevents_eighth_intent(self):
        self.prepare()
        self.simulate_residency, self.fail_release = True, True
        with self.assertRaisesRegex(ValueError, 'did not unload'):
            self.execute(limit=8)
        self.assertEqual(len(self.calls), 7)
        self.assertEqual(len(self.unloads), 1)
        event = self.m.read(self.output / 'residency/release-007.json')
        self.assertFalse(event['absence_confirmed'])
        self.assertFalse(event['next_block_admission_allowed'])
        self.assertIsNotNone(event['error'])
        self.assertGreaterEqual(event['wall_seconds'], 0)
        self.assertTrue((self.output / 'residency/release-intent-007.json').is_file())
        self.assertFalse((self.output / 'freeze.json').exists())

    def test_foreign_model_not_evicted(self):
        self.prepare()
        self.models = [{'name': 'foreign'}]
        with self.assertRaisesRegex(ValueError, 'queue without eviction'):
            self.execute()
        self.assertEqual((self.calls, self.unloads), ([], []))
        self.assertFalse(self.output.exists())

    def test_timing_boundaries_capture_and_release_are_separate(self):
        self.prepare()
        self.simulate_residency = True
        clock = [0.0]
        original = self.m.capture_observation

        def capture(*args):
            value = original(*args)
            clock[0] += 7.0
            return value

        def release_delay():
            clock[0] += 3.0

        self.unload_hook = release_delay
        with (patch.object(self.m.time, 'perf_counter', side_effect=lambda: clock[0]),
              patch.object(self.m, 'capture_observation', side_effect=capture)):
            result = self.execute(limit=8)
        self.assertEqual(result['model_release_wall_seconds'], 6.0)
        for job in self.jobs[115:123]:
            row = self.m.read(self.output / self.m.response_path(job))
            self.assertEqual((row['request_wall_seconds'], row['wall_seconds'], row['observation_retention_wall_seconds']), (0.0, 0.0, 7.0))

    def test_input_change_during_journal_fsync_blocks_request(self):
        self.prepare()
        job = self.jobs[115]

        def mutate():
            path = Path(job['bundle_path'])
            path.write_bytes(path.read_bytes() + b' ')

        self.fsync_hook = mutate
        with self.assertRaises(ValueError):
            self.execute()
        self.assertEqual(self.calls, [])
        self.assertTrue((self.output / 'failure.json').is_file())

    def test_isolated_namespace_origin_and_foreign_fallback_rejection(self):
        for foreign in (False, True):
            code = f'''import importlib.util,sys,json
from pathlib import Path
from types import ModuleType
def guard(event,args):
    if event.startswith('socket.'):raise RuntimeError('Network forbidden')
sys.addaudithook(guard)
s=importlib.util.spec_from_file_location('isolated_r5',Path({str(self.runtime_root / self.m.ENTRY)!r}))
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
if {foreign!r}:
    p=ModuleType('atenex_nova');p.__file__='/editable/atenex_nova/__init__.py';sys.modules['atenex_nova']=p
r=m.Runtime({self.runtime_pin!r});r.check()
assert not {{'torch','numpy','transformers','tokenizers','continue_legal_rank_responses'}} & sys.modules.keys()
print(json.dumps({{'runtime':str(r.root)}}))
'''
            process = subprocess.run([sys.executable, '-I', '-B', '-c', code], cwd='/tmp', capture_output=True, text=True, check=False)
            if foreign:
                self.assertNotEqual(process.returncode, 0)
                self.assertIn('Foreign', process.stderr)
            else:
                self.assertEqual(process.returncode, 0, process.stderr)

    def test_freeze_is_parsed_from_the_same_hashed_bytes(self):
        root = self.root / 'bounded-source'
        self.m.write(root / 'value.json', {'source': 'synthetic'})
        pin = self.m.seal(root)
        original, seen = self.m.loads, []

        def parse(raw):
            seen.append(hashlib.sha256(raw).hexdigest())
            return original(raw)

        with (patch.object(self.m, 'loads', side_effect=parse),
              patch.object(self.m, 'read', side_effect=AssertionError('Unverified reopen forbidden'))):
            members = self.m.frozen(root, pin, ('value.json',))
        self.assertEqual(seen, [pin])
        self.assertEqual(members['value.json'], self.m.sha(root / 'value.json'))

    def test_resealed_runtime_cannot_change_r1_or_r4_dependency(self):
        for group in ('code', 'r4/code'):
            root = self.root / ('altered-' + group.replace('/', '-'))
            shutil.copytree(self.runtime_root, root)
            path = root / group / 'backend/atenex_nova/legal_evidence/domain/models.py'
            path.write_bytes(path.read_bytes() + b'\n# unauthorized\n')
            if group.startswith('r4'):
                (root / 'r4/freeze.json').unlink()
                self.m.seal(root / 'r4')
            (root / 'freeze.json').unlink()
            pin = self.m.seal(root)
            code = f'''import importlib.util
from pathlib import Path
s=importlib.util.spec_from_file_location('changed',Path({str(root / self.m.ENTRY)!r}))
m=importlib.util.module_from_spec(s);s.loader.exec_module(m);m.Runtime({pin!r})
'''
            child = subprocess.run([sys.executable, '-I', '-B', '-c', code], cwd='/tmp', capture_output=True, text=True, check=False)
            self.assertNotEqual(child.returncode, 0)

    def test_capture_io_failure_retains_returned_raw_and_measures_entered_stage(self):
        self.prepare()
        with (patch.object(self.m, 'capture_observation', side_effect=OSError('synthetic capture IO failure')),
              self.assertRaises(ValueError)):
            self.execute()
        row = self.m.read(self.output / self.m.response_path(self.jobs[115]))
        self.assertEqual(row['raw_response'], self.raw())
        self.assertGreaterEqual(row['observation_retention_wall_seconds'], 0)
        self.assertEqual(row['origin']['measurement_states']['observation_retention_wall_seconds'], 'measured')
        counts = self.m.read(self.output / 'failure.json')['counts']
        self.assertEqual(counts['raw_service_objects_observed'], 114)
        self.assertEqual(counts['dedicated_pre_derivation_raw_captures'], 0)
        self.assertFalse((self.output / 'freeze.json').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
