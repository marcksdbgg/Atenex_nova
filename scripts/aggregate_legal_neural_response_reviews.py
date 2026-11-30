"""Aggregate complete R/A reviews with repetitions and training seeds paired by query."""

import argparse
import itertools
from fractions import Fraction
from pathlib import Path

from aggregate_legal_additional_reviews import OUTCOMES, summarize
from legal_adjudication_integrity import (
    validate_batch_identity_and_controls,
    validate_citation_semantics,
    validate_citations_against_response,
    validate_claim_coverage,
    validate_control_citations,
    validate_judgment_types,
    validate_strict_sensitivity,
    verify_adjudication_freeze,
)
from legal_e0_baseline_review_context import (
    bind_reviewed_response,
    provided_passages,
    review_packet,
)
from legal_experiment_core import digest
from legal_neural_response_review_context import (
    load_catalog,
    load_complete,
    primary,
    profile,
    response_location,
    unobserved_problems,
    validate_identity,
    validate_unobserved_judgment,
)
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_rank_responses import capture_code
from run_legal_neural_rank_comparison import read


def mean_known(values):
    return None if not values or None in values else sum(values, Fraction()) / len(values)


def paired_summary(rows, cases, family):
    arms = profile(family)['arms']
    expected = {(cid, arm, rep) for cid in cases for arm in arms for rep in range(3)}
    if set(rows) != expected:
        raise ValueError('Complete physical review factorial required for paired means')
    groups = ({'LAYA-ZS': ['LAYA-ZS'],
               'BGE-FT': [f'BGE-FT-s{s}-e8' for s in (418, 419, 420)],
               'LAYA-FT': [f'LAYA-FT-s{s}-e8' for s in (418, 419, 420)]}
              if family == 'R' else {arm: [arm] for arm in arms})
    per_case, physical = {}, []
    for cid, case in cases.items():
        arm_means = {}
        for arm in arms:
            values = [rows[cid, arm, rep]['deployment_success'] for rep in range(3)]
            if any(v is not None and type(v) is not bool for v in values):
                raise ValueError('Reviewed outcomes must be bool or unknown')
            arm_means[arm] = mean_known([None if v is None else Fraction(int(v)) for v in values])
        means = {group: mean_known([arm_means[arm] for arm in configs]) for group, configs in groups.items()}
        per_case[cid] = means
        physical.append({'case_id': cid, 'answerability': case['answerability'],
            'per_endpoint_mean_exact': {k: str(v) if v is not None else None for k, v in arm_means.items()},
            'model_or_condition_mean_exact': {k: str(v) if v is not None else None for k, v in means.items()}})
    comparisons = {}
    for left, right in itertools.combinations(groups, 2):
        comparisons[right + '-minus-' + left] = {}
        for label in ('answerable', 'insufficient', 'ambiguous'):
            ids = [cid for cid, case in cases.items() if case['answerability'] == label]
            values = [None if per_case[cid][left] is None or per_case[cid][right] is None
                      else per_case[cid][right] - per_case[cid][left] for cid in ids]
            mean = mean_known(values)
            comparisons[right + '-minus-' + left][label] = {'questions': len(ids),
                'unknown_questions': sum(v is None for v in values),
                'mean_paired_delta_exact': str(mean) if mean is not None else None,
                'mean_paired_delta': float(mean) if mean is not None else None,
                'confidence_interval': None, 'status': 'descriptive_only' if mean is not None else 'not_computed'}
    return {'per_question': physical, 'comparisons': comparisons,
            'averaging': 'Generation repetitions within endpoint/query, then training seeds within model/query; unknowns not imputed.',
            'A_OFF_reused_as_secondary_control': family == 'A'}


