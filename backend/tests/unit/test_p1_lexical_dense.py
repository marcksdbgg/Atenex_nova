"""P1 index channels: Spanish BM25 with IDF for new collections and a configurable dense dimension up to 768."""

from __future__ import annotations

import hashlib
import math
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from qdrant_client.http import models

from atenex_nova.infrastructure.embeddings.bm25_encoder import (
    LexicalBM25Encoder,
    LexicalHashEncoder,
    StableSparseEncoder,
    hash_token,
    select_sparse_encoder,
    sparse_collection_options,
    tokenize,
    tokenize_lexical,
)
from atenex_nova.infrastructure.embeddings.embedding_adapter import (
    EmbeddingDimensionError,
    EmbeddingGemmaAdapter,
)
from atenex_nova.infrastructure.qdrant.qdrant_adapter import QdrantAdapter
from atenex_nova.shared.config.settings import EmbeddingProfile, Settings


def test_lexical_tokens_keep_acronyms_and_short_numbers() -> None:
    text = "Art. 20 inc. 2 del CP y art. 1969 del CC; STC N.° 5-2019"
    assert tokenize_lexical(text) == ["art", "20", "inc", "2", "del", "cp", "y", "art", "1969", "del", "cc", "stc",
                                      "n", "5", "2019"]
    for kept in ("20", "2", "cp", "cc", "5"):
        assert kept in tokenize_lexical(text)
        assert kept not in tokenize(text)  # the legacy tokenizer (persisted hash vectors) still drops them
    assert tokenize_lexical("Prescripción ÚNICA del niño") == ["prescripcion", "unica", "del", "niño"]


def test_bm25_document_weights_follow_the_bm25_term_frequency_factor() -> None:
    encoder = LexicalBM25Encoder(k1=1.5, b=0.75, avg_doc_tokens=4.0)
    indices, values = encoder.encode_document("CC CC art 20")
    weights = dict(zip(indices, values, strict=True))
    norm = 1.5 * (1 - 0.75 + 0.75 * 4 / 4.0)
    assert weights[hash_token("cc")] == pytest.approx(2 * 2.5 / (2 + norm))
    assert weights[hash_token("art")] == pytest.approx(1 * 2.5 / (1 + norm))
    assert weights[hash_token("20")] == pytest.approx(1 * 2.5 / (1 + norm))
    assert indices == sorted(indices) and len(set(indices)) == len(indices)
    longer = dict(zip(*LexicalBM25Encoder(avg_doc_tokens=4.0).encode_document("CC " + "relleno " * 40), strict=True))
    assert longer[hash_token("cc")] < weights[hash_token("art")]  # length normalisation
    assert encoder.encode_document("") == ([], [])
    assert encoder.encode_documents(["CC art 20", "CP art 2"]) == [encoder.encode_document("CC art 20"),
                                                                 encoder.encode_document("CP art 2")]
    with pytest.raises(ValueError):
        LexicalBM25Encoder(avg_doc_tokens=0)
    with pytest.raises(ValueError):
        encoder.encode_documents(["x"], batch_size=0)


def test_bm25_query_is_binary_and_the_whole_document_is_encoded() -> None:
    encoder = LexicalBM25Encoder()
    indices, values = encoder.encode_query("art. 20 inc. 2 del CP del CP")
    assert values == [1.0] * len(indices)
    assert set(indices) == {hash_token(token) for token in ("art", "20", "inc", "2", "del", "cp")}
    long_text = " ".join(f"palabra{n}" for n in range(3000)) + " usucapion"
    document_indices, _values = encoder.encode_document(long_text)
    assert hash_token("usucapion") in document_indices  # nothing is cut at 512 tokens
    assert len(document_indices) == 3001
    assert (encoder.uses_fallback, encoder.encoder_name) == (False, "bm25-es-v1")


def test_bm25_with_collection_idf_ranks_the_passage_with_the_rare_acronym_and_number() -> None:
    """Dot product query x idf x document, as a Qdrant collection created with ``Modifier.IDF`` scores it."""
    encoder = LexicalBM25Encoder(avg_doc_tokens=8.0)
    documents = [
        "El artículo 20 inciso 2 del CP regula la legítima defensa",
        "El artículo 1969 del CC regula la responsabilidad por dolo o culpa",
        "El contrato de arrendamiento se regula en el código y la ley del inquilinato",
        "La ley regula el procedimiento administrativo general del Estado",
    ]
    encoded = [dict(zip(*encoder.encode_document(text), strict=True)) for text in documents]

    def idf(index: int) -> float:
        frequency = sum(index in document for document in encoded)
        return math.log(1 + (len(encoded) - frequency + 0.5) / (frequency + 0.5))

    def scores(query: str) -> list[float]:
        query_indices, query_values = encoder.encode_query(query)
        return [sum(weight * idf(index) * document.get(index, 0.0)
                    for index, weight in zip(query_indices, query_values, strict=True)) for document in encoded]

    penal = scores("art. 20 inc. 2 del CP")
    assert penal.index(max(penal)) == 0
    civil = scores("¿qué dice el CC?")
    assert civil.index(max(civil)) == 1
    # without short tokens the legacy hash cannot tell the two codes apart on "CP" / "CC" / "20" / "2"
    legacy_query = set(StableSparseEncoder._encode_lexical("20 2 CP CC")[0])
    assert legacy_query == set()


