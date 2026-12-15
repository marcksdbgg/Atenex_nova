"""P1 retrieval: equal-weight RRF without overlap heuristics or double counting, weighted facets, chunk-only pool."""

from __future__ import annotations

import pytest

from atenex_nova.application.orchestrators.retrieval_orchestrator import (
    RetrievalOrchestrator,
    SearchHit,
)
from atenex_nova.application.policies.multi_query_retrieval_policy import RetrievalQueryVariant
from atenex_nova.domain.entities.query import Query
from atenex_nova.domain.services.discourse_markers import (
    has_contradiction_marker,
    has_contrast_marker,
    sentence_pair_relation,
)
from atenex_nova.domain.services.evidence_ranking import fuse_ranked_lists, order_fused
from atenex_nova.shared.config.settings import Settings

QUESTION = "plazo de prescripción de la acción penal"


def _query(text: str = QUESTION) -> Query:
    return Query(id="q", collection_id="c", text=text, normalized_text=text, language="es", intent="factual",
                 route_mode="factual_local", retrieval_text="")


def _hit(source_id: str, snippet: str = "", source_type: str = "chunk", score: float = 0.0,
         heading: bool = False) -> SearchHit:
    return SearchHit(id=source_id, source_type=source_type, source_id=source_id, document_id="d", title="",
                     snippet=snippet, score=score, rank=0,
                     metadata={"source_text": snippet, **({"heading_path": ["T"]} if heading else {})})


def _orchestrator(**overrides: object) -> RetrievalOrchestrator:
    orchestrator = RetrievalOrchestrator.__new__(RetrievalOrchestrator)
    orchestrator._settings = Settings(_env_file=None, **overrides)
    orchestrator._passage_reranker_factory = None
    orchestrator._passage_rerank_audit = None
    return orchestrator


def _variant(index: int, kind: str = "original", weight: float = 1.0) -> RetrievalQueryVariant:
    return RetrievalQueryVariant(index=index, kind=kind, text=f"v{index}", audit_text=f"v{index}", weight=weight)


def test_fuse_ranked_lists_is_plain_rrf_without_double_counting() -> None:
    fused = fuse_ranked_lists([["a", "b", "c"], ["b", "a", "d"]])
    assert fused["a"] == pytest.approx(1 / 61 + 1 / 62)
    assert fused["b"] == pytest.approx(1 / 62 + 1 / 61)
    assert fused["c"] == pytest.approx(1 / 63) and fused["d"] == pytest.approx(1 / 63)
    assert order_fused(fused) == ["a", "b", "c", "d"]  # ties by first appearance
    # an id repeated inside one list counts once, at its first position
    assert fuse_ranked_lists([["a", "a", "b"]]) == {"a": pytest.approx(1 / 61), "b": pytest.approx(1 / 62)}
    weighted = fuse_ranked_lists([["a"], ["b"]], weights=[1.0, 0.3], k=10)
    assert weighted == {"a": pytest.approx(1 / 11), "b": pytest.approx(0.3 / 11)}
    with pytest.raises(ValueError):
        fuse_ranked_lists([["a"]], weights=[1.0, 1.0])
    with pytest.raises(ValueError):
        fuse_ranked_lists([["a"]], k=0)


def test_rrf_fusion_ignores_lexical_overlap_headings_and_route_weights() -> None:
    orchestrator = _orchestrator(evidence_profile="legal-pe")
    dense = [_hit("d1"), _hit("both"), _hit("d3")]
    # the sparse-only hit repeats the whole question and has a heading: the legacy heuristic would put it first
    sparse = [_hit("both"), _hit("echo", snippet=QUESTION, heading=True)]
    fused = orchestrator._fuse_hits(_query(), dense, sparse, "factual_local", limit=1)
    assert [hit.source_id for hit in fused] == ["both", "d1", "echo", "d3"]  # whole union, not cut to the limit
    scores = {hit.source_id: hit.score for hit in fused}
    assert scores["both"] == pytest.approx(1 / 62 + 1 / 61)  # one term per channel, never counted twice
    assert scores["d1"] == pytest.approx(1 / 61)
    assert scores["echo"] == pytest.approx(1 / 62)
    assert scores["d3"] == pytest.approx(1 / 63)
    assert fused[0].metadata["first_stage_fusion"] == "rrf"
    assert fused[0].metadata["first_stage_channel_ranks"] == {"dense": 2, "sparse": 1}
    assert [hit.rank for hit in fused] == [1, 2, 3, 4]


