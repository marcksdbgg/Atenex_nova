"""Synthetic binding attacks; no labels, tokenizer, models, service or network."""
import copy
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

spec = importlib.util.spec_from_file_location('original_bge_equivalence', Path(__file__).resolve().parents[1] /
                                            'verify_legal_original_bge_response_equivalence.py')
v = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = v
spec.loader.exec_module(v)


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


class EquivalenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.sources = {key: (key, '') for key in v.SOURCES}
        self.profile = v.Profile(self.root, self.sources, 'physical', 1, True)
        instruction = 'Fixed synthetic instruction; preserve all conditions.'
        constants = f'GENERATOR={v.MODEL!r}\nGENERATOR_DIGEST={v.MODEL_DIGEST!r}\nRESPONSE_INSTRUCTION={instruction!r}\n'
        for key in ('preparation', 'r_runtime'):
            self.code(key, 'run_legal_dev_experiment.py', constants)
            self.code(key, 'prepare_legal_e0_baseline_generation.py', 'def validate_envelope(row):\n    return row\n')
        self.code('r_runtime', 'prepare_legal_rank_responses.py', 'OPTIONS=' + repr(v.OPTIONS))
        self.code('r_runtime', 'run_legal_rank_responses.py', '# Synthetic frozen runtime, never executed.\n')
        self.code('r_runtime', 'build_legal_dev_experiment.py', "QWEN_REV='frozen-evidence-tokenizer'\n")
        self.code('r_runtime', 'run_legal_additional_generation.py', "TOKENIZER_REV='frozen-generator-tokenizer'\n")
        policy = {'token_budget': 3000, 'revision': 'frozen-evidence-tokenizer', 'expand': False}
        self.code('r_runtime', 'pack_legal_pilot_baselines.py', 'POLICY=' + repr(policy))
        token = self.root / 'tokenizer/tokenizer.json'
        token.parent.mkdir()
        token.write_text('synthetic tokenizer bytes, never loaded')
        write(self.path('design', 'design.json'), {'tokenizer': {'model': 'Qwen/Qwen3-8B', 'revision': 'frozen-generator-tokenizer',
              'snapshot_path': str(token.parent), 'files': {'tokenizer.json': v.sha(token)}}})
        write(self.path('split', 'split.json'), {'assignments': {'Q': 'tuning_validation', 'TRAIN': 'train', 'TEACHER': 'teacher_validation'}})
        write(self.path('original_packs', 'manifest.json'), {'policy': policy})
        passage = {'id': 'p-source', 'version': {'source_sha256': 'a' * 64}, 'page_start': 1, 'page_end': 1,
                   'text': 'A condition and its exception.', 'extraction_sha256': 'b' * 64, 'start': 0, 'end': 29}
        bundle = {'query_id': 'Q', 'snapshot_id': 'source-snapshot', 'generation_id': 'source-generation',
                  'passages': [passage], 'token_budget': 3000, 'used_tokens': 9}
        action = {'query': {'id': 'Q', 'question': 'What does the condition require?'}, 'arm': 'BGE-DEPTH100',
                  'action_depth': 100, 'bundle': bundle, 'bundle_hash': v.digest(bundle),
                  'evidence_rendered': v.render([passage]), 'ranked_root_ids': [f'p-{i}' for i in range(100)]}
        self.action = action
        write(self.path('actions', 'BGE-DEPTH100/Q.json'), action)
        write(self.path('original_packs', 'E0-HYBRID-BGE/Q.json'), {**action, 'arm': 'E0-HYBRID-BGE'})
        for key in ('design', 'split', 'actions', 'original_packs', 'r_runtime'):
            self.seal(key)
        prompt = instruction + '\n\nPREGUNTA:\n' + action['query']['question'] + '\n\nPASAJES:\n' + action['evidence_rendered']
        self.jobs = [{'case_id': 'Q', 'role': 'tuning_validation', 'action_depth': depth,
            'config_id': f'BGE-DEPTH{depth}', 'repetition': rep, 'seed': 418 + rep,
            'bundle_path': str(self.path('actions', 'BGE-DEPTH100/Q.json')), 'bundle_envelope_sha256': v.sha(self.path('actions', 'BGE-DEPTH100/Q.json')),
            'bundle_hash': action['bundle_hash'], 'prompt': prompt, 'prompt_sha256': v.digest(prompt), 'expected_prompt_tokens': 200}
            for depth in (0, 20, 50, 100) for rep in range(3)]
        self.cm = {'expected_questions': 1, 'expected_jobs': 12, 'generator': v.MODEL, 'generator_digest': v.MODEL_DIGEST,
            'options': v.OPTIONS, 'think': False, 'format': 'json', 'jobs_sha256_canonical': v.digest(self.jobs),
            'snapshot_id': 'source-snapshot', 'generation_id': 'source-generation',
            'design_root': str(self.root/'design'), 'design_freeze_sha256': self.sources['design'][1],
            'actions_root': str(self.root/'actions'), 'split_root': str(self.root/'split'),
            'inputs': {str(self.root/key/'freeze.json'): self.sources[key][1] for key in ('design', 'actions', 'split')}}
        write(self.path('preparation', 'jobs.json'), self.jobs)
        write(self.path('preparation', 'manifest.json'), self.cm)
        self.seal('preparation')
        self.run = self.root/'physical'
        self.rm = {k: self.cm[k] for k in ('generator', 'generator_digest', 'options', 'think', 'format')}
        runner=self.run/'code/scripts/run_legal_controller_responses.py'
        runner.parent.mkdir(parents=True)
        runner.write_text('# Synthetic frozen runtime, never executed.\n')
        self.rm.update(preparation_root=str(self.root/'preparation'), preparation_pin=self.sources['preparation'][1],
                       preparation_manifest_sha256=v.sha(self.path('preparation', 'manifest.json')),
                       code={'run_legal_controller_responses.py':v.sha(runner)})
        self.complete = {'status': 'Verified', 'expected_jobs': 12, 'saved_jobs': 12, 'response_hashes': {}}
        for job in self.jobs:
            row = {k: job[k] for k in ('case_id', 'config_id', 'role', 'action_depth', 'repetition', 'seed',
                                     'bundle_hash', 'prompt_sha256', 'expected_prompt_tokens')}
            row.update(run_hash=v.digest(self.rm), generator_id=v.MODEL, raw_response={'model': v.MODEL, 'prompt_eval_count': 204},
                       status='ok', technical_complete=True, complete_generation=True, wall_seconds=1.0)
            name = f"responses/{job['config_id']}/Q-r{job['repetition']}.json"
            write(self.run/name, row)
            self.complete['response_hashes'][name] = v.sha(self.run/name)
        self.refresh_physical()
        self.baseline = v._verify(self.profile)
        self.assertEqual(self.baseline['historical_physical_records'], 3)

    def tearDown(self):
        self.temp.cleanup()

    def path(self, key, name):
        return self.root/self.sources[key][0]/name

    def code(self, key, name, text):
        p = self.path(key, 'code/scripts/'+name)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def seal(self, key):
        root = self.root/self.sources[key][0]
        files = {p.relative_to(root).as_posix(): v.sha(p) for p in sorted(root.rglob('*')) if p.is_file() and p.name != 'freeze.json'}
        write(root/'freeze.json', {'files': files})
        self.sources[key] = (self.sources[key][0], v.sha(root/'freeze.json'))

    def refresh_physical(self):
        write(self.run/'manifest.json', self.rm)
        self.complete['manifest_sha256'] = v.sha(self.run/'manifest.json')
        write(self.run/'completion-432.json', self.complete)
        write(self.path('costs', 'summary.json'), {'inputs': {'manifest_sha256': v.sha(self.run/'manifest.json'),
              'completion_sha256': v.sha(self.run/'completion-432.json'), 'preparation_freeze_sha256': self.sources['preparation'][1]}})
        self.seal('costs')

    def refresh_preparation(self):
        self.cm['jobs_sha256_canonical'] = v.digest(self.jobs)
        self.cm['inputs'] = {str(self.root/key/'freeze.json'): self.sources[key][1] for key in ('design', 'actions', 'split')}
        write(self.path('preparation', 'jobs.json'), self.jobs)
        write(self.path('preparation', 'manifest.json'), self.cm)
        self.seal('preparation')
        self.rm.update(preparation_pin=self.sources['preparation'][1], preparation_manifest_sha256=v.sha(self.path('preparation','manifest.json')))
        self.refresh_physical()

    def mutate_physical(self, change):
        name = 'responses/BGE-DEPTH100/Q-r0.json'
        row = v.read(self.run/name)
        change(row)
        write(self.run/name, row)
        self.complete['response_hashes'][name] = v.sha(self.run/name)
        self.refresh_physical()

    def test_positive_keeps_physical_identity_axes_and_diagnostic_delta(self):
        self.assertEqual(self.baseline['questions'], 1)
        self.assertEqual(self.baseline['reported_minus_preflight_tokens'], {'4': 3})
        self.assertTrue(self.baseline['synthetic_fixture'])
        self.assertEqual(self.baseline['new_physical_records'], 0)
        self.assertFalse(self.baseline['legal_judgments_read_or_reused'])
        self.assertEqual([e['generation_seed'] for e in self.baseline['entries']], [418, 419, 420])
        self.assertTrue(all(e['training_seed'] is None and e['reused_not_reexecuted'] for e in self.baseline['entries']))

    def test_resealed_prompt_change_is_not_accepted(self):
        selected = next(j for j in self.jobs if j['action_depth']==100)
        selected['prompt'] += '\nALTERED'
        selected['prompt_sha256'] = v.digest(selected['prompt'])
        self.refresh_preparation()
        with self.assertRaisesRegex(ValueError, 'Question/prompt/context'):
            v._verify(self.profile)

    def test_resealed_question_context_or_source_change_rejected_against_original(self):
        for name in ('question','text','source_sha256'):
            action=copy.deepcopy(self.action)
            if name=='question':action['query']['question'] += ' altered'
            elif name=='text':action['bundle']['passages'][0]['text'] += ' altered'
            else:action['bundle']['passages'][0]['version']['source_sha256']='c'*64
            write(self.path('actions','BGE-DEPTH100/Q.json'),action)
            self.seal('actions');self.refresh_preparation()
            with self.subTest(name=name),self.assertRaisesRegex(ValueError,'Original BGE question/context/source'):
                v._verify(self.profile)

    def test_byte_identical_source_clone_reference_is_rejected(self):
        clone=self.root/'clone.json'
        clone.write_bytes(self.path('actions','BGE-DEPTH100/Q.json').read_bytes())
        next(j for j in self.jobs if j['action_depth']==100)['bundle_path']=str(clone)
        self.refresh_preparation()
        with self.assertRaisesRegex(ValueError,'source reference'):
            v._verify(self.profile)

    def test_resealed_raw_model_and_seed_changes_are_rejected(self):
        self.mutate_physical(lambda row:row['raw_response'].update(model='another-model'))
        with self.assertRaisesRegex(ValueError,'raw model'):
            v._verify(self.profile)
        self.mutate_physical(lambda row:(row['raw_response'].update(model=v.MODEL),row.update(seed=419)))
        with self.assertRaisesRegex(ValueError,'job/seed/model'):
            v._verify(self.profile)

    def test_noncanonical_job_numbers_and_duplicate_factorial_rejected(self):
        self.jobs[0]['seed']=418.0
        self.refresh_preparation()
        with self.assertRaisesRegex(ValueError,'job identity'):
            v._verify(self.profile)
        self.jobs[0]['seed']=418
        self.jobs[1]=copy.deepcopy(self.jobs[0])
        self.refresh_preparation()
        with self.assertRaisesRegex(ValueError,'job identity'):
            v._verify(self.profile)

    def test_resealed_declared_model_options_and_wrapper_changes_rejected(self):
        self.cm['generator_digest']='d'*64
        self.refresh_preparation()
        with self.assertRaisesRegex(ValueError,'generator contract'):
            v._verify(self.profile)
        self.cm['generator_digest']=v.MODEL_DIGEST
        self.refresh_preparation()
        self.code('r_runtime','prepare_legal_rank_responses.py','OPTIONS='+repr({**v.OPTIONS,'temperature':.3}))
        self.seal('r_runtime')
        with self.assertRaisesRegex(ValueError,'R options'):
            v._verify(self.profile)
        self.code('r_runtime','prepare_legal_rank_responses.py','OPTIONS='+repr(v.OPTIONS))
        self.code('r_runtime','prepare_legal_e0_baseline_generation.py','def validate_envelope(row):\n    return None\n')
        self.seal('r_runtime')
        with self.assertRaisesRegex(ValueError,'prompt wrapper'):
            v._verify(self.profile)

    def test_failed_unknown_record_is_retained_without_repair(self):
        for raw in (None,{},['malformed service response'],'malformed service response'):
            self.mutate_physical(lambda row,raw=raw:row.update(status='failed',raw_response=raw,technical_complete=None,
                                                      complete_generation=None,wall_seconds=None))
            result=v._verify(self.profile)
            self.assertEqual(len(result['entries']),3)
            failed=next(e for e in result['entries'] if e['generation_repetition']==0)
            self.assertIsNone(failed['raw_model_match'])
            self.assertIsNone(failed['prompt_eval_count_delta'])
            self.assertIsNone(failed['historical_wall_seconds'])
            self.assertIsNone(failed['technical_complete'])

    def test_completion_missing_duplicate_and_wrong_pin_rejected(self):
        self.complete['saved_jobs']=11
        self.refresh_physical()
        with self.assertRaisesRegex(ValueError,'completion/run'):
            v._verify(self.profile)
        self.complete['saved_jobs']=12
        self.complete['response_hashes'].pop('responses/BGE-DEPTH0/Q-r0.json')
        self.refresh_physical()
        with self.assertRaisesRegex(ValueError,'completion factorial'):
            v._verify(self.profile)
        self.sources['costs']=(self.sources['costs'][0],'a'*64)
        with self.assertRaisesRegex(ValueError,'Pinned source freeze'):
            v._verify(self.profile)

    def test_missing_required_members_rejected_before_reading_contract(self):
        f=v.read(self.path('r_runtime','freeze.json'))
        del f['files']['code/scripts/run_legal_dev_experiment.py']
        write(self.path('r_runtime','freeze.json'),f)
        self.sources['r_runtime']=(self.sources['r_runtime'][0],v.sha(self.path('r_runtime','freeze.json')))
        with self.assertRaisesRegex(ValueError,'Mandatory source member'):
            v._verify(self.profile)

    def test_tokenizer_bytes_are_checked_without_loading_it(self):
        (self.root/'tokenizer/tokenizer.json').write_text('changed bytes')
        with self.assertRaisesRegex(ValueError,'Source bytes differ'):
            v._verify(self.profile)

    def test_hf_snapshot_links_bind_exact_blob_bytes_without_loading(self):
        token=self.root/'tokenizer/tokenizer.json'
        blob=self.root/'cache-blob'
        blob.write_bytes(token.read_bytes())
        token.unlink()
        token.symlink_to(blob)
        self.assertEqual(v._verify(self.profile)['historical_physical_records'],3)
        blob.write_text('changed cache blob')
        with self.assertRaisesRegex(ValueError,'Source bytes differ'):
            v._verify(self.profile)

    def test_strict_json_and_source_membership_paths(self):
        p=self.root/'duplicate.json'
        p.write_text('{"a":1,"a":2}')
        with self.assertRaisesRegex(ValueError,'Duplicate'):
            v.read(p)
        p.write_text('{"a":NaN}')
        with self.assertRaisesRegex(ValueError,'Nonfinite'):
            v.read(p)
        f=v.read(self.path('r_runtime','freeze.json'))
        f['files']['../duplicate.json']=v.sha(p)
        write(self.path('r_runtime','freeze.json'),f)
        self.sources['r_runtime']=(self.sources['r_runtime'][0],v.sha(self.path('r_runtime','freeze.json')))
        with self.assertRaisesRegex(ValueError,'Source member escape'):
            v._verify(self.profile)

    def test_source_change_without_reseal_and_input_recheck_rejected(self):
        inputs=v.Inputs(self.profile)
        self.path('split','split.json').write_text('{}')
        with self.assertRaisesRegex(ValueError,'changed during verification'):
            inputs.recheck()
        with self.assertRaisesRegex(ValueError,'Source bytes differ'):
            v._verify(self.profile)

    def test_publish_is_fresh_and_preserves_original_references(self):
        out=self.root/'published'
        with mock.patch.object(v,'verify',return_value=self.baseline):
            pin=v.publish(self.root,out)
            self.assertEqual(pin,v.sha(out/'freeze.json'))
            self.assertEqual(v.read(out/'receipt.json')['entries'],self.baseline['entries'])
            with self.assertRaisesRegex(ValueError,'Fresh'):
                v.publish(self.root,out)
        link=self.root/'dangling-output'
        link.symlink_to(self.root/'absent')
        with self.assertRaisesRegex(ValueError,'Fresh'):
            v.publish(self.root,link)


if __name__ == '__main__':
    unittest.main()
