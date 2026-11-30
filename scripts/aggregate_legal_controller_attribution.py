"""Join committed controller routes to a fully validated physical response experiment."""

import argparse
import contextlib
import io
import json
import statistics
import tempfile
from pathlib import Path

from aggregate_legal_additional_reviews import OUTCOMES, summarize
from aggregate_legal_controller_reviews import aggregate as validate_physical
from compile_legal_temporal_registry import pinned_files
from legal_experiment_core import digest
from prepare_legal_controller_response_attribution import EXPECTED, assemble
from prepare_legal_corpus import atomic_json, sha256
from run_legal_controller_responses import load_jobs


def strict_mean(values):
    return None if not values or any(v is None for v in values) else statistics.mean(values)


def evaluate(mappings, physical):
    """Keep training and generation axes explicit; propagate unknowns through means."""
    indexed = {}
    for row in physical:
        p = row['provenance']
        key = (p['case_id'], p['action_depth'], p['rep'])
        if key in indexed:
            raise ValueError('Duplicate physical response')
        if (type(key[1]) is not int or type(key[2]) is not int
                or key[1] not in (0, 20, 50, 100) or key[2] not in range(3)
                or any(row[field] is not None and type(row[field]) is not bool for field in OUTCOMES)):
            raise ValueError('Invalid physical dimensions or judgments')
        indexed[key] = row
    questions = {key[0] for key in indexed}
    if len(questions) != 36 or set(indexed) != {
            (q, d, rep) for q in questions for d in (0, 20, 50, 100) for rep in range(3)}:
        raise ValueError('Incomplete physical factorial')
    labels = {}
    for q in questions:
        found = {indexed[q, d, rep]['provenance']['answerability']
                 for d in (0, 20, 50, 100) for rep in range(3)}
        if len(found) != 1 or not found <= {'answerable', 'insufficient', 'ambiguous'}:
            raise ValueError('Inconsistent answerability')
        labels[q] = found.pop()
    joined = {}
    for route in mappings:
        condition = (route['controller'], route['training_seed'])
        q, depth, rep = route['case_id'], route['action_depth'], route['generation_repetition']
        key = (*condition, q, rep)
        expected_path = f'responses/BGE-DEPTH{depth}/{q}-r{rep}.json'
        if (condition not in EXPECTED or key in joined or type(depth) is not int
                or (condition[1] is not None and type(condition[1]) is not int)
                or type(rep) is not int or type(route['generation_seed']) is not int
                or route['generation_seed'] != 418 + rep
                or route['physical_response_relative_path'] != expected_path
                or (q, depth, rep) not in indexed):
            raise ValueError('Invalid, duplicate or unmapped route')
        joined[key] = {**route, 'answerability': labels[q],
                       'physical_response_sha256': indexed[q, depth, rep]['provenance']['sha256'],
                       **{f: indexed[q, depth, rep][f] for f in OUTCOMES}}
    if set(joined) != {(c, s, q, rep) for c, s in EXPECTED for q in questions for rep in range(3)}:
        raise ValueError('Incomplete policy factorial')
    conditions, per_question = [], {}
    for controller, seed in sorted(EXPECTED, key=str):
        selected = [joined[controller, seed, q, rep] for q in sorted(questions) for rep in range(3)]
        per_question[controller, seed] = {
            q: strict_mean([joined[controller, seed, q, rep]['deployment_success'] for rep in range(3)])
            for q in sorted(questions)}
        metrics = {}
        for label in ('answerable', 'insufficient', 'ambiguous'):
            rows = [{**row, 'provenance': {'case_id': row['case_id']}}
                    for row in selected if row['answerability'] == label]
            metrics[label] = summarize(rows)
        conditions.append({'controller': controller, 'training_seed': seed,
                           'metrics_by_answerability': metrics,
                           'mean_selected_depth': statistics.mean(r['action_depth'] for r in selected),
                           'per_question_deployment_means': per_question[controller, seed]})
    families = []
    for controller in sorted({c for c, _ in EXPECTED}):
        seeds = sorted([s for c, s in EXPECTED if c == controller], key=str)
        means = {q: strict_mean([per_question[controller, seed][q] for seed in seeds])
                 for q in sorted(questions)}
        comparison = {}
        for label in ('answerable', 'insufficient', 'ambiguous'):
            qs = [q for q in sorted(questions) if labels[q] == label]
            pairs = [(means[q], per_question['C-ALWAYS', None][q]) for q in qs]
            valid = all(a is not None and b is not None for a, b in pairs)
            comparison[label] = {
                'questions': len(qs), 'unknown_question_pairs': sum(a is None or b is None for a, b in pairs),
                'mean_deployment_success': strict_mean([means[q] for q in qs]),
                'mean_paired_delta_vs_always': statistics.mean(a-b for a, b in pairs) if pairs and valid else None,
                'confidence_interval': None, 'status': 'descriptive_only' if pairs and valid else 'not_computed'}
        families.append({'controller': controller, 'training_seeds': seeds,
                         'per_question_deployment_means_across_training_seeds': means,
                         'comparison_vs_always': comparison})
    return {'mapped_policy_outputs': len(joined), 'physical_outputs': len(indexed),
            'unique_physical_outputs_selected': len({r['physical_response_relative_path'] for r in joined.values()}),
            'distinct_questions': len(questions), 'condition_metrics': conditions, 'family_metrics': families,
            'rows': list(joined.values())}


