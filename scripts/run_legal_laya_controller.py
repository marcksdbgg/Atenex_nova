"""Frozen feature-only Laya ZS/CAL diagnostic; default command is tokenizer preflight.

Importing this module does not import torch/Laya, read outcomes or load a model.
The run command needs complete pinned action evaluations. Neural FT is absent.
"""

import argparse
import copy
import hashlib
import importlib.metadata
import importlib.util
import json
import math
import os
import shutil
import statistics
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from numbers import Real
from pathlib import Path

DESIGN_PIN = "5d85f724ef5ad335ef686bae0823083450a4ab840e49fc26372eb5ca1eddf1c7"
TABULAR_PIN = "be3eede17ff457bfe374017e16ba3642f2bc59d3674bf36c487ecebf96a92427"
LAYA_COMMIT = "d74e8be46ef5241e4ba2b16cd25e896f24f71373"
LABEL_DEPTH = {"KEEP_0": 0, "RERANK_20": 20, "RERANK_50": 50, "RERANK_100": 100}
ORDERS = ((0, 1, 2, 3), (1, 2, 3, 0), (2, 3, 0, 1), (3, 0, 1, 2))
ROLES = ("train", "tuning_validation")
MAX_LEN, HEAD_LEN, PRIMARY_BATCH = 2048, 512, 1


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def runtime_versions():
    return {"python": sys.version.split()[0], **{name: importlib.metadata.version(name) for name in
            ("torch", "transformers", "tokenizers", "numpy", "safetensors", "huggingface-hub")}}


def freeze_members(root, pin, required=()):
    root = root.resolve()
    if sha256(root / "freeze.json") != pin:
        raise ValueError("Freeze pin differs")
    entries = read(root / "freeze.json")["files"]
    if isinstance(entries, list):
        if len({e["path"] for e in entries}) != len(entries):
            raise ValueError("Duplicate frozen member")
        entries = {e["path"]: e["sha256"] for e in entries}
    if not isinstance(entries, dict) or not set(required) <= set(entries):
        raise ValueError("Required frozen member missing")
    for name, expected in entries.items():
        if not isinstance(name, str) or Path(name).is_absolute():
            raise ValueError("Invalid frozen path")
        path = (root / name).resolve()
        if not path.is_relative_to(root) or sha256(path) != expected:
            raise ValueError("Frozen member changed or escaped root")
    return entries


