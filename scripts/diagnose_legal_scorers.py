#!/usr/bin/env python3
"""Reproduce limitations of lexical scores; does not modify application code."""
import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    path = ROOT / 'backend/atenex_nova/evaluation/scorers' / (name + '.py')
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    answer, answer_hash = load('answer_scorer')
    retrieval, retrieval_hash = load('retrieval_scorer')
    expected = 'La conciliación no es obligatoria en este supuesto.'
    variants = [expected + ' [1]', 'La conciliación es obligatoria en este supuesto. [1]']
    scores = [answer.AnswerScorer().score(value, expected, 1, [expected]) for value in variants]
    hits = [{'title': 'beta', 'snippet': '', 'document_id': 'b'},
            {'title': 'alpha', 'snippet': '', 'document_id': 'a'}]
    ranks = [retrieval.RetrievalScorer().score(hits, words) for words in [['alpha', 'beta'], ['beta', 'alpha']]]
    print(json.dumps({
        'date': '2026-10-18', 'status': 'Verified',
        'scope': 'Synthetic scorer diagnostic, not legal gold or end-to-end Atenex evaluation',
        'source_sha256': {'answer_scorer': answer_hash, 'retrieval_scorer': retrieval_hash},
        'negation': {'expected': expected, 'answers': variants, 'scores': scores, 'scores_identical': scores[0] == scores[1]},
        'keyword_order': {'hits': hits, 'keyword_orders': [['alpha', 'beta'], ['beta', 'alpha']], 'scores': ranks},
        'reproduce': 'python3 scripts/diagnose_legal_scorers.py'
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
