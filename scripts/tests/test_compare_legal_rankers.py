import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from compare_legal_rankers import ADDITIONAL, BASELINES, comparisons, paired_rows


def fixture(configs):
    return [{"case_id": "q", "group_id": "g", "answerability": "answerable",
             **{c: {"primary": 1 / 3} for c in configs}}]


def test_pairing_rejects_duplicates_missing_cases_and_changed_group():
    first, second = fixture(BASELINES), fixture(ADDITIONAL)
    for invalid in ([], second * 2):
        with pytest.raises(ValueError, match="identities"):
            paired_rows(first, invalid)
    changed = copy.deepcopy(second)
    changed[0]["group_id"] = "other"
    with pytest.raises(ValueError, match="group"):
        paired_rows(first, changed)


def test_nine_comparisons_preserve_direction_and_question_unit():
    first, second = fixture(BASELINES), fixture(ADDITIONAL)
    second[0]["JINA"]["primary"] = 1
    result = comparisons(paired_rows(first, second))
    assert len(result) == 9
    for baseline in BASELINES:
        row = result["JINA-minus-" + baseline]
        assert row["difference"] == pytest.approx(2 / 3)
        assert row["cases"] == row["groups"] == 1


def test_unknown_not_imputed_or_case_removed():
    first, second = fixture(BASELINES), fixture(ADDITIONAL)
    second[0]["LAYA-ZS"]["primary"] = None
    result = comparisons(paired_rows(first, second))
    assert result["LAYA-ZS-minus-BGE"]["status"] == "not_computed"
    assert result["JINA-minus-BGE"]["difference"] == 0


@pytest.mark.parametrize("value", [True, -1, 2, float("nan"), "1"])
def test_invalid_means_cannot_be_accepted(value):
    first, second = fixture(BASELINES), fixture(ADDITIONAL)
    second[0]["JINA"]["primary"] = value
    with pytest.raises(ValueError, match="Invalid"):
        paired_rows(first, second)


@pytest.mark.parametrize("field,value", [("generator", "other"), ("generator_digest", "other"),
    ("prompt", "changed"), ("think", True), ("format", "text"), ("seeds", [1, 2, 3]),
    ("options", {"num_ctx": 16384, "num_predict": 768, "temperature": .2})])
def test_changed_additional_generator_protocol_rejected(tmp_path, field, value):
    import json

    from compare_legal_rankers import (
        GENERATOR,
        GENERATOR_DIGEST,
        RESPONSE_INSTRUCTION,
        verify_baseline_protocol,
    )

    protocol = {"generator": GENERATOR, "generator_digest": GENERATOR_DIGEST,
                "prompt": RESPONSE_INSTRUCTION, "options": {"num_ctx": 8192, "num_predict": 768, "temperature": .2},
                "think": False, "format": "json", "seeds": [418, 419, 420], "repetitions": 3}
    baseline = {"model": {"name": GENERATOR, "digest": GENERATOR_DIGEST},
                **{k: v for k, v in protocol.items() if k not in ("generator", "generator_digest")}}
    (tmp_path / "manifest-generate.json").write_text(json.dumps({"config": baseline}))
    assert verify_baseline_protocol(tmp_path, protocol, []) == {}
    protocol[field] = value
    with pytest.raises(ValueError, match="protocol differs"):
        verify_baseline_protocol(tmp_path, protocol, [])


def test_historical_baseline_outcome_mutation_rejected_by_original_receipt(tmp_path):
    from aggregate_legal_response_reviews import aggregate
    from prepare_legal_corpus import atomic_json, sha256
    path = tmp_path / 'blind-review-batch-01/adjudication-v1.json'
    atomic_json(path, {'observed_outputs': []})
    receipt = tmp_path / 'response-review-summary-v1.json'
    atomic_json(receipt, {'input_hashes': {str(path.relative_to(tmp_path)): sha256(path)}})
    pin = sha256(receipt)
    atomic_json(path, {'observed_outputs': [{'overall_supported_correct': True}]})
    with pytest.raises(ValueError, match='Frozen historical baseline'):
        aggregate(tmp_path, tmp_path / 'out.json', baseline_pin=pin)
    assert not (tmp_path / 'out.json').exists()
