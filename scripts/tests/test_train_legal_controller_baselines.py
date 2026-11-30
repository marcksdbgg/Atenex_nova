import copy
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import train_legal_controller_baselines as module

FEATURES = [
    "normative_version_count", "fact_date_resolved", "date_ambiguous", "pending_reference_count",
    "exception_count", "extraction_quality", "query_characters", "query_word_count",
    "numeric_date_pattern_count", "bm25_top_score", "bm25_top_margin", "bm25_score_std",
    "dense_top_score", "dense_top_margin", "dense_score_std", "hybrid_top_score",
    "hybrid_top_margin", "hybrid_score_std", "lexical_dense_jaccard_20",
    "lexical_dense_jaccard_50", "lexical_dense_jaccard_100", "candidate_count",
    "documentary_source_count", "candidate_characters", "evidence_tokens_consumed",
]


@pytest.fixture
def design():
    return {
        "schema": "legal-controller-baselines-design-v1", "depths": [0, 20, 50, 100],
        "seeds": [418, 419, 420], "threads": 1, "feature_names": FEATURES,
        "unobservable_features": FEATURES[:6],
        "role_counts": {"train": 4, "tuning_validation": 2, "teacher_validation": 1},
        "rules": {
            "missing_observed_rule_feature_depth": 100,
            "keep": {"lexical_dense_jaccard_20_min": .75, "lexical_dense_jaccard_50_min": .75,
                     "hybrid_top_margin_min": .005},
            "rerank20": {"lexical_dense_jaccard_20_min": .5, "lexical_dense_jaccard_50_min": .5,
                         "hybrid_top_margin_min": .001},
            "rerank50": {"lexical_dense_jaccard_100_min": .25}, "otherwise_depth": 100},
        "logit": {"fixed": {"solver": "lbfgs", "max_iter": 1000, "tol": .0001,
                              "class_weight": None}, "grid": [{"C": .1}, {"C": 1.}, {"C": 10.}]},
        "trees": {"fixed": {"max_iter": 100, "min_samples_leaf": 10,
                              "l2_regularization": 1., "early_stopping": False},
                  "grid": [{"learning_rate": .05, "max_leaf_nodes": 7},
                           {"learning_rate": .05, "max_leaf_nodes": 15}]},
    }


def vector(value):
    result = {k: None if i < 6 else float(value + i) for i, k in enumerate(FEATURES)}
    result.update(query_characters=float(value), lexical_dense_jaccard_20=.1,
                  lexical_dense_jaccard_50=.1, lexical_dense_jaccard_100=.1,
                  hybrid_top_margin=.0001)
    return result


@pytest.fixture
def data():
    assignments = {**{f"t{i}": "train" for i in range(4)}, "v0": "tuning_validation",
                   "v1": "tuning_validation", "h": "teacher_validation"}
    features = {c: vector(i) for i, c in enumerate(assignments)}
    results = {}
    for model in module.MODELS:
        rows = {}
        for cid, role in assignments.items():
            if role == "teacher_validation":
                continue
            threshold = [0, 20, 50, 100][int(cid[1])] if cid.startswith("t") else 100
            for depth in module.DEPTHS:
                cc = depth >= threshold
                rows[cid, depth] = {"case_id": cid, "role": role, "answerability": "answerable",
                                    "depth": depth, "coverage": {"cc": cc, "cei": 1. if cc else .5},
                                    "used_tokens": 12}
        results[model] = rows
    return {"assignments": assignments, "features": features, "results": results,
            "labels": {c: "answerable" for c, r in assignments.items() if r != "teacher_validation"}}


class SpyModel:
    def __init__(self, depth, ids):
        self.depth = depth
        self.metadata = {"fit_case_ids": ids}

    def predict(self, features):
        return [self.depth] * len(features)


def spy_fitter(calls):
    def fit(family, params, seed, design, features, targets, ids):
        calls.append(copy.deepcopy((family, params, seed, features, targets, ids)))
        depth = 100 if params.get("C") == 10. or params.get("max_leaf_nodes") == 15 else 20
        return SpyModel(depth, ids)
    return fit


def test_specialist_uses_tuning_only_and_bge_exact_tie(data):
    before = module.select_specialist(data)
    assert before["model"] == "BGE" and before["case_ids"] == ["v0", "v1"]
    for cid in ["t0", "t1", "t2", "t3"]:
        data["results"]["BGE"][cid, 100]["coverage"] = {"cc": False, "cei": 0.}
    assert module.select_specialist(data) == before
    data["results"]["BGE"]["v0", 100]["coverage"] = {"cc": False, "cei": .5}
    assert module.select_specialist(data)["model"] == "QWEN"


