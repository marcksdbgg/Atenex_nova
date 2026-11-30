import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from evaluate_legal_e0_bundles import validate_bundle_trace
from legal_experiment_core import digest


@pytest.mark.parametrize("mutation", [
    "extra_roots", "root_order", "fake_attachment", "invented_relation",
    "erase_issues", "boolean_coordinate",
])
def test_rehashed_bundle_cannot_override_source_replay(mutation):
    expected = {"ranked_root_ids": ["first", "second"], "structural_attachments": [],
                "bundle": {"passages": [{"id": "first", "start": 0}],
                           "relations": [], "issues": [{"kind": "evidence_budget"}]}}
    expected["bundle_hash"] = digest(expected["bundle"])
    validate_bundle_trace(expected, copy.deepcopy(expected))
    changed = copy.deepcopy(expected)
    if mutation == "extra_roots":
        changed["ranked_root_ids"].append("gold-containing-window-not-retrieved")
    elif mutation == "root_order":
        changed["ranked_root_ids"].reverse()
    elif mutation == "fake_attachment":
        changed["structural_attachments"].append({"window_id": "other-source", "anchor_id": "first"})
    elif mutation == "invented_relation":
        changed["bundle"]["relations"].append({"id": "fake", "reviewed": True})
    elif mutation == "erase_issues":
        changed["bundle"]["issues"] = []
    elif mutation == "boolean_coordinate":
        changed["bundle"]["passages"][0]["start"] = False
    changed["bundle_hash"] = digest(changed["bundle"])
    with pytest.raises(ValueError, match="frozen source replay"):
        validate_bundle_trace(changed, expected)
