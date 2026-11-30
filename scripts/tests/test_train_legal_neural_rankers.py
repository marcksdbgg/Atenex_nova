import copy
import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import adjudicate_legal_rank_training as consumer
import train_legal_neural_rankers as runtime
from train_legal_neural_rankers import (
    LAYA_OPTIONS,
    cosine_multiplier,
    pinned,
    validate_examples,
)


def examples():
    return [{'review_id': str(i), 'case_id': 'q', 'passage_id': str(i), 'role': 'train',
             'question': 'Q?', 'passage': 'P', 'candidate_digest': 'hash', 'relevance_label': i}
            for i in (0, 1)]


class SupervisionBoundary(unittest.TestCase):
    def test_canonical_noul_uses_descriptive_options(self):
        self.assertEqual(LAYA_OPTIONS, ['false: no, the statement does not hold',
                                        'true: yes, the statement holds'])

    def test_both_classes_clean(self):
        rows = examples()
        self.assertEqual(validate_examples(rows), rows)

    def test_rejects_all_unsafe_inputs(self):
        mutations = [lambda e: e[0].update(role='tune'),
                     lambda e: e[0].update(role='teacher'),
                     lambda e: e[0].update(relevance_label=None),
                     lambda e: e[0].update(relevance_label=False),
                     lambda e: e[0].update(relevance_label=0.),
                     lambda e: e[0].update(reference_answer='secret'),
                     lambda e: e[0].update(question='  '),
                     lambda e: e[0].update(review_id=e[1]['review_id']),
                     lambda e: e[0].update(relevance_label=1)]
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                data = copy.deepcopy(examples())
                mutation(data)
                with self.assertRaises(ValueError):
                    validate_examples(data)

    def test_freeze_integrity_and_traversal(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)/'root'
            root.mkdir()
            file = root/'data'
            file.write_text('original')
            digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
            freeze = root/'freeze.json'
            freeze.write_text(json.dumps({'files': {'data': digest(file)}}))
            pin = digest(freeze)
            self.assertEqual(pinned(root, pin)['files']['data'], digest(file))
            file.write_text('changed')
            with self.assertRaises(ValueError):
                pinned(root, pin)
            outer = Path(temp)/'secret'
            outer.write_text('outside')
            freeze.write_text(json.dumps({'files': {'../secret': digest(outer)}}))
            with self.assertRaises(ValueError):
                pinned(root, digest(freeze))

    def test_cosine_counts_actual_updates_only(self):
        self.assertEqual(cosine_multiplier(0, 4), 1.)
        self.assertAlmostEqual(cosine_multiplier(2, 4), .5)
        self.assertEqual(cosine_multiplier(4, 4), 0.)
        for x, y in [(True, 4), (1., 4), (1, 0), (5, 4), (-1, 4)]:
            with self.assertRaises(ValueError):
                cosine_multiplier(x, y)

    def test_resealed_missing_members_cannot_authorize_training(self):
        # Rebuild real adjudication, replacing only the source-candidate acquisition.
        packet = {'rows': [{'review_id': f'r{i}', 'question': 'Q?',
                           'candidate': {'id': f'p{i}', 'start': 0, 'end': 3, 'text': 'abc'}}
                          for i in range(3)]}
        keys = {r['review_id']: {'case_id': 'q', 'passage_id': r['candidate']['id'],
                                'role': 'train'} for r in packet['rows']}

        def seal(root, omitted=()):
            runtime.write(root/'freeze.json', {'files': {
                p.relative_to(root).as_posix(): runtime.sha256(p)
                for p in root.rglob('*') if p.is_file() and p.name != 'freeze.json'
                and p.relative_to(root).as_posix() not in omitted}})
            return runtime.sha256(root/'freeze.json')

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            c = root/'experiments/pilot240-rank-supervision-consumer-v3'
            (c/'code/scripts').mkdir(parents=True)
            filenames = ('adjudicate_legal_rank_training.py',
                         'prepare_legal_rank_training_candidates.py')
            for name in filenames:
                shutil.copyfile(Path(consumer.__file__).with_name(name), c/'code/scripts'/name)
            consumer_pin = seal(c)
            bodies, review_pins = {}, {}
            for letter in ('a', 'b'):
                body = {'schema_version': 1, 'reviewer': 'reviewer-'+letter,
                        'review_type': 'automated_independent',
                        'packet_digest': consumer.digest(packet), 'annotations': []}
                for i, source in enumerate(packet['rows']):
                    body['annotations'].append({
                        'review_id': source['review_id'],
                        'candidate_digest': consumer.digest(source['candidate']),
                        'candidate_read_complete': True, 'relevance_label': i if i < 2 else None,
                        'rationale': 'Synthetic judgement.',
                        'evidence': [{'start': 0, 'end': 3, 'quote': 'abc'}] if i == 1 else [],
                        'unresolved_reason': 'Synthetic unknown' if i == 2 else None})
                review_root = root/f'review/pilot240-rank-relevance-v1/reviewer-{letter}'
                review_root.mkdir(parents=True)
                runtime.write(review_root/'annotations.json', body)
                review_pins[letter] = seal(review_root)
                bodies[letter] = body
            decisions = {'schema_version': 1, 'packet_digest': consumer.digest(packet),
                         'review_digests': {k: consumer.digest(v) for k, v in bodies.items()},
                         'rows': {r['review_id']: {'select': 'a', 'rationale': 'Synthetic decision.'}
                                  for r in packet['rows']}}
            value = consumer.combine(packet, keys, bodies['a'], bodies['b'], decisions)
            sup = root/'supervision'
            sup.mkdir()
            for name in filenames:
                shutil.copyfile(c/'code/scripts'/name, sup/name)
            runtime.write(sup/'decisions.json', decisions)
            value['inputs'] = {'candidate_freeze': runtime.CANDIDATE_PIN,
                               'review_freezes': review_pins,
                               'decision_sha256': runtime.sha256(sup/'decisions.json'),
                               'code_sha256': runtime.sha256(sup/filenames[0]),
                               'dependency_sha256': runtime.sha256(sup/filenames[1])}
            runtime.write(sup/'supervision.json', value)
            with patch.object(runtime, 'CONSUMER_PIN', consumer_pin), patch.object(
                    consumer, 'load_candidates', return_value=(packet, keys)):
                loaded, _ = runtime.load_supervision(sup, seal(sup), root)
                self.assertEqual([x['relevance_label'] for x in loaded], [0, 1])
                members = ('supervision.json', 'decisions.json', *filenames)
                for omitted in [(x,) for x in members] + [members]:
                    with self.subTest(omitted=omitted), self.assertRaisesRegex(
                            ValueError, 'Required frozen members missing'):
                        runtime.load_supervision(sup, seal(sup, omitted), root)
                for letter in ('a', 'b'):
                    review_root = root/f'review/pilot240-rank-relevance-v1/reviewer-{letter}'
                    value['inputs']['review_freezes'][letter] = seal(
                        review_root, ('annotations.json',))
                    runtime.write(sup/'supervision.json', value)
                    with self.subTest(review=letter), self.assertRaisesRegex(
                            ValueError, 'Required frozen members missing'):
                        runtime.load_supervision(sup, seal(sup), root)
                    value['inputs']['review_freezes'][letter] = seal(review_root)
                runtime.write(sup/'supervision.json', value)
                self.assertEqual(len(runtime.load_supervision(sup, seal(sup), root)[0]), 2)


if __name__ == '__main__':
    unittest.main()
