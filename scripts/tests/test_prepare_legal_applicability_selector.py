"""Weight-free A contract tests. Synthetic baseline accepted before mutation."""
import copy
import importlib.util
import math
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / 'prepare_legal_applicability_selector.py'
spec = importlib.util.spec_from_file_location('selector_a_under_test', SCRIPT)
a = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = a
spec.loader.exec_module(a)


class FakeTokenizer:
    def __init__(self, inputs):
        self.metadata = {'fixture': True, 'weights_loaded': False, 'cuda_initialized': False}
        self.markers = {head: [1, 4] for head in a.HEADS}

    def sequences(self, text):
        if '<mask>' in text:
            raise ValueError('Reserved mask token in input; no sanitization permitted')
        # Deterministic content-dependent stand-in, not a real tokenizer preflight.
        values = [ord(char) for char in text]
        return {head: [i, *values] for i, head in enumerate(a.HEADS)}


def seal(root):
    files = {str(p.relative_to(root)): a.sha(p) for p in sorted(root.rglob('*'))
             if p.is_file() and p.name != 'freeze.json'}
    a.write(root / 'freeze.json', {'status': 'Planned', 'files': files})
    return a.sha(root / 'freeze.json')


def passage(text, offset):
    body = {'document_id': 'frozen-file', 'source_sha256': 'a' * 64, 'extraction_sha256': 'b' * 64,
            'version_id': 'a' * 64, 'start': offset, 'end': offset + len(text), 'text': text,
            'page_start': 1, 'page_end': 1}
    return {'id': 'p-' + a.digest(body)[:20], **body}


