import copy
import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import evaluate_legal_e0_baselines as evaluator
import prepare_legal_e0_baseline_generation as prep
import run_legal_e0_baseline_generation as runner
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256


class Tokenizer:
    def encode(self, text, **kwargs):
        return list(range(len(text.split())))

    def apply_chat_template(self, messages, **kwargs):
        return self.encode(messages[0]['content'])


@pytest.fixture
def preparation(tmp_path, monkeypatch):
    pair = (Tokenizer(), Tokenizer())
    monkeypatch.setattr(prep, 'tokenizers', lambda receipt: pair)
    monkeypatch.setattr(runner, 'tokenizers', lambda receipt: pair)
    bundles = tmp_path / 'bundles'
    for arm in prep.ARMS:
        passage = {'id': 'p', 'version': {'source_sha256': 'source'}, 'page_start': 1, 'page_end': 1, 'text': 'Exact text'}
        rendered = '[p] fuente=source páginas=1-1\nExact text'
        bundle = {'query_id': 'q', 'snapshot_id': 's', 'generation_id': 'g', 'passages': [passage],
                  'used_tokens': len(pair[1].encode(rendered)), 'token_budget': 3000}
        atomic_json(bundles / arm / 'q.json', {'bundle': bundle, 'bundle_hash': digest(bundle),
            'query': {'id': 'q', 'question': 'Question?'}, 'arm': arm, 'evidence_rendered': rendered})
    atomic_json(bundles / 'freeze-v1.json', {'files': {str(p.relative_to(bundles)): sha256(p)
                                                        for p in bundles.glob('*/*.json')}})
    receipt = tmp_path / 'tokenizer.json'
    atomic_json(receipt, {'fixture': True})
    output = tmp_path / 'prep'
    prep.prepare(bundles, sha256(bundles / 'freeze-v1.json'), receipt, output)
    return output, bundles, receipt


def seal(output, jobs):
    manifest = json.loads((output / 'manifest.json').read_text())
    manifest['jobs_sha256_canonical'] = digest(jobs)
    atomic_json(output / 'jobs.json', jobs)
    atomic_json(output / 'manifest.json', manifest)
    atomic_json(output / 'freeze.json', {'files': {n: sha256(output / n) for n in ('jobs.json', 'manifest.json')}})
    return sha256(output / 'freeze.json')


def test_valid_preparation_and_reconstructed_jobs(preparation):
    output, _, _ = preparation
    _, jobs = runner.load_jobs(output, sha256(output / 'freeze.json'))
    assert len(jobs) == 9


def test_strong_profile_preserves_prompt_and_three_repetitions(preparation):
    output, bundles, receipt = preparation
    original = json.loads((bundles / prep.ARMS[0] / 'q.json').read_text())
    original['arm'] = prep.STRONG_ARMS[0]
    strong = bundles.with_name('strong-bundles')
    atomic_json(strong / prep.STRONG_ARMS[0] / 'q.json', original)
    atomic_json(strong / 'freeze-v1.json', {'files': {str(p.relative_to(strong)): sha256(p)
                                                    for p in strong.glob('*/*.json')}})
    target = output.with_name('strong-preparation')
    prep.prepare(strong, sha256(strong / 'freeze-v1.json'), receipt, target, prep.STRONG_ARMS)
    manifest, jobs = runner.load_jobs(target, sha256(target / 'freeze.json'))
    assert manifest['configurations'] == list(prep.STRONG_ARMS)
    assert [j['seed'] for j in jobs] == [418, 419, 420]
    baseline_jobs = json.loads((output / 'jobs.json').read_text())
    assert all(j['prompt'] == baseline_jobs[0]['prompt'] for j in jobs)
    assert manifest['options'] == {'num_ctx': 8192, 'num_predict': 768, 'temperature': .2}
    jobs.pop()
    manifest['expected_jobs'] = 2
    atomic_json(target / 'manifest.json', manifest)
    with pytest.raises(ValueError, match='Missing, duplicated or unexpected'):
        runner.load_jobs(target, seal(target, jobs))


