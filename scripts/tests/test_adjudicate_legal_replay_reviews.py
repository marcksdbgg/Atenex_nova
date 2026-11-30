import copy
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from adjudicate_legal_replay_reviews import adjudicate, apply_overrides, primary
from prepare_legal_corpus import atomic_json, sha256
from prepare_legal_replay_review import inspect_response


def test_unresolved_judgment_is_not_success_but_known_failure_still_fails():
    row = {"conclusion_correct": True, "material_error": None,
           "all_material_claims_supported": True, "required_claims_covered": 1, "required_claims_total": 1}
    assert primary(row) is None
    row["required_claims_covered"] = 0
    assert primary(row) is False


@pytest.fixture
def replay(tmp_path):
    body = {"answer": "Texto legible", "claims": ["insufficiency"]}
    raw = {"status": "failed", "complete_generation": True,
           "raw_response": {"response": json.dumps(body), "done_reason": "stop"}}
    response = tmp_path / "raw.json"
    atomic_json(response, raw)
    problems = inspect_response(raw)[2]
    atomic_json(tmp_path / "packet.json", {"rows": [{"review_id": "r", "response": body, "required_claims": ["claim"]}]})
    atomic_json(tmp_path / "coordinator-key.json", {"r": {"kind": "observed", "path": str(response),
        "sha256": sha256(response), "case_id": "q", "config_id": "H0", "rep": 0, "answerability": "answerable"}})
    atomic_json(tmp_path / "technical-ledger.json", [{"review_id": "r", "problems": problems, "technical_complete": False}])
    review = {"review_id": "r", "conclusion_correct": True, "material_error": None, "material_errors": [],
              "required_claims_covered": 1, "required_claims_total": 1, "all_material_claims_supported": None,
              "overall_supported_correct": None, "citations": [], "reason": "Unassessable malformed element retained"}
    for letter in ("a", "b"):
        path = tmp_path / f"reviewer-{letter}/annotations.json"
        atomic_json(path, {"annotations" if letter == "a" else "reviews": [copy.deepcopy(review)]})
        atomic_json(tmp_path / f"coordinator-audit-{letter}-v1.json", {"errors": [], "anchors": [],
            "review_sha256": sha256(path), "packet_sha256": sha256(tmp_path / "packet.json")})
        atomic_json(tmp_path / f"coordinates-{letter}.json", {"errors": [],
            "review_sha256": sha256(path), "packet_sha256": sha256(tmp_path / "packet.json")})
    return tmp_path


def decisions(root):
    path = root / "decisions.json"
    atomic_json(path, {"scope": "synthetic technical failure fixture", "rows": {},
        "coordinate_audits": {letter: f"coordinates-{letter}.json" for letter in ("a", "b")},
        "expected_inputs": {str(p.relative_to(root)): sha256(p) for p in root.rglob("*.json") if p != path}})
    return path


def test_malformed_output_stays_in_denominator_and_unknown_legal_is_not_false(replay):
    original = (replay / "raw.json").read_bytes()
    adjudicate(replay, decisions(replay))
    result = json.loads((replay / "adjudication-v1.json").read_text())
    row = result["observed_outputs"][0]
    assert row["overall_supported_correct"] is None
    assert row["technical_complete"] is False and row["deployment_success"] is False
    assert result["metrics"]["H0"]["answerable"]["outputs"] == 1
    assert (replay / "raw.json").read_bytes() == original


def test_forged_technical_completion_rejected_even_with_matching_input_hash(replay):
    ledger = json.loads((replay / "technical-ledger.json").read_text())
    ledger[0]["technical_complete"] = True
    atomic_json(replay / "technical-ledger.json", ledger)
    with pytest.raises(ValueError, match="ledger inconsistent"):
        adjudicate(replay, decisions(replay))
    assert not (replay / "adjudication-v1.json").exists()


@pytest.mark.parametrize("changes", [{"review_id": "forged"}, {"citations": [{"quote": "invented"}]},
                                     {"required_claims_total": 0}, {"overall_supported_correct": True}])
def test_coordinator_cannot_bypass_citation_identity_guard(changes):
    with pytest.raises(ValueError, match="cannot change identities"):
        apply_overrides({}, {"overrides": changes}, 1)