def aggregate(attribution, attribution_pin, preparation, preparation_pin, catalog, catalog_pin,
              replay, physical_summary, physical_pin, output):
    if output.exists():
        raise FileExistsError('Preserve previous controller outcome attribution')
    frozen = pinned_files(attribution / 'freeze.json', attribution_pin)
    if not {'mappings.json', 'manifest.json'} <= set(frozen['files']):
        raise ValueError('Attribution commitment lacks mappings or manifest')
    commitment = json.loads((attribution / 'manifest.json').read_text())
    results = {}
    from prepare_legal_controller_response_attribution import ROUTES
    for kind, (name, pin) in ROUTES.items():
        root = attribution.parent / name
        if commitment['inputs'].get(str(root / 'freeze.json')) != pin:
            raise ValueError('Routing commitment differs')
        pinned_files(root / 'freeze.json', pin)
        results[kind] = json.loads((root / 'results.json').read_text())
    if commitment['inputs'].get(str(preparation / 'freeze.json')) != preparation_pin:
        raise ValueError('Preparation commitment differs')
    _, jobs = load_jobs(preparation, preparation_pin)
    manifest = json.loads((preparation / 'manifest.json').read_text())
    split = json.loads((Path(manifest['split_root']) / 'split.json').read_text())
    mappings = json.loads((attribution / 'mappings.json').read_text())
    if digest(mappings) != digest(assemble(results, split['assignments'], jobs)):
        raise ValueError('Mappings differ from committed routing results')
    if sha256(physical_summary) != physical_pin:
        raise ValueError('Physical summary changed')
    with tempfile.TemporaryDirectory(prefix='legal-controller-validate-') as temporary:
        rebuilt = Path(temporary) / 'summary.json'
        with contextlib.redirect_stdout(io.StringIO()):
            validate_physical(preparation, preparation_pin, catalog, catalog_pin, replay, rebuilt)
        physical = json.loads(rebuilt.read_text())
    if digest(physical) != digest(json.loads(physical_summary.read_text())):
        raise ValueError('Physical summary is not reproduced by current frozen consumer')
    rows = []
    for relative in physical['adjudication_hashes']:
        rows.extend(json.loads((replay / relative).read_text())['observed_outputs'])
    result = evaluate(mappings, rows)
    atomic_json(output, {'status': 'Verified', **result,
        'attribution_freeze_sha256': attribution_pin, 'physical_summary_sha256': physical_pin,
        'code_sha256': sha256(Path(__file__)), 'held_out_test': False, 'human_review': False,
        'full_online_latency_measured': False, 'complete_project': False,
        'limitations': [
            'Known tuning data, already used for policy selection and calibration; descriptive outcomes only.',
            'All training seeds crossed with all generation repetitions; no best seed selection.',
            'Physical responses are shared between controllers and seeds, not independent observations.',
            'Generation repetitions averaged within each question, then training seeds averaged within family.',
            'Unknown judgments propagate through means and paired differences; technical failures remain failures.',
            'No certified independent sampling groups, confidence intervals, or significance claims.',
            'Fixed prefix-depth replay; complete controller plus downstream online latency is unmeasured.']})
    print(json.dumps({'mapped_outputs': result['mapped_policy_outputs'], 'sha256': sha256(output)}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('attribution', 'preparation', 'catalog', 'replay', 'physical-summary', 'output'):
        parser.add_argument('--'+name, type=Path, required=True)
    for name in ('attribution-pin', 'preparation-pin', 'catalog-pin', 'physical-pin'):
        parser.add_argument('--'+name, required=True)
    args = parser.parse_args()
    aggregate(**vars(args))