def test_sparse_encoder_selection_and_explicit_splade() -> None:
    calls: list[dict[str, object]] = []

    class _Legacy:
        def __init__(self, **kwargs: object) -> None:
            calls.append(kwargs)

    assert isinstance(select_sparse_encoder(SimpleNamespace(sparse_encoder="auto"), legacy_factory=_Legacy), _Legacy)
    assert isinstance(select_sparse_encoder(SimpleNamespace(), legacy_factory=_Legacy), _Legacy)  # default: legacy
    assert isinstance(select_sparse_encoder(SimpleNamespace(sparse_encoder="splade"), legacy_factory=_Legacy), _Legacy)
    assert calls == [{}, {}, {"required": True}]  # SPLADE is required only when asked for by name

    calls.clear()
    bm25 = select_sparse_encoder(
        Settings(_env_file=None, sparse_encoder="bm25", sparse_bm25_k1=1.2, sparse_bm25_b=0.5,
                 sparse_bm25_avg_doc_tokens=300), legacy_factory=_Legacy)
    assert bm25 == LexicalBM25Encoder(k1=1.2, b=0.5, avg_doc_tokens=300.0)
    hashed = select_sparse_encoder(SimpleNamespace(sparse_encoder="lexical_hash"), legacy_factory=_Legacy)
    assert isinstance(hashed, LexicalHashEncoder) and hashed.encoder_name == "lexical_hash"
    assert hashed.encode_document("libertad y realidad") == StableSparseEncoder._encode_lexical("libertad y realidad")
    assert calls == []  # neither loads the legacy (SPLADE-capable) encoder
    with pytest.raises(ValueError):
        select_sparse_encoder(SimpleNamespace(sparse_encoder="tfidf"))

    assert sparse_collection_options(Settings(_env_file=None)) == {}
    assert sparse_collection_options(Settings(_env_file=None, sparse_encoder="bm25")) == {"sparse_idf": True}
    assert Settings(_env_file=None).sparse_idf_modifier is False
    assert Settings(_env_file=None, sparse_encoder="bm25").sparse_idf_modifier is True


def test_embedding_contract_is_unchanged_for_legacy_settings_and_changes_with_the_new_index_options() -> None:
    legacy = Settings(_env_file=None)
    fields = ("embedding-contract-v2", legacy.embedding_backend, legacy.embedding_model,
              legacy.embedding_ollama_model, "384", legacy.embedding_query_prefix, legacy.embedding_document_prefix,
              legacy.embedding_default_document_title, "400", "800", "80", "stable-sparse-v1")
    expected = "emb-v2-" + hashlib.sha256("\x1f".join(fields).encode("utf-8")).hexdigest()[:16]
    assert legacy.embedding_contract_fingerprint == expected  # existing collections stay compatible
    variants = [
        Settings(_env_file=None, sparse_encoder="bm25"),
        Settings(_env_file=None, sparse_encoder="bm25", sparse_bm25_avg_doc_tokens=500),
        Settings(_env_file=None, sparse_encoder="splade"),
        Settings(_env_file=None, sparse_encoder="lexical_hash"),
        Settings(_env_file=None, embedding_dimension_override=768),
        Settings(_env_file=None, chunk_article_units=True),
    ]
    fingerprints = {settings.embedding_contract_fingerprint for settings in variants}
    assert len(fingerprints) == len(variants) and expected not in fingerprints


def _collection_info(*, dense_size: int, modifier: object = None) -> SimpleNamespace:
    return SimpleNamespace(config=SimpleNamespace(params=SimpleNamespace(
        vectors={"dense": {"size": dense_size}}, sparse_vectors={"sparse": {"modifier": modifier}})))


