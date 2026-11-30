"""Fit frozen coverage-proxy controllers on known development roles only.

No generator, reranker, teacher evaluation or legal-correctness estimate is run.
The preparation pins the design before outcomes; execution requires both complete
independently pinned action evaluations. Nothing executes merely on import.
"""

import argparse
import hashlib
import importlib.metadata
import json
import math
import statistics
import warnings
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

DEPTHS = (0, 20, 50, 100)
MODELS = ("BGE", "QWEN")
ROLES = ("train", "tuning_validation")
LABELS = ("answerable", "insufficient", "ambiguous", "out_of_scope")


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def pinned(root, pin, required):
    if sha256(root / "freeze.json") != pin:
        raise ValueError("Caller freeze pin differs")
    files = json.loads((root / "freeze.json").read_text())["files"]
    if not set(required) <= files.keys():
        raise ValueError("Required frozen membership missing")
    for name, expected in files.items():
        path = (root / name).resolve()
        if not path.is_relative_to(root.resolve()) or sha256(path) != expected:
            raise ValueError("Frozen member changed or escaped root")
    return files


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def validate_design(design):
    if (design["schema"] != "legal-controller-baselines-design-v1"
            or design["depths"] != list(DEPTHS) or design["seeds"] != [418, 419, 420]
            or len(design["feature_names"]) != 25 or len(set(design["feature_names"])) != 25
            or len(design["unobservable_features"]) != 6
            or not set(design["unobservable_features"]) <= set(design["feature_names"])
            or set(design["role_counts"]) != {*ROLES, "teacher_validation"}
            or any(type(v) is not int or v < 1 for v in design["role_counts"].values())
            or design["threads"] != 1):
        raise ValueError("Unsupported frozen design")


def validate_result(result, model, assignments, reference_pin, split_pin, policy_pin):
    eligible = {cid for cid, role in assignments.items() if role in ROLES}
    if (result["status"] != "Verified" or result["model"] != model
            or result["reference_sha256"] != reference_pin
            or result["split_pin"] != split_pin or result["policy_pin"] != policy_pin):
        raise ValueError("Action evaluation identity or provenance differs")
    indexed, labels = {}, {}
    for row in result["rows"]:
        cid, depth = row["case_id"], row["depth"]
        if (cid not in eligible or row["role"] != assignments[cid]
                or type(depth) is not int or depth not in DEPTHS
                or (cid, depth) in indexed or row["answerability"] not in LABELS):
            raise ValueError("Unexpected/duplicate action row, role or depth")
        if cid in labels and labels[cid] != row["answerability"]:
            raise ValueError("Answerability changes across actions")
        labels[cid] = row["answerability"]
        cc, cei = row["coverage"]["cc"], row["coverage"]["cei"]
        # Historical interval evaluators emit exact 0/1 integers. Normalize only
        # those serialized indicator values; floats and arbitrary integers fail.
        if type(cc) is int and cc in (0, 1):
            cc = bool(cc)
        if ((cc is not None and type(cc) is not bool)
                or (cei is not None and (not number(cei) or not 0 <= cei <= 1))
                or (type(cc) is bool and number(cei) and cc != (cei == 1))
                or (row["answerability"] != "answerable" and (cc is not None or cei is not None))
                or (row["used_tokens"] is not None and
                    (type(row["used_tokens"]) is not int or not 0 <= row["used_tokens"] <= 3000))):
            raise ValueError("Invalid coverage/unknown/token types or bounds")
        indexed[cid, depth] = {**row, "coverage": {**row["coverage"], "cc": cc}}
    if set(indexed) != {(cid, depth) for cid in eligible for depth in DEPTHS}:
        raise ValueError("Incomplete action factorial")
    return indexed, labels