def test_targets_train_only_minimum_depth_tie_and_unknown_excluded(data):
    targets, excluded = module.training_targets(data, "BGE")
    assert targets == {"t0": 0, "t1": 20, "t2": 50, "t3": 100} and excluded == {}
    data["results"]["BGE"]["t1", 20]["coverage"] = {"cc": None, "cei": None}
    targets, excluded = module.training_targets(data, "BGE")
    assert "t1" not in targets and excluded == {"t1": "unknown_action_outcome"}


def test_teacher_and_tuning_features_never_reach_fit(data, design):
    calls = []
    first = module.run_controllers(data, design, spy_fitter(calls))
    changed = copy.deepcopy(data)
    changed["features"]["h"] = {"not even a vector": "must not be consulted"}
    for cid in ("v0", "v1"):
        changed["features"][cid] = vector(10**12)
    again = []
    second = module.run_controllers(changed, design, spy_fitter(again))
    assert calls == again
    assert first["specialist_selection"] == second["specialist_selection"]
    assert all(ids == ["t0", "t1", "t2", "t3"] for *_, ids in calls)
    assert all(r["role"] in module.ROLES and r["case_id"] != "h"
               for c in first["controllers"] for r in c["rows"])


def test_tuning_outcomes_select_parameters_without_refitting_on_tuning(data, design):
    calls = []
    first = module.run_controllers(data, design, spy_fitter(calls))
    assert next(c for c in first["controllers"] if c["controller"] == "C-LOGIT")["params"] == {"C": 10.}
    for model in module.MODELS:
        for cid in ("v0", "v1"):
            data["results"][model][cid, 20]["coverage"] = {"cc": True, "cei": 1.}
    again = []
    second = module.run_controllers(data, design, spy_fitter(again))
    assert calls == again
    assert next(c for c in second["controllers"] if c["controller"] == "C-LOGIT")["params"] == {"C": .1}


def test_unknown_selection_and_single_class_do_not_substitute_models(data, design):
    data["results"]["QWEN"]["v0", 100]["coverage"] = {"cc": None, "cei": None}
    calls = []
    result = module.run_controllers(data, design, spy_fitter(calls))
    assert result["specialist_selection"]["model"] is None and calls == []
    assert all(c["status"] == "specialist_unavailable" for c in result["controllers"])
    data["results"]["QWEN"]["v0", 100]["coverage"] = {"cc": True, "cei": 1.}
    for model in module.MODELS:
        for cid in ("t0", "t1", "t2", "t3"):
            for depth in module.DEPTHS:
                data["results"][model][cid, depth]["coverage"] = {"cc": True, "cei": 1.}
    result = module.run_controllers(data, design, spy_fitter(calls))
    learned = [c for c in result["controllers"] if c["seed"] is not None]
    assert len(learned) == 6 and calls == []
    assert all(c["status"] == "not_fitted_single_class" and all(r["depth"] is None for r in c["rows"])
               for c in learned)


def test_failed_candidates_and_unknown_metrics_stay_explicit(data, design):
    def fail(*args):
        raise RuntimeError("synthetic failure")
    result = module.run_controllers(data, design, fail)
    for controller in result["controllers"][2:]:
        assert controller["status"] == "not_fitted_all_candidates_failed"
        assert controller["candidate_failures"]
        metrics = controller["metrics_by_role_and_answerability"]["train"]["answerable"]
        assert metrics["cases"] == metrics["cc_unknown"] == 4 and metrics["cc_mean"] is None
        assert metrics["candidate_workload_mean"] is None


def test_pre_fit_failure_is_attempted_not_successful_training(data, design, monkeypatch):
    def fail(*args):
        raise RuntimeError("before estimator.fit")
    monkeypatch.setattr(module, "fit_scikit", fail)
    result = module.run_controllers(data, design)
    assert result["training_attempted"] is True
    assert result["training_executed"] is False
    assert result["fit_attempts"] == 15
    assert result["fits_returned_successfully"] == 0


def test_returned_fit_remains_recorded_when_prediction_fails(data, design, monkeypatch):
    class BadPredictor:
        def predict(self, features):
            raise RuntimeError("after fitting")
    monkeypatch.setattr(module, "fit_scikit", lambda *args: BadPredictor())
    result = module.run_controllers(data, design)
    assert result["training_attempted"] is True
    assert result["training_executed"] is True
    assert result["fits_returned_successfully"] == result["fit_attempts"] == 15
    assert all(c["status"] == "fit_completed_no_usable_candidate" for c in result["controllers"][2:])


@pytest.mark.parametrize("cc,cei", [(True, 0.), (True, .5), (False, 1.)])
def test_inconsistent_complete_and_partial_coverage_rejected(inputs, cc, cei):
    args = list(inputs)
    root = args[5]
    body = json.loads((root / "results.json").read_text())
    body["rows"][0]["coverage"] = {"cc": cc, "cei": cei}
    module.write_json(root / "results.json", body)
    args[6] = seal(root)
    with pytest.raises(ValueError, match="Invalid coverage"):
        module.load_inputs(*args)


