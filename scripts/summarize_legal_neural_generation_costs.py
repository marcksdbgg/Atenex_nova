"""Report measured R/A generation costs, keeping physical requests and unknowns."""

import argparse
import json
import math
from pathlib import Path

from legal_neural_response_review_context import (
    MULTILAYER_MODULE,
    MULTILAYER_PROFILE,
    R6_MODULE,
    continuation_inspection,
    load_complete,
    multilayer_inspection,
    pinned_a_inspection,
    profile,
    requires_continuation,
    requires_multilayer,
    requires_pinned_a,
    requires_r6,
    unobserved_problems,
)
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_rank_responses import capture_code
from summarize_legal_controller_generation_costs import (
    RAW_FIELDS,
    distribution,
    numeric,
)

MULTILAYER_STATES = {
    'r5_imported_r1_observation': ('measured', 'not_recorded', 'not_recorded'),
    'r5_imported_r4_observation': ('measured', 'measured', 'measured'),
    'r5_unobserved_r1_intent': ('unknown', 'unknown', 'unknown'),
    'r5_unobserved_r4_transport': ('measured', 'measured', 'not_started'),
    'r5_observation': ('measured', 'measured', 'measured'),
}
MULTILAYER_TIMINGS = ('recorded_generation_wall_seconds', 'request_wall_seconds',
                     'observation_retention_wall_seconds')


