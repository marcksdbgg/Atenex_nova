import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import prepare_legal_controller_responses as preparation
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256


class Tokenizer:
    def encode(self, value, **kwargs):
        return value.split()

    def apply_chat_template(self, messages, **kwargs):
        return [1] * 80


@pytest.fixture
def source(tmp_path):
    assignments = {f'train-{i}': 'train' for i in range(168)}
    assignments.update({f'teacher-{i}': 'teacher_validation' for i in range(36)})
    assignments.update({f'tune-{i:02}': 'tuning_validation' for i in range(36)})
    files = {}
    for qid, role in assignments.items():
        if role != 'tuning_validation':
            continue
        for depth in preparation.DEPTHS:
            arm = f'BGE-DEPTH{depth}'
            bundle = {'query_id': qid, 'passages': [], 'used_tokens': 0,
                      'token_budget': 3000, 'snapshot_id': 'snapshot', 'generation_id': 'generation'}
            row = {'query': {'id': qid, 'question': '¿Qué falta?'}, 'arm': arm,
                   'action_depth': depth, 'bundle': bundle, 'bundle_hash': digest(bundle),
                   'evidence_rendered': ''}
            relative = f'{arm}/{qid}.json'
            atomic_json(tmp_path / relative, row)
            files[relative] = sha256(tmp_path / relative)
    return {'assignments': assignments}, tmp_path, files


def assemble(source):
    split, root, files = source
    return preparation.assemble({'expected_physical_jobs': 432}, split, root, files, Tokenizer(), Tokenizer())


def mutate(source, change, repin=True):
    _, root, files = source
    relative = 'BGE-DEPTH0/tune-00.json'
    path = root / relative
    row = json.loads(path.read_text())
    change(row)
    atomic_json(path, row)
    if repin:
        files[relative] = sha256(path)


def test_teacher_and_train_never_enter_jobs(source):
    jobs, identity = assemble(source)
    assert len(jobs) == len({(j['case_id'], j['action_depth'], j['seed']) for j in jobs}) == 432
    assert {j['case_id'] for j in jobs} == {f'tune-{i:02}' for i in range(36)}
    assert identity == ('snapshot', 'generation')
    assert [j['action_depth'] for j in jobs[:8]] == [0, 20, 50, 100, 20, 50, 100, 0]


def test_role_contamination_rejected_before_reading_bundles(source):
    source[0]['assignments']['teacher-0'] = 'tuning_validation'
    with pytest.raises(ValueError, match='role allocation'):
        assemble(source)


@pytest.mark.parametrize('value', [False, 0.0, '0', 20])
def test_forged_depth_rejected(source, value):
    mutate(source, lambda row: row.update(action_depth=value))
    with pytest.raises(ValueError, match='Action depth'):
        assemble(source)


def test_changed_question_rejected_even_with_new_bundle_file_hash(source):
    mutate(source, lambda row: row['query'].update(question='Otra pregunta'))
    with pytest.raises(ValueError, match='Question changed'):
        assemble(source)


def test_rendered_text_must_come_from_passages(source):
    mutate(source, lambda row: row.update(evidence_rendered='Respuesta añadida'))
    with pytest.raises(ValueError, match='rendered evidence'):
        assemble(source)


def test_unfrozen_bundle_change_rejected(source):
    mutate(source, lambda row: row.update(action_depth=20), repin=False)
    with pytest.raises(ValueError, match='frozen membership'):
        assemble(source)


def test_mixed_generation_rejected(source):
    def change(row):
        row['bundle']['generation_id'] = 'different'
        row['bundle_hash'] = digest(row['bundle'])
    mutate(source, change)
    with pytest.raises(ValueError, match='Mixed action'):
        assemble(source)
