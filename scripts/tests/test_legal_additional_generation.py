import sys
from collections import UserDict
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from run_legal_additional_generation import (
    chat_token_count,
    context_mismatch,
    digest,
    inspect_generation_row,
    validate_saved,
)


class Tokenizer:
    def __init__(self, result):
        self.result = result

    def apply_chat_template(self, messages, **kwargs):
        assert messages == [{"role": "user", "content": "pregunta"}]
        assert kwargs == {"tokenize": True, "add_generation_prompt": True, "enable_thinking": False}
        return self.result


@pytest.mark.parametrize("result", [list(range(13)), UserDict(input_ids=list(range(13)), attention_mask=[1]*13)])
def test_counts_token_ids_instead_of_encoding_dictionary_keys(result):
    assert chat_token_count(Tokenizer(result), "pregunta") == 13


@pytest.mark.parametrize("result", [{"attention_mask": [1]}, {"input_ids": [[1, 2]]}, [], [True], [-1]])
def test_rejects_missing_batched_empty_or_invalid_token_ids(result):
    with pytest.raises(ValueError, match="flat sequence"):
        chat_token_count(Tokenizer(result), "pregunta")


def test_resume_cannot_skip_a_previously_saved_context_discrepancy():
    job = {"case_id": "c", "config_id": "JINA", "repetition": 0, "seed": 418,
           "bundle": {"bundle_hash": "b"}, "prompt": "q", "expected_prompt_tokens": 4000}
    row = {"run_hash": "r", "case_id": "c", "config_id": "JINA", "repetition": 0,
           "seed": 418, "bundle_hash": "b", "prompt_sha256": digest("q"),
           "expected_prompt_tokens": 4000, "raw_response": {"prompt_eval_count": 2}}
    with pytest.raises(ValueError, match="Saved context discrepancy"):
        validate_saved(row, job, "r")


@pytest.mark.parametrize("raw", [None, [], "bad", {"prompt_eval_count": True}, {"prompt_eval_count": 8000}])
def test_missing_or_invalid_service_counts_are_not_context_success(raw):
    assert context_mismatch(raw, 4000, {"num_predict": 768, "num_ctx": 8192})


@pytest.mark.parametrize("raw", [[], [1], "malformed", 42])
def test_non_object_service_output_is_inspectable_without_losing_raw(raw):
    row = {"status": "failed", "raw_response": raw, "complete_generation": False}
    body, citations, problems = inspect_generation_row(row)
    assert body is None and citations == []
    assert "service_response_not_object" in problems
    assert row["raw_response"] is raw


@pytest.mark.parametrize("count", [-1, 0])
def test_impossible_count_cannot_pass_the_template_allowance(count):
    assert context_mismatch({"prompt_eval_count": count}, 286, {"num_predict": 768, "num_ctx": 8192})