def load_tabular(root, pin=TABULAR_PIN):
    if pin != TABULAR_PIN:
        raise ValueError("Only reviewed tabular V3 is supported")
    freeze_members(root, pin, ("implementation.json", "design.json", "reference-binding.json",
                               "code/scripts/train_legal_controller_baselines.py"))
    path = root / "code/scripts/train_legal_controller_baselines.py"
    if sha256(path) != read(root / "implementation.json")["train_script_sha256"]:
        raise ValueError("Tabular implementation binding differs")
    spec = importlib.util.spec_from_file_location("_legal_laya_reviewed_tabular_v3", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def validate_question(questions, order=None):
    if (not isinstance(questions, dict) or set(questions) != {"route"}
            or not isinstance(questions["route"], dict)):
        raise ValueError("Exactly one route question is required")
    q = questions["route"]
    expected_keys = {"type", "instructions", "criteria"} | ({"option_order"} if order else set())
    if (set(q) != expected_keys or q["type"] != "choice"
            or not isinstance(q["instructions"], str) or not q["instructions"].strip()
            or not isinstance(q["criteria"], dict) or tuple(q["criteria"]) != tuple(LABEL_DEPTH)
            or any(not isinstance(v, str) or not v.strip() for v in q["criteria"].values())):
        raise ValueError("Question type, exact labels, order or fields differ")
    if order is not None and (not isinstance(order, (list, tuple)) or len(order) != 4
                             or any(type(i) is not int for i in order)
                             or sorted(order) != list(range(4))
                             or q.get("option_order") != list(order)):
        raise ValueError("Invalid option permutation")
    return q


def with_order(questions, order):
    validate_question(questions)
    q = copy.deepcopy(questions)
    q["route"]["option_order"] = list(order)
    validate_question(q, order)
    return q


def load_specs(design_root, tabular_root, observations, split, policy):
    freeze_members(design_root, DESIGN_PIN, ("design.json", "questions.json",
                                             "calibration-folds.json", "checkpoint-inspection.json"))
    design = read(design_root / "design.json")
    questions = read(design_root / "questions.json")
    validate_question(questions)
    if (sha256(design_root / "questions.json") != design["question_contract"]["sha256"]
            or sha256(design_root / "calibration-folds.json") != design["calibration"]["fold_sha256"]
            or design["question_contract"]["label_to_depth"] != LABEL_DEPTH
            or design["model_identity"]["package_commit"] != LAYA_COMMIT):
        raise ValueError("Frozen Laya contract differs")
    tab = load_tabular(tabular_root)
    tab_design = read(tabular_root / "design.json")
    tab.validate_design(tab_design)
    if design["common_observation"]["features_order"] != tab_design["feature_names"]:
        raise ValueError("Laya/tabular feature information differs")
    pins = tab_design["input_pins"]
    tab.pinned(observations, pins["observations"], ("observations.json", "manifest.json"))
    tab.pinned(split, pins["split"], ("split.json",))
    tab.pinned(policy, pins["policy"], ("policy.json",))
    partition, observed = read(split / "split.json"), read(observations / "observations.json")
    assignments = partition["assignments"]
    if (partition["held_out_test_created"] is not False
            or Counter(assignments.values()) != Counter(tab_design["role_counts"])
            or observed["schema"] != "legal-controller-observations-v1"):
        raise ValueError("Observation roles or schema differ")
    vectors, seen = {}, set()
    for row in observed["rows"]:
        cid = row["case_id"]
        if cid not in assignments or cid in seen or row["observation_hash"] != digest(row["features"]):
            raise ValueError("Observation identity/hash differs")
        seen.add(cid)
        if assignments[cid] in ROLES:
            serialize_features(row["features"], tab_design["feature_names"],
                               tab_design["unobservable_features"])
            vectors[cid] = row["features"]
    if seen != set(assignments):
        raise ValueError("Incomplete observation universe")
    folds = read(design_root / "calibration-folds.json")["folds"]
    validate_folds(folds, assignments, partition["groups"])
    return {"design": design, "tab_design": tab_design, "tab": tab,
            "questions": questions, "assignments": assignments, "features": vectors,
            "folds": folds, "checkpoint": read(design_root / "checkpoint-inspection.json"),
            "input_paths": {k: str(v.resolve()) for k, v in
                            (("design", design_root), ("tabular", tabular_root),
                             ("observations", observations), ("split", split), ("policy", policy))}}


def serialize_features(vector, names, unavailable, reverse=False):
    if (len(names) != 25 or len(set(names)) != 25 or not isinstance(vector, dict)
            or set(vector) != set(names) or len(unavailable) != 6
            or not set(unavailable) <= set(names)
            or any(v is not None and not finite(v) for v in vector.values())
            or any(vector[k] is not None for k in unavailable)):
        raise ValueError("Expected exactly 25 finite numeric/null features; six remain unknown")
    order = list(reversed(names)) if reverse else names
    return json.dumps({"features": {k: vector[k] for k in order}}, ensure_ascii=False,
                      allow_nan=False, separators=(",", ":"))


def validate_folds(folds, assignments, groups):
    if (len(folds) != 3 or any(type(f.get("fold_id")) is not int for f in folds)
            or sorted(f["fold_id"] for f in folds) != [0, 1, 2]):
        raise ValueError("Three explicit external folds required")
    group_map = {g["group_id"]: g for g in groups}
    if len(group_map) != len(groups):
        raise ValueError("Duplicate split group")
    seen, seen_groups = set(), set()
    for fold in folds:
        ids, gids = fold["case_ids"], fold["group_ids"]
        if (not ids or len(set(ids)) != len(ids) or seen.intersection(ids)
                or len(set(gids)) != len(gids) or seen_groups.intersection(gids)
                or any(assignments.get(c) != "tuning_validation" for c in ids)
                or any(g not in group_map or group_map[g]["role"] != "tuning_validation" for g in gids)
                or set(ids) != {c for g in gids for c in group_map[g]["case_ids"]}):
            raise ValueError("Fold membership leaks roles, splits groups or duplicates cases")
        seen.update(ids)
        seen_groups.update(gids)
    if seen != {c for c, role in assignments.items() if role == "tuning_validation"}:
        raise ValueError("External fold universe differs")


def variants(specs):
    names = specs["tab_design"]["feature_names"]
    unknown = specs["tab_design"]["unobservable_features"]
    for cid in sorted(specs["features"]):
        if specs["assignments"][cid] not in ROLES:
            raise ValueError("Teacher cannot enter C states")
        vector = specs["features"][cid]
        for i, order in enumerate(ORDERS):
            yield {"case_id": cid, "variant": f"rotation_{i}", "order": list(order),
                   "state": serialize_features(vector, names, unknown),
                   "questions": with_order(specs["questions"], order)}
        yield {"case_id": cid, "variant": "features_reversed", "order": list(ORDERS[0]),
               "state": serialize_features(vector, names, unknown, reverse=True),
               "questions": with_order(specs["questions"], ORDERS[0])}


def verify_checkpoint(checkpoint, inspection):
    if not checkpoint.is_absolute() or not checkpoint.is_dir():
        raise ValueError("An existing absolute checkpoint directory is required; aliases forbidden")
    expected = {e["relative_path"]: e["sha256"] for e in inspection["files"]}
    if {str(p.relative_to(checkpoint)) for p in checkpoint.rglob("*") if p.is_file()} != set(expected):
        raise ValueError("Checkpoint member set differs")
    for name, pin in expected.items():
        path = checkpoint / name
        if not path.resolve().is_relative_to(checkpoint.resolve()) or sha256(path) != pin:
            raise ValueError("Checkpoint hash or path differs")
    cfg = read(checkpoint / "rl_agent_config.json")
    if (cfg.get("temperature") != [1., 1., 1.] or cfg.get("temperature_by_options") != {}
            or cfg.get("option_layout", "sequential") != "sequential"):
        raise ValueError("Base temperature/layout differs")
    return expected


def import_laya(package, frozen=False):
    if not package.is_absolute() or not (package / "laya/agent.py").is_file():
        raise ValueError("Existing absolute local Laya package required")
    if not frozen:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=package, text=True).strip()
        dirty = subprocess.check_output(["git", "status", "--porcelain"], cwd=package, text=True)
        if commit != LAYA_COMMIT or dirty:
            raise ValueError("Laya source commit/worktree differs")
    for name, module in list(sys.modules.items()):
        if name == "laya" or name.startswith("laya."):
            path = getattr(module, "__file__", None)
            if path is None or not Path(path).resolve().is_relative_to(package.resolve()):
                raise ValueError("A different Laya package is already imported")
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", USE_TF="0")
    sys.path.insert(0, str(package))
    import laya
    from laya import common
    return laya, common