@pytest.mark.parametrize('arms', [[], ['E0-BM25'], ['E0-HYBRID-BGE', 'E0-BM25'],
                                  ['E0-HYBRID-BGE'] * 2, ['unknown'], tuple(prep.ARMS)])
def test_incomplete_or_mixed_profiles_rejected(arms):
    with pytest.raises(ValueError):
        prep.validated_arms(arms)


@pytest.mark.parametrize('defect', ['prompt', 'bundle_hash', 'case', 'arm', 'tokens', 'evidence_tokens'])
def test_resealed_jobs_cannot_detach_from_evidence(preparation, defect):
    output, _, _ = preparation
    jobs = json.loads((output / 'jobs.json').read_text())
    if defect == 'prompt':
        jobs[0].update(prompt='Invented context', prompt_sha256=digest('Invented context'))
    elif defect == 'bundle_hash':
        jobs[0]['bundle_hash'] = 'wrong'
    elif defect == 'case':
        for job in jobs:
            job['case_id'] = 'renamed'
    elif defect == 'arm':
        fields = ('bundle_path', 'bundle_envelope_sha256', 'bundle_hash', 'prompt', 'prompt_sha256', 'expected_prompt_tokens')
        other = {k: jobs[1][k] for k in fields}
        jobs[0].update(other)
    elif defect == 'tokens':
        jobs[0]['expected_prompt_tokens'] = 1
    else:
        jobs[0]['evidence_tokens'] = 1
    with pytest.raises(ValueError):
        runner.load_jobs(output, seal(output, jobs))


def test_prepare_rejects_same_length_rendered_context_substitution(preparation):
    output, bundles, receipt = preparation
    path = bundles / prep.ARMS[0] / 'q.json'
    row = json.loads(path.read_text())
    row['evidence_rendered'] = row['evidence_rendered'].replace('Exact', 'Wrong')
    atomic_json(path, row)
    atomic_json(bundles / 'freeze-v1.json', {'files': {str(p.relative_to(bundles)): sha256(p)
                                                    for p in bundles.glob('*/*.json')}})
    with pytest.raises(ValueError, match='rendered evidence'):
        prep.prepare(bundles, sha256(bundles / 'freeze-v1.json'), receipt, output.with_name('invalid'))


@pytest.mark.parametrize('profile', [prep.ARMS, prep.STRONG_ARMS])
@pytest.mark.parametrize('defect', ['empty_freeze', 'omitted_envelope', 'extra_envelope'])
def test_prepare_requires_frozen_envelope_membership(preparation, profile, defect):
    output, original, receipt = preparation
    bundles = original.with_name('membership-bundles')
    row = json.loads((original / prep.ARMS[0] / 'q.json').read_text())
    for arm in profile:
        row['arm'] = arm
        atomic_json(bundles / arm / 'q.json', row)
    files = {p.relative_to(bundles).as_posix(): sha256(p) for p in bundles.glob('*/*.json')}
    if defect == 'empty_freeze':
        files = {}
    elif defect == 'omitted_envelope':
        files.pop(f'{profile[0]}/q.json')
        row['arm'] = profile[0]
        row['query']['question'] = 'Uncommitted replacement question'
        atomic_json(bundles / profile[0] / 'q.json', row)
    else:
        row['arm'] = profile[0]
        row['query']['id'] = row['bundle']['query_id'] = 'uncommitted'
        row['bundle_hash'] = digest(row['bundle'])
        atomic_json(bundles / profile[0] / 'uncommitted.json', row)
    atomic_json(bundles / 'freeze-v1.json', {'files': files})
    target = output.with_name('rejected-preparation')
    with pytest.raises(ValueError, match='frozen membership'):
        prep.prepare(bundles, sha256(bundles / 'freeze-v1.json'), receipt, target, profile)
    assert not target.exists()