@pytest.mark.asyncio
@pytest.mark.parametrize(("sparse_idf", "expected"), [(True, models.Modifier.IDF), (False, None)])
async def test_new_collection_gets_the_idf_modifier_only_when_asked(sparse_idf: bool, expected: object) -> None:
    adapter = QdrantAdapter(required=True, retry_cooldown_seconds=1)
    create = AsyncMock()
    adapter.client = SimpleNamespace(collection_exists=AsyncMock(return_value=False), create_collection=create)
    await adapter.init_collection("collection_new", 768, dense_enabled=True, sparse_idf=sparse_idf)
    kwargs = create.await_args.kwargs
    assert kwargs["vectors_config"]["dense"].size == 768
    assert kwargs["sparse_vectors_config"]["sparse"].modifier == expected


@pytest.mark.asyncio
async def test_existing_collection_is_never_altered_and_a_modifier_mismatch_is_rejected() -> None:
    create, update = AsyncMock(), AsyncMock()
    adapter = QdrantAdapter(required=True, retry_cooldown_seconds=1)
    adapter.client = SimpleNamespace(
        collection_exists=AsyncMock(return_value=True),
        get_collection=AsyncMock(return_value=_collection_info(dense_size=384)),
        create_collection=create, update_collection=update,
    )
    await adapter.init_collection("collection_live", 384, dense_enabled=True)  # legacy collection, legacy encoder
    with pytest.raises(Exception, match="sparse vector modifier is 'none', expected idf"):
        await adapter.init_collection("collection_live", 384, dense_enabled=True, sparse_idf=True)
    create.assert_not_awaited()
    update.assert_not_awaited()

    for modifier in ("idf", models.Modifier.IDF):
        QdrantAdapter._validate_collection_schema(_collection_info(dense_size=768, modifier=modifier),
                                                  vector_size=768, dense_enabled=True, sparse_idf=True)
        with pytest.raises(ValueError, match="expected none"):
            QdrantAdapter._validate_collection_schema(_collection_info(dense_size=768, modifier=modifier),
                                                      vector_size=768, dense_enabled=True, sparse_idf=False)
    with pytest.raises(ValueError, match="expected 768"):  # collection and configured dimension must match
        QdrantAdapter._validate_collection_schema(_collection_info(dense_size=384), vector_size=768,
                                                  dense_enabled=True, sparse_idf=False)


def test_dense_dimension_is_configurable_up_to_768() -> None:
    assert Settings(_env_file=None).embedding_dimensions == 384
    assert Settings(_env_file=None, embedding_profile=EmbeddingProfile.MAX).embedding_dimensions == 768
    assert Settings(_env_file=None, embedding_dimension_override=768).embedding_dimensions == 768
    assert Settings(_env_file=None, embedding_dimension_override=512).embedding_dimensions == 512
    with pytest.raises(ValueError):
        Settings(_env_file=None, embedding_dimension_override=1024)
    with pytest.raises(ValueError):
        Settings(_env_file=None, embedding_dimension_override=8)


class _Response:
    def __init__(self, width: int, count: int) -> None:
        self._payload = {"embeddings": [[1.0] * width for _ in range(count)]}

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, object]:
        return self._payload


def _patch_ollama(monkeypatch: pytest.MonkeyPatch, width: int) -> None:
    class _Client:
        def __init__(self, *args: object, **kwargs: object) -> None:
            pass

        async def __aenter__(self) -> _Client:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def post(self, url: str, json: dict[str, object]) -> _Response:
            return _Response(width, len(json["input"]))  # type: ignore[arg-type]

    monkeypatch.setattr("atenex_nova.infrastructure.embeddings.embedding_adapter.httpx.AsyncClient", _Client)


@pytest.mark.asyncio
async def test_model_output_is_cut_to_the_configured_dimension(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_ollama(monkeypatch, width=768)
    full = await EmbeddingGemmaAdapter(dim=768, required=False).embed(["texto"])
    assert len(full[0]) == 768 and sum(value * value for value in full[0]) == pytest.approx(1.0)
    half = await EmbeddingGemmaAdapter(dim=384, required=False).embed(["texto"])
    assert len(half[0]) == 384 and sum(value * value for value in half[0]) == pytest.approx(1.0)


@pytest.mark.asyncio
@pytest.mark.parametrize("required", [False, True])
async def test_model_smaller_than_the_configured_dimension_is_an_error_not_a_fallback(
    monkeypatch: pytest.MonkeyPatch, required: bool
) -> None:
    _patch_ollama(monkeypatch, width=384)
    adapter = EmbeddingGemmaAdapter(dim=768, required=required)
    with pytest.raises(EmbeddingDimensionError, match="returned 384 dimensions but 768 are configured"):
        await adapter.embed(["texto"])
    assert adapter.uses_fallback is False  # never degraded to hash vectors of the wrong space