def load_inputs(preparation, preparation_pin, observations, split, policy,
                bge, bge_pin, qwen, qwen_pin):
    files = pinned(preparation, preparation_pin,
                   ("design.json", "implementation.json", "reference-binding.json"))
    implementation = json.loads((preparation / "implementation.json").read_text())
    if sha256(Path(__file__)) != implementation["train_script_sha256"]:
        raise ValueError("Executing implementation differs from reviewed preparation")
    design = json.loads((preparation / "design.json").read_text())
    validate_design(design)
    if files["design.json"] != implementation["design_sha256"]:
        raise ValueError("Implementation/design binding differs")
    reference = json.loads((preparation / "reference-binding.json").read_text())["reference_sha256"]
    pins = design["input_pins"]
    pinned(observations, pins["observations"], ("observations.json", "manifest.json"))
    pinned(split, pins["split"], ("split.json",))
    pinned(policy, pins["policy"], ("policy.json",))
    partition = json.loads((split / "split.json").read_text())
    policy_data = json.loads((policy / "policy.json").read_text())
    assignments = partition["assignments"]
    if (Counter(assignments.values()) != Counter(design["role_counts"])
            or partition["held_out_test_created"] is not False
            or reference not in partition["inputs"].values()
            or policy_data["observations_freeze_sha256"] != pins["observations"]
            or policy_data["split"]["freeze_sha256"] != pins["split"]
            or Path(policy_data["split"]["root"]).resolve() != split.resolve()
            or policy_data["split"]["fit_role"] != "train"
            or policy_data["split"]["selection_role"] != "tuning_validation"
            or policy_data["split"]["excluded_from_selection_and_controller_fit"] != "teacher_validation"
            or policy_data["specialist_selection"]["role"] != "tuning_validation"
            or policy_data["target"]["role"] != "train"):
        raise ValueError("Split/reference/policy binding differs")
    observed = json.loads((observations / "observations.json").read_text())
    if observed["schema"] != "legal-controller-observations-v1":
        raise ValueError("Observation schema differs")
    features = {}
    for row in observed["rows"]:
        cid, vector = row["case_id"], row["features"]
        if (cid not in assignments or cid in features
                or set(vector) != set(design["feature_names"])
                or row["observation_hash"] != digest(vector)):
            raise ValueError("Observation membership, schema or hash differs")
        if assignments[cid] in ROLES:
            if (any(v is not None and not number(v) for v in vector.values())
                    or any(vector[k] is not None for k in design["unobservable_features"])):
                raise ValueError("Observed values or unobservable legal metadata differ")
            features[cid] = vector
        else:
            features[cid] = None  # Teacher values never reach a vector, model or evaluator.
    if set(features) != set(assignments):
        raise ValueError("Observation case universe differs")
    results, labels, result_pins = {}, None, {}
    for model, root, pin in (("BGE", bge, bge_pin), ("QWEN", qwen, qwen_pin)):
        pinned(root, pin, ("results.json",))
        body = json.loads((root / "results.json").read_text())
        rows, current_labels = validate_result(body, model, assignments, reference,
                                              pins["split"], pins["policy"])
        action_root = Path(body["action_root"])
        action_files = pinned(action_root, body["action_pin"], ())
        for (cid, depth), row in rows.items():
            name = f"{model}-DEPTH{depth}/{cid}.json"
            if (name not in action_files or not isinstance(row.get("bundle_sha256"), str)
                    or action_files[name] != row["bundle_sha256"]):
                raise ValueError("Evaluated action bundle is not pinned")
        if labels is not None and labels != current_labels:
            raise ValueError("Models evaluated different case labels")
        labels = current_labels
        results[model] = rows
        result_pins[model] = {"root": str(root.resolve()), "freeze_sha256": pin,
                              "action_root": str(action_root.resolve()), "action_pin": body["action_pin"]}
    for cid in labels:
        a, b = (results[m][cid, 0] for m in MODELS)
        if digest([a["coverage"], a["used_tokens"]]) != digest([b["coverage"], b["used_tokens"]]):
            raise ValueError("KEEP outcomes differ between the original-pool profiles")
    return design, {"assignments": assignments, "features": features,
                    "results": results, "labels": labels, "result_pins": result_pins,
                    "reference_sha256": reference, "input_pins": pins}


def known(row):
    return type(row["coverage"]["cc"]) is bool and number(row["coverage"]["cei"])