def _summarize_multilayer(family, rows, context, contract):
    if (family != 'R' or not isinstance(context, dict) or context.get('profile') != MULTILAYER_PROFILE
            or not isinstance(context.get('jobs'), list)):
        raise ValueError('Multilayer costs require authenticated complete R5 context')
    jobs = {(j['case_id'], j['config_id'], j['repetition']): j for j in context['jobs']}
    observations, seen = [], set()
    for row in rows:
        key = (row['case_id'], row['config_id'], row['repetition'])
        if key in seen or key not in jobs:
            raise ValueError('Duplicate or unknown multilayer outcome slot')
        seen.add(key)
        _, _, problems = multilayer_inspection(row, jobs[key], context)
        marker = unobserved_problems(problems)
        kind = row['origin']['kind']
        if kind not in MULTILAYER_STATES or marker != kind.startswith('r5_unobserved_'):
            raise ValueError('Multilayer observation origin/state differs')
        states = row['origin']['measurement_states']
        if tuple(states.get(k) for k in MULTILAYER_TIMINGS) != MULTILAYER_STATES[kind]:
            raise ValueError('Multilayer measurement provenance differs')
        values = (row.get('wall_seconds'), row.get('request_wall_seconds'),
                  row.get('observation_retention_wall_seconds'))
        timings = {}
        for name, value, state in zip(MULTILAYER_TIMINGS, values, MULTILAYER_STATES[kind], strict=True):
            measured = numeric(value)
            if (state == 'measured' and measured is None or state != 'measured' and value is not None):
                raise ValueError('Do not erase measured intervals or impute unknown/not-started intervals')
            timings[name] = measured
        raw = row.get('raw_response')
        if marker:
            if raw is not None or row.get('response') is not None or row.get('cost_usd') is not None:
                raise ValueError('Unknown response must not acquire body or billed cost')
        elif not isinstance(raw, dict):
            raise ValueError('Observed multilayer slot requires retained service object')
        if row.get('cache_state') not in ('cold_load', 'resident', None):
            raise ValueError('Unexpected residency state')
        observations.append({**{n: row[n] for n in ('case_id', 'config_id', 'repetition', 'seed',
            'cache_state', 'technical_complete')}, **timings,
            'unobserved_intent': marker, 'response_observed': not marker, 'origin_kind': kind,
            'measurement_states': dict(states), 'reported_cost_usd': numeric(row.get('cost_usd')),
            **{field: numeric((raw or {}).get(field), integer=True) for field in RAW_FIELDS}})
    cases = {r['case_id'] for r in observations}
    expected = {(cid, arm, rep) for cid in cases for arm in contract['arms'] for rep in range(3)}
    if len(cases) != 36 or len(rows) != 756 or seen != expected or set(jobs) != expected:
        raise ValueError('Complete fixed multilayer matrix required')
    if (sum(r['response_observed'] for r in observations) != 754
            or {kind: sum(r['origin_kind'] == kind for r in observations) for kind in MULTILAYER_STATES}
            != dict(zip(MULTILAYER_STATES, (44, 69, 1, 1, 641), strict=True))):
        raise ValueError('Multilayer lineage denominator differs')

    def group(items):
        return {'planned_outcomes': len(items), 'distinct_questions': len({r['case_id'] for r in items}),
            'raw_service_responses_observed': sum(r['response_observed'] for r in items),
            'unobserved_intent_slots': sum(r['unobserved_intent'] for r in items),
            'technical_successes': sum(r['technical_complete'] is True for r in items),
            'technical_failures': sum(r['technical_complete'] is not True for r in items),
            'measurements': {field: distribution([r[field] for r in items]) for field in
                (*MULTILAYER_TIMINGS, 'reported_cost_usd', *RAW_FIELDS)}}

    for name, source in zip(MULTILAYER_TIMINGS,
            ('recorded_generation_wall_seconds', 'request_wall_seconds', 'measured_initial_retention_wall_seconds'), strict=True):
        observed = [r[name] for r in observations if r[name] is not None]
        account = context['counts']['measurement_fields'][source]
        if (account['known_count'] != len(observed) or account['unknown_count'] != 756 - len(observed)
                or not math.isclose(account['sum_seconds'], math.fsum(observed), rel_tol=1e-12, abs_tol=1e-9)):
            raise ValueError('Multilayer measured interval accounting differs')
    return {'status': 'Verified', 'family': family, 'profile': MULTILAYER_PROFILE,
        'scope': 'Measured generation components by authenticated observation origin',
        'full_online_latency_measured': False, 'held_out_test': False, 'background_load_controlled': False,
        'percentile_method': 'Linear interpolation at (n-1)*q over measured values',
        'units': {**{f: 'seconds' for f in MULTILAYER_TIMINGS}, 'reported_cost_usd': 'USD if reported',
            **{f: 'nanoseconds' if f.endswith('duration') else 'tokens' for f in RAW_FIELDS}},
        'all_requests': group(observations),
        'by_endpoint': {arm: group([r for r in observations if r['config_id'] == arm]) for arm in contract['arms']},
        'by_model_residency': {state: group([r for r in observations if (r['cache_state'] or 'unknown') == state])
            for state in ('cold_load', 'resident', 'unknown')},
        'by_observation_origin': {kind: group([r for r in observations if r['origin_kind'] == kind]) for kind in MULTILAYER_STATES},
        'multilayer_accounting': context['counts'], 'outcome_slots': observations,
        'request_delivery_or_inference_confirmed_by_journal': False,
        'timing_boundaries_by_origin': {
            'r5_imported_r1_observation': 'Original recorded wall only; helper/retention were not separately recorded.',
            'r5_imported_r4_observation': 'Original R4 request/helper, retention and recorded wall preserved; timing fields overlap.',
            'r5_unobserved_r1_intent': 'No response or measured wall/helper/retention interval.',
            'r5_unobserved_r4_transport': 'Measured failed helper and row wall retained; capture never started, retention measurement null.',
            'r5_observation': 'Request/helper includes transport/decoding; initial capture retention measured separately; recorded wall excludes retention and ends before inspection/final write.'},
        'limitations': ['The 756 slots include754 observed service objects and2 unknown responses, not756 confirmed inferences.',
            'Unknown legal quality and billed cost remain unknown; helper timing does not establish model completion.',
            'Overlapping row/helper intervals must not be added. Lifecycle intervals stay separate in accounting.',
            'New residency policy applies prospectively; imported observations keep their original lifecycle.',
            'Measured sums exclude unavailable intervals and are not experiment elapsed time or online latency.',
            'No causal savings, amortization, cache-hit, held-out quality or superiority claim.']}


