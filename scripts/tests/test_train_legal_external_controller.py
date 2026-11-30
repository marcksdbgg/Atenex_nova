import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import test_train_legal_controller_baselines as fixtures
import train_legal_external_controller as module
from test_train_legal_controller_baselines import vector


@pytest.fixture
def data():
    return fixtures.data.__wrapped__()


@pytest.fixture
def design():
    return fixtures.design.__wrapped__()


@pytest.fixture
def ext():
    result = {'schema': 'legal-external-controller-adaptation-v1', 'family_order': list(module.FAMILIES),
            'families': {f: {'fixed': {}, 'grid': [{'candidate': 0}, {'candidate': 1}]} for f in module.FAMILIES},
            'seeds': [418, 419, 420], 'threads': 1, 'replication': False,
            'maximum_candidate_fits': 39, 'variant': 'C-EXT-SKLEARN6'}
    result['families']['logit']['grid'].append({'candidate': 2})
    return result


class FakeModel:
    def __init__(self, depth, ids):
        self.depth = depth
        self.metadata = {'fit_case_ids': ids}

    def probabilities(self, features):
        return [[float(d == self.depth) for d in module.base.DEPTHS] for _ in features]


def spy(calls):
    def fit(family, params, seed, design, features, targets, ids):
        calls.append(copy.deepcopy((family, params, seed, features, targets, ids)))
        return FakeModel(100 if params['candidate'] else 20, ids)
    return fit


def test_probability_alignment_and_soft_ties():
    assert module.align_probabilities([100, 0], [[.8, .2]], 1) == [[.2, 0., 0., .8]]
    assert module.decisions(module.soft_vote([[1., 0., 0., 0.]], [[0., 0., 0., 1.]])) == [0]


@pytest.mark.parametrize('classes,values,count', [([0, 0], [[.5, .5]], 1), ([False], [[1.]], 1),
    ([0], [[float('nan')]], 1), ([20], [[1.1]], 1), ([50], [[.1]], 1), ([0], [[1.]], 2)])
def test_bad_probabilities_rejected(classes, values, count):
    with pytest.raises(ValueError):
        module.align_probabilities(classes, values, count)


def test_ensemble_uses_distinct_families_and_frozen_ties(data, design, ext):
    calls = []
    result = module.run(data, design, ext, spy(calls))
    for controller in result['controllers']:
        assert [(c['family'], c['grid_index']) for c in controller['selected']] == [('logit', 1), ('knn', 1)]
        assert all(row['depth'] == 100 for row in controller['rows'])
    assert len(calls) == 39
    assert result['teacher_evaluated'] is False
    assert result['training_executed'] is False  # Injected synthetic fitter.


def test_tuning_and_teacher_features_never_fit(data, design, ext):
    calls = []
    module.run(data, design, ext, spy(calls))
    changed = copy.deepcopy(data)
    changed['features']['h'] = {'forbidden': 'teacher'}
    changed['features']['v0'] = vector(100000)
    again = []
    result = module.run(changed, design, ext, spy(again))
    assert calls == again
    assert result['fit_case_ids'] == ['t0', 't1', 't2', 't3']
    assert all(row['case_id'] != 'h' for c in result['controllers'] for row in c['rows'])


def test_selection_changes_without_refit_when_tuning_outcomes_change(data, design, ext):
    calls = []
    first = module.run(data, design, ext, spy(calls))
    for model in module.base.MODELS:
        for cid in ('v0', 'v1'):
            data['results'][model][cid, 20]['coverage'] = {'cc': True, 'cei': 1.}
    again = []
    second = module.run(data, design, ext, spy(again))
    assert calls == again
    assert first['controllers'][0]['selected'][0]['grid_index'] == 1
    assert second['controllers'][0]['selected'][0]['grid_index'] == 0


def test_failed_fits_are_not_training_and_do_not_substitute(data, design, ext, monkeypatch):
    def fail(*args):
        raise RuntimeError('pre-fit failure')
    monkeypatch.setattr(module, 'fit_model', fail)
    result = module.run(data, design, ext)
    assert result['training_attempted'] is True and result['training_executed'] is False
    assert result['fits_returned_successfully'] == 0
    assert all(c['status'] == 'fewer_than_two_usable_families' for c in result['controllers'])
    assert all(r['coverage']['cc'] is None for c in result['controllers'] for r in c['rows'])


def test_only_one_family_does_not_become_an_ensemble(data, design, ext):
    def only_logit(family, params, seed, design, features, targets, ids):
        if family != 'logit':
            raise RuntimeError('family unavailable')
        return FakeModel(100, ids)
    result = module.run(data, design, ext, only_logit)
    assert all(len(c['selected']) == 1 and c['status'] == 'fewer_than_two_usable_families'
               for c in result['controllers'])


@pytest.mark.parametrize('family,params', [('logit', {'max_iter': 30}), ('knn', {'n_neighbors': 3}),
    ('mlp', {'hidden_layer_sizes': [4], 'max_iter': 5, 'early_stopping': False}),
    ('decision_tree', {'max_depth': 3}), ('gradient_boosting', {'n_estimators': 5}),
    ('random_forest', {'n_estimators': 5, 'n_jobs': 1})])
def test_six_real_estimators_small_synthetic_smoke(design, family, params):
    features = [vector(i) for i in range(20)]
    fitted = module.fit_model(family, params, 418, design, features, list(module.base.DEPTHS) * 5,
                              [f't{i}' for i in range(20)])
    before = copy.deepcopy(fitted.metadata)
    assert len(fitted.probabilities([vector(10000)])) == 1
    assert fitted.metadata == before
    assert len(fitted.metadata['active_columns']) == 19
    assert fitted.metadata['scaler_mean'][0] == 9.5


def test_grid_budget_must_equal_declared_before_any_fit(data, design, ext):
    ext['families']['logit']['grid'].append({'candidate': 3})
    calls = []
    with pytest.raises(ValueError, match='Unsupported'):
        module.run(data, design, ext, spy(calls))
    assert calls == []


@pytest.mark.parametrize('label', [False, 20.9, 20.0])
def test_classifier_probability_labels_cannot_be_coerced(label):
    import numpy as np

    class Classifier:
        classes_ = (label,)

    class Pipeline:
        def __getitem__(self, key):
            return Classifier()

        def predict_proba(self, matrix):
            return np.array([[1.]])

    model = module.ProbabilityModel(Pipeline(), ['x'], {})
    with pytest.raises(ValueError, match='exact integer'):
        model.probabilities([{'x': 1}])