def test_heuristic_fusion_stays_available_and_is_the_generic_default() -> None:
    dense = [_hit("d1"), _hit("both"), _hit("d3")]
    sparse = [_hit("both"), _hit("echo", snippet=QUESTION, heading=True)]
    legacy = _orchestrator()  # generic-es
    fused = legacy._fuse_hits(_query(), dense, sparse, "factual_local", limit=10)
    assert fused[0].source_id == "echo"  # lexical overlap dominates the legacy score
    assert "first_stage_fusion" not in (fused[0].metadata or {})
    configured = _orchestrator(evidence_profile="legal-pe", retrieval_fusion="heuristic")
    assert configured._fuse_hits(_query(), dense, sparse, "factual_local", limit=10)[0].source_id == "echo"
    generic_rrf = _orchestrator(retrieval_fusion="rrf")
    assert generic_rrf._fuse_hits(_query(), dense, sparse, "factual_local", limit=10)[0].source_id == "both"


def test_single_channel_rrf_has_no_heuristics() -> None:
    orchestrator = _orchestrator(evidence_profile="legal-pe")
    only_dense = [_hit("a"), _hit("b", snippet=QUESTION, heading=True)]
    ranked = orchestrator._rank_single_channel(_query(), only_dense, "factual_local", limit=1, query_text=QUESTION)
    assert [(hit.source_id, hit.score) for hit in ranked] == [("a", pytest.approx(1 / 61)), ("b", pytest.approx(1 / 62))]
    legacy = _orchestrator()._rank_single_channel(_query(), [_hit("a"), _hit("b", snippet=QUESTION, heading=True)],
                                                  "factual_local", limit=5, query_text=QUESTION)
    assert legacy[0].source_id == "b"


def test_variant_fusion_in_rrf_mode_is_one_rrf_over_every_variant_and_channel_list() -> None:
    orchestrator = _orchestrator(evidence_profile="legal-pe")
    lists = {
        ("q", "dense"): ["a", "b", "c", "d"], ("q", "sparse"): ["c", "e"],
        ("rw", "dense"): ["d", "a"], ("rw", "sparse"): ["f", "c", "b"],
    }
    results = []
    for index, name in enumerate(("q", "rw")):
        fused = orchestrator._fuse_hits(_query(), [_hit(i) for i in lists[(name, "dense")]],
                                        [_hit(i) for i in lists[(name, "sparse")]], "factual_local", limit=100)
        results.append((_variant(index), fused, 0.0))
    pool = orchestrator._fuse_query_variant_hits(results, limit=4)
    reference = fuse_ranked_lists(list(lists.values()))
    assert order_fused(reference) == ["c", "a", "d", "b", "f", "e"]
    assert [hit.source_id for hit in pool] == ["c", "a", "d", "b"]
    for hit in pool:
        assert hit.score == pytest.approx(reference[hit.source_id])
    assert pool[0].metadata["retrieval_query_expanded"] is True


def test_facet_variants_weigh_less_than_the_question_in_both_fusions() -> None:
    for overrides in ({"evidence_profile": "legal-pe"}, {}):
        orchestrator = _orchestrator(**overrides)
        question = orchestrator._fuse_hits(_query(), [_hit("from_question")], [_hit("from_question")],
                                           "factual_local", limit=10)
        facet = orchestrator._fuse_hits(_query(), [_hit("from_facet")], [_hit("from_facet")], "factual_local", limit=10)
        pool = orchestrator._fuse_query_variant_hits(
            [(_variant(0), question, 0.0), (_variant(1, "facet", weight=0.3), facet, 0.0)], limit=10)
        scores = {hit.source_id: hit.score for hit in pool}
        assert [hit.source_id for hit in pool] == ["from_question", "from_facet"]
        assert scores["from_facet"] == pytest.approx(0.3 * scores["from_question"])


