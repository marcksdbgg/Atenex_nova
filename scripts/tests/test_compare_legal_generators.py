import copy
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from compare_legal_generators import (
    assert_derived_summary,
    comparisons,
    g1_technical_problems,
    paired_rows,
)


@pytest.mark.parametrize("field", ["per_question_deployment_means", "metrics_by_answerability",
                                  "controls_passed", "response_hashes"])
def test_derived_summary_tampering_is_rejected(field):
    original = {field: {"value": 0}}
    tampered = {field: {"value": 1}}
    assert_derived_summary(original, original, (field,))
    with pytest.raises(ValueError, match="derived field differs"):
        assert_derived_summary(tampered, original, (field,))


def test_rounding_tolerance_is_confined_to_bootstrap_floats():
    field = "exploratory_paired_group_bootstrap"
    original = {field: {"ci95": [0.10344827586206896, 0.2]}}
    rounded = {field: {"ci95": [0.10344827586206895, 0.2]}}
    assert_derived_summary(rounded, original, (field,))
    rounded[field]["ci95"][0] += 1e-10
    with pytest.raises(ValueError, match="derived field differs"):
        assert_derived_summary(rounded, original, (field,))
    with pytest.raises(ValueError, match="derived field differs"):
        assert_derived_summary({"mean": 0.1 + 1e-16}, {"mean": 0.1}, ("mean",))


def test_legacy_completion_uses_positive_server_evidence_without_editing_source():
    body = {"answer": "Respuesta", "claims": [], "insufficiency": None}
    row = {"status": "ok", "response": body,
           "raw_response": {"done": True, "done_reason": "stop", "response": json.dumps(body)}}
    assert g1_technical_problems(row) == []
    assert "complete_generation" not in row
    row["raw_response"]["done_reason"] = "length"
    assert "generation_not_complete" in g1_technical_problems(row)
    row["raw_response"]["done_reason"] = "stop"
    row["raw_response"]["done"] = False
    assert "generation_not_complete" in g1_technical_problems(row)


def fixture():
    return [{"case_id": "q", "group_id": "g", "answerability": "answerable",
             **{c: {"primary": 1 / 3} for c in ("H0", "BGE", "QWEN")}}]


def test_mismatched_group_or_question_is_rejected():
    first = fixture()
    second = copy.deepcopy(first)
    second[0]["group_id"] = "other"
    with pytest.raises(ValueError, match="group"):
        paired_rows(first, second)
    with pytest.raises(ValueError, match="identities"):
        paired_rows(first, [])


def test_unknown_judgment_not_silently_dropped_or_imputed():
    first, second = fixture(), fixture()
    second[0]["BGE"]["primary"] = None
    result = comparisons(paired_rows(first, second))
    assert result["BGE"]["status"] == "not_computed"
    assert result["H0"]["difference"] == 0
    assert result["H0"]["cases"] == 1


def test_repetition_averages_are_one_question_and_direction_is_explicit():
    first, second = fixture(), fixture()
    second[0]["QWEN"]["primary"] = 1
    result = comparisons(paired_rows(first, second))["QWEN"]
    assert result["difference"] == pytest.approx(2 / 3)
    assert result["cases"] == result["groups"] == 1


def test_generator_comparison_requires_external_historical_pin(tmp_path):
    from compare_legal_generators import compare
    (tmp_path / 'response-review-summary-v1.json').write_text('{}')
    with pytest.raises(ValueError, match='receipt pin mismatch'):
        compare(tmp_path, tmp_path, tmp_path / 'first', tmp_path / 'second', tmp_path / 'out', baseline_pin='wrong')
    assert not (tmp_path / 'out').exists()
