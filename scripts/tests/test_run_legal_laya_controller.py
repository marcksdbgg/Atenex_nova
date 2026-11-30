"""Weight-free tests: no real pilot outcomes, Laya model, neural fit or GPU."""

import copy
import importlib.util
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_legal_laya_controller as m

FEATURES = [
    "normative_version_count", "fact_date_resolved", "date_ambiguous", "pending_reference_count",
    "exception_count", "extraction_quality", "query_characters", "query_word_count",
    "numeric_date_pattern_count", "bm25_top_score", "bm25_top_margin", "bm25_score_std",
    "dense_top_score", "dense_top_margin", "dense_score_std", "hybrid_top_score",
    "hybrid_top_margin", "hybrid_score_std", "lexical_dense_jaccard_20",
    "lexical_dense_jaccard_50", "lexical_dense_jaccard_100", "candidate_count",
    "documentary_source_count", "candidate_characters", "evidence_tokens_consumed",
]


def question():
    return {"route": {"type": "choice", "instructions": "Select coverage then minimum workload.",
                      "criteria": {k: f"Choose depth {v}" for k, v in m.LABEL_DEPTH.items()}}}


def vector(i=0):
    return {k: None if j < 6 else float(i + j) for j, k in enumerate(FEATURES)}


def response(choice="KEEP_0"):
    return {"answers": {"route": {"type": "choice", "choice": choice,
                                 "probabilities": {k: .25 for k in m.LABEL_DEPTH},
                                 "confidence": 0., "answer_confidence": .25}},
            "usage": {"input_tokens": 100, "state_tokens_dropped": 0,
                      "truncated": False, "truncated_questions": []}}