def tokenizer_preflight(specs, tok, common):
    rows = []
    for item in variants(specs):
        q = validate_question(item["questions"], item["order"])
        internal = {"t": "choice", "ins": q["instructions"], "crit": q["criteria"]}
        if tok.mask_token in item["state"] or tok.mask_token in q["instructions"]:
            raise ValueError("Mask sanitization would change input")
        instruction = tok("choice question: " + q["instructions"], add_special_tokens=False)["input_ids"]
        options = [tok(" " + s, add_special_tokens=False)["input_ids"]
                   for s in common.render_options(internal)]
        if any(not o or len(o) > 48 for o in options) or len({tuple(o) for o in options}) != 4:
            raise ValueError("Options truncate at 48 tokens or collapse")
        expected_head = [tok.cls_token_id, *instruction, tok.sep_token_id]
        for i in item["order"]:
            expected_head.extend([tok.mask_token_id, *options[i]])
        expected_head.append(tok.sep_token_id)
        actual_head, _, option_stats = common.build_head(tok, internal, HEAD_LEN, item["order"])
        seq, markers, _, stats = common.build_sequence(
            tok, item["state"], internal, MAX_LEN, HEAD_LEN, option_order=item["order"],
            return_stats=True, return_truncation_stats=True)
        if (actual_head != expected_head or option_stats["options_distinct"] != 4
                or len(markers) != 4 or len(seq) > MAX_LEN or stats["truncated"] is not False
                or type(stats["state_tokens_dropped"]) is not int or stats["state_tokens_dropped"] != 0):
            raise ValueError("Instructions/options/state truncated or effective budget differs")
        rows.append({"case_id": item["case_id"], "variant": item["variant"], "order": item["order"],
                     "state_sha256": hashlib.sha256(item["state"].encode()).hexdigest(),
                     "sequence_tokens": len(seq), "head_tokens": len(actual_head),
                     "state_tokens": stats["state_tokens"], "state_tokens_dropped": 0,
                     "options_distinct": 4})
    if len(rows) != 5 * len(specs["features"]):
        raise ValueError("Preflight factorial differs")
    return {"status": "Verified", "mode": "tokenizer_only", "model_loaded": False,
            "pilot_outcomes_read": False, "neural_training_executed": False,
            "primary_batch_size": PRIMARY_BATCH, "max_len": MAX_LEN, "head_max_len": HEAD_LEN,
            "cases": len(specs["features"]), "sequences": len(rows),
            "maximum_tokens": max(r["sequence_tokens"] for r in rows), "rows": rows}


def validate_preflight_receipt(preflight, specs, runner_sha):
    if (preflight.get("status") != "Verified" or preflight.get("mode") != "tokenizer_only"
            or preflight.get("code_sha256") != runner_sha
            or type(preflight.get("cases")) is not int or preflight["cases"] != len(specs["features"])
            or type(preflight.get("sequences")) is not int or preflight["sequences"] != 5 * len(specs["features"])
            or preflight.get("model_loaded") is not False or preflight.get("pilot_outcomes_read") is not False
            or preflight.get("primary_batch_size") != PRIMARY_BATCH
            or type(preflight["primary_batch_size"]) is not int):
        raise ValueError("Preflight code/count/state flags differ")
    expected = {(r["case_id"], r["variant"]): r for r in variants(specs)}
    seen = set()
    for row in preflight["rows"]:
        key = row["case_id"], row["variant"]
        if key in seen or key not in expected:
            raise ValueError("Preflight identities duplicate or differ")
        job = expected[key]
        if (row["order"] != job["order"] or any(type(i) is not int for i in row["order"])
                or row["state_sha256"] != hashlib.sha256(job["state"].encode()).hexdigest()
                or any(type(row[k]) is not int for k in
                       ("sequence_tokens", "head_tokens", "state_tokens", "state_tokens_dropped", "options_distinct"))
                or not 1 <= row["head_tokens"] <= HEAD_LEN + 3
                or not 1 <= row["state_tokens"]
                or row["sequence_tokens"] != row["head_tokens"] + row["state_tokens"] + 1
                or row["sequence_tokens"] > MAX_LEN or row["options_distinct"] != 4
                or row["state_tokens_dropped"] != 0):
            raise ValueError("Preflight state/order/budgets differ")
        seen.add(key)
    if seen != set(expected):
        raise ValueError("Preflight factorial incomplete")