def test_incomplete_tuning_is_logged_not_imputed_or_hidden(data, design):
    data["results"]["BGE"]["v0", 20]["coverage"] = {"cc": None, "cei": None}
    result = module.run_controllers(data, design, spy_fitter([]))
    assert result["tuning_objective_case_ids"] == ["v1"]
    assert result["excluded_tuning_cases"] == {"v0": "unknown_action_outcome"}
    assert result["source_outcome_unknowns"][0]["case_id"] == "v0"
    for controller in result["controllers"][2:]:
        assert controller["candidate_tuning_scores"]
        assert controller["tuning_case_ids"] == ["v1"]


def test_rules_are_fixed_and_unknown_observed_feature_uses_100(design):
    f = vector(0)
    assert module.rule_depth(f, design) == 100
    f.update(lexical_dense_jaccard_100=.3)
    assert module.rule_depth(f, design) == 50
    f.update(lexical_dense_jaccard_20=.6, lexical_dense_jaccard_50=.6, hybrid_top_margin=.002)
    assert module.rule_depth(f, design) == 20
    f.update(lexical_dense_jaccard_20=.8, lexical_dense_jaccard_50=.8, hybrid_top_margin=.01)
    assert module.rule_depth(f, design) == 0
    f["hybrid_top_margin"] = None
    assert module.rule_depth(f, design) == 100


@pytest.mark.parametrize("family", ["logit", "trees"])
def test_real_sklearn_tiny_smoke_train_statistics_only(design, family):
    pytest.importorskip("sklearn")
    features = [vector(i) for i in range(20)]
    features[0]["query_word_count"] = None
    fitted = module.fit_scikit(family, design[family]["grid"][0], 418, design,
                               features, list(module.DEPTHS) * 5, [f"t{i}" for i in range(20)])
    assert fitted.metadata["unavailable_all_null_train_columns"] == FEATURES[:6]
    assert len(fitted.metadata["active_columns"]) == 19
    assert set(fitted.metadata["classes"]) == set(module.DEPTHS)
    before = copy.deepcopy(fitted.metadata)
    assert all(x in module.DEPTHS for x in fitted.predict([vector(10**12)]))
    assert fitted.metadata == before
    index = fitted.metadata["active_columns"].index("query_characters")
    assert fitted.metadata["imputer_statistics"][index] == 9.5
    assert fitted.metadata["scaler_mean"][index] == 9.5


def seal(root):
    module.write_json(root / "freeze.json", {"files": {
        str(p.relative_to(root)): module.sha256(p) for p in root.rglob("*")
        if p.is_file() and p.name != "freeze.json"}})
    return module.sha256(root / "freeze.json")


@pytest.fixture
def inputs(tmp_path, data, design):
    obs, split, policy, preparation, bge, qwen = [tmp_path / n for n in
                                               ("obs", "split", "policy", "prep", "bge", "qwen")]
    reference = "a" * 64
    module.write_json(obs / "observations.json", {"schema": "legal-controller-observations-v1", "rows": [
        {"case_id": c, "features": f, "observation_hash": module.digest(f),
         "accounting": {"wall_seconds": 999}} for c, f in data["features"].items()]})
    module.write_json(obs / "manifest.json", {})
    op = seal(obs)
    module.write_json(split / "split.json", {"assignments": data["assignments"],
        "inputs": {"reference": reference}, "held_out_test_created": False})
    sp = seal(split)
    module.write_json(policy / "policy.json", {"observations_freeze_sha256": op,
        "split": {"root": str(split), "freeze_sha256": sp, "fit_role": "train",
                  "selection_role": "tuning_validation", "excluded_from_selection_and_controller_fit": "teacher_validation"},
        "specialist_selection": {"role": "tuning_validation"}, "target": {"role": "train"}})
    pp = seal(policy)
    design["input_pins"] = {"observations": op, "split": sp, "policy": pp}
    module.write_json(preparation / "design.json", design)
    module.write_json(preparation / "reference-binding.json", {"reference_sha256": reference})
    module.write_json(preparation / "implementation.json", {
        "train_script_sha256": module.sha256(Path(module.__file__)),
        "design_sha256": module.sha256(preparation / "design.json")})
    prep_pin = seal(preparation)
    pins = []
    for model, root in zip(module.MODELS, (bge, qwen), strict=True):
        actions = tmp_path / (model + "-actions")
        rows = copy.deepcopy(list(data["results"][model].values()))
        for row in rows:
            path = actions / f"{model}-DEPTH{row['depth']}/{row['case_id']}.json"
            module.write_json(path, {"fixture": row["case_id"], "depth": row["depth"]})
            row["bundle_sha256"] = module.sha256(path)
        ap = seal(actions)
        module.write_json(root / "results.json", {"status": "Verified", "model": model,
            "reference_sha256": reference, "split_pin": sp, "policy_pin": pp,
            "action_root": str(actions), "action_pin": ap, "rows": rows})
        pins.append(seal(root))
    return preparation, prep_pin, obs, split, policy, bge, pins[0], qwen, pins[1]


