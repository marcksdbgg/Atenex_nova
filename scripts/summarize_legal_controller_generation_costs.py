"""Describe measured generation requests; never infer end-to-end cascade savings."""

import argparse
import json
import math
import statistics
from pathlib import Path

import run_legal_controller_responses as runner
from legal_experiment_core import digest
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_pilot_qwen import code_closure
from run_legal_controller_responses import load_jobs, validate_saved

RAW_FIELDS = ('total_duration', 'load_duration', 'prompt_eval_duration', 'eval_duration',
              'prompt_eval_count', 'prompt_eval_cached_count', 'eval_count')


def numeric(value, *, integer=False):
    if value is None:
        return None
    if (type(value) not in ((int,) if integer else (int, float))
            or not math.isfinite(value) or value < 0):
        raise ValueError('Nonnegative finite measured number required')
    return value


def distribution(values):
    known = sorted(v for v in values if v is not None)

    def percentile(q):
        position = (len(known) - 1) * q
        lower = math.floor(position)
        return known[lower] + (known[math.ceil(position)] - known[lower]) * (position - lower)

    return {'observations': len(values), 'measured': len(known),
            'unknown': len(values) - len(known),
            'sum_measured': sum(known) if known else None,
            'mean_measured': statistics.mean(known) if known else None,
            'p50_measured': percentile(.5) if known else None,
            'p95_measured': percentile(.95) if known else None}


def summarize(rows):
    if not rows:
        raise ValueError('Empty generation experiment')
    observations, seen = [], set()
    for row in rows:
        key = (row['case_id'], row['action_depth'], row['repetition'])
        if key in seen:
            raise ValueError('Duplicate physical generation request')
        seen.add(key)
        if (type(row['action_depth']) is not int or row['action_depth'] not in (0, 20, 50, 100)
                or type(row['repetition']) is not int or row['repetition'] not in (0, 1, 2)
                or type(row['seed']) is not int or row['seed'] != 418 + row['repetition']
                or row['config_id'] != f"BGE-DEPTH{row['action_depth']}"
                or row['role'] != 'tuning_validation'
                or type(row['technical_complete']) is not bool
                or row['cache_state'] not in ('resident', 'cold_load')):
            raise ValueError('Unexpected physical request identity or state')
        wall = numeric(row['wall_seconds'])
        if wall is None:
            raise ValueError('Every completed request record must retain wall time')
        raw = row.get('raw_response')
        raw = raw if isinstance(raw, dict) else {}
        measured = {field: numeric(raw.get(field), integer=True) for field in RAW_FIELDS}
        billed = numeric(row.get('cost_usd'))
        observations.append({**{k: row[k] for k in ('case_id', 'config_id', 'action_depth',
                            'repetition', 'seed', 'cache_state', 'technical_complete')},
                             'request_wall_seconds': wall, 'reported_cost_usd': billed,
                             **measured})
    cases = {r['case_id'] for r in observations}
    if seen != {(q, depth, repetition) for q in cases for depth in (0, 20, 50, 100)
                for repetition in (0, 1, 2)}:
        raise ValueError('Generation factorial incomplete')

    def group(items):
        return {'physical_requests': len(items),
                'distinct_questions': len({r['case_id'] for r in items}),
                'technical_successes': sum(r['technical_complete'] for r in items),
                'technical_failures': sum(not r['technical_complete'] for r in items),
                'measurements': {field: distribution([r[field] for r in items]) for field in
                                 ('request_wall_seconds', 'reported_cost_usd', *RAW_FIELDS)}}

    return {'status': 'Verified', 'scope': 'Measured local generation component only',
            'full_online_latency_measured': False, 'held_out_test': False,
            'percentile_method': 'Linear interpolation at (n-1)*q over explicitly measured values',
            'units': {'request_wall_seconds': 'seconds', 'reported_cost_usd': 'USD if reported',
                      **{f: 'nanoseconds' if f.endswith('duration') else 'tokens' for f in RAW_FIELDS}},
            'all_requests': group(observations),
            'by_depth': {str(depth): group([r for r in observations if r['action_depth'] == depth])
                         for depth in (0, 20, 50, 100)},
            'by_model_residency': {cache: group([r for r in observations if r['cache_state'] == cache])
                                   for cache in ('cold_load', 'resident')},
            'observations': observations,
            'limitations': [
                'Retrieval, graph, reranking, controller, verification and scheduling gaps are excluded.',
                'Model residency is observed before each request; it does not imply absence of prompt caching.',
                'Failures remain in all-request denominators; unavailable service counters remain null.',
                'Unknown billed cost is not free inference; hardware cost and amortization are not inferred.',
                'Sum of measured request durations is not elapsed experiment time or end-to-end latency.',
                'Repeated generations and shared policy attribution are not independent question samples.',
                'Descriptive group differences do not establish causal savings or equal cache conditions.']}