def aggregate(family, preparation, preparation_pin, replay, replay_pin, catalog, reviews, output):
    if output.exists():
        raise FileExistsError('Preserve previous legal quality aggregate')
    context = load_complete(family, preparation, preparation_pin, replay, replay_pin)
    dataset, all_cases, _ = load_catalog(catalog, context['design'])
    expected = {(j['case_id'], j['config_id'], j['repetition']): j for j in context['jobs']}
    cases = {cid: all_cases[cid] for cid in sorted({key[0] for key in expected})}
    rows, controls, receipts, response_hashes = {}, [], {}, {}
    for path in sorted(reviews.glob('blind-review-batch-*/adjudication-v1.json')):
        batch = path.parent
        freeze_pin = verify_adjudication_freeze(path)
        adjudicated = read(path)
        if adjudicated.get('response_family') != family:
            raise ValueError('Mixed response families in review batches')
        for name, expected_hash in adjudicated['expected_inputs'].items():
            target = (batch / name).resolve()
            if not target.is_relative_to(batch.resolve()) or sha256(target) != expected_hash:
                raise ValueError('Changed or escaping adjudication input')
        if sha256(batch / 'coordinator-decisions-v1.json') != adjudicated['decisions_sha256']:
            raise ValueError('Adjudication decisions changed')
        packet = review_packet(adjudicated, batch)
        validate_batch_identity_and_controls(adjudicated, batch, primary)
        validate_control_citations(adjudicated, batch, dataset, catalog)
        receipts[batch.name] = {'adjudication_sha256': sha256(path), 'freeze_sha256': freeze_pin}
        controls.extend(adjudicated['control_checks'])
        for row in adjudicated['observed_outputs']:
            origin = row['provenance']
            key = (origin['case_id'], origin['config_id'], origin['rep'])
            if key not in expected or key in rows:
                raise ValueError('Duplicate or unexpected reviewed physical response')
            job = expected[key]
            path, name, committed = response_location(context, key, replay)
            if (Path(origin['path']).resolve() != path.resolve()
                    or origin['sha256'] != committed
                    or origin.get('response_family') != family
                    or digest(origin.get('job_metadata')) != digest({k: job[k] for k in context['contract']['metadata']})):
                raise ValueError('Reviewed physical response or endpoint provenance differs')
            raw = context['rows'][key]
            body, _, problems = validate_identity(raw, job, context['run_hash'], family, context)
            envelope = read(Path(job['bundle_path']))
            if sha256(Path(job['bundle_path'])) != job['bundle_envelope_sha256']:
                raise ValueError('Reviewed evidence envelope changed')
            provided = provided_passages(envelope, dataset)
            # This binder's context slot is named evidence_rendered. A's actual
            # supplied context also contains its authenticated prefix/warnings.
            binding_envelope = {**envelope, 'evidence_rendered': envelope['context_rendered']} if family == 'A' else envelope
            bind_reviewed_response(row, raw, packet[row['review_id']], binding_envelope, provided,
                                   unobserved=unobserved_problems(problems))
            validate_judgment_types(row)
            if unobserved_problems(problems):
                validate_unobserved_judgment(row)
            validate_citations_against_response(row, body, provided)
            if (row['technical_complete'] is not (not problems) or row['technical_problems'] != problems
                    or row['overall_supported_correct'] is not primary(row)
                    or row['deployment_success'] is not (False if problems else row['overall_supported_correct'])):
                raise ValueError('Reviewed outcome differs from observed content or completion')
            case = cases[key[0]]
            if origin['answerability'] != case['answerability']:
                raise ValueError('Review answerability differs from reference')
            validate_claim_coverage(row, len(case['required_claims']))
            validate_citation_semantics(row)
            validate_strict_sensitivity(row)
            if any(row[k] is not None and type(row[k]) is not bool for k in OUTCOMES):
                raise ValueError('Outcome must be bool or unknown')
            rows[key] = row
            response_hashes[name] = committed
    if set(rows) != set(expected) or not controls or not all(c['pass'] for c in controls):
        raise ValueError('Incomplete reviewed factorial or missing/failed controls')
    arms = context['contract']['arms']
    metrics = {arm: {label: summarize([r for (cid, config, _), r in rows.items()
        if config == arm and cases[cid]['answerability'] == label])
        for label in ('answerable', 'insufficient', 'ambiguous')} for arm in arms}
    atomic_json(output, {'status': 'Verified', 'family': family,
        'generation_validation_runtime': context.get('validation_runtime'),
        'scope': 'Known-development response diagnostic, automated same-family double reviews and coordinator adjudication',
        'outputs': len(rows),
        **({('multilayer_accounting' if context['contract']['module'] == 'continue_legal_rank_responses_multilayer'
            else 'generation_accounting' if family == 'A' else 'continuation_accounting'):
            context['counts']} if 'counts' in context else {}),
        'distinct_questions': len(cases), 'metrics_by_answerability': metrics,
        'paired': paired_summary(rows, cases, family), 'controls_reused_excluded': len(controls),
        'preparation_pin': preparation_pin, 'replay_pin': replay_pin, 'catalog_pin': sha256(catalog / 'freeze.json'),
        'review_receipts': receipts, 'response_hashes': response_hashes,
        'code': capture_code(output.parent, Path(__file__), write=False),
        'complete_project': False, 'held_out': False, 'human_review': False,
        'limits': ['No superiority, sampling independence, confidence interval or significance claim.',
                   'Unknown judgments are not failures imputed for means; technical failure prevents deployment success.',
                   'R averages all three training seeds; A secondary conditions share the same physical A-OFF.',
                   'Reused original BGE response comparison requires separate exact-prompt equivalence validation.',
                   'Costs, legal applicability certification and second-generator replication are separate.']})
    return {'outputs': len(rows), 'sha256': sha256(output)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--family', choices=['R', 'A'], required=True)
    for field in ('preparation', 'replay', 'catalog', 'reviews', 'output'):
        parser.add_argument('--' + field, type=Path, required=True)
    for field in ('preparation-pin', 'replay-pin'):
        parser.add_argument('--' + field, required=True)
    print(aggregate(**vars(parser.parse_args())))