def test_pinned_full_inputs_have_same_cases_and_only_allowed_features(inputs):
    design, data = module.load_inputs(*inputs)
    assert len(data["results"]["BGE"]) == 24
    assert data["features"]["h"] is None
    assert set(data["features"]["t0"]) == set(design["feature_names"])
    assert module.select_specialist(data)["model"] == "BGE"


@pytest.mark.parametrize("defect", ["tamper", "missing_row", "duplicate", "teacher", "role",
                                    "depth_bool", "cc_integer_outside", "cc_float", "cei_bound", "reference", "policy",
                                    "missing_action_member"])
def test_invalid_membership_types_or_bindings_rejected(inputs, defect):
    module.load_inputs(*inputs)  # Positive complete fixture before each attack.
    args = list(inputs)
    root = args[5]
    body = json.loads((root / "results.json").read_text())
    if defect == "tamper":
        body["rows"][0]["used_tokens"] += 1
    elif defect == "missing_row":
        body["rows"].pop()
    elif defect == "duplicate":
        body["rows"].append(copy.deepcopy(body["rows"][0]))
    elif defect == "teacher":
        body["rows"][0].update(case_id="h", role="teacher_validation")
    elif defect == "role":
        body["rows"][0]["role"] = "tuning_validation"
    elif defect == "depth_bool":
        body["rows"][0]["depth"] = False
    elif defect == "cc_integer_outside":
        body["rows"][0]["coverage"]["cc"] = 2
    elif defect == "cc_float":
        body["rows"][0]["coverage"]["cc"] = 1.0
    elif defect == "cei_bound":
        body["rows"][0]["coverage"]["cei"] = 2.
    elif defect in ("reference", "policy"):
        body[defect + ("_sha256" if defect == "reference" else "_pin")] = "wrong"
    elif defect == "missing_action_member":
        actions = Path(body["action_root"])
        path = actions / f"BGE-DEPTH{body['rows'][0]['depth']}/{body['rows'][0]['case_id']}.json"
        path.unlink()
        body["action_pin"] = seal(actions)
        body["rows"][0].pop("bundle_sha256")
    module.write_json(root / "results.json", body)
    if defect != "tamper":
        args[6] = seal(root)
    with pytest.raises(ValueError):
        module.load_inputs(*args)


def test_outcome_failure_remains_unknown_not_negative(inputs):
    args = list(inputs)
    body = json.loads((args[5] / "results.json").read_text())
    body["rows"][1]["coverage"] = {"cc": None, "cei": None}
    body["rows"][1]["used_tokens"] = None
    module.write_json(args[5] / "results.json", body)
    args[6] = seal(args[5])
    _, data = module.load_inputs(*args)
    targets, excluded = module.training_targets(data, "BGE")
    assert "t0" not in targets and excluded["t0"] == "unknown_action_outcome"


def test_historical_integer_indicators_normalize_without_modifying_source(inputs):
    args = list(inputs)
    for index, pin_index in ((5, 6), (7, 8)):
        body = json.loads((args[index] / "results.json").read_text())
        for row in body["rows"]:
            row["coverage"]["cc"] = int(row["coverage"]["cc"])
        module.write_json(args[index] / "results.json", body)
        args[pin_index] = seal(args[index])
    before = {index: (args[index] / "results.json").read_bytes() for index in (5, 7)}
    _, data = module.load_inputs(*args)
    assert all(type(row["coverage"]["cc"]) is bool for rows in data["results"].values() for row in rows.values())
    assert module.training_targets(data, "BGE")[0] == {"t0": 0, "t1": 20, "t2": 50, "t3": 100}
    assert all((args[index] / "results.json").read_bytes() == content for index, content in before.items())


def test_nonanswerable_is_not_supervised_as_negative(inputs):
    args = list(inputs)
    for index, pin_index in ((5, 6), (7, 8)):
        body = json.loads((args[index] / "results.json").read_text())
        for row in body["rows"]:
            if row["case_id"] == "t3":
                row.update(answerability="insufficient", coverage={"cc": None, "cei": None})
        module.write_json(args[index] / "results.json", body)
        args[pin_index] = seal(args[index])
    _, data = module.load_inputs(*args)
    targets, excluded = module.training_targets(data, "BGE")
    assert "t3" not in targets and excluded["t3"] == "not_answerable"
