"""C-EXT-SKLEARN6: external-feature soft-voting adaptation, not a paper replication."""

import argparse
import importlib.metadata
import json
import math
import statistics
import warnings
from numbers import Integral
from pathlib import Path

import train_legal_controller_baselines as base

FAMILIES = ('logit', 'knn', 'mlp', 'decision_tree', 'gradient_boosting', 'random_forest')


def validate_design(design):
    if (design['schema'] != 'legal-external-controller-adaptation-v1'
            or design['family_order'] != list(FAMILIES)
            or set(design['families']) != set(FAMILIES)
            or design['seeds'] != [418, 419, 420]
            or design['threads'] != 1 or design['replication'] is not False
            or type(design['maximum_candidate_fits']) is not int
            or design['maximum_candidate_fits'] != 39
            or len(design['seeds']) * sum(len(design['families'][f]['grid']) for f in FAMILIES) != 39):
        raise ValueError('Unsupported external-controller adaptation design')


def fit_model(family, params, seed, design, features, targets, ids):
    from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.neighbors import KNeighborsClassifier
    from sklearn.neural_network import MLPClassifier
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.tree import DecisionTreeClassifier
    from threadpoolctl import threadpool_limits

    classes = {'logit': LogisticRegression, 'knn': KNeighborsClassifier, 'mlp': MLPClassifier,
               'decision_tree': DecisionTreeClassifier, 'gradient_boosting': GradientBoostingClassifier,
               'random_forest': RandomForestClassifier}
    options = {**params}
    if family != 'knn':
        options['random_state'] = seed
    columns = [k for k in design['feature_names'] if any(row[k] is not None for row in features)]
    if not columns:
        raise ValueError('No active training features')
    matrix = [[math.nan if row[k] is None else row[k] for k in columns] for row in features]
    pipeline = Pipeline([('impute', SimpleImputer(strategy='median')), ('scale', StandardScaler()),
                         ('classifier', classes[family](**options))])
    with warnings.catch_warnings(record=True) as captured, threadpool_limits(limits=1):
        warnings.simplefilter('always')
        pipeline.fit(matrix, targets)
    metadata = {'fit_case_ids': ids, 'active_columns': columns,
                'imputer_statistics': pipeline['impute'].statistics_.tolist(),
                'scaler_mean': pipeline['scale'].mean_.tolist(),
                'scaler_scale': pipeline['scale'].scale_.tolist(),
                'fit_warnings': [{'category': w.category.__name__, 'message': str(w.message)} for w in captured]}
    return ProbabilityModel(pipeline, columns, metadata)


class ProbabilityModel:
    def __init__(self, pipeline, columns, metadata):
        self.pipeline, self.columns, self.metadata = pipeline, columns, metadata

    def probabilities(self, features):
        from threadpoolctl import threadpool_limits
        matrix = [[math.nan if row[k] is None else row[k] for k in self.columns] for row in features]
        with threadpool_limits(limits=1):
            values = self.pipeline.predict_proba(matrix).tolist()
        raw_classes = self.pipeline['classifier'].classes_
        if any(isinstance(c, bool) or not isinstance(c, Integral) for c in raw_classes):
            raise ValueError('Classifier classes must be exact integer action labels')
        classes = [int(c) for c in raw_classes]
        return align_probabilities(classes, values, len(features))


def align_probabilities(classes, values, expected_rows):
    if (not classes or any(type(c) is not int or c not in base.DEPTHS for c in classes)
            or len(set(classes)) != len(classes) or len(values) != expected_rows):
        raise ValueError('Probability class identity or row count differs')
    result = []
    for row in values:
        if (len(row) != len(classes) or any(not base.number(p) or not 0 <= p <= 1 for p in row)
                or not math.isclose(sum(row), 1, rel_tol=0, abs_tol=1e-7)):
            raise ValueError('Malformed probability vector')
        mapping = dict(zip(classes, row, strict=True))
        result.append([mapping.get(d, 0.) for d in base.DEPTHS])
    return result


def decisions(probabilities):
    checked = align_probabilities(list(base.DEPTHS), probabilities, len(probabilities))
    return [base.DEPTHS[max(range(4), key=lambda i: (row[i], -base.DEPTHS[i]))] for row in checked]


def soft_vote(first, second):
    if len(first) != len(second):
        raise ValueError('Ensemble row counts differ')
    first = align_probabilities(list(base.DEPTHS), first, len(first))
    second = align_probabilities(list(base.DEPTHS), second, len(first))
    return [[(a + b) / 2 for a, b in zip(x, y, strict=True)] for x, y in zip(first, second, strict=True)]