def select_specialist(data):
    ids = sorted(c for c, role in data["assignments"].items()
                 if role == "tuning_validation" and data["labels"][c] == "answerable")
    if not ids:
        return {"model": None, "status": "unavailable_no_answerable_tuning", "case_ids": []}
    missing = {m: [c for c in ids if not known(data["results"][m][c, 100])] for m in MODELS}
    metrics = {}
    for model in MODELS:
        rows = [data["results"][model][c, 100] for c in ids]
        metrics[model] = {"cases": len(ids), "unknown_case_ids": missing[model],
                          "cc_count": None if missing[model] else sum(r["coverage"]["cc"] for r in rows),
                          "cei_mean": None if missing[model] else statistics.mean(r["coverage"]["cei"] for r in rows)}
    if any(missing.values()):
        return {"model": None, "status": "unavailable_unknown_tuning100", "case_ids": ids, "metrics": metrics}
    chosen = max(MODELS, key=lambda m: (metrics[m]["cc_count"], metrics[m]["cei_mean"], m == "BGE"))
    return {"model": chosen, "status": "provisional_coverage_only", "case_ids": ids, "metrics": metrics}


def training_targets(data, model):
    targets, excluded = {}, {}
    for cid, role in sorted(data["assignments"].items()):
        if role != "train":
            continue
        if data["labels"][cid] != "answerable":
            excluded[cid] = "not_answerable"
        elif not all(known(data["results"][model][cid, d]) for d in DEPTHS):
            excluded[cid] = "unknown_action_outcome"
        else:
            targets[cid] = max(DEPTHS, key=lambda d: (data["results"][model][cid, d]["coverage"]["cc"],
                                                      data["results"][model][cid, d]["coverage"]["cei"], -d))
    return targets, excluded


def rule_depth(features, design):
    rules = design["rules"]
    names = ("lexical_dense_jaccard_20", "lexical_dense_jaccard_50",
             "lexical_dense_jaccard_100", "hybrid_top_margin")
    if any(features[n] is None for n in names):
        return rules["missing_observed_rule_feature_depth"]
    for branch, depth in (("keep", 0), ("rerank20", 20), ("rerank50", 50)):
        if all(features[k.removesuffix("_min")] >= threshold
               for k, threshold in rules[branch].items()):
            return depth
    return rules["otherwise_depth"]


def make_estimator(family, params, seed, design):
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    factory = {"logit": LogisticRegression, "trees": HistGradientBoostingClassifier}[family]
    estimator = factory(**design[family]["fixed"], **params, random_state=seed)
    return Pipeline([("impute", SimpleImputer(strategy="median")),
                     ("scale", StandardScaler()), ("classifier", estimator)])


class FittedController:
    def __init__(self, pipeline, columns, metadata):
        self.pipeline, self.columns, self.metadata = pipeline, columns, metadata

    def predict(self, features):
        from threadpoolctl import threadpool_limits
        matrix = [[math.nan if row[k] is None else row[k] for k in self.columns] for row in features]
        with threadpool_limits(limits=1):
            predictions = [int(x) for x in self.pipeline.predict(matrix)]
        if any(x not in DEPTHS for x in predictions):
            raise ValueError("Estimator predicted an unknown action")
        return predictions


def fit_scikit(family, params, seed, design, train_features, targets, train_ids):
    from threadpoolctl import threadpool_limits
    columns = [k for k in design["feature_names"] if any(row[k] is not None for row in train_features)]
    if not columns:
        raise ValueError("No observed training features")
    matrix = [[math.nan if row[k] is None else row[k] for k in columns] for row in train_features]
    pipeline = make_estimator(family, params, seed, design)
    with warnings.catch_warnings(record=True) as captured, threadpool_limits(limits=1):
        warnings.simplefilter("always")
        pipeline.fit(matrix, targets)
    metadata = {"fit_case_ids": train_ids, "active_columns": columns,
                "unavailable_all_null_train_columns": [k for k in design["feature_names"] if k not in columns],
                "imputer_statistics": pipeline["impute"].statistics_.tolist(),
                "scaler_mean": pipeline["scale"].mean_.tolist(),
                "scaler_scale": pipeline["scale"].scale_.tolist(),
                "classes": pipeline["classifier"].classes_.tolist(),
                "fit_warnings": [{"category": w.category.__name__, "message": str(w.message)}
                                 for w in captured]}
    return FittedController(pipeline, columns, metadata)


def summaries(rows):
    result = {}
    for role in ROLES:
        result[role] = {}
        for label in LABELS:
            selected = [r for r in rows if r["role"] == role and r["answerability"] == label]
            cc, cei, work = ([r["coverage"]["cc"] for r in selected],
                             [r["coverage"]["cei"] for r in selected], [r["depth"] for r in selected])
            result[role][label] = {
                "cases": len(selected), "cc_true": sum(x is True for x in cc),
                "cc_false": sum(x is False for x in cc), "cc_unknown": sum(x is None for x in cc),
                "cc_mean": None if not cc or None in cc else statistics.mean(cc),
                "cei_unknown": sum(x is None for x in cei),
                "cei_mean": None if not cei or None in cei else statistics.mean(cei),
                "candidate_workload_unknown": sum(x is None for x in work),
                "candidate_workload_mean": None if not work or None in work else statistics.mean(work),
                "candidate_workload_total": None if None in work else sum(work)}
    return result