def decode_prediction(result):
    if not isinstance(result, dict) or not isinstance(result.get("answers"), dict):
        raise TypeError("Malformed prediction")
    if set(result["answers"]) != {"route"}:
        raise ValueError("Unexpected question count")
    answer, usage = result["answers"]["route"], result.get("usage", {})
    if not isinstance(answer, dict) or not isinstance(usage, dict):
        raise TypeError("Malformed answer/usage")
    probabilities = answer.get("probabilities", {})
    if (answer.get("type") != "choice" or type(answer.get("choice")) is not str
            or answer["choice"] not in LABEL_DEPTH or not isinstance(probabilities, dict)
            or set(probabilities) != set(LABEL_DEPTH)
            or any(not finite(p) or not 0 <= p <= 1 for p in probabilities.values())
            or abs(sum(probabilities.values()) - 1) > .000201
            or any(not finite(answer.get(k)) or not 0 <= answer[k] <= 1
                   for k in ("confidence", "answer_confidence"))
            or usage.get("truncated") is not False
            or type(usage.get("state_tokens_dropped")) is not int or usage["state_tokens_dropped"] != 0
            or usage.get("truncated_questions") != [] or usage.get("options")
            or type(usage.get("input_tokens")) is not int or usage["input_tokens"] < 1):
        raise ValueError("Invalid exact label, probabilities, cardinality or truncation")
    # Deliberately preserve the library's unrounded argmax, not max(rounded probabilities).
    return {"choice": answer["choice"], "depth": LABEL_DEPTH[answer["choice"]],
            "probabilities": probabilities, "answer_confidence": answer["answer_confidence"],
            "raw": result}


def validate_temperature(fitted):
    if (not isinstance(fitted, dict) or not isinstance(fitted.get("temperature"), (list, tuple))
            or len(fitted["temperature"]) != 3
            or any(not finite(t) or not .5 <= t <= 5 for t in fitted["temperature"])
            or list(fitted["temperature"][1:]) != [1., 1.]
            or fitted.get("temperature_by_options") != {}
            or fitted.get("binning_map") is not None):
        raise ValueError("Positive finite type temperature required; no bucket/binning fallback")
    return fitted["temperature"][0]


def softmax(logits, temperature=1.):
    if not finite(temperature) or not .5 <= temperature <= 5:
        raise ValueError("Temperature outside frozen positive band")
    if len(logits) != 4 or any(not finite(x) for x in logits):
        raise ValueError("Four finite logits required")
    offset = max(logits)
    exps = [math.exp((x - offset) / temperature) for x in logits]
    return [v / sum(exps) for v in exps]


def calibration_targets(data, model, tab):
    targets, excluded = {}, {}
    for cid, role in sorted(data["assignments"].items()):
        if role != "tuning_validation":
            continue
        if data["labels"][cid] != "answerable":
            excluded[cid] = "not_answerable"
        elif not all(tab.known(data["results"][model][cid, d]) for d in LABEL_DEPTH.values()):
            excluded[cid] = "unknown_action_outcome"
        else:
            depth = max(LABEL_DEPTH.values(), key=lambda d: (
                data["results"][model][cid, d]["coverage"]["cc"],
                data["results"][model][cid, d]["coverage"]["cei"], -d))
            targets[cid] = next(k for k, value in LABEL_DEPTH.items() if value == depth)
    return targets, excluded


def validate_records(records, ids, targets, canonical):
    if len(records) != len(ids) or len(set(ids)) != len(ids):
        raise ValueError("Calibration record cardinality differs")
    converted = {}
    for cid, record in zip(ids, records, strict=True):
        qt, logits, target, k = record
        if any(not isinstance(x, Real) or isinstance(x, bool) for x in [*logits, *target]):
            raise ValueError("Numeric logit/target arrays required without coercion")
        logits, target = [float(x) for x in logits], [float(x) for x in target]
        gold = [float(label == targets[cid]) for label in LABEL_DEPTH]
        if (type(qt) is not int or qt != 0 or type(k) is not int or k != 4
                or target != gold or cid not in canonical or canonical[cid].get("choice") is None):
            raise ValueError("Calibration type, canonical target/order or source differs")
        probs = softmax(logits)
        choice = tuple(LABEL_DEPTH)[max(range(4), key=lambda i: probs[i])]
        if choice != canonical[cid]["choice"]:
            raise ValueError("Serving/record argmax differs; precision or input mismatch")
        converted[cid] = (qt, logits, target, k)
    return converted