def test_legal_pool_keeps_only_chunks() -> None:
    hits = [
        _hit("edge", snippet="Relación: la afirmación 'a' contradice a 'b'.", source_type="graph_edge", score=0.9),
        _hit("prop", snippet="oración suelta", source_type="proposition", score=0.8),
        _hit("sum", snippet="resumen", source_type="summary", score=0.7),
        _hit("c1", snippet="texto del artículo", score=0.03),
        _hit("c2", snippet="otro artículo", score=0.02),
    ]

    class _Order:
        def scores(self, question: str, ids: list[str]) -> list[float]:
            return [float(len(ids) - position) for position in range(len(ids))]

    legal = _orchestrator(evidence_profile="legal-pe")
    legal._passage_reranker_factory = lambda texts: _Order()
    ranked = legal._rank_hits(_query(), [*hits], "multi_hop", limit=10)
    assert [hit.source_id for hit in ranked] == ["c1", "c2"]
    assert legal._passage_rerank_audit is not None and legal._passage_rerank_audit["pool_size"] == 2

    generic = _orchestrator()
    generic._passage_reranker_factory = lambda texts: _Order()
    assert {hit.source_type for hit in generic._rank_hits(_query(), [*hits], "multi_hop", limit=10)} == {
        "graph_edge", "proposition", "summary", "chunk"}
    widened = _orchestrator(evidence_profile="legal-pe", retrieval_pool_source_types=["chunk", "summary"])
    widened._passage_reranker_factory = lambda texts: _Order()
    assert {hit.source_id for hit in widened._rank_hits(_query(), [*hits], "multi_hop", limit=10)} == {"sum", "c1", "c2"}


def test_channel_depth_is_configurable_independently_of_the_pool() -> None:
    default = _orchestrator(passage_reranker="cross_encoder", retrieval_pool_size=100)
    assert default._chunk_channel_depth(40) == 100
    deep = _orchestrator(passage_reranker="cross_encoder", retrieval_pool_size=100, retrieval_candidate_depth=1000)
    assert deep._chunk_channel_depth(40) == 1000
    assert deep._chunk_candidate_limit(20) == 100  # the fused pool stays at the pool size
    assert _orchestrator()._chunk_channel_depth(40) == 40  # legacy path untouched
    legal = _orchestrator(evidence_profile="legal-pe", passage_reranker="cross_encoder", retrieval_pool_size=100)
    assert legal._chunk_channel_depth(40) == 1000  # the measured depth of the legal profile
    assert legal._chunk_candidate_limit(20) == 100
    shallow = _orchestrator(evidence_profile="legal-pe", passage_reranker="cross_encoder", retrieval_candidate_depth=200)
    assert shallow._chunk_channel_depth(40) == 200


def test_contradiction_markers_are_whole_words_and_spanish() -> None:
    tributario = "El régimen tributario grava el atributo patrimonial del contribuyente."
    assert has_contrast_marker(tributario) is False
    assert has_contradiction_marker(tributario) is False
    assert RetrievalOrchestrator._contains_contradiction(tributario) is False
    assert sentence_pair_relation(tributario, "La deuda tributaria prescribe a los cuatro años.") == "elaborates"
    for text in ("Sin embargo, el juez puede apartarse.", "La regla es clara, pero admite excepciones.",
                 "No obstante lo anterior, procede el recurso.", "However, the rule changed.",
                 "The claim holds but only in part."):
        assert has_contrast_marker(text) is True, text
        assert sentence_pair_relation("La regla general es la nulidad.", text) == "contradicts"
    assert RetrievalOrchestrator._contains_contradiction("El segundo párrafo contradice al primero.") is True
    assert sentence_pair_relation("Se entiende por posesión el ejercicio de hecho.", "Así lo fija el código.") == "defines"
    assert sentence_pair_relation("Procede la nulidad.", "Ello es así porque falta la forma.") == "supports"
    assert sentence_pair_relation("La causa del contrato es lícita.", "El objeto también.") == "elaborates"
