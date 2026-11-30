"""Prepare/run fixed feature-only Laya FT; no model or outcome access on import.

The preflight command uses tokenizers and synthetic placeholder labels only.
The explicit run command is reserved for later authorized fits on pinned outcomes.
"""

import argparse
import copy
import functools
import gc
import hashlib
import importlib.util
import inspect
import json
import math
import shutil
import sys
import time
import warnings
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

CORE_PIN = "ba446e522ab28d2377150296a1aab90482d21129d7f54730fd27a540a9ee971d"
CORE_SHA = "6c7dec1395921a840ca01c93145c86d0ad8b927c58cecf4c3901b302a188e3d8"
SEEDS = (418, 419, 420)


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def read(path):
    return json.loads(path.read_text())


def load_core(root):
    if sha256(root / "freeze.json") != CORE_PIN:
        raise ValueError("Only the closed reviewed ZS/CAL core is supported")
    files = read(root / "freeze.json")["files"]
    path = root / "code/scripts/run_legal_laya_controller.py"
    if files.get("code/scripts/run_legal_laya_controller.py") != CORE_SHA:
        raise ValueError("Core implementation commitment differs")
    for rel, pin in files.items():
        p = (root / rel).resolve()
        if Path(rel).is_absolute() or not p.is_relative_to(root.resolve()) or sha256(p) != pin:
            raise ValueError("Closed core member changed or escaped")
    # Frozen code and packages must never receive __pycache__ writes, even on import.
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("_legal_laya_closed_core_v1", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def config_values(design, seed):
    if type(seed) is not int or seed not in SEEDS:
        raise ValueError("A fixed seed is required")
    values = copy.deepcopy(design["fine_tuning"]["config"])
    if values.pop("seed_values") != list(SEEDS):
        raise ValueError("Frozen seed set differs")
    values.update(seed=seed, shuffle_options=tuple(values["shuffle_options"]))
    if (values["epochs"] != 8 or values["micro_batch"] != 2 or values["grad_accum"] != 8
            or values["calib_max"] != 0 or values["calib_frac"] != 0.
            or values["loss"] != "soft-ce" or values["freeze_encoder"] is not False
            or values["eval_data"] is not None or values["amp"] is not True
            or values["gradient_checkpointing"] is not True):
        raise ValueError("Unsupported FT policy")
    return values


def make_rows(core, specs, targets):
    names = specs["tab_design"]["feature_names"]
    unavailable = specs["tab_design"]["unobservable_features"]
    rows, ids = [], sorted(targets)
    for cid in ids:
        depth = targets[cid]
        if specs["assignments"].get(cid) != "train" or type(depth) is not int or depth not in core.LABEL_DEPTH.values():
            raise ValueError("Only valid train routing targets may enter FT")
        rows.append({"state": core.serialize_features(specs["features"][cid], names, unavailable),
                     "questions": copy.deepcopy(specs["questions"]),
                     "expected": {"route": next(k for k, d in core.LABEL_DEPTH.items() if d == depth)}})
    return ids, rows


def build_items(api, tok, rows, core):
    items, skipped = api.items_from_rows(tok, rows, core.MAX_LEN, core.HEAD_LEN, label_smoothing=0.)
    if skipped or len(items) != len(rows) or not items:
        raise ValueError("Training rows skipped, duplicated or absent")
    for row, item in zip(rows, items, strict=True):
        target = [float(k == row["expected"]["route"]) for k in core.LABEL_DEPTH]
        if (type(item.get("qtype")) is not int or item["qtype"] != 0
                or type(item.get("k")) is not int or item["k"] != 4 or item.get("target") != target):
            raise ValueError("Lower-level item target, option count or type differs")
    return items


def work_plan(n, values):
    return {"train_items": n, "epochs": values["epochs"],
            "forward_calls": values["epochs"] * math.ceil(n / values["micro_batch"]),
            "items_processed": n * values["epochs"],
            "optimizer_step_opportunities": values["epochs"] * math.ceil(
                math.ceil(n / values["micro_batch"]) / values["grad_accum"])}


def normalize_export(core, target, normalizer):
    """Apply the pinned upstream compatibility fix before committing export bytes."""
    config = target / "tokenizer/tokenizer_config.json"
    before_files = file_hashes(core, target)
    before = {"sha256": sha256(config), "metadata": read(config)}
    source = Path(inspect.getsourcefile(normalizer)).resolve()
    helper = {"name": normalizer.__name__, "source_path": str(source),
              "source_sha256": sha256(source),
              "function_sha256": hashlib.sha256(inspect.getsource(normalizer).encode()).hexdigest()}
    normalizer(str(target))
    after = {"sha256": sha256(config), "metadata": read(config)}
    after_files = file_hashes(core, target)
    changed = sorted(k for k in set(before_files) | set(after_files)
                     if before_files.get(k) != after_files.get(k))
    if any(k != "tokenizer/tokenizer_config.json" for k in changed):
        raise ValueError("Tokenizer compatibility fix changed an unexpected exported file")
    if (after["metadata"].get("tokenizer_class") in (None, "TokenizersBackend")
            or isinstance(after["metadata"].get("extra_special_tokens"), list)):
        raise ValueError("Upstream tokenizer compatibility fix did not produce loadable metadata")
    # A second application must be a byte no-op. Later loads retain the core's strict hash guard.
    normalizer(str(target))
    if file_hashes(core, target) != {**before_files, "tokenizer/tokenizer_config.json": after["sha256"]}:
        raise ValueError("Tokenizer compatibility fix is not byte-idempotent")
    return {"helper": helper, "before": before, "after": after,
            "changed_files": changed, "idempotent": True, "applied_before_export_hashes": True}


class NativeRuntime:
    """Calls the pinned lower-level API; instrumentation changes no loss or update."""

    synthetic = False

    def __init__(self, core, package, api=None, torch_module=None, normalizer=None):
        self.core, self.package = core, package
        if api is None:
            core.import_laya(package, frozen=True)
            import torch
            from laya import train
            from laya.agent import _fix_tokenizer_config
            api, torch_module = train, torch
            normalizer = _fix_tokenizer_config
        self.api, self.torch = api, torch_module
        self.normalizer = normalizer
        self.model, self.tok, self.cfg = None, None, None
        self.stats = {"train_api_entered": False, "forward_attempts": 0, "forward_returns": 0,
                      "items_processed": 0, "optimizer_step_attempts": 0, "optimizer_steps_returned": 0,
                      "epochs_completed": [], "epoch_losses": []}

    def load(self, local_copy, seed):
        self.torch.manual_seed(seed)
        self.model, self.tok, self.cfg = self.api.load_checkpoint(str(local_copy))
        return self.tok

    def train(self, items, values):
        cfg = self.api.TrainConfig(**values)
        cfg.validate()
        self.stats["train_api_entered"] = True
        original_step, original_forward = self.torch.optim.AdamW.step, self.api._forward
        stats = self.stats

        @functools.wraps(original_step)
        def tracked_step(optimizer, *args, **kwargs):
            stats["optimizer_step_attempts"] += 1
            value = original_step(optimizer, *args, **kwargs)
            stats["optimizer_steps_returned"] += 1
            return value

        @functools.wraps(original_forward)
        def tracked_forward(model, batch, device, amp, detach_encoder):
            if device.type != "cuda" or amp is not True or detach_encoder is not False:
                raise ValueError("Unexpected training device/precision/frozen encoder")
            stats["forward_attempts"] += 1
            value = original_forward(model, batch, device, amp, detach_encoder)
            stats["forward_returns"] += 1
            stats["items_processed"] += int(batch["input_ids"].shape[0])
            return value

        def epoch_end(epoch, loss):
            if type(epoch) is not int or epoch != len(stats["epochs_completed"]):
                raise ValueError("Unexpected epoch callback identity")
            if not self.core.finite(loss):
                raise ValueError("Nonfinite epoch loss")
            stats["epochs_completed"].append(epoch)
            stats["epoch_losses"].append(float(loss))

        # Scoped observers are restored even on exception. No production source is edited.
        with patch.object(self.torch.optim.AdamW, "step", tracked_step), patch.object(self.api, "_forward", tracked_forward):
            history = self.api.train_model(self.model, self.tok, items, cfg, self.torch.device("cuda"),
                                           self.core.MAX_LEN, self.core.HEAD_LEN,
                                           on_epoch_end=epoch_end, parallel=False)
        if history != stats["epoch_losses"] or len(history) != values["epochs"]:
            raise ValueError("Training returned an incomplete or inconsistent history")
        plan = work_plan(len(items), values)
        if (stats["forward_returns"] != plan["forward_calls"]
                or stats["items_processed"] != plan["items_processed"]
                or stats["optimizer_step_attempts"] != stats["optimizer_steps_returned"]
                or stats["optimizer_steps_returned"] > plan["optimizer_step_opportunities"]
                or stats["optimizer_steps_returned"] == 0):
            raise ValueError("Work incomplete, no optimizer update or unmeasured step failure")
        # GradScaler may skip updates; fewer returned steps than opportunities stay visible.
        self.stats["optimizer_steps_skipped_by_scaler"] = plan["optimizer_step_opportunities"] - stats["optimizer_steps_returned"]

    def export(self, target, values, provenance):
        cfg = copy.deepcopy(self.cfg)
        cfg.update(max_len=self.core.MAX_LEN, head_max_len=self.core.HEAD_LEN,
                   temperature=[1., 1., 1.], temperature_by_options={})
        cfg.setdefault("training", {})["atenex_feature_controller_ft"] = provenance
        self.api.save_checkpoint(self.model, self.tok, cfg, str(target))
        if self.normalizer is None:
            raise ValueError("Pinned upstream tokenizer normalizer is required for export")
        return normalize_export(self.core, target, self.normalizer)

    def release(self):
        if self.model is not None:
            self.model.to("cpu")
            self.model = None
            gc.collect()
            self.torch.cuda.empty_cache()

    def serving(self, export, expected, destination):
        return self.core.LayaBackend(self.package, export, expected, destination, frozen_package=True)


def file_hashes(core, root):
    return {str(p.relative_to(root)): core.sha256(p) for p in sorted(root.rglob("*")) if p.is_file()}


def fit_seed(core, specs, data, selection, ids, rows, values, checkpoint, expected, directory, runtime):
    directory.mkdir(parents=True, exist_ok=False)
    record = {"seed": values["seed"], "status": "not_started", "config": values,
              "train_case_ids": ids, "work_plan": work_plan(len(rows), values),
              "work_is_synthetic": runtime.synthetic, "warnings": [], "stage_seconds": {}}
    started = time.perf_counter()
    backend = None
    stage, mark = "base_copy", time.perf_counter()
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            local_copy = directory / "base-copy"
            shutil.copytree(checkpoint, local_copy, symlinks=False)
            core.verify_checkpoint(local_copy.resolve(), specs["checkpoint"])
            stage, mark = "base_load", time.perf_counter()
            tok = runtime.load(local_copy, values["seed"])
            if file_hashes(core, local_copy) != expected:
                raise ValueError("Lower-level load modified local base bytes")
            record["stage_seconds"]["base_load"] = time.perf_counter() - mark
            items = build_items(runtime.api, tok, rows, core)
            stage, mark = "training", time.perf_counter()
            runtime.train(items, values)
            record["stage_seconds"]["training"] = time.perf_counter() - mark
            provenance = {"config": values, "train_case_ids": ids,
                          "training_rows_sha256": core.digest(rows), "base_files": expected,
                          "design_pin": core.DESIGN_PIN, "core_pin": CORE_PIN,
                          "specialist_selection": selection, "action_evaluations": data["result_pins"],
                          "exact_work": runtime.stats, "no_internal_calibration_split": True}
            export = directory / "exported-checkpoint"
            stage, mark = "export", time.perf_counter()
            normalization = runtime.export(export, values, provenance)
            record["export_normalization"] = normalization
            core.write(directory / "export-normalization.json", normalization)
            core.write(export / "questions.json", specs["questions"])
            core.write(export / "training-provenance.json", provenance)
            exported = file_hashes(core, export)
            if not {"model.safetensors", "rl_agent_config.json", "encoder/config.json", "tokenizer/tokenizer_config.json"} <= set(exported):
                raise ValueError("Exported checkpoint incomplete")
            exported_config = core.read(export / "rl_agent_config.json")
            if (exported_config["max_len"] != core.MAX_LEN or exported_config["head_max_len"] != core.HEAD_LEN
                    or exported_config["temperature"] != [1., 1., 1.]
                    or exported_config["temperature_by_options"] != {}):
                raise ValueError("Export serving config/uncalibrated temperature differs")
            record.update(exported_files=exported, export_path=str(export.resolve()))
            record["stage_seconds"]["export"] = time.perf_counter() - mark
            # Free training weights/optimizer references before loading a serving model.
            stage, mark = "release_training_model", time.perf_counter()
            runtime.release()
            record["stage_seconds"][stage] = time.perf_counter() - mark
            stage, mark = "serving_and_external_calibration", time.perf_counter()
            backend = runtime.serving(export, exported, directory / "serving")
            result = core.run_controllers(specs, data, backend)
            if core.digest(result["specialist_selection"]) != core.digest(selection):
                raise ValueError("Serving reselected a different specialist")
            for controller in result["controllers"]:
                controller["controller"] = {"C-LAYA-ZS": "C-LAYA-FT-RAW", "C-LAYA-CAL": "C-LAYA-FT"}[controller["controller"]]
            result.update(neural_training_executed=False if runtime.synthetic else runtime.stats["optimizer_steps_returned"] > 0,
                          FT_implemented=True, seed=values["seed"], exported_files=exported)
            record["evaluation"] = result
            if result.get("calibration", {}).get("final", {}).get("status") == "fitted_external_tuning":
                backend.save(directory / "calibration.json", {"exported_files": exported,
                             "question_sha256": core.digest(specs["questions"]), "fold_sha256": core.digest(specs["folds"]),
                             "batch_size": 1, "dtype": "torch.float16", "max_len": core.MAX_LEN,
                             "head_max_len": core.HEAD_LEN, "core_pin": CORE_PIN,
                             "seed": values["seed"], "action_evaluations": data["result_pins"]})
            record.update(status=result["status"])
            record["stage_seconds"]["serving_and_external_calibration"] = time.perf_counter() - mark
        except Exception as exc:  # noqa: BLE001 - keep partial work and source exports
            record.update(status="seed_failed", failed_stage=stage, error=f"{type(exc).__name__}: {exc}")
            record["stage_seconds"][stage] = time.perf_counter() - mark
        finally:
            record["work"] = copy.deepcopy(runtime.stats)
            updates, attempts = runtime.stats["optimizer_steps_returned"], runtime.stats["optimizer_step_attempts"]
            record["training_attempted"] = not runtime.synthetic and runtime.stats["train_api_entered"]
            record["training_executed"] = False if runtime.synthetic else True if updates else None if attempts else False
            record["elapsed_seconds"] = time.perf_counter() - started
            try:
                runtime.release()
                if backend is not None and not runtime.synthetic:
                    backend.agent.model.to("cpu")
                    del backend
                    gc.collect()
                    runtime.torch.cuda.empty_cache()
            except Exception as exc:  # noqa: BLE001 - cleanup failure is not hidden
                record["cleanup_error"] = f"{type(exc).__name__}: {exc}"
            record["warnings"] = [{"category": w.category.__name__, "message": str(w.message),
                                  "filename": w.filename, "lineno": w.lineno} for w in seen]
            if file_hashes(core, checkpoint) != expected:
                record.update(status="source_integrity_failed", error="Original base checkpoint changed")
            core.write(directory / "result.json", record)
    return record


def run_loaded(core, specs, data, checkpoint, output, runtime_factory):
    selection = specs["tab"].select_specialist(data)
    body = {"scope": "Known-development FT coverage diagnostic; no held-out test", "core_pin": CORE_PIN,
            "specialist_selection": selection, "teacher_evaluated": False, "seeds": [],
            "primary_batch_size": 1, "specialist_FT_R_is_C_gate": False}
    if selection["model"] is None:
        return {**body, "status": "specialist_unavailable", "training_executed": False}
    targets, excluded = specs["tab"].training_targets(data, selection["model"])
    ids, rows = make_rows(core, specs, targets)
    body.update(train_targets=targets, excluded_train_targets=excluded,
                training_target_class_counts=dict(Counter(targets.values())))
    if len(set(targets.values())) < 2:
        return {**body, "status": "not_fitted_no_targets_or_single_class", "training_executed": False}
    expected = core.verify_checkpoint(checkpoint, specs["checkpoint"])
    for seed in SEEDS:
        values = config_values(specs["design"], seed)
        try:
            runtime = runtime_factory()
        except Exception as exc:  # noqa: BLE001 - failed initialization is not a fit
            body["seeds"].append({"seed": seed, "status": "seed_failed", "stage": "runtime_initialization",
                                  "error": f"{type(exc).__name__}: {exc}", "training_executed": False})
            continue
        record = fit_seed(core, specs, data, selection, ids, rows, values, checkpoint, expected,
                          output / f"seed-{seed}", runtime)
        body["seeds"].append(record)
        if record["status"] == "source_integrity_failed":
            break
    states = [r["training_executed"] for r in body["seeds"]]
    body.update(status="completed_with_recorded_seed_states", training_executed=True if True in states else None if None in states else False,
                planned_seed_count=3, realized_seed_count=len(body["seeds"]))
    return body


def preflight(core, specs, package, checkpoint):
    expected = core.verify_checkpoint(checkpoint, specs["checkpoint"])
    _, common = core.import_laya(package, frozen=True)
    from laya import train
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(str(checkpoint / "tokenizer"), local_files_only=True)
    report = core.tokenizer_preflight(specs, tok, common)
    train_ids = sorted(c for c, role in specs["assignments"].items() if role == "train")
    # Placeholders are only in memory for item construction; never real targets or fit data.
    placeholders = {c: tuple(core.LABEL_DEPTH.values())[i % 4] for i, c in enumerate(train_ids)}
    ids, rows = make_rows(core, specs, placeholders)
    items = build_items(train, tok, rows, core)
    for item in items:
        for order in core.ORDERS:
            encoded = train.encode_item(tok, item, core.MAX_LEN, core.HEAD_LEN,
                                        option_order=list(order), parallel=False)
            if encoded["target"] != [item["target"][i] for i in order] or len(encoded["markers"]) != 4:
                raise ValueError("Lower-level training permutation lost semantic target identity")
    report.update(status="Verified", mode="FT_tokenizer_and_identity_only", neural_fits=0,
                  synthetic_placeholder_labels=True, real_routing_targets_read=False,
                  training_items_constructed=len(items), train_case_ids=ids,
                  training_item_permutations_checked=len(items) * 4,
                  base_checkpoint_files=expected,
                  training_state_hashes={cid: hashlib.sha256(row["state"].encode()).hexdigest()
                                         for cid, row in zip(ids, rows, strict=True)},
                  configs={str(seed): config_values(specs["design"], seed) for seed in SEEDS})
    core.verify_checkpoint(checkpoint, specs["checkpoint"])
    return report


def validate_preflight(core, receipt, specs, script_sha):
    train_ids = sorted(c for c, role in specs["assignments"].items() if role == "train")
    expected_hashes = {c: hashlib.sha256(core.serialize_features(
        specs["features"][c], specs["tab_design"]["feature_names"],
        specs["tab_design"]["unobservable_features"]).encode()).hexdigest() for c in train_ids}
    if (receipt.get("status") != "Verified" or receipt.get("mode") != "FT_tokenizer_and_identity_only"
            or receipt.get("ft_script_sha256") != script_sha or receipt.get("core_pin") != CORE_PIN
            or receipt.get("core_script_sha256") != CORE_SHA
            or receipt.get("synthetic_placeholder_labels") is not True
            or receipt.get("real_routing_targets_read") is not False
            or receipt.get("train_case_ids") != train_ids
            or receipt.get("training_state_hashes") != expected_hashes
            or type(receipt.get("training_items_constructed")) is not int
            or receipt["training_items_constructed"] != len(train_ids)
            or type(receipt.get("training_item_permutations_checked")) is not int
            or receipt["training_item_permutations_checked"] != len(train_ids) * 4
            or core.digest(receipt.get("configs")) != core.digest(
                {str(seed): config_values(specs["design"], seed) for seed in SEEDS})):
        raise ValueError("FT tokenizer/item/config receipt differs")
    # Explicit adapter of the shared tokenizer proof; original receipt stays intact.
    common_receipt = {**receipt, "mode": "tokenizer_only", "code_sha256": receipt["core_script_sha256"]}
    core.validate_preflight_receipt(common_receipt, specs, CORE_SHA)


def execute(args):
    if args.output.exists() or args.output.resolve().is_relative_to(args.checkpoint.resolve()):
        raise ValueError("Output must be a new directory outside the source checkpoint")
    core = load_core(args.core_preparation)
    specs = core.load_specs(args.design_root, args.tabular_preparation, args.observations, args.split, args.policy)
    package = args.core_preparation / "code/laya-package"
    if args.command == "preflight":
        body = preflight(core, specs, package, args.checkpoint)
    else:
        if not all((args.preparation, args.preparation_pin, args.bge, args.bge_pin, args.qwen, args.qwen_pin)):
            raise ValueError("FT preparation and both complete action-evaluation pins required")
        core.freeze_members(args.preparation, args.preparation_pin,
                            ("implementation.json", "preflight/results.json", "code/scripts/train_legal_laya_controller.py"))
        implementation = read(args.preparation / "implementation.json")
        if (sha256(Path(__file__)) != implementation["ft_script_sha256"]
                or implementation["core_pin"] != CORE_PIN or implementation["design_pin"] != core.DESIGN_PIN):
            raise ValueError("FT implementation/preparation binding differs")
        receipt = read(args.preparation / "preflight/results.json")
        validate_preflight(core, receipt, specs, sha256(Path(__file__)))
        if (receipt["input_paths"] != specs["input_paths"]
                or receipt["runtime_versions"] != core.runtime_versions()
                or receipt["base_checkpoint_files"] != core.verify_checkpoint(args.checkpoint, specs["checkpoint"])):
            raise ValueError("FT preflight identity/version/config differs")
        _, data = specs["tab"].load_inputs(args.tabular_preparation, core.TABULAR_PIN,
                                           args.observations, args.split, args.policy,
                                           args.bge, args.bge_pin, args.qwen, args.qwen_pin)
        body = run_loaded(core, specs, data, args.checkpoint, args.output,
                          lambda: NativeRuntime(core, package))
        body.update(action_evaluations=data["result_pins"], reference_sha256=data["reference_sha256"])
    body.update(ft_script_sha256=sha256(Path(__file__)), core_script_sha256=CORE_SHA, core_pin=CORE_PIN,
                input_paths=specs["input_paths"], runtime_versions=core.runtime_versions(),
                created_at_utc=datetime.now(timezone.utc).isoformat(),
                provenance="Automated preparation on known development; prior source/tooling exposure, no human certification")
    write(args.output / "results.json", body)
    core.seal(args.output)
    return body


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("preflight", "run"))
    for name in ("core-preparation", "design-root", "tabular-preparation", "observations",
                 "split", "policy", "checkpoint", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("preparation", "bge", "qwen"):
        parser.add_argument("--" + name, type=Path)
    for name in ("preparation-pin", "bge-pin", "qwen-pin"):
        parser.add_argument("--" + name)
    result = execute(parser.parse_args())
    if any(s["status"] in {"seed_failed", "source_integrity_failed", "evaluated_with_explicit_failures",
                           "evaluated_with_calibration_failure"} for s in result.get("seeds", [])):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
