"""Unit tests for evidence context packing."""

from __future__ import annotations

from atenex_nova.application.policies.context_packing_policy import ContextPackingPolicy
from atenex_nova.domain.entities.evidence_item import EvidenceItem
from atenex_nova.domain.value_objects.identifiers import new_id


def _make_item(index: int, text: str, source_type: str = "chunk", document_id: str = "document-1") -> EvidenceItem:
    return EvidenceItem(
        id=new_id(),
        query_id="query-1",
        source_type=source_type,
        source_id=f"source-{index}",
        score=1.0 - (index * 0.01),
        rank=index + 1,
        document_id=document_id,
        title=f"Item {index}",
        snippet=text,
    )


def test_context_packing_uses_token_budget_instead_of_fixed_cap() -> None:
    policy = ContextPackingPolicy()
    items = [
        _make_item(
            index,
            f"Evidence item {index} supports the response with unique marker {index}.",
            document_id=f"document-{index % 4}",
        )
        for index in range(15)
    ]

    pack = policy.build("query-1", "factual_local", items, token_budget=500)

    assert 1 <= len(pack.items) <= 12
    assert pack.selected_count == len(pack.items)
    assert pack.estimated_tokens > 0
    assert 0 < pack.budget_utilization <= 1
    assert len({item.document_id for item in pack.items}) >= 2


def test_context_packing_trims_when_budget_is_exhausted() -> None:
    policy = ContextPackingPolicy()
    items = [
        _make_item(index, " ".join([f"long-{index}"] * 120))
        for index in range(4)
    ]

    pack = policy.build("query-1", "factual_local", items, token_budget=220)

    assert 1 <= len(pack.items) < len(items)
    assert pack.estimated_tokens >= len(pack.items)
    assert pack.budget_utilization <= 1


def test_context_packing_limits_document_saturation_for_multi_hop() -> None:
    policy = ContextPackingPolicy()
    items = [
        _make_item(index, f"Multi hop evidence marker {index}", source_type="proposition", document_id="document-a")
        for index in range(6)
    ] + [
        _make_item(index + 10, f"Supporting evidence marker {index}", source_type="chunk", document_id="document-b")
        for index in range(4)
    ]

    pack = policy.build("query-1", "multi_hop", items, token_budget=600)

    per_document = {}
    for item in pack.items:
        per_document[item.document_id] = per_document.get(item.document_id, 0) + 1

    assert per_document["document-a"] <= 4
    assert per_document["document-b"] <= 4


def test_context_budget_does_not_count_unprompted_full_source_text() -> None:
    policy = ContextPackingPolicy()
    items = [
        EvidenceItem(
            id=f"item-{index}",
            query_id="query-1",
            source_type="chunk",
            source_id=f"chunk-{index}",
            document_id=f"document-{index}",
            score=1.0 - (index * 0.01),
            rank=index + 1,
            snippet=f"Fragmento breve y pertinente número {index} para responder.",
            metadata={"source_text": "transcripción " * 20_000},
        )
        for index in range(4)
    ]

    pack = policy.build("query-1", "factual_local", items, token_budget=300)

    assert len(pack.items) == 4
    assert pack.estimated_tokens < 100


def test_graph_edges_cannot_saturate_multi_hop_context() -> None:
    policy = ContextPackingPolicy()
    edges = [
        _make_item(
            index,
            f"Relación de grafo repetida número {index}",
            source_type="graph_edge",
            document_id="document-a",
        )
        for index in range(6)
    ]
    chunks = [
        _make_item(
            index + 10,
            f"Fragmento documental diverso número {index}",
            document_id=f"document-{index + 2}",
        )
        for index in range(4)
    ]

    pack = policy.build("query-1", "multi_hop", [*edges, *chunks], token_budget=600)

    assert sum(item.source_type == "graph_edge" for item in pack.items) <= 2
    assert sum(item.source_type == "chunk" for item in pack.items) == 4


