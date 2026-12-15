"""P1 ingestion of normative texts: whole articles per chunk, the article heading in the text and in the prompt."""

from __future__ import annotations

from atenex_nova.application.policies.context_packing_policy import (
    generation_passage,
    passage_locator,
)
from atenex_nova.application.policies.token_budget_policy import TokenBudgetPolicy
from atenex_nova.domain.entities.document_node import DocumentNode
from atenex_nova.domain.entities.evidence_item import EvidenceItem
from atenex_nova.domain.services.normative_units import (
    article_label,
    article_labels,
    format_article_locator,
    heading_path_article,
)
from atenex_nova.domain.services.sentence_citation import AnswerContract
from atenex_nova.domain.value_objects.identifiers import NodeType
from atenex_nova.shared.config.settings import Settings
from atenex_nova.workers.jobs.mem_builder_job import build_document_chunks


def _node(index: int, text: str, *, heading_path: list[str] | None = None,
          node_type: NodeType = NodeType.PARAGRAPH) -> DocumentNode:
    return DocumentNode(id=f"n{index}", document_id="doc", node_type=node_type, raw_text=text, normalized_text=text,
                        page_number=1, order_index=index, metadata={"heading_path": heading_path or []})


def _body(words: int, tag: str) -> str:
    """``words`` four-character words: one estimated token (len // 4) per word with a one-letter tag."""
    return " ".join(f"{tag}{n:02d}" for n in range(words))


def _chunks(nodes: list[DocumentNode], *, article_units: bool, max_tokens: int = 100):
    return build_document_chunks("doc", nodes, policy=TokenBudgetPolicy(), min_tokens=20, max_tokens=max_tokens,
                                 overlap_tokens=5, article_units=article_units)


def test_article_heading_detection() -> None:
    assert article_label("Artículo 5.- Capacidad de goce") == "Artículo 5"
    assert article_label("ARTÍCULO 20° Legítima defensa") == "Artículo 20"
    assert article_label("Art. 1969.- Indemnización") == "Artículo 1969"
    assert article_label("Artículo 2-A.- Definiciones") == "Artículo 2-A"
    assert article_label("Artículo IV.- Interés para obrar") == "Artículo IV"
    assert article_label("Artículo único.- Objeto") == "Artículo único"
    assert article_label("Según el artículo 5 del Código Civil") is None  # a mention, not a heading
    assert article_label("El artículo civil más citado") is None
    text = "Artículo 5.- Uno.\nTexto que cita el artículo 9.\nArtículo 6.- Dos.\nArtículo 5.- repetido"
    assert article_labels(text) == ["Artículo 5", "Artículo 6"]
    assert heading_path_article(["Libro I", "Título II", "Artículo 7.- Domicilio"]) == (
        "Artículo 7", "Artículo 7.- Domicilio")
    assert heading_path_article(["Libro I", "Título II"]) is None
    assert format_article_locator(["Artículo 5"]) == "Artículo 5"
    assert format_article_locator(["Artículo 5", "Artículo 6"]) == "Artículos 5 y 6"
    assert format_article_locator(["Artículo 5", "Artículo 6", "Artículo 7-A"]) == "Artículos 5 a 7-A"
    assert format_article_locator([]) == ""


def test_an_article_that_fits_is_not_split_between_two_chunks() -> None:
    # ~58, ~31 + ~30 and ~58 tokens with a 100-token budget: the legacy grouping cuts article 2 in the middle
    nodes = [
        _node(0, f"Artículo 1.- {_body(55, 'a')}"),
        _node(1, f"Artículo 2.- {_body(28, 'b')}"),
        _node(2, _body(30, "d")),  # second paragraph of article 2
        _node(3, f"Artículo 3.- {_body(55, 'c')}"),
    ]
    legacy = _chunks(nodes, article_units=False)
    assert any("Artículo 1.-" in chunk.text and "Artículo 2.-" in chunk.text for chunk in legacy)
    assert not any("Artículo 2.-" in chunk.text and "d29" in chunk.text for chunk in legacy)  # article 2 was split

    chunks = _chunks(nodes, article_units=True)
    assert all(chunk.token_count <= 100 for chunk in chunks)
    whole = [chunk for chunk in chunks if "Artículo 2.-" in chunk.text]
    assert len(whole) == 1 and "b27" in whole[0].text and "d29" in whole[0].text  # both paragraphs together
    assert [chunk.metadata["articles"] for chunk in chunks] == [["Artículo 1"], ["Artículo 2"], ["Artículo 3"]]
    assert "articles" not in legacy[0].metadata


