import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from compile_legal_temporal_registry import compile_groups


def fixture():
    fact = {"fact_id": "f", "evidence_unit_ids": ["date", "whole"], "support_only_unit_ids": ["context"],
            "subject_bindings": [{"unit_id": "subject"}], "formal_onset_candidate": "2023-11-23",
            "assertion": "broad assertion", "observed_date": None, "date_arithmetic": None,
            "temporal_role": "candidate", "hard_filter_allowed": False, "overwrite_valid_time": False,
            "applicability_to_case": "unknown", "end_date": None, "end_status": "unknown"}
    new = {**fact, "proposal_id": "new-f", "subject_unit_id": "subject", "assertion": "narrow assertion",
           "not_a_replacement_for_original": True,
           "minimal_complete_evidence_sets": [{"unit_ids": ["date", "whole"], "all_units_complete": True}]}
    group = {"group_id": "g", "original_fact_id": "f", "subject_unit_id": "subject",
             "original_required_all_of_unit_ids": ["date", "whole", "context"], "proposed_new_fact": new}
    judgment = {"group_id": "g", "original_fact_id": "f", "subject_unit_id": "subject",
        "original_required_all_of_unit_ids": ["date", "whole", "context"], "original_assertion_preserved": True,
        "substantive_support_error_found": False, "new_proposal_id": "new-f",
        "decision": "supported_new_scoped_assertion_given_authenticated_identity",
        "content_complete_evidence_sets": [{"unit_ids": ["date", "whole"], "and_within_set": True}]}
    return {"subject_groups": [group]}, {"groups": [judgment]}, {"facts": [fact]}


def test_narrowed_assertion_keeps_original_requirements_and_inputs_unchanged():
    inputs = fixture()
    before = copy.deepcopy(inputs)
    result = compile_groups(*inputs)[0]
    assert inputs == before
    assert result["fact_id"] == "new-f"
    assert result["original_required_all_of_unit_ids"] == ["date", "whole", "context"]
    assert result["required_all_of_unit_ids"] == ["date", "whole"]


@pytest.mark.parametrize("mutation", ["drop_context", "change_subject", "invent_date", "drop_proof", "activate"])
def test_changed_or_unreviewed_scope_is_rejected(mutation):
    proposal, review, metadata = fixture()
    g = proposal["subject_groups"][0]
    if mutation == "drop_context":
        g["original_required_all_of_unit_ids"].remove("context")
    elif mutation == "change_subject":
        g["subject_unit_id"] = "another"
    elif mutation == "invent_date":
        g["proposed_new_fact"]["formal_onset_candidate"] = "2099-01-01"
    elif mutation == "drop_proof":
        g["proposed_new_fact"]["minimal_complete_evidence_sets"][0]["unit_ids"] = ["date"]
    else:
        g["proposed_new_fact"]["hard_filter_allowed"] = True
    with pytest.raises(ValueError):
        compile_groups(proposal, review, metadata)