def tabular():
    path = Path(__file__).resolve().parents[1] / "train_legal_controller_baselines.py"
    spec = importlib.util.spec_from_file_location("_test_laya_tab", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def sample():
    assignments = {"t0": "train", "t1": "train", "teacher": "teacher_validation",
                   **{f"v{i:02}": "tuning_validation" for i in range(30)}}
    features = {c: vector(i) for i, (c, role) in enumerate(assignments.items()) if role in m.ROLES}
    folds = [{"fold_id": i, "case_ids": [f"v{j:02}" for j in range(i * 10, (i + 1) * 10)],
              "group_ids": [f"g{j:02}" for j in range(i * 10, (i + 1) * 10)]} for i in range(3)]
    specs = {"tab": tabular(), "tab_design": {"feature_names": FEATURES,
             "unobservable_features": FEATURES[:6]}, "questions": question(),
             "assignments": assignments, "features": features, "folds": folds}
    results = {}
    for model in ("BGE", "QWEN"):
        results[model] = {}
        for cid in features:
            target_depth = 0 if int(cid[1:]) % 2 == 0 else 20
            for d in m.LABEL_DEPTH.values():
                cc = d >= target_depth
                results[model][cid, d] = {"case_id": cid, "role": assignments[cid],
                    "answerability": "answerable", "depth": d,
                    "coverage": {"cc": cc, "cei": 1. if cc else .5}, "used_tokens": 100}
    data = {"assignments": assignments, "features": {**features, "teacher": {"secret": "never use"}},
            "labels": dict.fromkeys(features, "answerable"), "results": results}
    return specs, data


class FakeBackend:
    synthetic = True

    def __init__(self):
        self.pairs = []
        self.fits = []
        self.predict_calls = []

    def predict(self, state, questions):
        self.predict_calls.append((state, questions))
        return m.decode_prediction(response())

    def records(self, pairs):
        self.pairs.extend(copy.deepcopy(pairs))
        return [(0, [3., 1., 0., -1.], pair[2]["route"], 4) for pair in pairs]

    def fit(self, records):
        self.fits.append(copy.deepcopy(records))
        return {"temperature": [2., 1., 1.], "temperature_by_options": {}}


def test_common_state_only_25_features_and_unknowns():
    state = m.serialize_features(vector(), FEATURES, FEATURES[:6])
    decoded = json.loads(state)
    assert list(decoded) == ["features"] and list(decoded["features"]) == FEATURES
    assert all(decoded["features"][k] is None for k in FEATURES[:6])
    assert list(json.loads(m.serialize_features(vector(), FEATURES, FEATURES[:6], True))["features"]) == list(reversed(FEATURES))


@pytest.mark.parametrize("defect", ["extra_id", "missing", "bool", "nan", "unknown_as_zero"])
def test_bad_feature_information_rejected(defect):
    v = vector()
    if defect == "extra_id":
        v["case_id"] = 1
    elif defect == "missing":
        v.pop(FEATURES[-1])
    elif defect == "bool":
        v[FEATURES[-1]] = True
    elif defect == "nan":
        v[FEATURES[-1]] = float("nan")
    else:
        v[FEATURES[0]] = 0
    with pytest.raises(ValueError):
        m.serialize_features(v, FEATURES, FEATURES[:6])


def test_rotation_factorial_and_teacher_excluded(sample):
    specs, _ = sample
    jobs = list(m.variants(specs))
    assert len(jobs) == 32 * 5 and all(j["case_id"] != "teacher" for j in jobs)
    assert all(set(json.loads(j["state"])["features"]) == set(FEATURES) for j in jobs)
    assert [j["order"] for j in jobs[:4]] == [list(o) for o in m.ORDERS]
    assert all(sorted(p[i] for p in m.ORDERS) == [0, 1, 2, 3] for i in range(4))


@pytest.mark.parametrize("order", [[0, 1, 2, True], [0, 1, 2, 2], [0., 1, 2, 3], [0, 1, 2]])
def test_strict_permutations(order):
    with pytest.raises(ValueError):
        m.with_order(question(), order)


def test_aliases_and_extra_questions_rejected():
    q = question()
    q["route"]["criteria"]["KEEP"] = q["route"]["criteria"].pop("KEEP_0")
    with pytest.raises(ValueError):
        m.validate_question(q)
    q = {**question(), "extra": {}}
    with pytest.raises(ValueError):
        m.validate_question(q)


def test_choice_preserved_when_rounded_probabilities_tie():
    r = response("RERANK_20")
    assert max(r["answers"]["route"]["probabilities"], key=r["answers"]["route"]["probabilities"].get) == "KEEP_0"
    assert m.decode_prediction(r)["depth"] == 20


@pytest.mark.parametrize("defect", ["alias", "count", "prob_bool", "sum", "trunc_bool", "drop_float", "options", "extra_q"])
def test_prediction_types_counts_and_truncation(defect):
    r = response()
    a, u = r["answers"]["route"], r["usage"]
    if defect == "alias":
        a["choice"] = "KEEP"
    elif defect == "count":
        a["probabilities"].pop("KEEP_0")
    elif defect == "prob_bool":
        a["probabilities"]["KEEP_0"] = True
    elif defect == "sum":
        a["probabilities"]["KEEP_0"] = .9
    elif defect == "trunc_bool":
        u["truncated"] = 0
    elif defect == "drop_float":
        u["state_tokens_dropped"] = 0.
    elif defect == "options":
        u["options"] = {"route": {"options_distinct": 3}}
    else:
        r["answers"]["unexpected"] = {}
    with pytest.raises(ValueError):
        m.decode_prediction(r)


def test_external_folds_only_tuning_and_whole_groups(sample):
    specs, _ = sample
    groups = [{"group_id": f"g{i:02}", "case_ids": [f"v{i:02}"], "role": "tuning_validation"} for i in range(30)]
    m.validate_folds(specs["folds"], specs["assignments"], groups)
    bad = copy.deepcopy(specs["folds"])
    bad[0]["case_ids"][0] = "teacher"
    with pytest.raises(ValueError):
        m.validate_folds(bad, specs["assignments"], groups)
    bad = copy.deepcopy(specs["folds"])
    bad[1]["case_ids"].append("v00")
    with pytest.raises(ValueError):
        m.validate_folds(bad, specs["assignments"], groups)


def test_full_fake_run_does_not_fit_neural_and_ignores_teacher(sample):
    specs, data = sample
    fake = FakeBackend()
    out = m.run_controllers(specs, data, fake)
    assert out["status"] == "evaluated" and out["primary_batch_size"] == 1
    assert out["inference_executed"] is False and out["neural_training_executed"] is False
    assert len(fake.pairs) == 30 and len(fake.fits) == 4
    assert [len(x) for x in fake.fits] == [20, 20, 20, 30]
    assert all(set(json.loads(state)["features"]) == set(FEATURES) for state, _, _ in fake.pairs)
    assert len(out["robustness"]) == 160
    zs, cal = out["controllers"]
    assert [(r["case_id"], r["depth"]) for r in zs["rows"]] == [(r["case_id"], r["depth"]) for r in cal["rows"]]
    assert all(r["role"] in m.ROLES for c in out["controllers"] for r in c["rows"])
    changed = copy.deepcopy(data)
    changed["features"]["teacher"] = {"gold": "anything"}
    changed["labels"]["teacher"] = "out_of_scope"
    again = FakeBackend()
    assert m.run_controllers(specs, changed, again) == out
    assert again.fits == fake.fits


def test_calibration_target_role_and_unknowns(sample):
    specs, data = sample
    data["results"]["BGE"]["v00", 20]["coverage"] = {"cc": None, "cei": None}
    targets, excluded = m.calibration_targets(data, "BGE", specs["tab"])
    assert len(targets) == 29 and excluded == {"v00": "unknown_action_outcome"}
    assert "t0" not in targets and "teacher" not in targets


def test_no_fit_or_neutral_fallback_under_minimum(sample):
    specs, _ = sample
    fake = FakeBackend()
    records = {f"v{i:02}": (0, [1., 0., 0., 0.], [1., 0., 0., 0.], 4) for i in range(9)}
    out = m.external_calibration(records, specs["folds"], fake)
    assert fake.fits == [] and out["final"]["temperature"] is None
    assert out["final"]["status"].startswith("unavailable")


def test_calibration_failure_and_positive_T_invariance(sample):
    specs, _ = sample
    class Broken(FakeBackend):
        def fit(self, records):
            raise RuntimeError("explicit failure")
    records = {f"v{i:02}": (0, [3., 1., 0., -1.], [float(j == i % 2) for j in range(4)], 4) for i in range(30)}
    out = m.external_calibration(records, specs["folds"], Broken())
    assert out["final"]["status"] == "calibration_failed"
    for temperature in (.5, 1., 2., 5.):
        p = m.softmax([-2., 3., 2., 0.], temperature)
        assert max(range(4), key=p.__getitem__) == 1
    for temperature in (True, 0., -.1, float("nan"), 6.):
        with pytest.raises(ValueError):
            m.softmax([0., 1., 2., 3.], temperature)


def test_calibration_record_order_no_rounding_or_type_repair():
    ids, targets = ["v0"], {"v0": "RERANK_20"}
    canonical = {"v0": {"choice": "RERANK_20"}}
    good = [(0, [1., 3., 0., -1.], [0., 1., 0., 0.], 4)]
    assert set(m.validate_records(good, ids, targets, canonical)) == {"v0"}
    for bad in ([(True, *good[0][1:])], [(0, [1., "3", 0., -1.], good[0][2], 4)],
                [(0, good[0][1], [1., 0., 0., 0.], 4)], good * 2):
        with pytest.raises(ValueError):
            m.validate_records(bad, ids, targets, canonical)


def agent():
    return SimpleNamespace(device=SimpleNamespace(type="cuda"), backend="eager", dtype="torch.float16",
                           amp_enabled=True, cpu_fallback_count=0, last_fallback_reason=None,
                           model=SimpleNamespace(training=False), cfg={"max_len": 2048, "head_max_len": 512},
                           parallel_options=False, _fast=None, _compiled=False,
                           lang_temperatures={}, binning_map=None, hooks=())


@pytest.mark.parametrize("attribute,value", [("cpu_fallback_count", 1), ("cpu_fallback_count", False),
    ("dtype", "torch.float32"), ("amp_enabled", False), ("parallel_options", True),
    ("lang_temperatures", {"es": {}}), ("binning_map", {}), ("hooks", ["rewrite"])])
def test_runtime_fallback_or_hidden_processing_rejected(attribute, value):
    backend = m.LayaBackend.__new__(m.LayaBackend)
    backend.agent = agent()
    backend.check()
    setattr(backend.agent, attribute, value)
    with pytest.raises(ValueError):
        backend.check()


def test_primary_batch_one_and_effective_cfg_required():
    backend = m.LayaBackend.__new__(m.LayaBackend)
    backend.agent, backend.calls = agent(), 0
    calls = []
    def predict(states, questions, **kwargs):
        calls.append((states, kwargs))
        return [response()]
    backend.agent.predict_batch = predict
    assert backend.predict("state", question())["choice"] == "KEEP_0"
    assert calls[0][1]["batch_size"] == 1 and calls[0][1]["max_len"] == 2048
    backend.agent.cfg["max_len"] = 1024
    with pytest.raises(ValueError):
        backend.predict("state", question())


def test_failures_retained_without_canonical_substitution(sample):
    specs, data = sample
    class Broken(FakeBackend):
        def predict(self, state, questions):
            raise RuntimeError("no GPU")
    out = m.run_controllers(specs, data, Broken())
    assert len(out["robustness"]) == 160
    assert out["robustness"][0]["status"] == "inference_failed"
    assert out["robustness"][1]["status"] == "not_attempted_after_runtime_failure"
    assert all(r["depth"] is None and r["coverage"]["cc"] is None for c in out["controllers"] for r in c["rows"])


def test_frozen_files_paths_memberships_and_tamper(tmp_path):
    m.write(tmp_path / "a.json", {"a": 1})
    m.seal(tmp_path)
    pin = m.sha256(tmp_path / "freeze.json")
    m.freeze_members(tmp_path, pin, ["a.json"])
    m.write(tmp_path / "a.json", {"a": 2})
    with pytest.raises(ValueError):
        m.freeze_members(tmp_path, pin, ["a.json"])
    m.write(tmp_path / "freeze.json", {"files": {"../outside": "0" * 64}})
    with pytest.raises(ValueError):
        m.freeze_members(tmp_path, m.sha256(tmp_path / "freeze.json"))


def test_v3_loader_integration_integer_cc_without_source_mutation(tmp_path, monkeypatch):
    source = Path(__file__).resolve().parents[1] / "train_legal_controller_baselines.py"
    m.write(tmp_path / "design.json", {})
    m.write(tmp_path / "reference-binding.json", {})
    target = tmp_path / "code/scripts/train_legal_controller_baselines.py"
    target.parent.mkdir(parents=True)
    target.write_bytes(source.read_bytes())
    m.write(tmp_path / "implementation.json", {"train_script_sha256": m.sha256(target)})
    m.seal(tmp_path)
    pin = m.sha256(tmp_path / "freeze.json")
    monkeypatch.setattr(m, "TABULAR_PIN", pin)
    tab = m.load_tabular(tmp_path, pin)
    rows = [{"case_id": "c", "role": "train", "answerability": "answerable", "depth": d,
             "coverage": {"cc": int(d == 100), "cei": 1. if d == 100 else .5}, "used_tokens": 10}
            for d in m.LABEL_DEPTH.values()]
    result = {"status": "Verified", "model": "BGE", "reference_sha256": "r", "split_pin": "s", "policy_pin": "p", "rows": rows}
    before = copy.deepcopy(result)
    indexed, _ = tab.validate_result(result, "BGE", {"c": "train"}, "r", "s", "p")
    assert result == before and all(type(r["coverage"]["cc"]) is bool for r in indexed.values())
    result["rows"][0]["coverage"]["cc"] = 0.
    with pytest.raises(ValueError):
        tab.validate_result(result, "BGE", {"c": "train"}, "r", "s", "p")
    target.write_text("tamper")
    with pytest.raises(ValueError):
        m.load_tabular(tmp_path, pin)


def test_cli_help_is_isolated_and_does_not_import_model(tmp_path):
    import subprocess
    script = Path(m.__file__)
    env = dict(os.environ)
    if env.get("LD_LIBRARY_PATH"):
        env["LD_LIBRARY_PATH"] = ":".join(str(Path(p).resolve()) for p in env["LD_LIBRARY_PATH"].split(":"))
    probe = ("import runpy,sys\n"
             f"sys.argv=[{str(script)!r}, '--help']\n"
             "try: runpy.run_path(sys.argv[0], run_name='__main__')\n"
             "except SystemExit as exc: assert exc.code == 0\n"
             "assert 'torch' not in sys.modules and 'laya' not in sys.modules\n")
    out = subprocess.run([sys.executable, "-I", "-B", "-c", probe],
                         cwd=tmp_path, env=env, capture_output=True, text=True, check=True)
    assert "preflight" in out.stdout and "run" in out.stdout


def test_checkpoint_alias_and_temperature_pins_fail(tmp_path):
    with pytest.raises(ValueError):
        m.verify_checkpoint(Path("multilingual"), {"files": []})
    m.write(tmp_path / "rl_agent_config.json", {"temperature": [1., 1., 1.], "temperature_by_options": {}})
    inspection = {"files": [{"relative_path": "rl_agent_config.json", "sha256": m.sha256(tmp_path / "rl_agent_config.json")}]}
    m.verify_checkpoint(tmp_path, inspection)
    m.write(tmp_path / "rl_agent_config.json", {"temperature": [2., 1., 1.], "temperature_by_options": {}})
    with pytest.raises(ValueError):
        m.verify_checkpoint(tmp_path, inspection)
    for value in (0, -1, True, float("nan")):
        with pytest.raises(ValueError):
            m.validate_temperature({"temperature": [value, 1., 1.], "temperature_by_options": {}})


def test_summary_unknown_is_not_a_negative_or_latency_claim():
    rows = [{"role": "train", "answerability": "answerable", "coverage": {"cc": True, "cei": 1.}, "candidate_workload_requested": 20},
            {"role": "train", "answerability": "answerable", "coverage": {"cc": None, "cei": None}, "candidate_workload_requested": None}]
    result = m.summarize(rows)[0]
    assert result["cases"] == 2 and result["cc_unknown"] == 1
    assert result["cc_mean"] is None and result["cei_mean"] is None and result["candidate_workload_mean"] is None
    assert "latency" not in result


class TinyTokenizer:
    cls_token_id, sep_token_id, mask_token_id, mask_token = 1, 2, 3, "[MASK]"

    def __call__(self, text, **kwargs):
        return {"input_ids": [ord(c) + 10 for c in text]}


class TinySequenceBuilder:
    def __init__(self, defect=None):
        self.defect = defect

    @staticmethod
    def render_options(q):
        return [f"{k}: {v}" for k, v in q["crit"].items()]

    def build_head(self, tok, q, head_len, order):
        ids = [tok.cls_token_id, *tok("choice question: " + q["ins"])["input_ids"], tok.sep_token_id]
        for i in order:
            ids.extend([tok.mask_token_id, *tok(" " + self.render_options(q)[i])["input_ids"]])
        ids.append(tok.sep_token_id)
        if self.defect == "instructions":
            ids.pop(2)
        return ids, [0, 1, 2, 3], {"options_distinct": 3 if self.defect == "collapse" else 4}

    def build_sequence(self, tok, state, q, max_len, head_len, **kwargs):
        head, _, options = self.build_head(tok, q, head_len, kwargs["option_order"])
        state_ids = tok(state)["input_ids"]
        ids = head + state_ids + [tok.sep_token_id]
        if self.defect == "length":
            ids = [0] * (max_len + 1)
        markers = [0, 1, 2] if self.defect == "markers" else [0, 1, 2, 3]
        return ids, markers, options, {"state_tokens": len(state_ids),
            "state_tokens_dropped": int(self.defect == "state"), "truncated": self.defect == "state"}


def test_tokenizer_only_preflight_complete_grid(sample):
    specs, _ = sample
    result = m.tokenizer_preflight(specs, TinyTokenizer(), TinySequenceBuilder())
    assert result["sequences"] == 160 and result["cases"] == 32
    assert result["model_loaded"] is False and result["pilot_outcomes_read"] is False
    assert result["primary_batch_size"] == 1
    result["code_sha256"] = "runner"
    m.validate_preflight_receipt(result, specs, "runner")


@pytest.mark.parametrize("defect", ["script", "duplicate", "missing", "state", "bool_count", "bool_option"])
def test_preflight_receipt_binding_and_counts(sample, defect):
    specs, _ = sample
    result = m.tokenizer_preflight(specs, TinyTokenizer(), TinySequenceBuilder())
    result["code_sha256"] = "runner"
    if defect == "script":
        result["code_sha256"] = "other"
    elif defect == "duplicate":
        result["rows"].append(result["rows"][0])
    elif defect == "missing":
        result["rows"].pop()
    elif defect == "state":
        result["rows"][0]["state_sha256"] = "other"
    elif defect == "bool_count":
        result["sequences"] = True
    else:
        result["rows"][0]["options_distinct"] = True
    with pytest.raises(ValueError):
        m.validate_preflight_receipt(result, specs, "runner")


@pytest.mark.parametrize("defect", ["instructions", "collapse", "length", "markers", "state"])
def test_tokenizer_preflight_refuses_silent_loss(sample, defect):
    specs, _ = sample
    with pytest.raises(ValueError):
        m.tokenizer_preflight(specs, TinyTokenizer(), TinySequenceBuilder(defect))


def test_scoped_cpu_fallback_cannot_be_hidden_after_return():
    backend = m.LayaBackend.__new__(m.LayaBackend)
    backend.agent, backend.calls = agent(), 0
    def predict(states, questions, **kwargs):
        backend.agent.cpu_fallback_count = 1
        return [response()]
    backend.agent.predict_batch = predict
    with pytest.raises(ValueError):
        backend.predict("state", question())
    assert backend.calls == 1


def test_no_specialist_does_not_call_backend_and_keeps_unknown_rows(sample):
    specs, data = sample
    data["results"]["QWEN"]["v00", 100]["coverage"] = {"cc": None, "cei": None}
    out = m.run_controllers(specs, data, None)
    assert out["status"] == "specialist_unavailable" and out["inference_executed"] is False
    assert len(out["robustness"]) == 160
    assert all(len(c["rows"]) == 32 and all(r["depth"] is None for r in c["rows"]) for c in out["controllers"])


def test_calibration_helper_disables_internal_random_split():
    backend = m.LayaBackend.__new__(m.LayaBackend)
    backend.agent = agent()
    calls = []
    def fit(records, **kwargs):
        calls.append((records, kwargs))
        return {"temperature": [1.5, 1., 1.], "temperature_by_options": {}}
    backend.agent.fit_temperatures = fit
    backend.fit([(0, [1., 0., 0., 0.], [1., 0., 0., 0.], 4)])
    assert calls[0][1] == {"compute_ece": False, "seed": 418}


@pytest.mark.parametrize("defect", [None, "model", "config", "version", "temperature"])
def test_calibration_persistence_has_hard_identity_guards(tmp_path, defect):
    backend = m.LayaBackend.__new__(m.LayaBackend)
    backend.agent = agent()
    backend.agent.model_id_or_path = str(tmp_path / "checkpoint")
    def save(path):
        payload = {"version": 2, "model_id_or_path": backend.agent.model_id_or_path,
                   "subfolder": None, "config": dict(backend.agent.cfg),
                   "temperature": [2., 1., 1.], "temperature_by_options": {}}
        if defect == "model":
            payload["model_id_or_path"] = "other checkpoint"
        elif defect == "config":
            payload["config"]["max_len"] = 1024
        elif defect == "version":
            payload.pop("version")
        elif defect == "temperature":
            payload["temperature"][0] = -1.
        m.write(Path(path), payload)
    backend.agent.save_calibration = save
    path = tmp_path / "calibration.json"
    if defect is not None:
        with pytest.raises(ValueError):
            backend.save(path, {"design_pin": m.DESIGN_PIN})
    else:
        backend.save(path, {"design_pin": m.DESIGN_PIN})
        assert m.read(path.with_suffix(".identity.json"))["calibration_sha256"] == m.sha256(path)


def test_calibration_argmax_discrepancy_is_retained_without_credit(sample):
    specs, data = sample
    class Inconsistent(FakeBackend):
        def predict(self, state, questions):
            label = "RERANK_20" if self.fits else "KEEP_0"
            return m.decode_prediction(response(label))
    out = m.run_controllers(specs, data, Inconsistent())
    assert out["status"] == "evaluated_with_calibration_failure"
    assert out["calibration"]["status"] == "calibration_or_invariance_failed"
    assert len(out["calibration"]["records"]) == 30
    assert out["calibration"]["prediction_attempts"][0]["prediction"]["choice"] == "RERANK_20"
    assert all(r["depth"] is None for r in out["controllers"][1]["rows"])
    assert all(r["prediction"]["raw"]["answers"]["route"]["choice"] == "KEEP_0" for r in out["controllers"][0]["rows"])


@pytest.mark.parametrize("attempts,expected", [(0, False), (1, None)])
def test_failed_before_return_does_not_claim_completed_inference(sample, attempts, expected):
    specs, data = sample
    class NoResult(FakeBackend):
        synthetic = False
        calls = 0
        completed_model_calls = 0
        def predict(self, state, questions):
            self.calls += attempts
            raise RuntimeError("pre-forward or model API failure")
    out = m.run_controllers(specs, data, NoResult())
    assert out["inference_executed"] is expected
    assert out["inference_attempted"] is bool(attempts)