def confidence_metrics(records, temperature):
    if not records:
        return {"cases": 0, "nll": None, "brier": None, "ece_10_bins": None}
    nll, brier, bins = [], [], [[] for _ in range(10)]
    for _, logits, target, _ in records:
        p = softmax(logits, temperature)
        y = target.index(1.)
        chosen = max(range(4), key=lambda i: p[i])
        nll.append(-math.log(max(p[y], 1e-300)))
        brier.append(sum((a - b) ** 2 for a, b in zip(p, target, strict=True)))
        bins[min(9, int(max(p) * 10))].append((max(p), float(chosen == y)))
    ece = sum(len(bucket) / len(records) * abs(statistics.mean(x for x, _ in bucket)
              - statistics.mean(y for _, y in bucket)) for bucket in bins if bucket)
    return {"cases": len(records), "nll": statistics.mean(nll),
            "brier": statistics.mean(brier), "ece_10_bins": ece}


def external_calibration(records, folds, backend):
    reports = []
    for fold in folds:
        held = set(fold["case_ids"])
        train_ids, held_ids = sorted(set(records) - held), sorted(set(records) & held)
        report = {"fold_id": fold["fold_id"], "fit_case_ids": train_ids,
                  "evaluation_case_ids": held_ids, "internal_random_split": False,
                  "unique_fit_cases": len(train_ids), "fit_target_classes": len({tuple(records[c][2]) for c in train_ids})}
        labels = {tuple(records[c][2]) for c in train_ids}
        if not held_ids:
            report.update(status="unavailable_no_eligible_held_cases", temperature=None, metrics=None)
        elif len(train_ids) < 10 or len(labels) < 2:
            report.update(status="unavailable_insufficient_cases_or_classes", temperature=None,
                          metrics=None)
        else:
            try:
                fitted = backend.fit([records[c] for c in train_ids])
                temperature = validate_temperature(fitted)
                report.update(status="evaluated_external_fold", temperature=temperature,
                              fitted=fitted, metrics=confidence_metrics(
                                  [records[c] for c in held_ids], temperature))
            except Exception as exc:  # noqa: BLE001 - preserve failed external calibration
                report.update(status="calibration_failed", temperature=None, metrics=None,
                              error=f"{type(exc).__name__}: {exc}")
        reports.append(report)
    final = {"fit_case_ids": sorted(records), "in_sample": True}
    if len(records) < 10 or len({tuple(r[2]) for r in records.values()}) < 2:
        final.update(status="unavailable_insufficient_cases_or_classes", temperature=None)
    else:
        try:
            fitted = backend.fit([records[c] for c in sorted(records)])
            temperature = validate_temperature(fitted)
            final.update(status="fitted_external_tuning", temperature=temperature, fitted=fitted,
                         metrics=confidence_metrics(list(records.values()), temperature))
        except Exception as exc:  # noqa: BLE001 - no neutral-temperature substitution
            final.update(status="calibration_failed", temperature=None,
                         error=f"{type(exc).__name__}: {exc}")
    return {"folds": reports, "final": final,
            "selection_coupling": "Specialist selected on all tuning cases; no independent validation claim"}


