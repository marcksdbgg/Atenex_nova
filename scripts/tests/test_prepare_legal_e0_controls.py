import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prepare_legal_e0_controls import oracle_passage_catalog, select_oracle


def fixture():
    source = {'document_id': 'd', 'source_sha256': 'source', 'extraction_sha256': 'raw',
              'start': 0, 'end': 38, 'physical_pdf_page_start': 1, 'physical_pdf_page_end': 1}
    text = 'No procede, salvo la excepción expresa.'
    evidence = [{**source, 'unit_id': 'u', 'quote': text}]
    passages = [{**source, 'id': 'anchor-u', 'text': text}]
    case = {'answerability': 'answerable', 'alternative_complete_evidence_sets': [['u']],
            'abstention_support_sets': [], 'additional_context_evidence_unit_ids': [],
            'acceptable_answer': 'SECRET REFERENCE PROSE', 'required_claims': ['SECRET CLAIM']}
    return case, evidence, passages


def test_oracle_preserves_negation_exception_and_does_not_render_reference_prose():
    case, evidence, passages = fixture()
    out = select_oracle(case, evidence, passages, len)
    assert out['passages'] == passages
    assert out['evidence_rendered'].endswith(evidence[0]['quote'])
    assert 'SECRET' not in out['evidence_rendered']


def test_oracle_never_truncates_a_support_set_to_fit():
    case, evidence, passages = fixture()
    with pytest.raises(ValueError, match='exceeds shared budget'):
        select_oracle(case, evidence, passages, len, budget=1)


@pytest.mark.parametrize('units', [[], [[]], [['missing']]])
def test_answerable_oracle_requires_real_complete_source_set(units):
    case, evidence, passages = fixture()
    case['alternative_complete_evidence_sets'] = units
    with pytest.raises(ValueError):
        select_oracle(case, evidence, passages, len)


def test_wrong_version_cannot_satisfy_reference_even_if_text_matches():
    case, evidence, passages = fixture()
    passages[0]['source_sha256'] = 'different-version'
    with pytest.raises(ValueError, match='no exact source passage'):
        select_oracle(case, evidence, passages, len)


def test_duplicate_passage_identity_is_rejected():
    case, evidence, passages = fixture()
    with pytest.raises(ValueError, match='Duplicate'):
        select_oracle(case, evidence, passages * 2, len)


def test_minimum_alternative_is_complete_and_stable_not_a_union_of_alternatives():
    case, evidence, passages = fixture()
    longer = {**evidence[0], 'unit_id': 'long', 'end': 80, 'quote': 'A' * 80}
    evidence.append(longer)
    passages.append({**longer, 'id': 'anchor-long', 'text': longer['quote']})
    case['alternative_complete_evidence_sets'] = [['long'], ['u']]
    selected = select_oracle(case, evidence, passages, len)
    assert selected['selected_reference_units'] == ['u']
    assert len(selected['passages']) == 1
    case['alternative_complete_evidence_sets'].reverse()
    assert select_oracle(case, evidence, passages, len) == selected


def test_missing_errata_is_not_invented_by_insufficient_oracle():
    case, evidence, passages = fixture()
    case.update(answerability='insufficient', additional_context_evidence_unit_ids=['u'])
    out = select_oracle(case, evidence, passages, len)
    assert out['policy'] == 'declared_context_only_no_documentary_absence_proof'
    assert out['selected_reference_units'] == ['u']
    assert len(out['passages']) == 1


def test_abstention_support_takes_precedence_over_extra_context():
    case, evidence, passages = fixture()
    case.update(answerability='insufficient', abstention_support_sets=[['u']],
                additional_context_evidence_unit_ids=['nonexistent-errata'])
    out = select_oracle(case, evidence, passages, len)
    assert out['policy'] == 'abstention_support_set'
    assert out['selected_reference_units'] == ['u']


def test_oracle_interval_has_new_identity_and_preserves_original_catalog():
    case, evidence, passages = fixture()
    for p in passages + evidence:
        p['version_id'] = p['source_sha256']
    evidence[0]['id'] = 'ref-u'
    original = dict(passages[0])
    evidence[0].update(start=3, quote=original['text'][3:])
    expanded, mapping = oracle_passage_catalog(passages, evidence)
    assert passages == [original]
    assert len(expanded) == 2
    added = expanded[1]
    assert added['id'].startswith('oracle-span-')
    assert added['start'] == 3 and added['text'] == original['text'][3:]
    assert mapping == {'ref-u': [added['id']]}
    out = select_oracle(case, evidence, expanded, len)
    assert out['passages'] == [added]
    assert oracle_passage_catalog(expanded, evidence)[0] == expanded


def test_identical_text_in_different_source_gets_distinct_oracle_identity():
    _, evidence, passages = fixture()
    for p in passages + evidence:
        p['version_id'] = p['source_sha256']
    evidence[0].update(id='ref-u', source_sha256='other', version_id='other')
    expanded, _ = oracle_passage_catalog(passages, evidence)
    assert len(expanded) == 2
    assert expanded[1]['source_sha256'] == 'other'