def summarize(family, rows, context=None):
    contract = profile(family)
    if (any(requires_r6(row, row.get('run_hash'), context) for row in rows)
            or contract['module'] == R6_MODULE
            and not any(requires_multilayer(row, row.get('run_hash'), context) for row in rows)):
        raise ValueError('R6 two-layer cost summary not implemented; use the sealed R6 completion receipt')
    if (contract['module'] == MULTILAYER_MODULE
            or any(requires_multilayer(row, row.get('run_hash'), context) for row in rows)):
        return _summarize_multilayer(family, rows, context, contract)
    observations, seen = [], set()
    continuation = (contract['module'] == 'continue_legal_rank_responses'
                    or any(requires_continuation(row, row.get('run_hash'), context) for row in rows))
    pinned_a = (contract['module'] == 'run_legal_applicability_responses_pinned'
                or any(requires_pinned_a(row, row.get('run_hash'), context) for row in rows))
    if continuation and pinned_a:
        raise ValueError('Mixed generation contracts')
    bound_generation = continuation or pinned_a
    if bound_generation and (not isinstance(context, dict) or not isinstance(context.get('jobs'), list)):
        raise ValueError('Current generation profile requires authenticated matrix context; historical fallback forbidden')
    jobs = {(j['case_id'], j['config_id'], j['repetition']): j for j in context['jobs']} if bound_generation else {}
    for row in rows:
        key = (row['case_id'], row['config_id'], row['repetition'])
        if key in seen:
            raise ValueError('Duplicate physical generation request')
        seen.add(key)
        marker = False
        if continuation:
            if family != 'R' or key not in jobs:
                raise ValueError('Unexpected continuation cost identity')
            _, _, problems = continuation_inspection(row, jobs[key], context)
            marker = problems == ['interrupted_response_unobserved']
        elif pinned_a:
            if family != 'A' or key not in jobs:
                raise ValueError('Unexpected pinned A cost identity')
            pinned_a_inspection(row, jobs[key], context)
        elif 'origin' in row:
            raise ValueError('Continuation costs require the authenticated matrix context')
        if (not isinstance(row['case_id'], str) or not row['case_id'].strip()
                or row['config_id'] not in contract['arms']
                or type(row['repetition']) is not int or row['repetition'] not in (0, 1, 2)
                or type(row['seed']) is not int or row['seed'] != 418 + row['repetition']
                or row['role'] != 'tuning_validation'
                or type(row['technical_complete']) is not bool
                or row['cache_state'] not in (('resident', 'cold_load', None) if marker else ('resident', 'cold_load'))):
            raise ValueError('Unexpected physical request identity or state')
        wall = numeric(row['wall_seconds'])
        if marker:
            if (wall is not None or row['cache_state'] is not None or row.get('raw_response') is not None
                    or row.get('cost_usd') is not None or row['technical_complete'] is not False):
                raise ValueError('Unobserved interruption measurements must remain unknown')
        elif wall is None:
            raise ValueError('Completed request must retain wall time')
        timings = {}
        if bound_generation:
            origin = row['origin']['kind']
            if pinned_a and origin != 'a4_observation':
                raise ValueError('Pinned A costs require an A4 observation')
            request_wall = numeric(row.get('request_wall_seconds'))
            retention_wall = numeric(row.get('observation_retention_wall_seconds'))
            if origin == ('a4_observation' if pinned_a else 'continuation_observation'):
                if request_wall is None or retention_wall is None:
                    raise ValueError('New observation must retain measured request and retention intervals')
            elif origin not in ('r1_observation', 'unobserved_interruption'):
                raise ValueError('Unknown observation producer')
            elif request_wall is not None or retention_wall is not None:
                raise ValueError('Do not invent missing legacy or interruption timing intervals')
            timings = {'recorded_generation_wall_seconds': wall, 'request_wall_seconds': request_wall,
                       'observation_retention_wall_seconds': retention_wall}
        raw = row.get('raw_response')
        raw = raw if isinstance(raw, dict) else {}
        measured = {field: numeric(raw.get(field), integer=True) for field in RAW_FIELDS}
        observations.append({**{k: row[k] for k in ('case_id', 'config_id', 'repetition',
            'seed', 'cache_state', 'technical_complete')},
            **(timings if bound_generation else {'request_wall_seconds': wall}),
            'unobserved_intent': marker, 'response_observed': row.get('raw_response') is not None,
            **({'origin_kind': row['origin']['kind']} if bound_generation else {}),
            'reported_cost_usd': numeric(row.get('cost_usd')), **measured})
    cases = {row['case_id'] for row in observations}
    expected = {(cid, arm, rep) for cid in cases for arm in contract['arms'] for rep in range(3)}
    if len(cases) != 36 or len(rows) != contract['jobs'] or seen != expected:
        raise ValueError('Complete fixed physical generation factorial required')

    def group(items):
        return {**({'planned_outcomes': len(items),
            'observed_response_rows': sum(not r['unobserved_intent'] for r in items),
            'raw_service_responses_observed': sum(r['response_observed'] for r in items),
            'unobserved_intent_slots': sum(r['unobserved_intent'] for r in items)}
            if bound_generation else {'physical_requests': len(items)}),
            'distinct_questions': len({r['case_id'] for r in items}),
            'technical_successes': sum(r['technical_complete'] for r in items),
            'technical_failures': sum(not r['technical_complete'] for r in items),
            'measurements': {field: distribution([r[field] for r in items]) for field in
                ('request_wall_seconds', 'reported_cost_usd', *RAW_FIELDS,
                 *(('recorded_generation_wall_seconds', 'observation_retention_wall_seconds') if bound_generation else ()))}}

    return {'status': 'Verified', 'family': family,
        'scope': 'Measured generation component only', 'full_online_latency_measured': False,
        'held_out_test': False, 'background_load_controlled': False,
        'percentile_method': 'Linear interpolation at (n-1)*q over measured values',
        'units': {'request_wall_seconds': 'seconds', 'reported_cost_usd': 'USD if reported',
            **({'recorded_generation_wall_seconds': 'seconds', 'observation_retention_wall_seconds': 'seconds'}
               if bound_generation else {}),
            **{f: 'nanoseconds' if f.endswith('duration') else 'tokens' for f in RAW_FIELDS}},
        'all_requests': group(observations),
        'by_endpoint': {arm: group([r for r in observations if r['config_id'] == arm])
                        for arm in contract['arms']},
        'by_model_residency': {state: group([r for r in observations if (r['cache_state'] if r['cache_state'] is not None else 'unknown') == state])
                               for state in (('cold_load', 'resident', 'unknown') if continuation else ('cold_load', 'resident'))},
        **({('generation_accounting' if pinned_a else 'continuation_accounting'): context['counts'],
            'request_delivery_or_inference_confirmed_by_journal': False,
            'timing_boundaries_by_origin': {
                **({'a4_observation': 'Request interval ends immediately after request/helper returns. Retention measures initial validation and fsync capture. Recorded wall excludes that measured retention interval and ends before inspector, citations and final row write.'} if pinned_a else {
                'r1_observation': 'Recorded wall includes request/helper and parse until row construction; excludes inspector, citation metrics and final write. Separate HTTP and initial-retention intervals were not measured.',
                'continuation_observation': 'Request interval ends immediately after request/helper returns. Retention interval measures initial validation and fsync capture. Recorded wall includes request and parse until row construction, minus that measured retention interval; excludes inspector, citation metrics and final write.',
                'unobserved_interruption': 'No request, retention or generation wall interval was observed.'})},
            'by_observation_origin': {origin: group([r for r in observations if r['origin_kind'] == origin])
                for origin in (('a4_observation',) if pinned_a else ('r1_observation', 'continuation_observation', 'unobserved_interruption'))}}
            if bound_generation else {}),
        ('outcome_slots' if bound_generation else 'observations'): observations,
        'limitations': [
            'Training, retrieval, ranking, selector, verification and scheduling costs are excluded.',
            'Failures stay in denominators; unavailable counters and billed cost remain unknown.',
            'An inherited unobserved intent is a planned outcome, not proof of dispatch, inference or cost.',
            'Measured sums exclude missing observations and do not establish complete-run totals.',
            'Sum of request durations is not experiment elapsed time or full online latency.',
            'HTTP/helper wall time includes transport and decoding, not pure model service latency.',
            'R2 timing boundaries differ by observation origin; no inherited interval is reconstructed.',
            'Residency before a request does not imply absence of prompt caching.',
            'Generation repetitions and training seeds are not independent question samples.',
            'A-OFF physical requests are counted once across primary and descriptive arms.',
            'No causal savings, hardware amortization or matched compute budget is inferred.']}


def execute(family, preparation, preparation_pin, replay, replay_pin, output):
    if output.exists():
        raise FileExistsError('Preserve prior measurement report')
    context = load_complete(family, preparation, preparation_pin, replay, replay_pin)
    result = summarize(family, list(context['rows'].values()), context)
    result['inputs'] = {'preparation': str(preparation.resolve()),
        'preparation_pin': preparation_pin, 'replay': str(replay.resolve()),
        'replay_pin': replay_pin, 'run_hash': context['run_hash'],
        'generation_validation_runtime': context['validation_runtime']}
    result['code'] = capture_code(output, Path(__file__))
    atomic_json(output / 'summary.json', result)
    atomic_json(output / 'freeze.json', {'files': {p.relative_to(output).as_posix(): sha256(p)
        for p in sorted(output.rglob('*')) if p.is_file() and p.name != 'freeze.json'}})
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--family', choices=('R', 'A'), required=True)
    for name in ('preparation', 'replay', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    for name in ('preparation-pin', 'replay-pin'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args()
    result = execute(args.family, args.preparation, args.preparation_pin,
                     args.replay, args.replay_pin, args.output)
    print(json.dumps(result['all_requests']))