def run(data, tabular, design, fitter=None):
    validate_design(design)
    injected = fitter is not None
    fitter = fitter or fit_model
    selection = base.select_specialist(data)
    specialist = selection['model']
    ids = sorted(c for c, role in data['assignments'].items() if role in base.ROLES)
    targets, excluded = base.training_targets(data, specialist) if specialist else ({}, {})
    train_ids = sorted(targets)
    tuning_ids = sorted(c for c in ids if data['assignments'][c] == 'tuning_validation'
                        and data['labels'][c] == 'answerable' and specialist
                        and all(base.known(data['results'][specialist][c, d]) for d in base.DEPTHS))
    reason = ('specialist_unavailable' if not specialist else 'no_targets' if not train_ids
              else 'single_class' if len(set(targets.values())) < 2 else 'no_complete_tuning' if not tuning_ids
              else 'no_active_features' if not any(data['features'][c][k] is not None
                  for c in train_ids for k in tabular['feature_names']) else None)
    controllers = []
    attempts, fits = 0, 0
    for seed in design['seeds']:
        selected, candidates, failures, family_winners = [], [], [], []
        if not reason:
            for family_index, family in enumerate(FAMILIES):
                family_candidates = []
                for grid_index, grid in enumerate(design['families'][family]['grid']):
                    params = {**design['families'][family]['fixed'], **grid}
                    try:
                        attempts += 1
                        fitted = fitter(family, params, seed, tabular, [data['features'][c] for c in train_ids],
                                        [targets[c] for c in train_ids], train_ids)
                        fits += 1
                        probs = fitted.probabilities([data['features'][c] for c in tuning_ids])
                        if len(probs) != len(tuning_ids):
                            raise ValueError('Tuning prediction count differs')
                        predictions = decisions(probs)
                        rows = [data['results'][specialist][c, d] for c, d in zip(tuning_ids, predictions, strict=True)]
                        score = (sum(r['coverage']['cc'] for r in rows), statistics.mean(r['coverage']['cei'] for r in rows),
                                 -statistics.mean(predictions), -grid_index)
                        record = {'family': family, 'grid_index': grid_index, 'params': params,
                                  'tuning_cc_count': score[0], 'tuning_cei_mean': score[1],
                                  'tuning_mean_depth': -score[2], 'fit_metadata': fitted.metadata}
                        candidates.append(record)
                        family_candidates.append((score, fitted, record))
                    except Exception as exc:  # noqa: BLE001 - retain failures without substitution
                        failures.append({'family': family, 'grid_index': grid_index, 'error': f'{type(exc).__name__}: {exc}'})
                if family_candidates:
                    score, fitted, record = max(family_candidates, key=lambda x: x[0])
                    family_winners.append(((*score[:3], -family_index), fitted, record))
            selected = sorted(family_winners, key=lambda x: x[0], reverse=True)[:2]
        status = reason or ('evaluated' if len(selected) == 2 else 'fewer_than_two_usable_families')
        probabilities, predictions, error = None, [None] * len(ids), None
        if status == 'evaluated':
            try:
                vectors = [data['features'][c] for c in ids]
                first, second = [fitted.probabilities(vectors) for _, fitted, _ in selected]
                if len(first) != len(ids) or len(second) != len(ids):
                    raise ValueError('Final probability row count differs')
                probabilities = soft_vote(first, second)
                predictions = decisions(probabilities)
            except Exception as exc:  # noqa: BLE001 - failed rows remain explicit
                status, error = 'prediction_failed', f'{type(exc).__name__}: {exc}'
                probabilities, predictions = None, [None] * len(ids)
        rows = base.evaluate_predictions(data, specialist, ids, predictions)
        controllers.append({'controller': 'C-EXT', 'variant': design['variant'], 'seed': seed,
                            'status': status, 'error': error, 'rows': rows,
                            'metrics_by_role_and_answerability': base.summaries(rows),
                            'selected': [record for _, _, record in selected],
                            'candidate_scores': candidates, 'candidate_failures': failures,
                            'probability_class_order': list(base.DEPTHS), 'probabilities': probabilities})
    return {'status': 'Verified', 'variant': design['variant'], 'replication': False,
            'specialist_selection': selection, 'fit_case_ids': train_ids, 'tuning_case_ids': tuning_ids,
            'excluded_train_targets': excluded, 'controllers': controllers,
            'fit_attempts': attempts, 'fits_returned_successfully': fits,
            'training_attempted': not injected and attempts > 0, 'training_executed': not injected and fits > 0,
            'fitter_injected_for_test': injected, 'teacher_evaluated': False,
            'confidence_calibrated': False, 'held_out_test': False,
            'legal_correctness_measured': False, 'latency_or_money_savings': None}


def execute(design_root, design_pin, preparation, preparation_pin, observations, split, policy,
            bge, bge_pin, qwen, qwen_pin, output):
    if output.exists():
        raise FileExistsError('Preserve previous external-controller output')
    expected_code = {'code/scripts/' + p.name: p for p in (Path(__file__), Path(base.__file__))}
    files = base.pinned(design_root, design_pin, ('design.json', *expected_code))
    if any(files[name] != base.sha256(path) for name, path in expected_code.items()):
        raise ValueError('External-controller implementation differs from frozen preparation')
    design = json.loads((design_root / 'design.json').read_text())
    tabular, data = base.load_inputs(preparation, preparation_pin, observations, split, policy, bge, bge_pin, qwen, qwen_pin)
    if (design['input_pins'] != tabular['input_pins']
            or design['tabular_design_sha256'] != base.sha256(preparation / 'design.json')
            or importlib.metadata.version('scikit-learn') != tabular['sklearn_version_preflight']):
        raise ValueError('Input design or runtime differs')
    body = run(data, tabular, design)
    body.update(design_pin=design_pin, design_sha256=files['design.json'], preparation_pin=preparation_pin,
                action_evaluations=data['result_pins'], input_pins=data['input_pins'],
                reference_sha256=data['reference_sha256'], code_sha256=base.sha256(Path(__file__)))
    base.write_json(output / 'results.json', body)
    for path in (Path(__file__), Path(base.__file__)):
        target = output / 'code' / path.name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(path.read_bytes())
    base.write_json(output / 'freeze.json', {'status': 'Verified', 'files': {
        p.relative_to(output).as_posix(): base.sha256(p) for p in sorted(output.rglob('*')) if p.is_file()}})
    return body


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('design-root', 'preparation', 'observations', 'split', 'policy', 'bge', 'qwen', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    for name in ('design-pin', 'preparation-pin', 'bge-pin', 'qwen-pin'):
        parser.add_argument('--' + name, required=True)
    execute(**vars(parser.parse_args()))