def test_resume_rejects_preparation_from_uncommitted_source_envelopes(preparation):
    output, bundles, _ = preparation
    source_freeze = bundles / 'freeze-v1.json'
    atomic_json(source_freeze, {'files': {}})
    manifest = json.loads((output / 'manifest.json').read_text())
    manifest['inputs'][str(source_freeze)] = sha256(source_freeze)
    atomic_json(output / 'manifest.json', manifest)
    jobs = json.loads((output / 'jobs.json').read_text())
    with pytest.raises(ValueError, match='frozen membership'):
        runner.load_jobs(output, seal(output, jobs))


@pytest.fixture
def reference(tmp_path, monkeypatch):
    source = tmp_path / 'original.pdf'
    source.write_bytes(b'original PDF fixture')
    raw = 'One rule.\fSecond page.'
    monkeypatch.setattr(evaluator.subprocess, 'run', lambda *a, **k: SimpleNamespace(stdout=raw.encode()))
    source_hash = sha256(source)
    extraction = hashlib.sha256(raw.encode()).hexdigest()
    span = {'document_id': 'doc', 'source_sha256': source_hash, 'extraction_sha256': extraction,
            'start': 0, 'end': 9, 'quote': 'One rule.', 'physical_pdf_page_start': 1, 'physical_pdf_page_end': 1}
    case = {'id': 'q', 'answerability': 'answerable', 'alternative_complete_evidence_sets': [['u']],
            'abstention_support_sets': [], 'required_claims': [{'id': 'claim', 'evidence_unit_ids': ['u']}],
            'additional_context_evidence_unit_ids': [], 'declared_evidence_unit_ids': []}
    return {'cases': [case], 'evidence_units': [{'id': 'u', 'spans': [span]}],
            'sources': [{'source_path': str(source), 'source_sha256': source_hash, 'extraction_sha256': extraction}]}


def test_valid_reference_exact_original_intervals(reference):
    cases, units = evaluator.validate_reference(reference)
    assert set(cases) == {'q'} and set(units) == {'u'}


@pytest.mark.parametrize('defect', ['cases', 'units', 'sources', 'alternative_member', 'empty_span', 'quote',
                                  'page', 'bool_offset', 'missing_unit', 'answerability', 'empty_alternative'])
def test_invalid_reference_cannot_change_denominator_or_coverage(reference, defect):
    data = copy.deepcopy(reference)
    span = data['evidence_units'][0]['spans'][0]
    if defect in ('cases', 'units', 'sources'):
        field = 'evidence_units' if defect == 'units' else defect
        data[field].append(copy.deepcopy(data[field][0]))
    elif defect == 'alternative_member':
        data['cases'][0]['alternative_complete_evidence_sets'][0].append('u')
    elif defect == 'empty_span':
        span.update(end=0, quote='')
    elif defect == 'quote':
        span['quote'] = 'Wrong rule'
    elif defect == 'page':
        span['physical_pdf_page_end'] = 2
    elif defect == 'bool_offset':
        span['start'] = False
    elif defect == 'missing_unit':
        data['cases'][0]['alternative_complete_evidence_sets'] = [['missing']]
    elif defect == 'answerability':
        data['cases'][0]['answerability'] = 'insufficient'
    else:
        data['cases'][0]['alternative_complete_evidence_sets'] = [[]]
    with pytest.raises(ValueError):
        evaluator.validate_reference(data)


@pytest.mark.parametrize('field', ['start', 'end', 'page_start', 'page_end'])
def test_numeric_equality_does_not_accept_float_source_coordinates(field):
    from legal_e0_baseline_review_context import provided_passages
    flat = {'id': 'p', 'start': 0, 'end': 4, 'text': 'Text', 'source_sha256': 's',
            'extraction_sha256': 'e', 'physical_pdf_page_start': 1, 'physical_pdf_page_end': 1}
    typed = {'id': 'p', 'start': 0, 'end': 4, 'text': 'Text', 'version': {'source_sha256': 's'},
             'extraction_id': 'e', 'page_start': 1, 'page_end': 1}
    envelope, dataset = {'bundle': {'passages': [typed]}}, {'passages': [flat]}
    assert provided_passages(envelope, dataset) == {'p': flat}
    typed[field] = float(typed[field])
    with pytest.raises(ValueError):
        provided_passages(envelope, dataset)
