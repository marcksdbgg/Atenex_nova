import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prepare_legal_pilot_review_sources import assemble, validate_span


@pytest.fixture
def fixture():
    span = {'document_id': 'doc', 'source_sha256': 'source', 'extraction_sha256': 'extract',
            'start': 0, 'end': 3, 'quote': 'abc', 'physical_pdf_page_start': 1, 'physical_pdf_page_end': 1}
    case = {'id': 'q', 'question': 'Question', 'required_claims': [{'evidence_unit_ids': ['unit']}],
            'alternative_complete_evidence_sets': [['unit']], 'abstention_support_sets': [],
            'additional_context_evidence_unit_ids': [], 'declared_evidence_unit_ids': ['unit']}
    reference = {'dataset_role': 'development', 'held_out_test': False, 'cases': [case],
                 'sources': [{'source_sha256': 'source', 'extraction_sha256': 'extract'}],
                 'evidence_units': [{'id': 'unit', 'spans': [span]}]}
    passage = {**span, 'id': 'p', 'version_id': 'source', 'text': span['quote']}
    del passage['quote']
    passage['page_start'] = passage.pop('physical_pdf_page_start')
    passage['page_end'] = passage.pop('physical_pdf_page_end')
    return reference, {'cases': [{'id': 'q', 'question': 'Question'}], 'passages': [passage]}, {'source': 'abc\fxyz'}


def test_reference_and_passages_match_exact_original_coordinates(fixture):
    passages, evidence, documents = assemble(*fixture)
    assert documents == {'source': 'doc'}
    assert passages[0]['text'] == evidence[0]['quote'] == 'abc'
    assert evidence[0]['id'] == 'unit::span-0'


@pytest.mark.parametrize('key,value', [('start', False), ('end', 3.0), ('physical_pdf_page_start', True),
                                       ('physical_pdf_page_end', 2), ('quote', 'abx'),
                                       ('extraction_sha256', 'different')])
def test_corrupt_reference_coordinates_or_text_are_rejected(fixture, key, value):
    reference, _, raw = fixture
    span = copy.deepcopy(reference['evidence_units'][0]['spans'][0])
    span[key] = value
    with pytest.raises(ValueError, match='differ from original'):
        validate_span(span, raw['source'], 'extract', 'quote')


def test_different_question_is_not_silently_joined_by_id(fixture):
    fixture[1]['cases'][0]['question'] = 'Different question'
    with pytest.raises(ValueError, match='question universe'):
        assemble(*fixture)


def test_duplicate_source_question_is_rejected(fixture):
    fixture[1]['cases'].append(copy.deepcopy(fixture[1]['cases'][0]))
    with pytest.raises(ValueError, match='question universe'):
        assemble(*fixture)


def test_duplicate_passage_or_wrong_version_is_rejected(fixture):
    ref, data, raw = fixture
    data['passages'].append(copy.deepcopy(data['passages'][0]))
    with pytest.raises(ValueError, match='unique identity'):
        assemble(ref, data, raw)
    data['passages'].pop()
    data['passages'][0]['version_id'] = 'other'
    with pytest.raises(ValueError, match='version'):
        assemble(ref, data, raw)


def test_unresolved_required_reference_is_rejected(fixture):
    fixture[0]['cases'][0]['required_claims'][0]['evidence_unit_ids'] = ['absent']
    with pytest.raises(ValueError, match='absent reference'):
        assemble(*fixture)


@pytest.mark.parametrize('value', [True, 1.0, 2])
def test_original_passage_page_coordinates_are_checked(fixture, value):
    fixture[1]['passages'][0]['page_start'] = value
    with pytest.raises(ValueError, match='differ from original'):
        assemble(*fixture)
