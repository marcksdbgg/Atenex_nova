import copy

import prepare_legal_applicability_responses as prep
import pytest
from test_prepare_legal_rank_responses import split


def test_fixed_full_matrix_and_shared_control():
    cases = prep.tuning_ids(split())
    rows = {(qid, name): {'case_id': qid, 'config_id': name}
            for qid in cases for name in prep.CONDITIONS}
    before = copy.deepcopy(rows)
    jobs = prep.interleave(rows, cases)
    assert rows == before
    assert len(jobs) == len({(j['case_id'], j['config_id'], j['repetition']) for j in jobs}) == 540
    assert sum(j['config_id'] == 'A-OFF' for j in jobs) == 108
    assert sum('REORDER' not in j['config_id'] for j in jobs) == 324
    assert sum('REORDER' in j['config_id'] for j in jobs) == 216
    assert all(j['seed'] == 418 + j['repetition'] for j in jobs)
    names = list(prep.CONDITIONS)
    assert [j['config_id'] for j in jobs[:5]] == names
    assert [j['config_id'] for j in jobs[5:10]] == names[1:] + names[:1]


@pytest.mark.parametrize('mutation', ['omit', 'teacher', 'invent'])
def test_incomplete_or_foreign_matrix_rejected(mutation):
    cases = prep.tuning_ids(split())
    rows = {(qid, name): {'case_id': qid, 'config_id': name}
            for qid in cases for name in prep.CONDITIONS}
    if mutation == 'omit':
        rows.pop(next(iter(rows)))
    elif mutation == 'teacher':
        rows['h0', 'A-OFF'] = {'case_id': 'h0', 'config_id': 'A-OFF'}
    else:
        rows[cases[0], 'A-JEV-10'] = {'case_id': cases[0], 'config_id': 'A-JEV-10'}
    with pytest.raises(ValueError, match='factorial'):
        prep.interleave(rows, cases)


class FakeTokenizer:
    def encode(self, text, add_special_tokens=False):
        return list(text)


def test_context_is_unchanged_and_full_prompt_is_counted(monkeypatch):
    monkeypatch.setattr(prep, 'chat_token_count', lambda tokenizer, text: len(text))
    row = {'context_rendered': 'Literal\nPasaje\nAviso', 'context_tokens': 19,
           'query': {'question': '¿Qué regla?'}}
    row['context_tokens'] = len(row['context_rendered'])
    prompt, tokens, context_tokens = prep.response_prompt(row, None, FakeTokenizer())
    assert prompt.endswith(row['context_rendered'])
    assert tokens == len(prompt) and tokens > context_tokens
    assert context_tokens == len(row['context_rendered'])


@pytest.mark.parametrize('bad', [True, 3001, 18.0, -1])
def test_context_token_tampering_rejected(monkeypatch, bad):
    monkeypatch.setattr(prep, 'chat_token_count', lambda *args: 500)
    with pytest.raises(ValueError, match='accounting'):
        prep.response_prompt({'context_rendered': 'text', 'context_tokens': bad}, None, FakeTokenizer())


def test_full_prompt_overflow_rejected(monkeypatch):
    monkeypatch.setattr(prep, 'chat_token_count', lambda *args: 7000)
    with pytest.raises(ValueError, match='fixed generator context'):
        prep.response_prompt({'context_rendered': 'text', 'context_tokens': 4,
                             'query': {'question': 'q'}}, None, FakeTokenizer())
