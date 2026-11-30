import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aggregate_legal_additional_reviews import OUTCOMES
from aggregate_legal_controller_attribution import evaluate
from prepare_legal_controller_response_attribution import EXPECTED


@pytest.fixture
def data():
    physical, mappings = [], []
    for q in range(36):
        for depth in (0, 20, 50, 100):
            for rep in range(3):
                physical.append({'provenance': {'case_id': str(q), 'action_depth': depth, 'rep': rep,
                    'answerability': 'answerable' if q < 30 else 'insufficient', 'sha256': f'{q}-{depth}-{rep}'},
                    **{f: (f != 'material_error') for f in OUTCOMES}})
        for controller, seed in sorted(EXPECTED, key=str):
            depth = 100 if controller == 'C-ALWAYS' else 0
            for rep in range(3):
                mappings.append({'controller': controller, 'training_seed': seed, 'case_id': str(q),
                    'action_depth': depth, 'generation_repetition': rep, 'generation_seed': 418+rep,
                    'physical_response_relative_path': f'responses/BGE-DEPTH{depth}/{q}-r{rep}.json'})
    return mappings, physical


def family(result, name):
    return next(f for f in result['family_metrics'] if f['controller'] == name)


def test_shared_rows_do_not_increase_question_denominator(data):
    result = evaluate(*data)
    assert result['mapped_policy_outputs'] == 1728
    assert result['physical_outputs'] == 432
    assert result['unique_physical_outputs_selected'] == 216
    ft = family(result, 'C-LAYA-FT')
    assert ft['training_seeds'] == [418, 419, 420]
    assert ft['comparison_vs_always']['answerable']['questions'] == 30
    assert ft['comparison_vs_always']['answerable']['confidence_interval'] is None


def test_generation_replicates_averaged_within_question(data):
    data[1][0]['deployment_success'] = False
    result = evaluate(*data)
    ft = family(result, 'C-LAYA-FT')
    assert ft['per_question_deployment_means_across_training_seeds']['0'] == pytest.approx(2/3)
    assert ft['comparison_vs_always']['answerable']['mean_paired_delta_vs_always'] == pytest.approx(-1/90)


def test_training_seed_and_generation_seed_are_distinct_axes(data):
    # Only one training condition selects the failing physical response.
    for row in data[0]:
        if row['controller'] == 'C-LAYA-FT' and row['training_seed'] in (419, 420):
            row['action_depth'] = 100
            row['physical_response_relative_path'] = f"responses/BGE-DEPTH100/{row['case_id']}-r{row['generation_repetition']}.json"
    data[1][0]['deployment_success'] = False
    ft = family(evaluate(*data), 'C-LAYA-FT')
    assert ft['per_question_deployment_means_across_training_seeds']['0'] == pytest.approx(8/9)
    assert ft['comparison_vs_always']['answerable']['mean_paired_delta_vs_always'] == pytest.approx(-1/270)


def test_unknown_not_dropped_or_replaced_with_failure(data):
    data[1][0]['deployment_success'] = None
    result = evaluate(*data)
    metric = family(result, 'C-LAYA-FT')['comparison_vs_always']['answerable']
    assert metric['questions'] == 30 and metric['unknown_question_pairs'] == 1
    assert metric['mean_deployment_success'] is None
    assert metric['mean_paired_delta_vs_always'] is None
    assert metric['status'] == 'not_computed'
    condition = next(c for c in result['condition_metrics'] if c['controller'] == 'C-LAYA-FT')
    assert condition['metrics_by_answerability']['answerable']['outcomes']['deployment_success']['unknown'] == 1


def test_technical_failure_does_not_erase_readable_legal_success(data):
    data[1][0]['technical_complete'] = False
    data[1][0]['deployment_success'] = False
    result = evaluate(*data)
    row = next(r for r in result['rows'] if r['controller'] == 'C-LAYA-ZS' and r['case_id'] == '0'
               and r['generation_repetition'] == 0)
    assert row['overall_supported_correct'] is True and row['deployment_success'] is False


@pytest.mark.parametrize('which', ['physical', 'policy'])
def test_missing_factorial_cell_rejected(data, which):
    data[1 if which == 'physical' else 0].pop()
    with pytest.raises(ValueError, match='factorial'):
        evaluate(*data)


@pytest.mark.parametrize('which', ['physical', 'policy'])
def test_duplicate_cell_rejected(data, which):
    rows = data[1 if which == 'physical' else 0]
    rows.append(copy.deepcopy(rows[0]))
    with pytest.raises(ValueError, match='[Dd]uplicate'):
        evaluate(*data)


@pytest.mark.parametrize('field,value', [('action_depth', False), ('generation_repetition', False),
                                        ('generation_seed', 999), ('generation_seed', 418.0),
                                        ('physical_response_relative_path', '../fake.json')])
def test_route_dimension_mutations_rejected(data, field, value):
    data[0][0][field] = value
    with pytest.raises(ValueError, match='route'):
        evaluate(*data)


def test_training_seed_float_does_not_alias_integer_condition(data):
    row = next(r for r in data[0] if r['training_seed'] == 418)
    row['training_seed'] = 418.0
    with pytest.raises(ValueError, match='route'):
        evaluate(*data)


def test_mixed_reference_labels_rejected(data):
    data[1][0]['provenance']['answerability'] = 'ambiguous'
    with pytest.raises(ValueError, match='answerability'):
        evaluate(*data)


