import copy

import pytest
from adjudicate_legal_rank_training import combine, digest, validate_review


def fixture():
    c = {'id': 'p1', 'text': 'Rule with exception.', 'start': 100, 'end': 120}
    packet = {'rows': [{'review_id': rid, 'question': 'May X?', 'candidate': c,
                        'reference_answer': 'Not a model feature', 'relevance_label': None}
                       for rid in ('r1', 'r2')]}
    keys = {rid: {'case_id': 'train1', 'passage_id': 'p1', 'role': 'train',
                  'selection_stratum': kind}
            for rid, kind in [('r1', 'contains_reference_span'), ('r2', 'no_reference_overlap')]}
    def review(letter):
        return {'schema_version': 1, 'reviewer': 'reviewer-'+letter,
                'review_type': 'automated_independent', 'packet_digest': digest(packet),
                'annotations': [{'review_id': rid, 'candidate_digest': digest(c),
                                 'candidate_read_complete': True,
                                 'relevance_label': 1, 'rationale': 'The exception is material.',
                                 'evidence': [{'start': 110, 'end': 119, 'quote': 'exception'}],
                                 'unresolved_reason': None} for rid in ('r1', 'r2')]}
    a, b = review('a'), review('b')
    d = {'schema_version': 1, 'packet_digest': digest(packet),
         'review_digests': {'a': digest(a), 'b': digest(b)},
         'rows': {rid: {'select': 'a', 'rationale': 'Evidence reviewed.'} for rid in keys}}
    return packet, keys, a, b, d


def rebind(args):
    args[4]['review_digests'] = {'a': digest(args[2]), 'b': digest(args[3])}


def test_selection_stratum_is_not_label_and_model_inputs_are_clean():
    result = combine(*fixture())
    assert result['label_counts'] == {'0': 0, '1': 2}
    assert len(result['examples']) == 2
    assert result['same_supervision_consumers'] == ['LAYA-FT', 'SPECIALIST-FT']
    assert all(set(x) == {'review_id', 'case_id', 'passage_id', 'role', 'question',
                          'passage', 'candidate_digest', 'relevance_label'} for x in result['examples'])
    assert result['supervision_digest'] == digest(result['examples'])


def test_disagreement_requires_decision_and_unknown_is_excluded_not_negative():
    args = fixture()
    args[3]['annotations'][0].update(relevance_label=0, evidence=[], rationale='Unrelated.', unresolved_reason=None)
    rebind(args)
    args[4]['rows']['r1']['override'] = {'relevance_label': None, 'unresolved_reason': 'Meaning unresolved.',
                                         'rationale': 'Ambiguous condition.', 'evidence': []}
    result = combine(*args)
    assert result['label_agreement_before_adjudication'] == {'agree': 1, 'n': 2}
    assert result['label_disagreements'] == [{'review_id': 'r1', 'a': 1, 'b': 0}]
    assert len(result['examples']) == 1 and len(result['excluded_unresolved']) == 1
    assert result['label_counts'] == {'0': 0, '1': 1}
    assert result['adjudicated'][0]['reviewer_labels'] == {'a': 1, 'b': 0}
    assert args[2]['annotations'][0]['relevance_label'] == 1
    del args[4]['rows']['r1']
    with pytest.raises(ValueError, match='every pair'):
        combine(*args)


@pytest.mark.parametrize('value', [True, False, 1.0, 0.0, '1', -1, 2])
def test_reject_bool_float_or_other_labels(value):
    args = fixture()
    args[2]['annotations'][0]['relevance_label'] = value
    rebind(args)
    with pytest.raises(ValueError, match='integer'):
        combine(*args)


@pytest.mark.parametrize('mutation', ['duplicate', 'missing', 'unknown_id', 'packet', 'candidate',
                                     'reader', 'identity', 'rationale', 'label_missing', 'no_evidence',
                                     'shift', 'outside', 'alter_quote', 'bool_offset', 'unknown_reason',
                                     'stale_unknown', 'wrong_source'])
def test_reject_invalid_annotations(mutation):
    args = fixture()
    a = args[2]
    row = a['annotations'][0]
    if mutation == 'duplicate':
        a['annotations'].append(copy.deepcopy(row))
    elif mutation == 'missing':
        a['annotations'].pop()
    elif mutation == 'unknown_id':
        row['review_id'] = 'not-in-packet'
    elif mutation == 'packet':
        a['packet_digest'] = 'bad'
    elif mutation == 'candidate':
        row['candidate_digest'] = 'bad'
    elif mutation == 'reader':
        row['candidate_read_complete'] = False
    elif mutation == 'identity':
        a['reviewer'] = 'reviewer-b'
    elif mutation == 'rationale':
        row['rationale'] = ' '
    elif mutation == 'label_missing':
        del row['relevance_label']
    elif mutation == 'no_evidence':
        row['evidence'] = []
    elif mutation == 'shift':
        row['evidence'][0]['start'] += 1
    elif mutation == 'outside':
        row['evidence'][0]['start'] = 99
    elif mutation == 'alter_quote':
        row['evidence'][0]['quote'] = 'Exception'
    elif mutation == 'bool_offset':
        row['evidence'][0]['start'] = True
    elif mutation == 'unknown_reason':
        row['relevance_label'] = None
    elif mutation == 'stale_unknown':
        row['unresolved_reason'] = 'uncertain'
    elif mutation == 'wrong_source':
        row['evidence'][0]['document_id'] = 'other'
    rebind(args)
    with pytest.raises(ValueError):
        combine(*args)