class LayaBackend:
    """Actual GPU operations are reachable only from the explicitly requested run command."""

    def __init__(self, package, checkpoint, expected, output, frozen_package=False):
        laya, _ = import_laya(package, frozen=frozen_package)
        os.environ["LAYA_CUDA_AMP"] = "fp16"
        shutil.copytree(checkpoint, output / "checkpoint", symlinks=False)
        self.checkpoint = output / "checkpoint"
        self.agent = laya.load(str(self.checkpoint.resolve()), device="cuda", backend="eager",
                               fast=False, compile=False, expected_sha256=expected,
                               calibration=None, lang_temperatures=None)
        self.agent.cfg.update(max_len=MAX_LEN, head_max_len=HEAD_LEN)
        self.check()
        for name, pin in expected.items():
            if sha256(self.checkpoint / name) != pin:
                raise ValueError("Local load changed checkpoint files")
        self.calls = 0
        self.completed_model_calls = 0

    def check(self):
        a = self.agent
        if (a.device.type != "cuda" or a.backend != "eager" or str(a.dtype) != "torch.float16"
                or a.amp_enabled is not True or type(a.cpu_fallback_count) is not int
                or a.cpu_fallback_count != 0
                or getattr(a, "last_fallback_reason", None) or a.model.training is not False
                or a.cfg.get("max_len") != MAX_LEN or type(a.cfg["max_len"]) is not int
                or a.cfg.get("head_max_len") != HEAD_LEN or type(a.cfg["head_max_len"]) is not int
                or a.cfg.get("option_layout", "sequential") != "sequential"
                or a.parallel_options is not False or a._fast is not None or a._compiled is not False
                or a.lang_temperatures or a.binning_map is not None or a.hooks):
            raise ValueError("Effective CUDA precision/layout/budget changed or fallback/hook detected")

    def predict(self, state, questions):
        self.last_prediction_result = None
        self.check()
        self.calls += 1
        out = self.agent.predict_batch([state], questions, batch_size=PRIMARY_BATCH, lang="es",
                                       max_len=MAX_LEN, head_max_len=HEAD_LEN,
                                       sort_by_length=False, min_confidence=None)
        self.completed_model_calls = getattr(self, "completed_model_calls", 0) + 1
        self.check()
        if not isinstance(out, list) or len(out) != 1:
            raise ValueError("Batch cardinality differs")
        self.last_prediction_result = out[0]
        return decode_prediction(out[0])

    def records(self, pairs):
        from laya.calibrate import records_from_labeled
        self.check()
        # Keep the package helper at one state/one question per forward, like primary service.
        records = []
        for pair in pairs:
            self.calls += 1
            records.extend(records_from_labeled(self.agent, [pair]))
            self.completed_model_calls += 1
            self.check()
        return records

    def fit(self, records):
        self.check()
        out = self.agent.fit_temperatures(records, compute_ece=False, seed=418)
        validate_temperature(out)
        self.check()
        return out

    def save(self, path, identity):
        self.check()
        self.agent.save_calibration(str(path))
        payload = read(path)
        expected_config = {k: v for k, v in self.agent.cfg.items()
                           if k not in {"temperature", "temperature_by_options"}}
        if (payload.get("version") != 2 or payload.get("model_id_or_path") != self.agent.model_id_or_path
                or payload.get("config") != expected_config or payload.get("subfolder") is not None
                or payload.get("binning_map") is not None):
            raise ValueError("Persisted calibration identity differs")
        validate_temperature(payload)
        write(path.with_suffix(".identity.json"), {"calibration_sha256": sha256(path), **identity})


def outcome_rows(data, model, predictions):
    rows = []
    for cid in sorted(c for c, role in data["assignments"].items() if role in ROLES):
        pred = predictions.get(cid, {})
        depth = pred.get("depth")
        source = data["results"][model][cid, depth] if depth is not None else None
        rows.append({"case_id": cid, "role": data["assignments"][cid],
                     "answerability": data["labels"][cid], "choice": pred.get("choice"),
                     "depth": depth, "status": pred.get("status", "unavailable"),
                     "error": pred.get("error"),
                     "coverage": source["coverage"] if source else {"cc": None, "cei": None},
                     "used_tokens": source["used_tokens"] if source else None,
                     "candidate_workload_requested": depth, "prediction": pred})
    return rows


def summarize(rows):
    summaries = []
    for role in ROLES:
        for stratum in ("answerable", "insufficient", "ambiguous", "out_of_scope"):
            subset = [r for r in rows if r["role"] == role and r["answerability"] == stratum]
            cc = [r["coverage"]["cc"] for r in subset]
            cei = [r["coverage"]["cei"] for r in subset]
            work = [r["candidate_workload_requested"] for r in subset]
            summaries.append({"role": role, "answerability": stratum, "cases": len(subset),
                              "cc_unknown": sum(v is None for v in cc),
                              "cei_unknown": sum(v is None for v in cei),
                              "cc_mean": statistics.mean(cc) if cc and all(type(v) is bool for v in cc) else None,
                              "cei_mean": statistics.mean(cei) if cei and all(finite(v) for v in cei) else None,
                              "candidate_workload_mean": statistics.mean(work) if work and all(type(v) is int for v in work) else None})
    return summaries


def unavailable_controllers(specs, data, selection, status, error=None):
    rows = outcome_rows(data, None, {})
    for row in rows:
        row.update(status=status, error=error)
    return {"status": status, "error": error, "specialist_selection": selection,
            "scope": "Known-development coverage/workload diagnostic only", "held_out_test": False,
            "inference_executed": False, "neural_training_executed": False, "teacher_evaluated": False,
            "FT_implemented": False, "primary_batch_size": PRIMARY_BATCH,
            "controllers": [{"controller": name, "rows": copy.deepcopy(rows), "summaries": summarize(rows)}
                            for name in ("C-LAYA-ZS", "C-LAYA-CAL")],
            "robustness": [{"case_id": job["case_id"], "variant": job["variant"],
                            "order": job["order"], "status": status, "error": error}
                           for job in variants(specs)]}


