"""Compare completed E0 baseline profiles after reproducing both frozen aggregates."""

import argparse
import json
import statistics
import tempfile
from pathlib import Path

from aggregate_legal_e0_baseline_reviews import aggregate
from compile_legal_temporal_registry import pinned_files
from pack_legal_pilot_baselines import code_closure
from prepare_legal_corpus import atomic_json, sha256
from run_legal_e0_baseline_generation import load_jobs

COMMON_FIELDS = ('snapshot_id', 'generation_id', 'generator', 'generator_digest',
                 'options', 'think', 'format', 'prompt', 'tokenizer', 'repetitions', 'seeds')


def compare_protocols(left, right):
    if any(left[k] != right[k] for k in COMMON_FIELDS):
        raise ValueError('Different generation, prompt, runtime, seed or corpus protocol')
    if (left['configurations'] != ['E0-BM25', 'E0-DENSE', 'E0-HYBRID']
            or right['configurations'] != ['E0-HYBRID-BGE']):
        raise ValueError('Expected three base arms and the strong baseline separately')
    return {k: left[k] for k in COMMON_FIELDS}


def paired_comparisons(left, right):
    def index(summary):
        rows = summary['per_question_deployment_means']
        result = {r['case_id']: r for r in rows}
        if len(result) != len(rows):
            raise ValueError('Duplicate question mean')
        return result

    a, b = index(left), index(right)
    if a.keys() != b.keys() or any(a[c]['answerability'] != b[c]['answerability'] for c in a):
        raise ValueError('Paired questions or answerability differ')
    rows = [{**a[c], 'E0-HYBRID-BGE': b[c]['E0-HYBRID-BGE']} for c in sorted(a)]
    comparisons = {}
    for arm in left['configurations']:
        comparisons['E0-HYBRID-BGE-minus-' + arm] = {}
        for label in ('answerable', 'insufficient'):
            selected = [r for r in rows if r['answerability'] == label]
            unknown = sum(r[arm] is None or r['E0-HYBRID-BGE'] is None for r in selected)
            comparisons['E0-HYBRID-BGE-minus-' + arm][label] = {
                'questions': len(selected), 'unknown_pairs': unknown,
                'mean_paired_delta': None if unknown or not selected else statistics.mean(
                    r['E0-HYBRID-BGE'] - r[arm] for r in selected),
                'confidence_interval': None, 'inference': 'descriptive_only_no_certified_independent_groups'}
    return rows, comparisons


def compare(baseline, baseline_pin, strong, strong_pin, catalog, catalog_pin, output):
    if output.exists():
        raise FileExistsError('Preserve previous profile comparison')
    summaries, preparations, job_sets = [], [], []
    for root, pin in ((baseline, baseline_pin), (strong, strong_pin)):
        frozen = pinned_files(root / 'freeze-summary-v1.json', pin)['files']
        if 'summary-v1.json' not in frozen:
            raise ValueError('Summary absent from pinned membership')
        summary = json.loads((root / 'summary-v1.json').read_text())
        manifest = json.loads((root / 'manifest.json').read_text())
        if (summary['manifest_sha256'] != sha256(root / 'manifest.json')
                or summary['catalog_freeze_sha256'] != catalog_pin
                or summary['preparation_freeze_sha256'] != manifest['preparation_freeze_sha256']):
            raise ValueError('Aggregate input bindings differ')
        preparation = Path(manifest['preparation_root'])
        prep, jobs = load_jobs(preparation, summary['preparation_freeze_sha256'])
        with tempfile.TemporaryDirectory(prefix='e0-comparison-') as temp:
            target = Path(temp) / 'summary.json'
            aggregate(preparation, summary['preparation_freeze_sha256'], catalog, catalog_pin, root, target)
            if json.loads(target.read_text()) != summary:
                raise ValueError('Stored summary differs from complete adjudication replay')
        summaries.append(summary)
        preparations.append(prep)
        job_sets.append(jobs)
    protocol = compare_protocols(*preparations)
    if summaries[0]['dataset_sha256'] != summaries[1]['dataset_sha256']:
        raise ValueError('Reference dataset differs')
    questions, budgets = [], []
    for jobs in job_sets:
        qs, bs = {}, set()
        for job in jobs:
            envelope = json.loads(Path(job['bundle_path']).read_text())
            q = envelope['query']
            if q['id'] in qs and qs[q['id']] != q:
                raise ValueError('Question text differs between jobs')
            qs[q['id']] = q
            bs.add((envelope['bundle']['token_budget'], envelope['bundle']['tokenizer_id']))
        questions.append(qs)
        budgets.append(bs)
    if questions[0] != questions[1] or budgets[0] != budgets[1] or len(budgets[0]) != 1:
        raise ValueError('Question text or evidence budget differs across profiles')
    rows, comparisons = paired_comparisons(*summaries)
    atomic_json(output / 'comparison.json', {'status': 'Verified',
        'scope': 'Descriptive E0 four-baseline response comparison on known development',
        'inputs': {str(root / 'freeze-summary-v1.json'): pin for root, pin in
                   ((baseline, baseline_pin), (strong, strong_pin))},
        'catalog_freeze_sha256': catalog_pin, 'protocol': protocol,
        'evidence_budget_and_tokenizer': list(next(iter(budgets[0]))),
        'outputs': sum(s['outputs'] for s in summaries), 'distinct_questions': len(rows),
        'controls_reused_excluded': sum(s['controls_reused_excluded'] for s in summaries),
        'per_question_means': rows, 'paired_comparisons': comparisons,
        'metrics_by_answerability': {k: v for s in summaries for k, v in s['metrics_by_answerability'].items()},
        'aggregate_replay_verified': True, 'held_out_test': False, 'human_review': False,
        'limitations': ['Three repetitions are averaged within each question, never independent observations.',
            'Runs occurred separately; execution order and hardware load were not randomized jointly.',
            'Comparison does not establish significance, equivalence, causal latency or overall superiority.',
            'Unknown outcomes are not imputed; original technical failures remain included.']})
    repo = Path(__file__).resolve().parents[1]
    paths = code_closure(Path(__file__).resolve()) + [repo / 'backend/atenex_nova/domain/services/quote_anchor.py']
    for path in paths:
        target = output / 'code' / path.relative_to(repo)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
    atomic_json(output / 'freeze.json', {'status': 'Verified', 'files': {
        p.relative_to(output).as_posix(): sha256(p) for p in sorted(output.rglob('*')) if p.is_file()}})
    print(json.dumps({'comparisons': comparisons, 'freeze': sha256(output / 'freeze.json')}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for n in ('baseline', 'strong', 'catalog', 'output'):
        parser.add_argument('--' + n, type=Path, required=True)
    for n in ('baseline-pin', 'strong-pin', 'catalog-pin'):
        parser.add_argument('--' + n, required=True)
    compare(**vars(parser.parse_args()))
