import copy
import hashlib
import json

import pytest
from prepare_legal_rank_training_candidates import frozen, related, select


def fixture():
    identity = {'document_id': 'doc', 'source_sha256': 's', 'extraction_sha256': 'e', 'version_id': 'v'}
    span = dict(identity, start=4, end=9, quote='rule!')
    passages = [dict(identity, id='partial', start=0, end=7, text='....rul'),
                dict(identity, id='positive', start=3, end=10, text='.rule!.'),
                dict(identity, id='unjudged', start=20, end=30, text='other rule')]
    cases = [{'id': cid, 'question': 'question '+cid, 'split': 'development',
                  'answerability': 'answerable', 'acceptable_answer': 'reference',
                  'required_claims': [], 'forbidden_claims': [], 'declared_evidence_unit_ids': ['unit']}
             for cid in ['train', 'tune', 'teacher']]
    dataset = {'held_out_test': False, 'dataset_role': 'development', 'cases': cases,
                   'evidence_units': [{'id': 'unit', 'spans': [span]}]}
    projected = {'passages': passages, 'cases': [{'id': c['id'], 'question': c['question']} for c in cases]}
    split = {'assignments': {'train': 'train', 'tune': 'tuning_validation', 'teacher': 'teacher_validation'}}
    rankings = {'train': {'case_id': 'train', 'config_id': 'E0-HYBRID',
                               'ranking': [{'passage_id': p['id']} for p in passages]}}
    return dataset, projected, split, rankings


def test_strata_never_become_labels_and_other_roles_are_absent():
    packet, key, excluded = select(*fixture())
    assert not excluded and len(packet['rows']) == 2
    assert {r['candidate']['id'] for r in packet['rows']} == {'positive', 'unjudged'}
    assert all(r['relevance_label'] is None for r in packet['rows'])
    assert {r['question'] for r in packet['rows']} == {'question train'}
    assert {r['role'] for r in key.values()} == {'train'}
    assert all('selection_stratum' not in r for r in packet['rows'])
    assert select(*fixture()) == (packet, key, excluded)


def test_partial_overlap_is_not_negative_and_complete_span_is_required():
    d, p, s, r = fixture()
    span = d['evidence_units'][0]['spans'][0]
    assert related(p['passages'][0], span)
    assert not related(p['passages'][0], span, complete=True)
    r['train']['ranking'] = [{'passage_id': 'partial'}, {'passage_id': 'unjudged'}]
    packet, key, excluded = select(d, p, s, r)
    assert not packet['rows'] and not key
    assert excluded == [{'case_id': 'train', 'reason': 'No complete pair inside fixed pool',
                             'containing_found': False, 'nonoverlap_found': True}]


def test_no_nonoverlap_excludes_entire_pair():
    d, p, s, r = fixture()
    r['train']['ranking'] = [{'passage_id': 'positive'}]
    packet, key, excluded = select(d, p, s, r)
    assert not packet['rows'] and not key and not excluded[0]['nonoverlap_found']


@pytest.mark.parametrize('mutation', ['heldout', 'role', 'query', 'duplicate_case',
                                     'duplicate_passage', 'duplicate_rank', 'unknown_rank',
                                     'teacher_ranking', 'missing_ranking', 'wrong_config',
                                     'wrong_case', 'bool_offset', 'short_text', 'short_quote'])
def test_reject_identity_role_and_text_mutations(mutation):
    d, p, s, r = fixture()
    if mutation == 'heldout':
        d['held_out_test'] = True
    elif mutation == 'role':
        s['assignments']['train'] = 'teacher_validation'
    elif mutation == 'query':
        p['cases'][0]['question'] = 'changed'
    elif mutation == 'duplicate_case':
        d['cases'].append(copy.deepcopy(d['cases'][0]))
    elif mutation == 'duplicate_passage':
        p['passages'].append(copy.deepcopy(p['passages'][0]))
    elif mutation == 'duplicate_rank':
        r['train']['ranking'].append({'passage_id': 'positive'})
    elif mutation == 'unknown_rank':
        r['train']['ranking'][0]['passage_id'] = 'absent'
    elif mutation == 'teacher_ranking':
        r['teacher'] = copy.deepcopy(r['train'])
    elif mutation == 'missing_ranking':
        r.clear()
    elif mutation == 'wrong_config':
        r['train']['config_id'] = 'BGE'
    elif mutation == 'wrong_case':
        r['train']['case_id'] = 'teacher'
    elif mutation == 'bool_offset':
        p['passages'][0]['start'] = False
    elif mutation == 'short_text':
        p['passages'][0]['text'] = 'short'
    elif mutation == 'short_quote':
        d['evidence_units'][0]['spans'][0]['quote'] = 'bad'
    with pytest.raises(ValueError):
        select(d, p, s, r)


def test_different_version_does_not_establish_reference_containment():
    d, p, s, r = fixture()
    p['passages'][1]['version_id'] = 'other'
    packet, _, excluded = select(d, p, s, r)
    assert not packet['rows'] and not excluded[0]['containing_found']


def test_equal_length_text_change_with_same_identity_is_rejected():
    d, p, s, r = fixture()
    p['passages'][1]['text'] = '.false.'
    with pytest.raises(ValueError, match='contradictory'):
        select(d, p, s, r)


@pytest.mark.parametrize('intersection', ['left', 'right', 'contained'])
def test_partial_intersection_text_must_match_even_when_complete_pair_exists(intersection):
    d, p, s, r = fixture()
    if intersection == 'left':
        p['passages'][0]['text'] = '....Xul'
    elif intersection == 'right':
        p['passages'][0].update(start=7, end=12, text='X!...')
    else:
        p['passages'][0].update(start=5, end=7, text='Xl')
    with pytest.raises(ValueError, match='contradictory'):
        select(d, p, s, r)


def test_legacy_span_uses_original_bytes_as_projection_edition_identity():
    d, p, s, r = fixture()
    span = d['evidence_units'][0]['spans'][0]
    del span['version_id']
    for passage in p['passages']:
        passage['version_id'] = passage['source_sha256']
    packet, _, excluded = select(d, p, s, r)
    assert len(packet['rows']) == 2 and not excluded


@pytest.mark.parametrize('source', ['alternatives', 'claims', 'additional'])
def test_reference_union_does_not_require_redundant_declared_ids(source):
    d, p, s, r = fixture()
    case = d['cases'][0]
    case['declared_evidence_unit_ids'] = []
    if source == 'alternatives':
        case['alternative_complete_evidence_sets'] = [['unit']]
    elif source == 'claims':
        case['required_claims'] = [{'text': 'required', 'evidence_unit_ids': ['unit']}]
    else:
        case['additional_context_evidence_unit_ids'] = ['unit']
    packet, _, excluded = select(d, p, s, r)
    assert len(packet['rows']) == 2 and not excluded


def test_freeze_pin_members_and_escape(tmp_path):
    source = tmp_path/'file'
    source.write_text('original')
    digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    f = tmp_path/'freeze.json'
    f.write_text(json.dumps({'files': {'file': digest(source)}}))
    pin = digest(f)
    assert frozen(tmp_path, pin)['file'] == digest(source)
    source.write_text('changed')
    with pytest.raises(ValueError, match='member'):
        frozen(tmp_path, pin)
    with pytest.raises(ValueError, match='Freeze'):
        frozen(tmp_path, 'wrong')
    f.write_text(json.dumps({'files': {'../escape': 'none'}}))
    with pytest.raises(ValueError, match='escapes'):
        frozen(tmp_path, digest(f))