def run_controllers(specs, data, backend):
    tab = specs["tab"]
    selection = tab.select_specialist(data)
    body = {"scope": "Known-development coverage/workload diagnostic only", "held_out_test": False,
            "specialist_selection": selection, "teacher_evaluated": False,
            "primary_batch_size": PRIMARY_BATCH, "neural_training_executed": False,
            "FT_implemented": False, "legal_correctness_measured": False,
            "latency_or_money_savings": None, "controllers": [], "robustness": []}
    model = selection["model"]
    if model is None:
        return unavailable_controllers(specs, data, selection, "specialist_unavailable")
    canonical, failed = {}, None
    for item in variants(specs):
        record = {k: item[k] for k in ("case_id", "variant", "order")}
        if failed:
            prediction = {"status": "not_attempted_after_runtime_failure", "error": failed}
        else:
            try:
                prediction = {**backend.predict(item["state"], item["questions"]), "status": "predicted"}
            except Exception as exc:  # noqa: BLE001 - fail closed, retain unattempted rows
                failed = f"{type(exc).__name__}: {exc}"
                prediction = {"status": "inference_failed", "error": failed,
                              "raw_failed_response_repr": repr(getattr(backend, "last_prediction_result", None))}
        record.update(prediction)
        depth = prediction.get("depth")
        source = data["results"][model][item["case_id"], depth] if depth is not None else None
        record.update(role=data["assignments"][item["case_id"]], answerability=data["labels"][item["case_id"]],
                      coverage=source["coverage"] if source else {"cc": None, "cei": None},
                      used_tokens=source["used_tokens"] if source else None,
                      candidate_workload_requested=depth)
        body["robustness"].append(record)
        if item["variant"] == "rotation_0":
            canonical[item["case_id"]] = prediction
    rows = outcome_rows(data, model, canonical)
    body["controllers"].append({"controller": "C-LAYA-ZS", "rows": rows, "summaries": summarize(rows)})
    cal_predictions, attempts, calibration = {}, [], {"status": "unavailable_after_inference_failure"}
    if not failed:
        targets, excluded = calibration_targets(data, model, tab)
        names, unavailable = specs["tab_design"]["feature_names"], specs["tab_design"]["unobservable_features"]
        ids = sorted(targets)
        pairs = [(serialize_features(specs["features"][c], names, unavailable), specs["questions"],
                  {"route": [float(label == targets[c]) for label in LABEL_DEPTH]}) for c in ids]
        try:
            raw_records = backend.records(pairs)
            records = validate_records(raw_records, ids, targets, canonical)
            calibration = external_calibration(records, specs["folds"], backend)
            calibration.update(targets=targets, excluded=excluded, records=[
                {"case_id": c, "state_sha256": hashlib.sha256(pairs[i][0].encode()).hexdigest(),
                 "qtype": records[c][0], "logits": records[c][1], "target": records[c][2], "k": 4}
                for i, c in enumerate(ids)])
            if calibration["final"]["status"] == "fitted_external_tuning":
                for cid in sorted(specs["features"]):
                    state = serialize_features(specs["features"][cid], names, unavailable)
                    prediction = backend.predict(state, specs["questions"])
                    attempts.append({"case_id": cid, "prediction": prediction})
                    if prediction["choice"] != canonical[cid]["choice"]:
                        raise ValueError("Positive T changed argmax; do not credit a routing gain")
                    cal_predictions[cid] = {**prediction, "status": "calibrated_predicted"}
        except Exception as exc:  # noqa: BLE001 - never promote a partial calibration
            calibration.update(status="calibration_or_invariance_failed",
                               error=f"{type(exc).__name__}: {exc}", targets=targets, excluded=excluded)
            if "final" in calibration:
                calibration["final"]["status_before_failure"] = calibration["final"]["status"]
                calibration["final"]["status"] = "unusable_after_serving_failure"
            cal_predictions = {}
    calibration["prediction_attempts"] = attempts
    rows = outcome_rows(data, model, cal_predictions)
    body["controllers"].append({"controller": "C-LAYA-CAL", "rows": rows, "summaries": summarize(rows)})
    calibrated = calibration.get("final", {}).get("status") == "fitted_external_tuning"
    cal_failed = (calibration.get("status") == "calibration_or_invariance_failed"
                  or calibration.get("final", {}).get("status") == "calibration_failed"
                  or any(f["status"] == "calibration_failed" for f in calibration.get("folds", [])))
    injected = getattr(backend, "synthetic", False)
    attempted, completed = getattr(backend, "calls", 0), getattr(backend, "completed_model_calls", 0)
    body.update(status=("evaluated_with_explicit_failures" if failed else
                        "evaluated_with_calibration_failure" if cal_failed else
                        "evaluated" if calibrated else "evaluated_calibration_unavailable"),
                inference_attempted=not injected and attempted > 0,
                inference_executed=False if injected else True if completed else None if attempted else False,
                inference_flag_definition="At least one model API call returned; unknown if calls attempted but none returned",
                calibration=calibration, backend_kind="injected_fake" if injected else "laya_cuda_eager")
    return body


def seal(output):
    write(output / "freeze.json", {"status": "Verified", "files": {
        str(p.relative_to(output)): sha256(p) for p in sorted(output.rglob("*"))
        if p.is_file() and p != output / "freeze.json"}})