def evaluate_predictions(data, model, ids, predictions):
    rows = []
    for cid, depth in zip(ids, predictions, strict=True):
        if depth is not None and (type(depth) is not int or depth not in DEPTHS):
            raise ValueError("Invalid controller action")
        outcome = data["results"][model][cid, depth] if depth is not None and model is not None else None
        rows.append({"case_id": cid, "role": data["assignments"][cid],
                     "answerability": data["labels"][cid], "depth": depth,
                     "coverage": {"cc": None, "cei": None} if outcome is None else outcome["coverage"],
                     "used_tokens": None if outcome is None else outcome["used_tokens"]})
    return rows


def run_controllers(data, design, fitter=None):
    validate_design(design)
    injected = fitter is not None
    fitter = fitter or fit_scikit
    selection = select_specialist(data)
    model = selection["model"]
    ids = sorted(c for c, role in data["assignments"].items() if role in ROLES)
    controllers, target_map, excluded = [], {}, {}
    fit_attempts, fits_returned = 0, 0

    def record(name, seed, status, predictions, **extra):
        rows = evaluate_predictions(data, model, ids, predictions)
        controllers.append({"controller": name, "seed": seed, "status": status,
                            "rows": rows, "metrics_by_role_and_answerability": summaries(rows), **extra})

    for name in ("C-ALWAYS", "C-RULES"):
        predictions = ([100 if name == "C-ALWAYS" else rule_depth(data["features"][cid], design) for cid in ids]
                       if model is not None else [None] * len(ids))
        record(name, None, "evaluated" if model else "specialist_unavailable", predictions)
    if model is not None:
        target_map, excluded = training_targets(data, model)
    train_ids = sorted(target_map)
    tune_ids = sorted(c for c in ids if data["assignments"][c] == "tuning_validation"
                      and data["labels"][c] == "answerable" and model is not None
                      and all(known(data["results"][model][c, d]) for d in DEPTHS))
    excluded_tuning = {c: ("specialist_unavailable" if model is None else "not_answerable"
                          if data["labels"][c] != "answerable" else "unknown_action_outcome")
                       for c in ids if data["assignments"][c] == "tuning_validation" and c not in tune_ids}
    for family, name in (("logit", "C-LOGIT"), ("trees", "C-TREES")):
        for seed in design["seeds"]:
            reason = ("specialist_unavailable" if model is None else "not_fitted_no_targets" if not train_ids
                      else "not_fitted_single_class" if len(set(target_map.values())) < 2
                      else "not_fitted_no_complete_tuning" if not tune_ids else None)
            if reason:
                record(name, seed, reason, [None] * len(ids), fit_case_ids=[], tuning_case_ids=tune_ids)
                continue
            if not any(data["features"][cid][k] is not None for cid in train_ids for k in design["feature_names"]):
                record(name, seed, "not_fitted_no_active_features", [None] * len(ids), fit_case_ids=[])
                continue
            candidates, failures, candidate_scores = [], [], []
            fits_before_grid = fits_returned
            for index, params in enumerate(design[family]["grid"]):
                try:
                    fit_attempts += 1
                    fitted = fitter(family, params, seed, design,
                                    [data["features"][c] for c in train_ids],
                                    [target_map[c] for c in train_ids], train_ids)
                    fits_returned += 1
                    predictions = fitted.predict([data["features"][c] for c in tune_ids])
                    if len(predictions) != len(tune_ids) or any(type(d) is not int or d not in DEPTHS for d in predictions):
                        raise ValueError("Malformed tuning predictions")
                    outcomes = [data["results"][model][c, d] for c, d in zip(tune_ids, predictions, strict=True)]
                    score = (sum(r["coverage"]["cc"] for r in outcomes),
                             statistics.mean(r["coverage"]["cei"] for r in outcomes),
                             -statistics.mean(predictions), -index)
                    candidates.append((score, index, params, fitted))
                    candidate_scores.append({"grid_index": index, "params": params,
                                             "cc_count": score[0], "cei_mean": score[1],
                                             "candidate_workload_mean": -score[2]})
                except Exception as exc:  # noqa: BLE001 - retain failed candidates, no substitution
                    failures.append({"grid_index": index, "params": params,
                                     "error": f"{type(exc).__name__}: {exc}"})
            if not candidates:
                status = ("fit_completed_no_usable_candidate" if fits_returned > fits_before_grid
                          else "not_fitted_all_candidates_failed")
                record(name, seed, status, [None] * len(ids),
                       candidate_failures=failures, fit_case_ids=train_ids, tuning_case_ids=tune_ids)
                continue
            score, index, params, fitted = max(candidates, key=lambda c: c[0])
            try:
                predictions = fitted.predict([data["features"][c] for c in ids])
                record(name, seed, "evaluated", predictions, params=params, grid_index=index,
                       tuning_objective=list(score[:3]), fit_metadata=fitted.metadata,
                       fit_case_ids=train_ids, tuning_case_ids=tune_ids, candidate_failures=failures,
                       candidate_tuning_scores=candidate_scores)
            except Exception as exc:  # noqa: BLE001 - retain failed final predictions
                record(name, seed, "prediction_failed", [None] * len(ids), params=params,
                       error=f"{type(exc).__name__}: {exc}", candidate_failures=failures,
                       candidate_tuning_scores=candidate_scores)
    return {"status": "Verified", "scope": "Known-development coverage/workload diagnostic only",
            "specialist_selection": selection,
            "targets": [{"case_id": c, "depth": d} for c, d in sorted(target_map.items())],
            "training_target_class_counts": dict(Counter(target_map.values())),
            "excluded_train_targets": excluded, "tuning_objective_case_ids": tune_ids,
            "excluded_tuning_cases": excluded_tuning,
            "source_outcome_unknowns": [
                {"model": m, "case_id": c, "depth": d, "coverage": row["coverage"],
                 "used_tokens": row["used_tokens"]}
                for m in MODELS for (c, d), row in sorted(data["results"][m].items()) if not known(row)],
            "controllers": controllers,
            "teacher_evaluated": False, "fitter_injected_for_test": injected,
            "fit_backend": "injected_synthetic" if injected else "sklearn",
            "fit_attempts": fit_attempts, "fits_returned_successfully": fits_returned,
            "training_attempted": not injected and fit_attempts > 0,
            "training_executed": not injected and fits_returned > 0,
            "training_flag_definition": "At least one fit returned a fitted controller; failed attempts retained separately",
            "held_out_test": False, "legal_correctness_measured": False,
            "latency_or_money_savings": None,
            "limitations": ["Coverage is not answer correctness or promotion evidence.",
                            "Seeds and cases are not certified independent observations.",
                            "Unknowns are preserved, not imputed to negative coverage.",
                            "Candidate workload is not measured latency or money."]}


