import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from legal_experiment_core import digest
from prepare_legal_e0_candidates import (
    select_editorial_ids,
    validate_flat_records,
    validate_queries,
)


def flat_fixture():
    flat = {"document_id": "doc", "source_sha256": "source", "extraction_sha256": "extract",
            "version_id": "source", "start": 0, "end": 5, "text": "Texto", "page_start": 1, "page_end": 1}
    flat["id"] = "p-" + digest(flat)[:20]
    passage = SimpleNamespace(**flat, extraction_id="extract", version=SimpleNamespace(
        authority_role="unclassified_documentary_window", instrument_id="unknown",
        id="documentary:source", source_sha256="source"))
    return flat, {passage.id: passage}, {passage.id: {"kind": "whole_file_window"}}


@pytest.mark.parametrize("change", [
    {"document_id": "wrong"}, {"version_id": "wrong"}, {"start": False}, {"gold_answer": "injected"},
])
def test_flat_metadata_cannot_change_even_if_external_receipt_is_rehashed(change):
    flat, typed, origins = flat_fixture()
    assert validate_flat_records([flat], typed, origins) == {flat["id"]}
    with pytest.raises(ValueError):
        validate_flat_records([{**flat, **change}], typed, origins)


def test_relabelled_anchor_cannot_become_flat_candidate():
    flat, typed, origins = flat_fixture()
    typed[flat["id"]].version.authority_role = "official_original_clause"
    with pytest.raises(ValueError, match="immutable passage role"):
        validate_flat_records([flat], typed, origins)


@pytest.mark.parametrize("queries", [
    [{"id": "q", "question": "Pregunta", "answer": "gold"}],
    [{"id": "../q", "question": "Pregunta"}],
    [{"id": "q", "question": "Pregunta"}] * 2,
    [{"id": "q", "question": ""}],
])
def test_query_gold_or_invalid_identity_is_rejected(queries):
    with pytest.raises(ValueError):
        validate_queries(queries)


def fixture():
    passages = [SimpleNamespace(id=key, version=SimpleNamespace(source_sha256=source))
                for key, source in (("w1", "current"), ("w2", "current"),
                                    ("old", "historical"), ("anchor", "current"))]
    origins = {p.id: {"kind": "reviewed_source_anchor" if p.id == "anchor" else "whole_file_window"}
               for p in passages}
    policy = {"allowed_source_sha256": ["current"], "allowed_kind": "whole_file_window",
              "passage_ids": ["w1", "w2"]}
    return passages, origins, policy


def test_editorial_selection_requires_whole_source_not_answer_specific_windows():
    passages, origins, policy = fixture()
    assert select_editorial_ids(passages, origins, policy) == {"w1", "w2"}
    for ids in (["w1"], ["w1", "w2", "anchor"], ["w1", "w2", "old"], ["w1", "w1", "w2"]):
        with pytest.raises(ValueError, match="allowlist differs"):
            select_editorial_ids(passages, origins, {**policy, "passage_ids": ids})


def test_unavailable_editorial_source_fails_closed():
    passages, origins, policy = fixture()
    policy["allowed_source_sha256"].append("missing")
    with pytest.raises(ValueError, match="source absent"):
        select_editorial_ids(passages, origins, policy)