def execute(root, completion_pin, output):
    if output.exists():
        raise FileExistsError('Preserve prior measurement report')
    completion_path = root / 'completion-432.json'
    if sha256(completion_path) != completion_pin:
        raise ValueError('Completion receipt changed')
    completion = json.loads(completion_path.read_text())
    manifest = json.loads((root / 'manifest.json').read_text())
    if (completion['expected_jobs'] != 432 or completion['saved_jobs'] != 432
            or completion['status'] != 'Verified'
            or completion['manifest_sha256'] != sha256(root / 'manifest.json')):
        raise ValueError('Incomplete generation receipt')
    preparation = Path(manifest['preparation_root'])
    design, jobs = load_jobs(preparation, manifest['preparation_pin'])
    closure = code_closure(Path(runner.__file__))
    for name in ('test_prepare_legal_controller_responses.py', 'test_run_legal_controller_responses.py'):
        closure['tests/' + name] = Path(runner.__file__).parent / 'tests' / name
    expected_manifest = {
        'status': 'Planned', 'scope': design['scope'], 'preparation_root': str(preparation.resolve()),
        'preparation_pin': manifest['preparation_pin'],
        'preparation_manifest_sha256': sha256(preparation / 'manifest.json'),
        'generator': runner.GENERATOR, 'generator_digest': runner.GENERATOR_DIGEST,
        'options': design['options'], 'think': False, 'format': 'json', 'expected_jobs': len(jobs),
        'code': {n: sha256(p) for n, p in closure.items()}, 'held_out': False,
        'full_online_latency_measured': False, 'primary_success': None,
    }
    if digest(manifest) != digest(expected_manifest):
        raise ValueError('Generation manifest differs from reconstructed frozen protocol')
    for name, pin in expected_manifest['code'].items():
        if sha256(root / 'code/scripts' / name) != pin or sha256(Path(__file__).parent / name) != pin:
            raise ValueError('Frozen generation dependency changed')
    paths = {f"responses/{j['config_id']}/{j['case_id']}-r{j['repetition']}.json": j for j in jobs}
    if len(paths) != 432 or set(paths) != set(completion['response_hashes']):
        raise ValueError('Physical job coverage differs')
    rows = []
    for name, job in paths.items():
        path = root / name
        if sha256(path) != completion['response_hashes'][name]:
            raise ValueError('Measured response changed')
        row = json.loads(path.read_text())
        raw = row.get('raw_response')
        if (row.get('generator_id') != runner.GENERATOR
                or (isinstance(raw, dict) and 'model' in raw and raw['model'] != runner.GENERATOR)):
            raise ValueError('Measured response generator identity differs')
        validate_saved(row, job, digest(manifest), manifest['options'])
        rows.append(row)
    result = summarize(rows)
    result['inputs'] = {'completion_sha256': completion_pin,
                        'manifest_sha256': sha256(root / 'manifest.json'),
                        'preparation_freeze_sha256': manifest['preparation_pin'],
                        'code_sha256': sha256(Path(__file__))}
    atomic_json(output, result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--completion-pin', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = execute(args.root, args.completion_pin, args.output)
    print(json.dumps(result['all_requests']))