def execute(args):
    if args.output.exists():
        raise FileExistsError("Preserve previous preparation/run output")
    specs = load_specs(args.design_root, args.tabular_preparation, args.observations,
                       args.split, args.policy)
    expected = verify_checkpoint(args.checkpoint, specs["checkpoint"])
    if args.command == "preflight":
        _, common = import_laya(args.laya_package)
        from transformers import AutoTokenizer
        tok = AutoTokenizer.from_pretrained(str(args.checkpoint / "tokenizer"), local_files_only=True)
        body = tokenizer_preflight(specs, tok, common)
        verify_checkpoint(args.checkpoint, specs["checkpoint"])
        body.update(checkpoint_files=expected, laya_commit=LAYA_COMMIT,
                    runtime_versions=runtime_versions(),
                    laya_source_files={str(p.relative_to(args.laya_package)): sha256(p)
                                       for p in sorted((args.laya_package / "laya").rglob("*.py"))})
    else:
        freeze_members(args.preparation, args.preparation_pin,
                       ("implementation.json", "preflight/results.json", "code/scripts/run_legal_laya_controller.py"))
        impl = read(args.preparation / "implementation.json")
        if (sha256(Path(__file__)) != impl["runner_sha256"] or impl["design_pin"] != DESIGN_PIN
                or impl["tabular_pin"] != TABULAR_PIN or impl["primary_batch_size"] != PRIMARY_BATCH):
            raise ValueError("Executing runner differs from preparation")
        preflight = read(args.preparation / "preflight/results.json")
        validate_preflight_receipt(preflight, specs, impl["runner_sha256"])
        if preflight["input_paths"] != specs["input_paths"] or preflight["status"] != "Verified":
            raise ValueError("Preflight and run input bindings differ")
        if (preflight["checkpoint_files"] != expected or preflight["primary_batch_size"] != PRIMARY_BATCH
                or preflight["max_len"] != MAX_LEN or preflight["head_max_len"] != HEAD_LEN
                or preflight["laya_commit"] != LAYA_COMMIT
                or preflight["runtime_versions"] != runtime_versions()):
            raise ValueError("Preflight effective checkpoint/budget differs")
        package = args.preparation / "code/laya-package"
        actual_source = {str(p.relative_to(package)): sha256(p) for p in (package / "laya").rglob("*.py")}
        if actual_source != preflight["laya_source_files"]:
            raise ValueError("Frozen package differs from tokenizer preflight source")
        if not all((args.bge, args.bge_pin, args.qwen, args.qwen_pin)):
            raise ValueError("Both complete independently pinned action evaluations required")
        _, data = specs["tab"].load_inputs(args.tabular_preparation, TABULAR_PIN,
                                           args.observations, args.split, args.policy,
                                           args.bge, args.bge_pin, args.qwen, args.qwen_pin)
        selection = specs["tab"].select_specialist(data)
        if selection["model"] is None:
            body = unavailable_controllers(specs, data, selection, "specialist_unavailable")
        else:
            body = None
            try:
                backend = LayaBackend(package, args.checkpoint,
                                      expected, args.output, frozen_package=True)
                body = run_controllers(specs, data, backend)
                if body.get("calibration", {}).get("final", {}).get("status") == "fitted_external_tuning":
                    identity = {"checkpoint_files": expected, "question_sha256": digest(specs["questions"]),
                                "fold_sha256": digest(specs["folds"]), "batch_size": PRIMARY_BATCH,
                                "max_len": MAX_LEN, "head_max_len": HEAD_LEN, "dtype": "torch.float16",
                                "result_pins": data["result_pins"], "design_pin": DESIGN_PIN}
                    backend.save(args.output / "calibration.json", identity)
                body["prediction_record_API_calls_attempted"] = backend.calls
            except Exception as exc:  # noqa: BLE001 - preserve model load/persistence failures
                if body is None:
                    body = unavailable_controllers(specs, data, selection, "model_load_failed")
                else:
                    body["status"] = "evaluated_with_persistence_failure"
                body["error"] = f"{type(exc).__name__}: {exc}"
        body.update(action_evaluations=data["result_pins"], reference_sha256=data["reference_sha256"])
    body.update(input_paths=specs["input_paths"], design_pin=DESIGN_PIN, tabular_pin=TABULAR_PIN,
                code_sha256=sha256(Path(__file__)), created_at_utc=datetime.now(timezone.utc).isoformat(),
                checkpoint_files=expected, runtime_versions=runtime_versions(),
                preparation_pin=args.preparation_pin if args.command == "run" else None,
                reviewer_kind="automated GPT-6.1-sol; known development, prior technical exposure")
    write(args.output / "results.json", body)
    seal(args.output)
    return body


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("preflight", "run"))
    for name in ("design-root", "tabular-preparation", "observations", "split", "policy",
                 "checkpoint", "laya-package", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("preparation", "bge", "qwen"):
        parser.add_argument("--" + name, type=Path)
    for name in ("preparation-pin", "bge-pin", "qwen-pin"):
        parser.add_argument("--" + name)
    body = execute(parser.parse_args())
    if body["status"] in {"model_load_failed", "evaluated_with_explicit_failures",
                          "evaluated_with_persistence_failure", "evaluated_with_calibration_failure"}:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