def test_small_articles_still_share_a_chunk_and_an_oversized_article_is_split_with_its_label() -> None:
    small = [_node(n, f"Artículo {n + 1}.- {_body(8, 'xyz'[n])}") for n in range(3)]
    chunks = _chunks(small, article_units=True)
    assert len(chunks) == 1
    assert chunks[0].metadata["articles"] == ["Artículo 1", "Artículo 2", "Artículo 3"]

    big = [_node(0, f"Artículo 9.- {_body(30, 'p')}"), _node(1, _body(60, "q")), _node(2, _body(60, "r"))]
    chunks = _chunks(big, article_units=True)
    assert len(chunks) >= 2 and all(chunk.token_count <= 100 for chunk in chunks)
    assert all(chunk.metadata["articles"] == ["Artículo 9"] for chunk in chunks)  # continuation chunks keep the label


def test_heading_moved_to_the_heading_path_is_written_back_into_the_chunk_text() -> None:
    path = ["Código Civil", "Título II"]
    nodes = [
        _node(0, _body(30, "a"), heading_path=[*path, "Artículo 5.- Irrenunciabilidad"]),
        _node(1, _body(10, "e"), heading_path=[*path, "Artículo 5.- Irrenunciabilidad"]),
        _node(2, _body(30, "b"), heading_path=[*path, "Artículo 6.- Acción por violación"]),
    ]
    legacy = _chunks(nodes, article_units=False, max_tokens=200)
    assert "Artículo 5" not in legacy[0].text  # the parser took the heading out of the text

    chunks = _chunks(nodes, article_units=True, max_tokens=200)
    text = chunks[0].text
    assert text.startswith("Artículo 5.- Irrenunciabilidad\na00 a01")
    assert text.count("Artículo 5.- Irrenunciabilidad") == 1  # once per article, not once per paragraph
    assert "Artículo 6.- Acción por violación\nb00 b01" in text
    assert chunks[0].metadata["articles"] == ["Artículo 5", "Artículo 6"]
    first_span = chunks[0].metadata["source_spans"][0]
    assert first_span["heading_prefix_chars"] == len("Artículo 5.- Irrenunciabilidad") + 1
    assert first_span["char_start"] == 0  # offsets still address the node text

    tight = _chunks(nodes, article_units=True, max_tokens=60)
    assert all(chunk.token_count <= 60 for chunk in tight)
    assert tight[0].text.startswith("Artículo 5.- Irrenunciabilidad\n")
    assert any(chunk.text.startswith("Artículo 6.- Acción por violación\n") for chunk in tight)


def test_a_structural_heading_ends_the_article_and_metadata_nodes_are_ignored() -> None:
    nodes = [
        _node(0, f"Artículo 1.- {_body(10, 'a')}"),
        _node(1, "TÍTULO II DE LAS PERSONAS", node_type=NodeType.HEADING),
        _node(2, _body(10, "i")),
        _node(3, f"Artículo 2.- {_body(10, 'b')}"),
    ]
    chunks = _chunks(nodes, article_units=True, max_tokens=200)
    assert chunks[0].metadata["articles"] == ["Artículo 1", "Artículo 2"]  # the title and its intro belong to none
    assert Settings(_env_file=None).chunk_article_units is False
    assert Settings(_env_file=None, chunk_article_units=True).chunk_article_units is True


def _item(text: str, **metadata: object) -> EvidenceItem:
    return EvidenceItem(id="e", query_id="q", source_type="chunk", source_id="c", score=1.0, rank=1,
                        document_id="d", page_number=12, title="Código Civil", snippet=text[:40], text=text,
                        metadata=dict(metadata))


def test_prompt_header_shows_the_norm_and_the_article() -> None:
    from atenex_nova.application.evidence_answer import contract_renderer

    recorded = _item("continuación del artículo sin encabezado", articles=["Artículo 1969"])
    assert generation_passage(recorded, "1").source_sha256 == "Código Civil · Artículo 1969"
    in_text = _item("Artículo 5.- Los derechos son irrenunciables.\nArtículo 6.- La acción corresponde al agraviado.")
    assert passage_locator(in_text) == "Artículos 5 y 6"
    from_path = _item("Los derechos son irrenunciables.", heading_path=["Libro I", "Artículo 5.- Irrenunciabilidad"])
    assert passage_locator(from_path) == "Artículo 5"
    sections = _item("Texto doctrinal sin artículos.", heading_path=["Parte general", "Capítulo 3", "La posesión"])
    assert generation_passage(sections, "1").source_sha256 == "Código Civil · Capítulo 3 > La posesión"
    plain = _item("Texto sin estructura.")
    assert passage_locator(plain) == "" and generation_passage(plain, "1").source_sha256 == "Código Civil"

    block = contract_renderer(AnswerContract.V2)([generation_passage(in_text, "1")])
    header = block.splitlines()[0]
    assert "Código Civil · Artículos 5 y 6" in header and "12" in header