def test_boolean_outcomes_are_not_integer_scores(data):
    data[1][0]['deployment_success'] = 1
    with pytest.raises(ValueError, match='judgments'):
        evaluate(*data)


@pytest.fixture
def committed_run(tmp_path, monkeypatch):
    import json

    import aggregate_legal_controller_attribution as module
    import prepare_legal_controller_response_attribution as preparation_module
    from prepare_legal_corpus import atomic_json, sha256
    from test_prepare_legal_controller_response_attribution import (
        inputs as routing_inputs,
    )
    results, assignments, jobs = routing_inputs.__wrapped__()
    experiments = tmp_path / 'experiments'
    attribution, preparation, catalog, replay = (experiments / n for n in ('attribution', 'preparation', 'catalog', 'replay'))
    split = experiments / 'split'
    atomic_json(split / 'split.json', {'assignments': assignments})
    atomic_json(preparation / 'manifest.json', {'split_root': str(split)})
    monkeypatch.setattr(module, 'load_jobs', lambda *_: ({}, jobs))
    manifest_inputs = {str(preparation / 'freeze.json'): 'prep-pin'}
    routes = {}
    def seal(path):
        atomic_json(path / 'freeze.json', {'files': {p.relative_to(path).as_posix(): sha256(p)
            for p in sorted(path.rglob('*')) if p.is_file() and p.name != 'freeze.json'}})
        return sha256(path / 'freeze.json')
    for kind, result in results.items():
        root = experiments / ('route-' + kind)
        atomic_json(root / 'results.json', result)
        pin = seal(root)
        routes[kind] = (root.name, pin)
        manifest_inputs[str(root / 'freeze.json')] = pin
    monkeypatch.setattr(preparation_module, 'ROUTES', routes)
    atomic_json(attribution / 'mappings.json', preparation_module.assemble(results, assignments, jobs))
    atomic_json(attribution / 'manifest.json', {'inputs': manifest_inputs})
    attribution_pin = seal(attribution)
    physical = []
    for job in jobs:
        physical.append({'provenance': {'case_id': job['case_id'], 'action_depth': job['action_depth'],
            'rep': job['repetition'], 'answerability': 'answerable', 'sha256': job['prompt_sha256']},
            **{f: f != 'material_error' for f in OUTCOMES}})
    relative = 'blind-review-batch-01/adjudication-v1.json'
    atomic_json(replay / relative, {'observed_outputs': physical})
    physical_body = {'adjudication_hashes': {relative: sha256(replay / relative)}}
    summary = experiments / 'physical.json'
    atomic_json(summary, physical_body)
    # Boundary stub: physical validation itself is covered by its own audited suite.
    monkeypatch.setattr(module, 'validate_physical', lambda *args: atomic_json(args[-1], physical_body))
    args = {'attribution': attribution, 'attribution_pin': attribution_pin,
        'preparation': preparation, 'preparation_pin': 'prep-pin', 'catalog': catalog, 'catalog_pin': 'catalog-pin',
        'replay': replay, 'physical_summary': summary, 'physical_pin': sha256(summary), 'output': tmp_path / 'result.json'}
    return module, args, seal, json, atomic_json, sha256


def test_committed_routes_join_all_outputs_through_wrapper(committed_run):
    module, args, _, json, _, _ = committed_run
    module.aggregate(**args)
    result = json.loads(args['output'].read_text())
    assert result['mapped_policy_outputs'] == 1728
    assert result['held_out_test'] is False and result['full_online_latency_measured'] is False
    assert len(result['condition_metrics']) == 16 and len(result['family_metrics']) == 8


def test_resealed_mapping_cannot_change_route_after_judgments(committed_run):
    module, args, seal, json, atomic_json, _ = committed_run
    path = args['attribution'] / 'mappings.json'
    rows = json.loads(path.read_text())
    rows[0]['action_depth'] = 50
    atomic_json(path, rows)
    args['attribution_pin'] = seal(args['attribution'])
    with pytest.raises(ValueError, match='Mappings differ'):
        module.aggregate(**args)
    assert not args['output'].exists()


@pytest.mark.parametrize('field', ['generation_seed', 'training_seed'])
def test_resealed_float_seed_mapping_rejected(committed_run, field):
    module, args, seal, json, atomic_json, _ = committed_run
    path = args['attribution'] / 'mappings.json'
    rows = json.loads(path.read_text())
    row = next(r for r in rows if r[field] is not None)
    row[field] = float(row[field])
    atomic_json(path, rows)
    args['attribution_pin'] = seal(args['attribution'])
    with pytest.raises(ValueError, match='Mappings differ'):
        module.aggregate(**args)
    assert not args['output'].exists()


def test_summary_pin_alone_does_not_replace_physical_validation(committed_run):
    module, args, _, json, atomic_json, sha256 = committed_run
    body = json.loads(args['physical_summary'].read_text())
    body['outputs'] = 1
    atomic_json(args['physical_summary'], body)
    args['physical_pin'] = sha256(args['physical_summary'])
    with pytest.raises(ValueError, match='not reproduced'):
        module.aggregate(**args)
    assert not args['output'].exists()


def test_changed_upstream_routing_output_is_rejected(committed_run):
    module, args, _, json, atomic_json, _ = committed_run
    path = args['attribution'].parent / 'route-tabular/results.json'
    body = json.loads(path.read_text()); body['controllers'][0]['rows'][0]['depth'] = 50
    atomic_json(path, body)
    with pytest.raises(ValueError):
        module.aggregate(**args)
    assert not args['output'].exists()
