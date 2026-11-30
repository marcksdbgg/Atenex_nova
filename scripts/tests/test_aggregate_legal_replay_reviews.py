import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aggregate_legal_replay_reviews import OUTCOMES, aggregate, summarize


def test_unknown_and_failure_are_retained_in_denominator():
    rows = [{"provenance": {"case_id": "q"}, **dict.fromkeys(OUTCOMES, value)}
            for value in (True, False, None)]
    result = summarize(rows)
    assert result["outputs"] == 3 and result["distinct_questions"] == 1
    assert result["outcomes"]["overall_supported_correct"] == {
        "true": 1, "false": 1, "unknown": 1, "true_fraction_of_all_outputs": 1 / 3}


def test_no_reviews_cannot_publish_complete_experiment(tmp_path):
    source, replay = tmp_path / "source", tmp_path / "replay"
    source.mkdir()
    replay.mkdir()
    (source / "dataset.json").write_text(json.dumps({"cases": [{"id": "q"}]}))
    (replay / "manifest.json").write_text(json.dumps({"source_root": str(source), "frozen_input_sha256": {}}))
    output = tmp_path / "summary.json"
    with pytest.raises(ValueError, match="Incomplete factorial"):
        aggregate(source, replay, output)
    assert not output.exists()
