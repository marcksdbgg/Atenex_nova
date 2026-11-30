import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from legal_experiment_core import digest
from prepare_legal_e0_hybrid_bge import convert_pool, validate_dataset, validate_rank


class HybridBgeContracts(unittest.TestCase):
    def setUp(self):
        self.source = {'case_id': 'Q1', 'config_id': 'E0-HYBRID', 'run_hash': 'source',
                       'ranking': [{'passage_id': p, 'score': s, 'bm25': 3.0, 'dense': .4}
                                   for p, s in [('p-a', .04), ('p-b', .02)]]}
        self.pool = convert_pool(self.source, 'Q1', 'source', ['p-a', 'p-b'])
        self.row = {'case_id': 'Q1', 'config_id': 'BGE', 'run_hash': 'rank', 'status': 'ok',
                    'candidate_pool_hash': self.pool['candidate_pool_hash'],
                    'ranking': [{'passage_id': 'p-b', 'score': 3.0}, {'passage_id': 'p-a', 'score': 2.0}],
                    'truncated_candidates': 0, 'input_lengths': [12, 18]}

    def test_conversion_preserves_membership_scores_order(self):
        self.assertEqual([x['passage_id'] for x in self.pool['candidates']], ['p-a', 'p-b'])
        self.assertEqual([x['rrf'] for x in self.pool['candidates']], [.04, .02])
        self.assertEqual(self.pool['candidate_pool_hash'], digest(self.pool['candidates']))
        validate_rank(self.row, self.pool, 'Q1', 'rank')

    def test_source_identity_membership_and_score_mutations_rejected(self):
        mutations = [lambda r: r.update(case_id='Q2'), lambda r: r.update(config_id='E0-BM25'),
                     lambda r: r.update(run_hash='wrong'), lambda r: r['ranking'].pop(),
                     lambda r: r['ranking'][1].update(passage_id='p-a'),
                     lambda r: r['ranking'][1].update(passage_id='p-c'),
                     lambda r: r['ranking'][0].update(score=float('nan')),
                     lambda r: r['ranking'][0].update(dense=True),
                     lambda r: r['ranking'].reverse()]
        for mutate in mutations:
            with self.subTest(mutate=mutate):
                row = copy.deepcopy(self.source)
                mutate(row)
                with self.assertRaises(ValueError):
                    convert_pool(row, 'Q1', 'source', ['p-a', 'p-b'])

    def test_rrf_ties_preserve_original_corpus_order_not_identifier_order(self):
        row = copy.deepcopy(self.source)
        row['ranking'][0]['score'] = row['ranking'][1]['score']
        row['ranking'].reverse()
        pool = convert_pool(row, 'Q1', 'source', ['p-b', 'p-a'])
        self.assertEqual([x['passage_id'] for x in pool['candidates']], ['p-b', 'p-a'])
        row['ranking'].reverse()
        with self.assertRaises(ValueError):
            convert_pool(row, 'Q1', 'source', ['p-b', 'p-a'])
        with self.assertRaises(ValueError):
            convert_pool(row, 'Q1', 'source', {'p-b', 'p-a'})

    def test_outputs_cannot_drop_replace_truncate_or_reuse_other_pool(self):
        mutations = [lambda r: r['ranking'].pop(),
                     lambda r: r['ranking'][0].update(passage_id='p-c'),
                     lambda r: r['ranking'][0].update(passage_id='p-a'),
                     lambda r: r.update(candidate_pool_hash='stale'),
                     lambda r: r.update(run_hash='other'), lambda r: r.update(case_id='Q2'),
                     lambda r: r.update(config_id='QWEN'), lambda r: r.update(status='failed'),
                     lambda r: r.update(truncated_candidates=1),
                     lambda r: r.update(input_lengths=[1025, 2]),
                     lambda r: r.update(input_lengths=[True, 2]),
                     lambda r: r['ranking'][0].update(score=float('inf')),
                     lambda r: r['ranking'].reverse()]
        for mutate in mutations:
            with self.subTest(mutate=mutate):
                row = copy.deepcopy(self.row)
                mutate(row)
                with self.assertRaises(ValueError):
                    validate_rank(row, self.pool, 'Q1', 'rank')

    def test_ties_use_original_rrf_position(self):
        self.row['ranking'][1]['score'] = 3.0
        with self.assertRaises(ValueError):
            validate_rank(self.row, self.pool, 'Q1', 'rank')
        self.row['ranking'].reverse()
        validate_rank(self.row, self.pool, 'Q1', 'rank')

    def test_pool_hash_recomputed(self):
        self.pool['candidates'][0]['rrf'] = .001
        with self.assertRaises(ValueError):
            validate_rank(self.row, self.pool, 'Q1', 'rank')

    def test_question_only_and_passage_identity(self):
        p = {'document_id': 'D', 'source_sha256': 's', 'extraction_sha256': 'e', 'version_id': 's',
             'start': 0, 'end': 1, 'text': 'x', 'page_start': 1, 'page_end': 1}
        p['id'] = 'p-' + digest(p)[:20]
        d = {'schema_version': 1, 'snapshot_id': 'S', 'generation_id': 'G',
             'cases': [{'id': 'Q1', 'question': 'Question?'}], 'passages': [p], 'query_inputs': {}}
        d['dataset_version'] = 'e0-candidates-' + digest(d)
        validate_dataset(d)
        for mutate in [lambda x: x['cases'][0].update(answer='gold'),
                       lambda x: x['cases'][0].update(id='../Q'),
                       lambda x: x['passages'][0].update(text='changed')]:
            changed = copy.deepcopy(d)
            mutate(changed)
            changed['dataset_version'] = 'e0-candidates-' + digest({
                k: v for k, v in changed.items() if k != 'dataset_version'})
            with self.assertRaises(ValueError):
                validate_dataset(changed)


if __name__ == '__main__':
    unittest.main()