def test_context_packing_prefers_document_coverage_before_repetition() -> None:
    policy = ContextPackingPolicy()
    dominant = [
        _make_item(
            index,
            f"Evidencia dominante y citable {index}",
            document_id="document-dominant",
        )
        for index in range(8)
    ]
    diverse = [
        _make_item(
            index + 20,
            f"Evidencia complementaria del documento {index}",
            document_id=f"document-{index}",
        )
        for index in range(5)
    ]

    pack = policy.build("query-1", "global", [*dominant, *diverse], token_budget=700)

    assert {item.document_id for item in pack.items} >= {
        "document-dominant",
        "document-0",
        "document-1",
        "document-2",
        "document-3",
        "document-4",
    }


def test_relevance_beats_source_type_priority() -> None:
    policy = ContextPackingPolicy()
    weak_graph = _make_item(
        1,
        "Relación genérica de poco valor",
        source_type="graph_edge",
        document_id="document-a",
    )
    weak_graph.score = 0.2
    strong_chunk = _make_item(
        2,
        "Fragmento documental directamente relevante y verificable",
        source_type="chunk",
        document_id="document-b",
    )
    strong_chunk.score = 0.95

    pack = policy.build("query-1", "multi_hop", [weak_graph, strong_chunk], token_budget=120)

    assert pack.items[0] is strong_chunk


# --- window mode (evidence_budget_mode=window, sentence-id contract) ------------------------------------------------


def _window_item(index: int, words: int, document_id: str = "document-1", source_type: str = "chunk") -> EvidenceItem:
    item = _make_item(index, f"extracto {index}", source_type=source_type, document_id=document_id)
    item.text = " ".join([f"palabra{index}"] * words)
    item.score = 0.01 * index  # deliberately inverse to rank: window packing must keep rank order
    return item


def _word_count(text: str) -> int:
    return len(text.split())


def test_window_packing_keeps_rank_order_skips_what_does_not_fit_and_has_no_caps() -> None:
    from atenex_nova.application.evidence_answer import contract_renderer
    from atenex_nova.domain.services.sentence_citation import AnswerContract

    render = contract_renderer(AnswerContract.V2)
    items = [_window_item(1, 30), _window_item(2, 400), _window_item(3, 30), _window_item(4, 30),
             _window_item(5, 30, source_type="summary")]  # one document: per-document caps would stop at 4
    pack = ContextPackingPolicy().build_window("query-1", "exact", items, token_budget=200,
                                               count_tokens=_word_count, render=render, token_counter="words-test")
    assert [item.source_id for item in pack.items] == ["source-1", "source-3", "source-4", "source-5"]
    assert pack.packing == "window" and pack.token_counter == "words-test"
    assert pack.excluded_count == 1 and pack.selected_count == 4
    # the budget binds the exact block the generator receives
    from atenex_nova.application.policies.context_packing_policy import generation_passage

    block = render([generation_passage(item, str(n)) for n, item in enumerate(pack.items, 1)])
    assert pack.estimated_tokens == _word_count(block) <= 200
    assert "palabra1 palabra1" in block and "extracto" not in block  # whole text, not the excerpt


def test_window_packing_takes_everything_when_the_window_is_large() -> None:
    from atenex_nova.application.evidence_answer import contract_renderer
    from atenex_nova.domain.services.sentence_citation import AnswerContract

    items = [_window_item(index, 50, document_id=f"document-{index % 2}") for index in range(1, 41)]
    pack = ContextPackingPolicy().build_window("query-1", "exact", items, token_budget=1_000_000,
                                               count_tokens=_word_count, render=contract_renderer(AnswerContract.V2))
    assert pack.items == items and pack.budget_utilization < 0.01


def test_generation_passage_uses_full_text_and_document_title_header() -> None:
    from atenex_nova.application.policies.context_packing_policy import generation_passage
    from atenex_nova.domain.services.sentence_citation import render_v1

    item = _window_item(7, 3)
    item.page_number = 4
    passage = generation_passage(item, "1")
    assert passage.text == "palabra7 palabra7 palabra7" and passage.source_sha256 == "Item 7"
    assert render_v1([passage]).startswith("[1] fuente=Item 7 páginas=4-4")
    assert generation_passage(item, "1", full_text=False).text == "extracto 7"
    item.text = ""
    assert generation_passage(item, "1").text == "extracto 7"
