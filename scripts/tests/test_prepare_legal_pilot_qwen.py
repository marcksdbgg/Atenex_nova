"""Boundary tests use pinned source fixtures and a tokenizer without models."""

import copy
import json
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import prepare_legal_pilot_qwen as wrapper
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256


class ToyTokenizer:
    def encode(self, text, **kwargs):
        return list(range(len(text.split())))

    def __call__(self, bodies, **kwargs):
        if kwargs != {'add_special_tokens': False, 'truncation': False}:
            raise AssertionError('Preflight must explicitly prohibit truncation')
        return {'input_ids': [self.encode(body) for body in bodies]}

    def convert_tokens_to_ids(self, text):
        return {'yes': 3, 'no': 7}[text]


def seal(root, name, exclude=()):
    files = {p.relative_to(root).as_posix(): sha256(p) for p in root.rglob('*')
             if p.is_file() and p.name not in {name, *exclude}}
    atomic_json(root / name, {'status': 'Verified', 'files': files})
    return sha256(root / name)


class PilotQwenBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / 'retrieval'
        self.output = self.root / 'qwen'
        self.assets = self.root / 'assets'
        self.assets.mkdir()
        for name in ('config.json', 'tokenizer.json', 'tokenizer_config.json', 'vocab.json', 'merges.txt'):
            (self.assets / name).write_text('{}')
        self.asset_patch = patch.object(wrapper, 'tokenizer_assets', side_effect=lambda: {
            p.name: p for p in self.assets.iterdir()})
        self.asset_patch.start()
        self.addCleanup(self.asset_patch.stop)
        fake_auto = types.SimpleNamespace(from_pretrained=lambda *args, **kwargs: ToyTokenizer())
        modules = patch.dict(sys.modules, {'transformers': types.SimpleNamespace(AutoTokenizer=fake_auto)})
        modules.start()
        self.addCleanup(modules.stop)
        passages = []
        for index, text in enumerate(('First documentary window.', 'Second window with exception.', 'Third source.')):
            p = {'document_id': 'D', 'source_sha256': 's' * 64,
                 'extraction_sha256': 'e' * 64, 'version_id': 's' * 64,
                 'start': index * 100, 'end': index * 100 + len(text), 'text': text,
                 'page_start': index + 1, 'page_end': index + 1}
            passages.append({'id': 'p-' + digest(p)[:20], **p})
        self.dataset = {'schema_version': 1, 'snapshot_id': 'S', 'generation_id': 'G',
            'cases': [{'id': 'Q1', 'question': 'First question?'},
                      {'id': 'Q2', 'question': 'Second question with conditions?'}],
            'passages': passages, 'query_inputs': 'id and question only'}
        self.dataset['dataset_version'] = 'e0-candidates-' + digest(self.dataset)
        atomic_json(self.source / 'dataset.json', self.dataset)
        self.manifest = {'dataset_sha256': sha256(self.source / 'dataset.json'),
            'questions': 2, 'passages': 3, 'limit': 100, 'arms': list(wrapper.BASE_ARMS),
            'truncate': False, 'rrf_k': 60, 'ties': 'original flat source/offset order', 'code': {}}
        self.write_source()

    def write_source(self):
        atomic_json(self.source / 'manifest.json', self.manifest)
        for arm in wrapper.BASE_ARMS:
            for q in self.dataset['cases']:
                row = {'case_id': q['id'], 'config_id': arm, 'run_hash': digest(self.manifest),
                    'ranking': [{'passage_id': p['id'], 'score': .03 if i < 2 else .01,
                                 'bm25': 3.0 - i, 'dense': .7 - i / 10}
                                for i, p in enumerate(self.dataset['passages'])]}
                atomic_json(self.source / f'rankings/{arm}/{q["id"]}.json', row)
        self.complete_source()

    def complete_source(self):
        files = {p.relative_to(self.source).as_posix(): sha256(p)
                 for p in self.source.rglob('*') if p.is_file()
                 and p.name not in {'freeze.json', 'completion.json'}}
        atomic_json(self.source / 'completion.json', {'status': 'Verified',
            'run_hash': digest(self.manifest), 'rankings': 6, 'files': files})
        self.source_pin = seal(self.source, 'freeze.json')

    def prepare(self):
        return wrapper.prepare(self.source, self.source_pin, self.output)

    def test_valid_preparation_roundtrip_and_exact_pool_conversion(self):
        pin = self.prepare()
        _, dataset, pools, lengths = wrapper.validate_preparation(self.output, pin)
        self.assertEqual(dataset, self.dataset)
        self.assertEqual(lengths['pairs'], 6)
        self.assertEqual(lengths['truncated'], 0)
        for qid, pool in pools.items():
            source = json.loads((self.source / f'rankings/E0-HYBRID/{qid}.json').read_text())
            self.assertEqual([c['passage_id'] for c in pool['candidates']],
                             [r['passage_id'] for r in source['ranking']])
            self.assertEqual([c['rrf'] for c in pool['candidates']], [r['score'] for r in source['ranking']])
        self.assertFalse((self.output / 'rankings').exists())

    def test_missing_source_members_rejected_before_tokenizer_or_output(self):
        freeze = json.loads((self.source / 'freeze.json').read_text())
        for missing in ('dataset.json', 'manifest.json', 'completion.json', 'rankings/E0-HYBRID/Q1.json'):
            with self.subTest(missing=missing):
                changed = copy.deepcopy(freeze)
                changed['files'].pop(missing)
                atomic_json(self.source / 'freeze.json', changed)
                with (patch.object(wrapper, 'tokenizer_assets', side_effect=AssertionError('too late')),
                      self.assertRaises(ValueError)):
                    wrapper.prepare(self.source, sha256(self.source / 'freeze.json'), self.output)
                self.assertFalse(self.output.exists())

    def test_source_bytes_changed_even_with_old_valid_pin_rejected(self):
        (self.source / 'dataset.json').write_text('{}')
        with (patch.object(wrapper, 'tokenizer_assets', side_effect=AssertionError('too late')),
              self.assertRaises(ValueError)):
            self.prepare()
        self.assertFalse(self.output.exists())

    def test_resealed_source_wrong_configuration_or_pool_rejected(self):
        original = copy.deepcopy(self.manifest)
        for field, value in (('truncate', True), ('rrf_k', 59), ('limit', 20),
                             ('ties', 'lexical passage ID'), ('questions', 7)):
            with self.subTest(field=field):
                self.manifest = {**original, field: value}
                self.write_source()
                with self.assertRaises(ValueError):
                    self.prepare()
        self.manifest = original
        self.write_source()
        path = self.source / 'rankings/E0-HYBRID/Q1.json'
        original_row = json.loads(path.read_text())
        for mutate in (lambda r: r['ranking'].pop(),
                       lambda r: r['ranking'].reverse(),
                       lambda r: r['ranking'][0].update(passage_id='invented'),
                       lambda r: r.update(run_hash='other')):
            row = copy.deepcopy(original_row)
            mutate(row)
            atomic_json(path, row)
            self.complete_source()
            with self.assertRaises(ValueError):
                self.prepare()
        self.assertFalse(self.output.exists())

    def test_gold_field_rejected_even_after_dataset_identity_recomputed(self):
        self.dataset['cases'][0]['acceptable_answer'] = 'Withheld answer'
        self.dataset['dataset_version'] = 'e0-candidates-' + digest({
            k: v for k, v in self.dataset.items() if k != 'dataset_version'})
        atomic_json(self.source / 'dataset.json', self.dataset)
        self.manifest['dataset_sha256'] = sha256(self.source / 'dataset.json')
        self.write_source()
        with self.assertRaises(ValueError):
            self.prepare()

    def test_oversize_input_fails_without_filtering_pool_or_writing_preparation(self):
        with (patch.object(ToyTokenizer, 'encode', return_value=list(range(1025))),
              self.assertRaisesRegex(ValueError, 'no truncation')):
            self.prepare()
        self.assertFalse(self.output.exists())

    def test_preparation_membership_omissions_rejected_before_subprocess(self):
        pin = self.prepare()
        frozen = json.loads((self.output / 'freeze-preparation.json').read_text())
        for missing in ('preparation.json', 'pools/Q1.json', 'dataset.json',
                        'code/run_legal_dev_experiment.py', 'tokenizer/tokenizer.json'):
            with self.subTest(missing=missing):
                changed = copy.deepcopy(frozen)
                changed['files'].pop(missing)
                atomic_json(self.output / 'freeze-preparation.json', changed)
                with (patch.object(wrapper.subprocess, 'run', side_effect=AssertionError('model boundary reached')),
                      self.assertRaises(ValueError)):
                    wrapper.execute(self.output, sha256(self.output / 'freeze-preparation.json'))
                self.assertFalse((self.output / 'rank.log').exists())
        atomic_json(self.output / 'freeze-preparation.json', frozen)
        self.assertEqual(sha256(self.output / 'freeze-preparation.json'), pin)

    def test_resealed_pool_config_code_or_length_changes_rejected_before_launch(self):
        self.prepare()
        targets = {'pool': self.output / 'pools/Q1.json', 'config': self.output / 'preparation.json',
                   'length': self.output / 'tokenizer-preflight.json',
                   'code': self.output / 'code/run_legal_dev_experiment.py'}
        originals = {k: p.read_bytes() for k, p in targets.items()}
        for key, path in targets.items():
            with self.subTest(key=key):
                if key == 'code':
                    path.write_bytes(originals[key] + b'\n# mutation\n')
                else:
                    body = json.loads(originals[key])
                    if key == 'pool':
                        body['candidates'].reverse()
                        body['candidate_pool_hash'] = digest(body['candidates'])
                    elif key == 'config':
                        body['rank_config']['revision'] = 'wrong'
                    else:
                        body['rows'][0]['input_lengths'][0] += 1
                    atomic_json(path, body)
                pin = seal(self.output, 'freeze-preparation.json')
                with (patch.object(wrapper.subprocess, 'run', side_effect=AssertionError('model boundary reached')),
                      self.assertRaises(ValueError)):
                    wrapper.execute(self.output, pin)
                path.write_bytes(originals[key])
                self.assertFalse((self.output / 'completion.json').exists())

    def test_local_tokenizer_changed_rejected_before_launch(self):
        pin = self.prepare()
        (self.assets / 'merges.txt').write_text('changed')
        with (patch.object(wrapper.subprocess, 'run', side_effect=AssertionError('model boundary reached')),
              self.assertRaisesRegex(ValueError, 'tokenizer changed')):
            wrapper.execute(self.output, pin)

    def simulate_producer(self, command, **kwargs):
        self.assertEqual(command[1:4], ['-I', '-B', '-c'])
        self.assertEqual(command[-4:], ['--config', 'QWEN', '--batch-size', '4'])
        self.assertEqual(kwargs['env']['HF_HUB_OFFLINE'], '1')
        _, dataset, pools, lengths = wrapper.validate_preparation(
            self.output, sha256(self.output / 'freeze-preparation.json'))
        manifest = wrapper.expected_manifest(self.output, dataset)
        atomic_json(self.output / 'manifest-rank-QWEN.json', manifest)
        for row in lengths['rows']:
            pool = pools[row['case_id']]
            atomic_json(self.output / f'rankings/QWEN/{row["case_id"]}.json', {
                'status': 'ok', 'case_id': row['case_id'], 'config_id': 'QWEN',
                'run_hash': digest(manifest), 'candidate_pool_hash': pool['candidate_pool_hash'],
                'truncated_candidates': 0, 'input_lengths': row['input_lengths'],
                'ranking': [{'passage_id': c['passage_id'], 'score': .5} for c in pool['candidates']]})
        return types.SimpleNamespace(returncode=0)

    def test_mocked_execution_and_final_consumer_preserve_scores_and_ties(self):
        pin = self.prepare()
        with patch.object(wrapper.subprocess, 'run', side_effect=self.simulate_producer):
            final = wrapper.execute(self.output, pin)
        dataset, ranked = wrapper.load_ranked(self.output, final)
        self.assertEqual(dataset, self.dataset)
        for row in ranked.values():
            self.assertEqual([c['passage_id'] for c in row], [p['id'] for p in self.dataset['passages']])
            self.assertEqual([c['score'] for c in row], [.5, .5, .5])
        with self.assertRaises(FileExistsError):
            wrapper.execute(self.output, pin)

    def test_failed_subprocess_preserved_and_never_promoted_or_resumed(self):
        pin = self.prepare()
        with (patch.object(wrapper.subprocess, 'run', return_value=types.SimpleNamespace(returncode=2)),
              self.assertRaises(RuntimeError)):
            wrapper.execute(self.output, pin)
        completion = json.loads((self.output / 'completion.json').read_text())
        self.assertEqual(completion['status'], 'failed')
        self.assertIsNone(completion['inference_executed'])
        self.assertTrue((self.output / 'rank.log').exists())
        self.assertFalse((self.output / 'freeze.json').exists())
        with self.assertRaises(FileExistsError):
            wrapper.execute(self.output, pin)

    def test_final_freeze_omitted_ranking_or_resealed_tie_corruption_rejected(self):
        pin = self.prepare()
        with patch.object(wrapper.subprocess, 'run', side_effect=self.simulate_producer):
            wrapper.execute(self.output, pin)
        final = json.loads((self.output / 'freeze.json').read_text())
        final['files'].pop('rankings/QWEN/Q1.json')
        atomic_json(self.output / 'freeze.json', final)
        with self.assertRaises(ValueError):
            wrapper.load_ranked(self.output, sha256(self.output / 'freeze.json'))
        path = self.output / 'rankings/QWEN/Q1.json'
        row = json.loads(path.read_text())
        row['ranking'].reverse()
        atomic_json(path, row)
        pin = seal(self.output, 'freeze.json')
        with self.assertRaisesRegex(ValueError, 'ties'):
            wrapper.load_ranked(self.output, pin)

    def test_output_mutations_cannot_drop_replace_truncate_or_change_lengths(self):
        pin = self.prepare()
        _, _, pools, lengths = wrapper.validate_preparation(self.output, pin)
        pool = pools['Q1']
        lens = lengths['rows'][0]['input_lengths']
        good = {'case_id': 'Q1', 'config_id': 'QWEN', 'status': 'ok', 'run_hash': 'R',
            'candidate_pool_hash': pool['candidate_pool_hash'], 'truncated_candidates': 0,
            'input_lengths': lens,
            'ranking': [{'passage_id': c['passage_id'], 'score': .5} for c in pool['candidates']]}
        wrapper.validate_rank(good, pool, 'Q1', 'R', lens)
        for mutate in (lambda r: r['ranking'].pop(),
                       lambda r: r['ranking'][0].update(passage_id='fake'),
                       lambda r: r['ranking'][0].update(score=float('nan')),
                       lambda r: r['ranking'][0].update(score=1.2),
                       lambda r: r.update(truncated_candidates=True),
                       lambda r: r.update(input_lengths=[True] * 3),
                       lambda r: r['input_lengths'].__setitem__(0, 1025),
                       lambda r: r.update(config_id='BGE'),
                       lambda r: r.update(candidate_pool_hash='stale')):
            row = copy.deepcopy(good)
            mutate(row)
            with self.subTest(row=row), self.assertRaises(ValueError):
                wrapper.validate_rank(row, pool, 'Q1', 'R', lens)

    def test_frozen_cli_uses_complete_internal_transitive_closure(self):
        self.prepare()
        code = self.output / 'code'
        bootstrap = ('import runpy,sys;sys.path.insert(0,sys.argv.pop(1));'
                     'runpy.run_path(sys.argv.pop(1),run_name="__main__")')
        result = subprocess.run([sys.executable, '-I', '-B', '-c', bootstrap, str(code),
            str(code / 'prepare_legal_pilot_qwen.py'), '--help'],
            capture_output=True, text=True, check=False, cwd=self.root)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('inspect', result.stdout)
        manifest = json.loads((self.output / 'preparation.json').read_text())
        self.assertTrue({'build_legal_dev_experiment.py', 'audit_research_corpus.py',
                         'reconcile_legal_catalog.py', 'run_legal_dev_experiment.py'} <= manifest['code'].keys())


if __name__ == '__main__':
    unittest.main()