def execute(preparation, preparation_pin, observations, split, policy, bge, bge_pin,
            qwen, qwen_pin, output, validate_only=False):
    if output.exists():
        raise FileExistsError("Preserve previous controller output")
    design, data = load_inputs(preparation, preparation_pin, observations, split, policy,
                               bge, bge_pin, qwen, qwen_pin)
    version = importlib.metadata.version("scikit-learn")
    if version != design["sklearn_version_preflight"]:
        raise ValueError("Scikit-learn differs from frozen preflight")
    body = ({"status": "Verified", "scope": "Input validation only; no fitting",
             "specialist_selection": select_specialist(data), "training_executed": False}
            if validate_only else run_controllers(data, design))
    body.update(reference_sha256=data["reference_sha256"], input_pins=data["input_pins"],
                preparation_pin=preparation_pin, action_evaluations=data["result_pins"],
                sklearn_version=version, code_sha256=sha256(Path(__file__)),
                created_at_utc=datetime.now(timezone.utc).isoformat())
    write_json(output / "results.json", body)
    write_json(output / "freeze.json", {"status": "Verified", "files": {
        "results.json": sha256(output / "results.json")}})
    return body


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("preparation", "observations", "split", "policy", "bge", "qwen", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("preparation-pin", "bge-pin", "qwen-pin"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--validate-only", action="store_true")
    execute(**vars(parser.parse_args()))
