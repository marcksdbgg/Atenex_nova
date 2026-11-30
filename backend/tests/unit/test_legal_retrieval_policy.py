"""Retrieval policies: weighted RRF, near-duplicate removal, role prior and rewrite cleaning (no models)."""

import hashlib

import pytest

from atenex_nova.legal_evidence.domain.retrieval_policy import (
    DEMOTED_ROLES,
    REWRITE_PROMPT,
    RetrievalPolicy,
    apply_role_prior,
    clean_rewrite,
    deduplicate,
    first_stage,
    order_by_scores,
    post_process,
    rank_order,
    rewrite_request,
    rrf,
)


def test_rewrite_prompt_is_the_frozen_experiment_prompt():
    # experiments/retrieval-lay-v1/rewrite-prompt-v1.txt
    assert hashlib.sha256(REWRITE_PROMPT.encode()).hexdigest() == (
        "b0d32c5e7a1f8326e64e17abf273d9daf3498b2483f5f2241b891150eea97674")
    assert rewrite_request("¿Q?").endswith("Pregunta del usuario:\n¿Q?\n")


def test_rewrite_cleaning_drops_think_blocks_and_falls_back_to_question():
    assert clean_rewrite("<think>x\ny</think>\n  recusación del juez \n", "q") == "recusación del juez"
    assert clean_rewrite("<think>only</think>  ", "pregunta") == "pregunta"


def test_rank_order_breaks_ties_by_corpus_index():
    assert rank_order([0.5, 0.9, 0.5, 0.1]) == [1, 0, 2, 3]


def test_rrf_weights_and_ties():
    order, fused = rrf([[0, 1, 2], [2, 1, 0]], [1, 1])
    assert order == [0, 2, 1]  # 0 and 2 tie at 1/61 + 1/63 (corpus order breaks it); 1 has 2/62, slightly less
    assert fused[0] == pytest.approx(1 / 61 + 1 / 63) and fused[1] == pytest.approx(2 / 62)
    order, _ = rrf([[0, 1, 2], [2, 1, 0]], [1, 2])
    assert order[0] == 2
    with pytest.raises(ValueError):
        rrf([[0, 1], [0]], [1, 1])
    with pytest.raises(ValueError):
        rrf([[0, 1]], [1, 1])


def test_first_stage_fuses_score_vectors_and_truncates_the_pool():
    lexical = [3.0, 2.0, 1.0, 0.0]
    dense = [0.0, 1.0, 2.0, 3.0]
    assert first_stage([lexical, dense], pool_size=2) == [0, 3]
    assert first_stage([lexical], pool_size=3) == [0, 1, 2]


def test_order_by_scores_keeps_pool_order_on_ties():
    assert order_by_scores(["a", "b", "c"], [1.0, 2.0, 1.0]) == ["b", "a", "c"]
    with pytest.raises(ValueError):
        order_by_scores(["a"], [1.0, 2.0])


def test_deduplicate_removes_near_copies_of_retained_candidates_only():
    base = "el acta carecerá de eficacia sólo si no existe certeza sobre las personas que intervinieron"
    texts = {"a": base, "b": base.upper().replace("Ó", "O"), "c": "texto distinto sobre plazos de apelación y recursos"}
    assert deduplicate(["a", "b", "c"], texts) == ["a", "c"]
    assert deduplicate(["c", "a"], texts) == ["c", "a"]
    assert deduplicate(["x", "y"], {"x": "uno dos", "y": "uno dos"}) == ["x"]  # short texts: one shingle each


def test_role_prior_moves_demoted_roles_five_positions_down_stably():
    ranked = [f"p{i}" for i in range(1, 9)]
    roles = {p: "compilación normativa" for p in ranked} | {"p1": "guía o manual oficial", "p2": "flujograma oficial"}
    assert apply_role_prior(ranked, roles) == ["p3", "p4", "p5", "p6", "p1", "p7", "p2", "p8"]
    assert "compilación normativa" not in DEMOTED_ROLES


def test_post_process_is_identity_for_h0_and_dedup_then_prior_for_q5():
    texts = {"a": "uno dos tres cuatro cinco seis", "b": "uno dos tres cuatro cinco seis", "c": "otro texto distinto aquí ya"}
    roles = {"a": "documento de consulta", "b": "compilación normativa", "c": "compilación normativa"}
    assert post_process(RetrievalPolicy.H0, ["a", "b", "c"], texts, roles) == ["a", "b", "c"]
    assert post_process(RetrievalPolicy.Q5, ["a", "b", "c"], texts, roles) == ["c", "a"]