@pytest.mark.parametrize('mutation', ['decision_digest', 'packet_digest', 'other_role', 'missing_key',
                                     'unknown_decision', 'decision_rationale', 'selection',
                                     'identity_override', 'bad_override_label', 'bad_override_quote'])
def test_adjudication_cannot_hide_changes_or_nontrain(mutation):
    args = fixture()
    _p, k, _a, _b, d = args
    if mutation == 'decision_digest':
        d['review_digests']['a'] = 'bad'
    elif mutation == 'packet_digest':
        d['packet_digest'] = 'bad'
    elif mutation == 'other_role':
        k['r1']['role'] = 'tuning_validation'
    elif mutation == 'missing_key':
        del k['r1']
    elif mutation == 'unknown_decision':
        d['rows']['other'] = copy.deepcopy(d['rows']['r1'])
    elif mutation == 'decision_rationale':
        d['rows']['r1']['rationale'] = ''
    elif mutation == 'selection':
        d['rows']['r1']['select'] = 'majority'
    elif mutation == 'identity_override':
        d['rows']['r1']['override'] = {'candidate_digest': 'bad'}
    elif mutation == 'bad_override_label':
        d['rows']['r1']['override'] = {'relevance_label': False}
    elif mutation == 'bad_override_quote':
        d['rows']['r1']['override'] = {'evidence': [{'start': 110, 'end': 119, 'quote': 'Exception'}]}
    with pytest.raises(ValueError):
        combine(*args)


def test_negative_needs_rationale_but_no_fabricated_positive_evidence():
    packet, _, a, _, _ = fixture()
    a['annotations'][0].update(relevance_label=0, rationale='The passage governs an unrelated actor.', evidence=[])
    assert validate_review(packet, a, 'reviewer-a')['r1']['relevance_label'] == 0


def test_execution_validates_all_pins_and_preserves_export(tmp_path, monkeypatch):
    import argparse
    import json

    import adjudicate_legal_rank_training as module
    packet, keys, a, b, decisions = fixture()
    for row in packet['rows']:
        row['relevance_label'] = None
    def write(path, body):
        path.write_text(json.dumps(body))
    def freeze(path):
        write(path/'freeze.json', {'files': {p.name: module.sha256(p)
                                             for p in path.iterdir() if p.is_file()}})
        return module.sha256(path/'freeze.json')
    candidates = tmp_path/'candidates'
    candidates.mkdir()
    write(candidates/'packet.json', packet)
    write(candidates/'coordinator-key.json', keys)
    input_path = tmp_path/'reference.json'
    write(input_path, {'identity': 'fixture'})
    write(candidates/'manifest.json', {'inputs': {str(input_path): module.sha256(input_path)},
                                      'labels_adjudicated': False, 'training_executed': False,
                                      'tuning_or_teacher_examples_selected_or_labelled': False,
                                      'held_out_test': False})
    monkeypatch.setattr(module, 'CANDIDATE_PIN', freeze(candidates))
    paths = {}
    for letter, body in [('a', a), ('b', b)]:
        path = tmp_path/letter
        path.mkdir()
        write(path/'annotations.json', body)
        paths[letter] = (path, freeze(path))
    decision_path = tmp_path/'decisions.json'
    write(decision_path, decisions)
    args = argparse.Namespace(candidates=candidates, reviewer_a=paths['a'][0],
                              reviewer_a_pin=paths['a'][1], reviewer_b=paths['b'][0],
                              reviewer_b_pin=paths['b'][1], decisions=decision_path,
                              output=tmp_path/'export')
    module.execute(args)
    result = json.loads((args.output/'supervision.json').read_text())
    assert result['label_counts'] == {'0': 0, '1': 2}
    assert module.frozen(args.output, module.sha256(args.output/'freeze.json'))
    import subprocess
    import sys
    # Launch from the exported closure only: the repository is not on sys.path.
    probe = subprocess.run([sys.executable, '-I', '-B', '-c',
                            ('import sys,runpy;sys.path.insert(0,sys.argv.pop(1));'
                             'runpy.run_module("adjudicate_legal_rank_training",run_name="__main__")'),
                            str(args.output), '--help'], cwd=tmp_path, capture_output=True, text=True, check=False)
    assert probe.returncode == 0, probe.stderr
    assert '--candidates' in probe.stdout
    assert module.sha256(args.output/'prepare_legal_rank_training_candidates.py') == result['inputs']['dependency_sha256']
    original = (args.output/'supervision.json').read_bytes()
    with pytest.raises(FileExistsError):
        module.execute(args)
    assert (args.output/'supervision.json').read_bytes() == original
    args.output = tmp_path/'second'
    input_path.write_text('changed')
    with pytest.raises(ValueError, match='input changed'):
        module.execute(args)
    assert not args.output.exists()