class InputsFixture:
    def __init__(self, root):
        self.root = root
        self.design = root / 'review/pilot240-applicability-selector-design-a-v1'
        self.bge = root / 'experiments/pilot240-hybrid-bge-rank-v1'
        self.source = root / 'experiments/pilot240-hybrid-retrieval-v1'
        self.split = root / 'experiments/pilot240-development-split-v1'
        self.core = root / 'experiments/pilot240-laya-controller-preparation-v1'
        self.checkpoint = root / 'experiments/dev28-v1/laya-checkpoint'
        for name in ['tokenizer/tokenizer.json', 'tokenizer/tokenizer_config.json', 'model.safetensors']:
            path = self.checkpoint / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('{}')
        ps = [passage('Regla íntegra con excepción.', 0), passage('Otra condición.', 40)]
        self.ids = [p['id'] for p in ps]
        data = {'schema_version': 1, 'snapshot_id': 'snapshot-fixture', 'generation_id': 'gen-fixture',
            'cases': [{'id': 'Q-TRAIN', 'question': '¿Qué condición rige?'},
                      {'id': 'Q-TUNE', 'question': '¿Qué excepción aparece?'},
                      {'id': 'Q-TEACHER', 'question': 'Nunca usar como input A.'}],
            'passages': ps, 'query_inputs': a.QUERY_INPUTS}
        data['dataset_version'] = 'e0-candidates-' + a.digest(data)
        a.write(self.bge / 'dataset.json', data)
        a.write(self.source / 'dataset.json', data)
        self.dataset = data
        a.write(self.design / 'protocol.json', {'development_queries': 2, 'selector': {'max_tokens': 2048, 'batch_size': 1}})
        a.write(self.design / 'schemas.json', {})
        a.write(self.design / 'evaluation-contract.json', {'probability_metrics': {'threshold':
            '0.5 fixed descriptive hypothesis; exact tie remains unknown. No cutoff learned from A tuning outcomes in V1.'}})
        (self.design / 'probe_design.py').write_text('HEADS = ' + repr(a.HEADS))
        a.write(self.source / 'manifest.json', {'source_only': True})
        source_hash = a.digest(a.read(self.source / 'manifest.json'))
        prep = {'source_root': str(self.source), 'source_freeze_sha256': None, 'source_run_hash': source_hash,
                'model': 'BAAI/bge-reranker-v2-m3', 'revision': '953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e',
                'gold_read': False, 'queries': 3}
        a.write(self.bge / 'manifest-rank-BGE.json', {'dataset_version': data['dataset_version']})
        run_hash = a.digest(a.read(self.bge / 'manifest-rank-BGE.json'))
        a.write(self.bge / 'completion.json', {'status': 'Verified', 'returncode': 0, 'rankings': 3, 'run_hash': run_hash})
        for case in data['cases']:
            qid = case['id']
            candidates = [{'passage_id': pid, 'rrf': 1 / (i + 1), 'bm25': 2 - i, 'dense': 0.5 - i}
                          for i, pid in enumerate(self.ids)]
            pool = {'case_id': qid, 'run_hash': source_hash,
                    'candidate_pool_hash': a.digest(candidates), 'candidates': candidates}
            a.write(self.bge / f'pools/{qid}.json', pool)
            a.write(self.source / f'rankings/E0-HYBRID/{qid}.json', {'case_id': qid, 'run_hash': source_hash,
                'config_id': 'E0-HYBRID', 'ranking': [{'passage_id': x['passage_id'], 'score': x['rrf'],
                    'bm25': x['bm25'], 'dense': x['dense']} for x in candidates]})
            a.write(self.bge / f'rankings/BGE/{qid}.json', {'case_id': qid, 'run_hash': run_hash,
                'config_id': 'BGE', 'status': 'ok', 'truncated_candidates': 0, 'input_lengths': [12, 13],
                'candidate_pool_hash': pool['candidate_pool_hash'],
                'ranking': [{'passage_id': pid, 'score': 0.2} for pid in self.ids]})
        a.write(self.split / 'split.json', {'assignments': {'Q-TRAIN': 'train', 'Q-TUNE': 'tuning_validation',
                                                           'Q-TEACHER': 'teacher_validation'}})
        core_code = self.core / 'code/laya-package/laya/common.py'
        core_code.parent.mkdir(parents=True)
        core_code.write_text('# not executed by fake tokenizer\n')
        a.write(self.core / 'inputs/laya-design/checkpoint-inspection.json', {
            'checkpoint_root': str(self.checkpoint), 'files': [{'relative_path': str(p.relative_to(self.checkpoint)),
            'sha256': a.sha(p)} for p in self.checkpoint.rglob('*') if p.is_file()]})
        source_pin = seal(self.source)
        prep['source_freeze_sha256'] = source_pin
        a.write(self.bge / 'preparation.json', prep)
        self.patches = {'DESIGN_PIN': seal(self.design), 'BGE_PIN': seal(self.bge), 'SOURCE_PIN': source_pin,
                        'SPLIT_PIN': seal(self.split), 'CORE_PIN': seal(self.core), 'DATASET_SHA': a.sha(self.bge / 'dataset.json'),
                        'POOL_SIZE': 2, 'REVIEW_DEPTH': 2, 'TOTAL_QUERIES': 3, 'SELECTED_QUERIES': 2,
                        'ROLE_COUNTS': {'train': 1, 'tuning_validation': 1, 'teacher_validation': 1}}

    def repin(self, root, key):
        setattr(a, key, seal(root))


class SelectorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.fixture = InputsFixture(self.root)
        self.patch = mock.patch.multiple(a, **self.fixture.patches)
        self.patch.start()
        self.inputs = a.load_inputs(self.root)

    def tearDown(self):
        self.patch.stop()
        self.temp.cleanup()

    def common_panel_jobs(self):
        commons, panels, jobs, _ = a.make_jobs(self.inputs, FakeTokenizer(self.inputs))
        job = jobs[0]
        return commons[job['case_id']], panels[job['panel_id']], jobs[:3]

    def record(self, common, panel, job):
        return {'schema_version': 1, 'head': job['head'], 'candidate_id': job['candidate_id'],
            'question_sha256': common['question']['sha256'], 'panel_sha256': a.digest(panel),
            'checkpoint_manifest_sha256': a.digest(self.inputs['checkpoint_manifest']), 'logits': [0.0, 0.0],
            'probability': 0.5, 'input_tokens': job['input_tokens'], 'batch_size': 1, 'truncated': False,
            'wall_seconds': 0.01, 'synthetic_fixture': False}

    def test_literal_scope_and_model_projection(self):
        self.assertEqual(set(self.inputs['questions']), {'Q-TRAIN', 'Q-TUNE'})
        common, panel, _ = self.common_panel_jobs()
        text = a.model_state(common, panel)
        self.assertNotIn('Q-TRAIN', text)
        self.assertNotIn('candidate_pool_hash', text)
        self.assertNotIn('teacher', text)
        self.assertEqual(common['observations'], [])
        self.assertEqual(common['dependencies'], [])
        self.assertIsNone(common['documentary_context']['valid_from'])
        self.assertEqual(text, a.model_state(copy.deepcopy(common), copy.deepcopy(panel)))

    def test_missing_membership_rejected_before_tokenizer(self):
        f = a.read(self.fixture.bge / 'freeze.json')
        del f['files']['pools/Q-TRAIN.json']
        a.write(self.fixture.bge / 'freeze.json', f)
        a.BGE_PIN = a.sha(self.fixture.bge / 'freeze.json')
        factory = mock.Mock()
        with self.assertRaisesRegex(ValueError, 'not a frozen member'):
            a.prepare(self.root, self.root / 'output', tokenizer_factory=factory)
        factory.assert_not_called()
        self.assertFalse((self.root / 'output').exists())

    def test_source_clone_even_identical_bytes_rejected(self):
        prep = a.read(self.fixture.bge / 'preparation.json')
        clone = self.root / 'clone'
        import shutil
        shutil.copytree(self.fixture.source, clone)
        prep['source_root'] = str(clone)
        a.write(self.fixture.bge / 'preparation.json', prep)
        self.fixture.repin(self.fixture.bge, 'BGE_PIN')
        with self.assertRaisesRegex(ValueError, 'source authority'):
            a.load_inputs(self.root)

    def test_changed_bytes_with_old_freeze_rejected(self):
        (self.fixture.bge / 'pools/Q-TRAIN.json').write_text('{}')
        with self.assertRaisesRegex(ValueError, 'hash mismatch'):
            a.load_inputs(self.root)

    def test_resealed_pool_changed_source_order_rejected(self):
        path = self.fixture.bge / 'pools/Q-TRAIN.json'
        pool = a.read(path)
        pool['candidates'].reverse()
        pool['candidate_pool_hash'] = a.digest(pool['candidates'])
        a.write(path, pool)
        self.fixture.repin(self.fixture.bge, 'BGE_PIN')
        with self.assertRaisesRegex(ValueError, 'RRF pool changed'):
            a.load_inputs(self.root)

    def test_resealed_tie_inverted_rejected(self):
        path = self.fixture.bge / 'rankings/BGE/Q-TRAIN.json'
        rank = a.read(path)
        rank['ranking'].reverse()
        a.write(path, rank)
        self.fixture.repin(self.fixture.bge, 'BGE_PIN')
        with self.assertRaisesRegex(ValueError, 'tie order'):
            a.load_inputs(self.root)

    def test_dataset_labels_or_numeric_coordinates_rejected(self):
        for mode in ('labels', 'float', 'bool', 'version', 'offset'):
            data = copy.deepcopy(self.fixture.dataset)
            if mode == 'labels':
                data['cases'][0]['reference_answer'] = 'not an input'
            else:
                p = data['passages'][0]
                if mode == 'float':
                    p['page_start'] = 1.0
                elif mode == 'bool':
                    p['start'] = False
                elif mode == 'version':
                    p['version_id'] = 'c' * 64
                else:
                    p['end'] += 1
                p['id'] = 'p-' + a.digest({k: v for k, v in p.items() if k != 'id'})[:20]
            data['dataset_version'] = 'e0-candidates-' + a.digest({k: v for k, v in data.items() if k != 'dataset_version'})
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                a.validate_dataset(data)

    def test_teacher_cannot_be_projected(self):
        with self.assertRaisesRegex(ValueError, 'Excluded role'):
            a.common_input('Q-TEACHER', 'question', 'teacher_validation', self.inputs['ranks']['Q-TRAIN'])

    def test_all_requested_heads_preserved_when_overcap(self):
        class Long(FakeTokenizer):
            def sequences(self, text):
                return {head: [4] * (2049 if head == 'exception' else 100) for head in a.HEADS}
        _, _, jobs, decisions = a.make_jobs(self.inputs, Long(self.inputs))
        self.assertEqual(len(jobs), 12)
        self.assertEqual(sum(j['status'] == 'input_over_cap' for j in jobs), 4)
        self.assertTrue(all(r['decision']['technical_status'] == 'input_over_cap' for r in decisions))
        self.assertTrue(all(r['decision']['exception_probability'] is None for r in decisions))

    def tokenizer_modules(self, *, mutation=None):
        class Tokenizer:
            cls_token_id, sep_token_id, mask_token_id, mask_token = 1, 2, 3, '<mask>'

            def __call__(self, text, **kwargs):
                self.last_kwargs = kwargs
                ids = [ord(char) for char in text]
                if mutation == 'option_cap' and text.startswith(' false:'):
                    ids *= 3
                return {'input_ids': ids}
        tokenizer = Tokenizer()
        native = types.SimpleNamespace()
        native.render_options = lambda question: a.OPTIONS if mutation != 'options' else list(reversed(a.OPTIONS))

        def build_head(tok, question, head_max_len):
            head = [1, *tok('noul question: ' + question['ins'], add_special_tokens=False)['input_ids'], 2]
            markers = []
            for option in a.OPTIONS:
                markers.append(len(head))
                head.extend([3, *tok(' ' + option, add_special_tokens=False)['input_ids']])
            head.append(2)
            if mutation == 'head_truncation':
                head.pop()
            if mutation == 'markers':
                markers = [0, 0]
            return head, markers, {'options_distinct': 2}
        native.build_head = build_head
        loader = types.SimpleNamespace(create_module=lambda spec: None,
                                       exec_module=lambda module: module.__dict__.update(vars(native)))
        scoped_spec = importlib.util.spec_from_loader('a_scoped_laya_common', loader)
        torch = types.SimpleNamespace(set_num_threads=lambda count: None,
                                      cuda=types.SimpleNamespace(is_initialized=lambda: False))
        transformers = types.SimpleNamespace(AutoTokenizer=types.SimpleNamespace(from_pretrained=lambda *args, **kw: tokenizer))
        return tokenizer, scoped_spec, {'torch': torch, 'transformers': transformers}

    def test_native_head_guard_and_full_uncut_sequence(self):
        tokenizer, scoped_spec, modules = self.tokenizer_modules()
        with mock.patch.dict(sys.modules, modules), mock.patch.object(importlib.util, 'spec_from_file_location', return_value=scoped_spec):
            encoder = a.LocalTokenizer(self.inputs)
        sequences = encoder.sequences('x' * 2500)
        self.assertTrue(all(len(ids) > 2048 for ids in sequences.values()))
        self.assertEqual(tokenizer.last_kwargs, {'add_special_tokens': False, 'truncation': False})
        for head, ids in sequences.items():
            self.assertEqual([ids[i] for i in encoder.markers[head]], [3, 3])
        with self.assertRaisesRegex(ValueError, 'Reserved mask'):
            encoder.sequences('x<mask>y')

    def test_native_options_head_and_marker_attacks(self):
        for mutation in ['options', 'option_cap', 'head_truncation', 'markers']:
            _, scoped_spec, modules = self.tokenizer_modules(mutation=mutation)
            with self.subTest(mutation=mutation), mock.patch.dict(sys.modules, modules), \
                    mock.patch.object(importlib.util, 'spec_from_file_location', return_value=scoped_spec), self.assertRaises(ValueError):
                a.LocalTokenizer(self.inputs)

    def test_reserved_mask_rejected_without_repair(self):
        inputs = copy.deepcopy(self.inputs)
        inputs['questions']['Q-TRAIN'] += '<mask>'
        _, _, jobs, decisions = a.make_jobs(inputs, FakeTokenizer(inputs))
        self.assertEqual(sum(j['status'] == 'rejected' for j in jobs), 6)
        self.assertEqual(decisions[0]['decision']['technical_status'], 'failed')

    def test_unknown_independent_of_model_false(self):
        common, panel, jobs = self.common_panel_jobs()
        records = {j['head']: self.record(common, panel, j) for j in jobs}
        for record in records.values():
            record['logits'], record['probability'] = [1000.0, -1000.0], 0.0
        result = a.decision_from_records(common, panel, a.digest(self.inputs['checkpoint_manifest']), records, jobs)
        self.assertEqual(result['technical_status'], 'ok')
        self.assertEqual(result['unresolved_risk_probability'], 0)
        self.assertEqual(result['applicability']['status'], 'unresolved')
        self.assertEqual(result['indispensable']['status'], 'unknown')
        self.assertFalse(result['direct_removal'])
        self.assertTrue(result['applicability']['unresolved_reason_ids'])

    def test_record_attacks_rejected_after_valid_baseline(self):
        common, panel, jobs = self.common_panel_jobs()
        job = jobs[0]
        base = self.record(common, panel, job)
        pin = a.digest(self.inputs['checkpoint_manifest'])
        self.assertEqual(a.validate_head_record(base, common, panel, pin, job), 0.5)
        mutations = [('probability', 0.9), ('logits', None), ('logits', [math.nan, 0]),
                     ('candidate_id', 'fabricated'), ('panel_sha256', 'c' * 64), ('question_sha256', 'c' * 64),
                     ('checkpoint_manifest_sha256', 'c' * 64), ('input_tokens', float(base['input_tokens'])),
                     ('batch_size', True), ('truncated', True), ('synthetic_fixture', True),
                     ('wall_seconds', -1), ('head', 'indispensable')]
        for key, value in mutations:
            record = copy.deepcopy(base)
            record[key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                a.validate_head_record(record, common, panel, pin, job)

    def test_partial_record_not_promoted_to_complete(self):
        common, panel, jobs = self.common_panel_jobs()
        record = self.record(common, panel, jobs[0])
        result = a.decision_from_records(common, panel, a.digest(self.inputs['checkpoint_manifest']),
                                         {'relevance': record}, jobs)
        self.assertEqual(result['technical_status'], 'not_run')
        self.assertIsNone(result['exception_probability'])
        self.assertIsNone(result['head_record_refs']['exception'])

    def test_forward_failure_is_distinct_from_unattempted(self):
        common, panel, jobs = self.common_panel_jobs()
        failure = {'job_id': jobs[0]['job_id'], 'error_type': 'RuntimeError',
                   'message': 'synthetic forward failed', 'wall_seconds': 0.2}
        result = a.decision_from_records(common, panel, a.digest(self.inputs['checkpoint_manifest']), {}, jobs,
                                         failures={'relevance': failure})
        self.assertEqual(result['technical_status'], 'failed')
        self.assertIsNone(result['relevance_probability'])
        self.assertEqual(result['applicability']['status'], 'unresolved')
        with self.assertRaisesRegex(ValueError, 'Conflicting'):
            a.decision_from_records(common, panel, a.digest(self.inputs['checkpoint_manifest']),
                {'relevance': self.record(common, panel, jobs[0])}, jobs, failures={'relevance': failure})

    def test_reorder_unknown_slots_stable_ties_and_tail(self):
        ids = [f'p{i}' for i in range(100)]
        scores = {'p0': 0.2, 'p1': None, 'p2': 0.8, 'p3': 0.8, 'p9': 0.1}
        got = a.stable_prefix_reorder(ids, scores, 10)
        self.assertEqual(got[:4], ['p2', 'p1', 'p3', 'p0'])
        self.assertEqual(got[4:], ids[4:])
        self.assertEqual(a.stable_prefix_reorder(ids, {}, 20), ids)
        self.assertEqual(a.stable_prefix_reorder(ids, {}, 0), ids)
        self.assertEqual(set(got), set(ids))
        for score in [math.nan, True, -0.1, 1.1]:
            with self.subTest(score=score), self.assertRaises(ValueError):
                a.stable_prefix_reorder(ids, {'p0': score}, 10)
        for depth in [True, 10.0, 11]:
            with self.subTest(depth=depth), self.assertRaises(ValueError):
                a.stable_prefix_reorder(ids, {}, depth)
        with self.assertRaises(ValueError):
            a.stable_prefix_reorder(ids, {'p50': 0.5}, 10)

    def prepared(self):
        output = self.root / 'prepared'
        pin, manifest = a.prepare(self.root, output, tokenizer_factory=FakeTokenizer)
        self.assertFalse(manifest['summary']['inference_executed'])
        self.assertEqual(len(a.load_preparation(output, pin)['jobs']), 12)
        return output, pin

    def test_roundtrip_and_replay_all_ids(self):
        output, pin = self.prepared()
        rows = list(a.iter_sequences(output, pin, tokenizer_factory=FakeTokenizer))
        self.assertEqual(len(rows), 12)
        self.assertTrue(all(job['status'] != 'ready' or len(ids) == job['input_tokens'] for job, ids, _ in rows))
        with self.assertRaisesRegex(ValueError, 'already exists'):
            a.prepare(self.root, output, tokenizer_factory=FakeTokenizer)

    def test_resealed_adulterations_rejected(self):
        output, _ = self.prepared()
        for key, value in [('input_tokens', 100.0), ('baseline_position', False), ('common_sha256', 'f' * 64)]:
            jobs = a.read(output / 'jobs.json')
            original = copy.deepcopy(jobs)
            jobs[0][key] = value
            jobs[0]['job_id'] = a.digest({k: v for k, v in jobs[0].items() if k != 'job_id'})
            a.write(output / 'jobs.json', jobs)
            with self.subTest(key=key), self.assertRaises(ValueError):
                a.load_preparation(output, seal(output))
            a.write(output / 'jobs.json', original)
        commons = a.read(output / 'common-inputs.json')
        commons['Q-TRAIN']['observations'] = [{'fact_date': '2026-01-01'}]
        a.write(output / 'common-inputs.json', commons)
        with self.assertRaisesRegex(ValueError, 'literal source-only'):
            a.load_preparation(output, seal(output))

    def test_tokens_replayed_not_trusted_even_after_reseal(self):
        output, _ = self.prepared()
        jobs = a.read(output / 'jobs.json')
        jobs[0]['input_ids_sha256'] = 'd' * 64
        jobs[0]['job_id'] = a.digest({k: v for k, v in jobs[0].items() if k != 'job_id'})
        a.write(output / 'jobs.json', jobs)
        # Rebuild untouched null decisions whose technical references can include job IDs.
        data = a.load_inputs(self.root)
        commons, panels, _, _ = a.make_jobs(data, FakeTokenizer(data))
        decisions = []
        for offset in range(0, len(jobs), 3):
            group = jobs[offset:offset + 3]
            j = group[0]
            decisions.append({'case_id': j['case_id'], 'panel_id': j['panel_id'], 'decision': a.decision_from_records(
                commons[j['case_id']], panels[j['panel_id']], a.digest(data['checkpoint_manifest']), {}, group)})
        a.write(output / 'decisions-not-run.json', decisions)
        pin = seal(output)
        self.assertEqual(len(a.load_preparation(output, pin)['jobs']), 12)
        with self.assertRaisesRegex(ValueError, 'token sequence mismatch'):
            list(a.iter_sequences(output, pin, tokenizer_factory=FakeTokenizer))

    def test_unexpected_failure_preserved_no_freeze(self):
        factory = mock.Mock(side_effect=RuntimeError('fixture failure'))
        output = self.root / 'failed'
        with self.assertRaises(RuntimeError):
            a.prepare(self.root, output, tokenizer_factory=factory)
        self.assertTrue((output / 'preparation-failure.json').exists())
        self.assertFalse((output / 'freeze.json').exists())

    def test_warning_whole_selection_priority_visibility_and_omission(self):
        rows = []
        for i, code in enumerate(['MODEL_RELEVANCE_HYPOTHESIS', 'MODEL_EXCEPTION_HYPOTHESIS',
                                   'LEGAL_UNIT_COMPLETENESS_UNASSESSED', 'TECHNICAL_FAILURE']):
            model = code.startswith('MODEL_')
            rows.append({'candidate_id': f'p{i}', 'baseline_position': i,
                         'reason': a.reason(code, ['a' * 64, f'p{i}'] if model else [f'p{i}'], model),
                         'model_prediction': {'head': 'relevance' if i == 0 else 'exception', 'probability': 0.9,
                             'classification': 'positive', 'record_sha256': 'a' * 64} if model else None})
        # Artificial character-count counter creates deterministic pressure.
        baseline = a._render_warning_rows(rows, {'p0', 'p1', 'p2', 'p3'}, len)
        self.assertLessEqual(baseline['tokens'], 256)
        self.assertEqual(baseline['all_warnings'][0]['reason']['code'], 'TECHNICAL_FAILURE')
        self.assertTrue(baseline['omitted'])
        self.assertIn('Avisos omitidos:', baseline['text'])
        for row in baseline['all_warnings']:
            r = row['reason']
            probability = '' if row['model_prediction'] is None else ' p_modelo_true=0.9'
            line = f"{r['id']} {r['code']}" + probability + ' refs=' + ','.join(r['support_refs'])
            self.assertEqual(line in baseline['text'], r['id'] in baseline['selected_reason_ids'])
        visible = a._render_warning_rows(rows, {'p3'}, len)
        self.assertEqual(sum(x['cause'] == 'source_not_visible' for x in visible['omitted']), 3)
        self.assertFalse(visible['source_text_modified'])
        duplicated = [*rows, {**rows[2], 'baseline_position': 9}]
        forward = a._render_warning_rows(duplicated, {'p0', 'p1', 'p2', 'p3'}, len)
        reverse = a._render_warning_rows(list(reversed(duplicated)), {'p0', 'p1', 'p2', 'p3'}, len)
        self.assertEqual(forward['text'], reverse['text'])
        bad = copy.deepcopy(rows)
        bad[0]['reason']['code'] = 'LEGAL_APPLICABLE'
        with self.assertRaises(ValueError):
            a._render_warning_rows(bad, {'p0'}, len)

    def test_warning_prediction_positive_negative_tie_and_common_dedup(self):
        common, panel, jobs = self.common_panel_jobs()
        job = next(j for j in jobs if j['head'] == 'exception')
        pin = a.digest(self.inputs['checkpoint_manifest'])
        outputs = {}
        for label, logits, probability in [('negative', [1000.0, -1000.0], 0.0),
                                            ('positive', [-1000.0, 1000.0], 1.0), ('tie', [0.0, 0.0], 0.5)]:
            record = self.record(common, panel, job)
            record['logits'], record['probability'] = logits, probability
            bundle = {'common': common, 'panel': panel, 'checkpoint_manifest_sha256': pin,
                      'records': {'exception': record}, 'jobs': jobs, 'failures': {}}
            output = a.render_warnings([bundle], {panel['primary']['id']}, lambda text: len(text) // 4 + 1)
            outputs[label] = output
            self.assertEqual(output['diagnostic_decisions'][0]['applicability']['status'], 'unresolved')
            model_rows = [row for row in output['all_warnings'] if row['model_prediction'] is not None]
            self.assertEqual(len(model_rows), 1)
            self.assertEqual(model_rows[0]['model_prediction']['classification'], label)
            emitted = model_rows[0]['reason']['id'] in output['selected_reason_ids']
            self.assertEqual(emitted, label == 'positive')
            common_codes = {row['reason']['id']: row['reason']['code'] for row in output['all_warnings']}
            already = {common_codes[row['reason_id']] for row in output['omitted'] if row['cause'] == 'already_in_common'}
            self.assertEqual(already, {'QUERY_AS_WORDED', 'DOCUMENTARY_SCOPE_UNKNOWN'})
            self.assertIn('LEGAL_UNIT_COMPLETENESS_UNASSESSED', output['text'])
            self.assertLessEqual(output['tokens'], 256)
            if label == 'positive':
                self.assertIn('p_modelo_true=1.0', output['text'])
                self.assertIn(a.digest(record), output['text'])
            else:
                self.assertNotIn('MODEL_EXCEPTION_HYPOTHESIS', output['text'])
        self.assertNotEqual(outputs['positive']['text'], outputs['negative']['text'])
        self.assertTrue(any(row['cause'] == 'negative_hypothesis' for row in outputs['negative']['omitted']))
        self.assertTrue(any(row['cause'] == 'threshold_tie' for row in outputs['tie']['omitted']))

    def test_warning_renderer_revalidates_record_before_emitting(self):
        common, panel, jobs = self.common_panel_jobs()
        job = jobs[0]
        record = self.record(common, panel, job)
        record['probability'] = 1.0  # raw logits remain a tie: no canonical support.
        bundle = {'common': common, 'panel': panel, 'checkpoint_manifest_sha256': a.digest(self.inputs['checkpoint_manifest']),
                  'records': {'relevance': record}, 'jobs': jobs, 'failures': {}}
        with self.assertRaisesRegex(ValueError, 'probability mismatch'):
            a.render_warnings([bundle], {panel['primary']['id']}, len)

    def test_probability_tolerance_never_promotes_raw_tie(self):
        common, panel, jobs = self.common_panel_jobs()
        pin = a.digest(self.inputs['checkpoint_manifest'])
        base = self.record(common, panel, jobs[0])
        self.assertEqual(a.validate_head_record(base, common, panel, pin, jobs[0]), 0.5)
        for probability in [0.50000000001, 0.49999999999]:
            changed = {**base, 'probability': probability}
            with self.subTest(probability=probability), self.assertRaisesRegex(ValueError, 'threshold category'):
                a.validate_head_record(changed, common, panel, pin, jobs[0])
        for logits, probability in [([-0.000000001, 0.0], 0.49999999999),
                                     ([0.0, -0.000000001], 0.50000000001)]:
            changed = {**base, 'logits': logits, 'probability': probability}
            with self.subTest(logits=logits), self.assertRaisesRegex(ValueError, 'threshold category'):
                a.validate_head_record(changed, common, panel, pin, jobs[0])

    def test_stored_float32_rounded_tie_stays_unknown(self):
        import numpy as np
        common, panel, jobs = self.common_panel_jobs()
        pin = a.digest(self.inputs['checkpoint_manifest'])
        base = self.record(common, panel, jobs[0])
        for logits in [[-0.000000001, 0.0], [0.0, -0.000000001]]:
            values = np.asarray(logits, dtype=np.float32)
            exp = np.exp(values - values.max())
            probability = float((exp / exp.sum(dtype=np.float32))[1])
            self.assertEqual(probability, 0.5)
            record = {**base, 'logits': values.tolist(), 'probability': probability}
            self.assertEqual(a.validate_head_record(record, common, panel, pin, jobs[0]), 0.5)
            result = a.render_warnings([{'common': common, 'panel': panel, 'records': {'relevance': record},
                'checkpoint_manifest_sha256': pin, 'jobs': jobs, 'failures': {}}], {panel['primary']['id']},
                lambda text: len(text) // 4 + 1)
            self.assertNotIn('MODEL_RELEVANCE_HYPOTHESIS', result['text'])
            self.assertTrue(any(row['cause'] == 'threshold_tie' for row in result['omitted']))

    def test_policy_equal_common_and_incomplete_candidate_frozen(self):
        common, panel, jobs = self.common_panel_jobs()
        pin = a.digest(self.inputs['checkpoint_manifest'])
        records = {j['head']: self.record(common, panel, j) for j in jobs}
        complete = a.decision_from_records(common, panel, pin, records, jobs)
        pending = a.decision_from_records(common, panel, pin, {}, jobs)
        off = a.apply_policy(common, [], 'A-OFF')
        warning = a.apply_policy(common, [complete], 'A-LAYA-20')
        self.assertEqual(off['ordered_ids'], warning['ordered_ids'])
        self.assertEqual(off['common_prefix_sha256'], warning['common_prefix_sha256'])
        self.assertEqual(off['warning_reserve_tokens'], warning['warning_reserve_tokens'])
        reordered = a.apply_policy(common, [pending], 'A-LAYA-20', mode='stable_prefix_reorder')
        self.assertEqual(reordered['ordered_ids'], common['baseline']['ordered_ids'])
        self.assertIn(pending['candidate_id'], reordered['unavailable_or_unattempted_prefix_ids'])
        malformed = copy.deepcopy(complete)
        malformed['head_record_refs']['exception'] = None
        with self.assertRaises(ValueError):
            a.apply_policy(common, [malformed], 'A-LAYA-20')

    def test_path_escape_and_duplicate_json(self):
        with self.assertRaisesRegex(ValueError, 'escapes'):
            a.member(self.root, '../escape')
        path = self.root / 'duplicate.json'
        path.write_text('{"x":1,"x":2}')
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            a.read(path)

    def test_isolated_cli_help(self):
        result = subprocess.run([sys.executable, '-I', '-B', str(SCRIPT), '--help'], capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('prepare', result.stdout)
        self.assertIn('inspect', result.stdout)


if __name__ == '__main__':
    unittest.main()
