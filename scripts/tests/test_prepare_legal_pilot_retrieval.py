import copy
import hashlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from prepare_legal_pilot_retrieval import CODE, project, source_windows


def fixture():
    raw = ('a' * 1450 + '\f' + 'b' * 800).encode()
    sources = [{'source_sha256': 's', 'extraction_sha256': hashlib.sha256(raw).hexdigest()}]
    windows = source_windows(sources, {'s': {'doc'}}, lambda _: raw)
    data = {'dataset_role': 'development', 'held_out_test': False, 'sources': sources,
        'cases': [{'id': 'q', 'question': 'Question?', 'split': 'development',
                   'answerability': 'answerable', 'acceptable_answer': 'SECRET GOLD', 'required_claims': ['SECRET']}]}
    return data, windows, raw


def test_whole_source_windows_keep_offsets_pages_and_tail():
    _, windows, raw = fixture()
    assert [(p['start'], p['end']) for p in windows] == [(0, 1200), (1000, 2200), (2000, 2251)]
    assert [(p['page_start'], p['page_end']) for p in windows] == [(1, 1), (1, 2), (2, 2)]
    assert all(p['text'] == raw.decode()[p['start']:p['end']] for p in windows)


def test_projection_is_unchanged_when_gold_changes():
    data, windows, _ = fixture()
    first = project(data, windows)
    data['cases'][0].update(answerability='insufficient', acceptable_answer='OTHER', required_claims=['OTHER'])
    assert first == project(data, windows)
    assert first['cases'] == [{'id': 'q', 'question': 'Question?'}]
    assert 'SECRET' not in str(first)


@pytest.mark.parametrize('defect', ['test', 'duplicate', 'unsafe_id', 'changed_text'])
def test_bad_projection_is_rejected(defect):
    data, windows, _ = fixture()
    if defect == 'test':
        data['cases'][0]['split'] = 'test'
    elif defect == 'duplicate':
        data['cases'].append(copy.deepcopy(data['cases'][0]))
    elif defect == 'unsafe_id':
        data['cases'][0]['id'] = '../q'
    else:
        windows[0]['text'] = 'forged'
    with pytest.raises(ValueError):
        project(data, windows)


def test_changed_extraction_duplicate_or_ambiguous_source_rejected():
    data, _, raw = fixture()
    source = data['sources'][0]
    for sources, ids, extraction in [([source], {'s': {'doc'}}, b'changed'),
                                    ([source, source], {'s': {'doc'}}, raw),
                                    ([source], {'s': {'doc', 'other'}}, raw)]:
        with pytest.raises(ValueError):
            source_windows(sources, ids, lambda _, raw=extraction: raw)


def test_frozen_code_imports_without_repository_or_backend(tmp_path):
    for name in CODE:
        (tmp_path / name).write_bytes((Path(__file__).resolve().parents[1] / name).read_bytes())
    env = {k: v for k, v in os.environ.items() if k not in ('PYTHONPATH', 'PYTHONHOME')}
    if env.get('LD_LIBRARY_PATH'):
        env['LD_LIBRARY_PATH'] = os.pathsep.join(str(Path(p).resolve()) for p in env['LD_LIBRARY_PATH'].split(os.pathsep))
    result = subprocess.run([sys.executable, str(tmp_path / 'prepare_legal_pilot_retrieval.py'), '--help'],
                            cwd=tmp_path, env=env, capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
