"""Lightweight BM25 sparse encoder used for query routing and reranking."""

from __future__ import annotations

import hashlib
import logging
import math
import re
import threading
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, ClassVar, Protocol

from atenex_nova.shared.exceptions.base import ServiceUnavailableError

logger = logging.getLogger(__name__)
TOKEN_RE = re.compile(r"[\w\-]+", re.UNICODE)
SPANISH_ACCENT_TRANSLATION = str.maketrans(
    {
        "á": "a",
        "é": "e",
        "í": "i",
        "ó": "o",
        "ú": "u",
        "ü": "u",
    }
)


def tokenize(text: str) -> list[str]:
    return [
        token.casefold().translate(SPANISH_ACCENT_TRANSLATION)
        for token in TOKEN_RE.findall(text)
        if len(token) > 2
    ]


LEXICAL_TOKEN_RE = re.compile(r"\w+", re.UNICODE)


def tokenize_lexical(text: str) -> list[str]:
    """Tokens of the BM25 channel: every ``\\w+`` run, case-folded, Spanish vowel accents folded (``ñ`` kept).

    Unlike the legacy ``tokenize`` nothing is dropped by length: acronyms (``CC``, ``CP``, ``TC``), article and
    paragraph numbers (``2``, ``20``) and one-letter subsection marks survive; IDF, not a length cut, discounts the
    frequent ones. ``tokenize`` stays as it was because the persisted hash vectors and the legacy heuristics use it.
    """
    return [
        token.casefold().translate(SPANISH_ACCENT_TRANSLATION)
        for token in LEXICAL_TOKEN_RE.findall(text)
    ]


@lru_cache(maxsize=131_072)
def hash_token(token: str) -> int:
    """Return the existing stable 32-bit hash while caching repeated vocabulary."""
    return int.from_bytes(hashlib.md5(token.encode("utf-8")).digest()[:4], "big")


class StableSparseEncoder:
    """Stable sparse encoder for persisted sparse vectors.

    SPLADE is preferred when available. In local/dev setups where the model is
    absent, a deterministic lexical sparse vector is still persisted so sparse
    retrieval remains real and inspectable instead of becoming a silent no-op.
    """

    _instance: StableSparseEncoder | None = None
    _model: Any | None = None
    _tokenizer: Any | None = None
    _device: str = "cpu"
    _uses_fallback: bool = True
    _encoder_name: str = "lexical_hash"
    _load_attempted: bool = False
    _configuration_key: str | None = None
    _initialization_lock = threading.Lock()

    def __new__(cls, *args: object, **kwargs: object) -> StableSparseEncoder:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, model_name: str = "prithivida/Splade_PP_en_v1", required: bool = False) -> None:
        cls = self.__class__
        with cls._initialization_lock:
            if cls._load_attempted and cls._configuration_key == model_name:
                if required and cls._model is None:
                    raise ServiceUnavailableError(
                        service="sparse-encoder",
                        message=f"sparse model '{model_name}' is unavailable",
                    )
                return

            cls._load_attempted = True
            cls._configuration_key = model_name
            cls._model = None
            cls._tokenizer = None
            cls._device = "cpu"
            cls._uses_fallback = True
            cls._encoder_name = "lexical_hash"
            logger.info("Initializing SpladeSparseEncoder with model: %s", model_name)
            try:
                import torch
                from transformers import (
                    AutoModelForMaskedLM,
                    AutoTokenizer,
                )

                cls._device = "cuda" if torch.cuda.is_available() else "cpu"
                cls._tokenizer = AutoTokenizer.from_pretrained(
                    model_name,
                    local_files_only=True,
                )
                cls._model = AutoModelForMaskedLM.from_pretrained(
                    model_name,
                    local_files_only=True,
                ).to(cls._device)
                cls._model.eval()
                cls._uses_fallback = False
                cls._encoder_name = model_name
            except Exception as exc:
                if required:
                    raise ServiceUnavailableError(
                        service="sparse-encoder",
                        message=f"failed to load sparse model '{model_name}': {exc}",
                    ) from exc
                logger.warning(
                    "Failed to initialize local SPLADE: %s. "
                    "Using deterministic lexical sparse fallback.",
                    exc,
                )

    def _encode(self, text: str) -> tuple[list[int], list[float]]:
        if self._model is None or self._tokenizer is None:
            return self._encode_lexical(text)
        import torch

        inputs = self._tokenizer(text, return_tensors="pt", truncation=True, max_length=512).to(self._device)
        with torch.no_grad():
            outputs = self._model(**inputs)
        vec = torch.max(
            torch.log(1 + torch.relu(outputs.logits)) * inputs.attention_mask.unsqueeze(-1),
            dim=1
        )[0].squeeze()
        indices = vec.nonzero().squeeze(-1)
        values = vec[indices]
        if indices.dim() == 0:
            return [int(indices.item())], [float(values.item())]
        return [int(index) for index in indices.tolist()], [float(value) for value in values.tolist()]

    @staticmethod
    def _encode_lexical(text: str) -> tuple[list[int], list[float]]:
        counts = Counter(tokenize(text))
        if not counts:
            return [], []
        max_count = max(counts.values()) or 1
        weighted = sorted(
            (
                hash_token(token),
                1.0 + (count / max_count),
            )
            for token, count in counts.items()
        )
        return [index for index, _value in weighted], [value for _index, value in weighted]

    def encode_document(self, text: str) -> tuple[list[int], list[float]]:
        return self._encode(text)

    def encode_documents(
        self,
        texts: list[str],
        *,
        batch_size: int = 16,
    ) -> list[tuple[list[int], list[float]]]:
        """Encode persisted sparse vectors in bounded neural batches.

        SPLADE's masked-LM logits are expensive when invoked once per proposition.
        Padding-aware batches preserve the same per-document max-pooling semantics
        while keeping peak VRAM bounded on an 8 GiB workstation GPU.
        """
        if batch_size < 1:
            raise ValueError("batch_size must be positive")
        if not texts:
            return []
        if self._model is None or self._tokenizer is None:
            return [self._encode_lexical(text) for text in texts]

        import torch

        encoded: list[tuple[list[int], list[float]]] = []
        for offset in range(0, len(texts), batch_size):
            batch = texts[offset : offset + batch_size]
            inputs = self._tokenizer(
                batch,
                return_tensors="pt",
                padding=True,
                truncation=True,
                max_length=512,
            ).to(self._device)
            with torch.inference_mode():
                outputs = self._model(**inputs)
                vectors = torch.max(
                    torch.log1p(torch.relu(outputs.logits))
                    * inputs.attention_mask.unsqueeze(-1),
                    dim=1,
                )[0]
            for vector in vectors:
                indices = vector.nonzero().squeeze(-1)
                values = vector[indices]
                encoded.append(
                    (
                        [int(index) for index in indices.reshape(-1).tolist()],
                        [float(value) for value in values.reshape(-1).tolist()],
                    )
                )
        return encoded

    def encode_query(self, text: str) -> tuple[list[int], list[float]]:
        return self._encode(text)

    @property
    def uses_fallback(self) -> bool:
        return self._uses_fallback

    @property
    def encoder_name(self) -> str:
        return self._encoder_name

    @classmethod
    def reset_cache_for_tests(cls) -> None:
        """Reset process-wide model state for isolated tests."""
        with cls._initialization_lock:
            cls._model = None
            cls._tokenizer = None
            cls._device = "cpu"
            cls._uses_fallback = True
            cls._encoder_name = "lexical_hash"
            cls._load_attempted = False
            cls._configuration_key = None
            cls._instance = None
        hash_token.cache_clear()


class SparseEncoder(Protocol):
    """Encoder of the persisted sparse channel (document side and query side)."""

    def encode_document(self, text: str) -> tuple[list[int], list[float]]: ...

    def encode_documents(
        self, texts: list[str], *, batch_size: int = 16
    ) -> list[tuple[list[int], list[float]]]: ...

    def encode_query(self, text: str) -> tuple[list[int], list[float]]: ...

    @property
    def uses_fallback(self) -> bool: ...

    @property
    def encoder_name(self) -> str: ...


@dataclass(frozen=True)
class LexicalBM25Encoder:
    """BM25 sparse vectors for a Qdrant collection whose sparse vector was created with ``Modifier.IDF``.

    Qdrant scores ``sum(query_weight * idf(term) * document_weight)`` with the collection's own IDF,
    ``ln(1 + (N - df + 0.5) / (df + 0.5))``. The document weight written here is the BM25 term-frequency factor
    ``tf * (k1 + 1) / (tf + k1 * (1 - b + b * length / avg_doc_tokens))`` and the query weight is 1 per distinct term,
    so the product is BM25. ``avg_doc_tokens`` is fixed in configuration (an index cannot know the corpus average
    while it is being written) and belongs to the embedding contract. Terms are ``tokenize_lexical`` tokens hashed to
    32 bits (colliding terms share an index and add their frequencies). The whole text is encoded: no token limit.
    """

    k1: float = 1.5
    b: float = 0.75
    avg_doc_tokens: float = 256.0
    NAME: ClassVar[str] = "bm25-es-v1"

    def __post_init__(self) -> None:
        if self.k1 <= 0 or not 0 <= self.b <= 1 or self.avg_doc_tokens <= 0:
            raise ValueError("BM25 needs k1 > 0, 0 <= b <= 1 and avg_doc_tokens > 0")

    def encode_document(self, text: str) -> tuple[list[int], list[float]]:
        counts = Counter(hash_token(token) for token in tokenize_lexical(text))
        if not counts:
            return [], []
        length = sum(counts.values())
        norm = self.k1 * (1.0 - self.b + self.b * length / self.avg_doc_tokens)
        weighted = sorted(
            (index, frequency * (self.k1 + 1.0) / (frequency + norm))
            for index, frequency in counts.items()
        )
        return [index for index, _value in weighted], [value for _index, value in weighted]

    def encode_documents(
        self, texts: list[str], *, batch_size: int = 16
    ) -> list[tuple[list[int], list[float]]]:
        if batch_size < 1:
            raise ValueError("batch_size must be positive")
        return [self.encode_document(text) for text in texts]

    def encode_query(self, text: str) -> tuple[list[int], list[float]]:
        indices = sorted({hash_token(token) for token in tokenize_lexical(text)})
        return indices, [1.0] * len(indices)

    @property
    def uses_fallback(self) -> bool:
        return False

    @property
    def encoder_name(self) -> str:
        return self.NAME


class LexicalHashEncoder:
    """The legacy TF hash (``StableSparseEncoder``'s fallback) selected on purpose: never loads SPLADE."""

    def encode_document(self, text: str) -> tuple[list[int], list[float]]:
        return StableSparseEncoder._encode_lexical(text)

    def encode_documents(
        self, texts: list[str], *, batch_size: int = 16
    ) -> list[tuple[list[int], list[float]]]:
        if batch_size < 1:
            raise ValueError("batch_size must be positive")
        return [self.encode_document(text) for text in texts]

    def encode_query(self, text: str) -> tuple[list[int], list[float]]:
        return StableSparseEncoder._encode_lexical(text)

    @property
    def uses_fallback(self) -> bool:
        return False

    @property
    def encoder_name(self) -> str:
        return "lexical_hash"


def select_sparse_encoder(
    settings: object,
    *,
    legacy_factory: Callable[..., SparseEncoder] | None = None,
) -> SparseEncoder:
    """Sparse encoder named by ``settings.sparse_encoder``.

    ``auto`` is the legacy behaviour kept for existing collections (English SPLADE when cached, else the TF hash);
    ``splade`` asks for English SPLADE explicitly and fails when it cannot be loaded; ``bm25`` is the Spanish BM25
    channel for new collections; ``lexical_hash`` is the TF hash without ever loading a model. ``legacy_factory``
    builds the ``auto``/``splade`` encoder (callers pass their module-level ``StableSparseEncoder``).
    """
    name = str(getattr(settings, "sparse_encoder", "auto") or "auto")
    if name == "bm25":
        return LexicalBM25Encoder(
            k1=float(getattr(settings, "sparse_bm25_k1", 1.5)),
            b=float(getattr(settings, "sparse_bm25_b", 0.75)),
            avg_doc_tokens=float(getattr(settings, "sparse_bm25_avg_doc_tokens", 256.0)),
        )
    if name == "lexical_hash":
        return LexicalHashEncoder()
    factory = legacy_factory or StableSparseEncoder
    if name == "splade":
        return factory(required=True)
    if name != "auto":
        raise ValueError(f"unknown sparse encoder: {name}")
    return factory()


def sparse_collection_options(settings: object) -> dict[str, bool]:
    """Keyword arguments for ``init_collection``: the IDF modifier only for the BM25 encoder (new collections)."""
    return {"sparse_idf": True} if str(getattr(settings, "sparse_encoder", "auto")) == "bm25" else {}


@dataclass
class BM25SparseEncoder:
    """Simple BM25 scorer that can rank a small local corpus."""

    k1: float = 1.5
    b: float = 0.75

    def fit(self, texts: list[str]) -> None:
        self._documents = [tokenize(text) for text in texts]
        self._doc_lengths = [len(doc) for doc in self._documents]
        self._avg_doc_length = sum(self._doc_lengths) / max(1, len(self._doc_lengths))
        self._document_frequency: Counter[str] = Counter()
        for document in self._documents:
            self._document_frequency.update(set(document))
        self._document_count = len(self._documents)

    def score(self, query: str, texts: list[str]) -> list[float]:
        if not texts:
            return []
        self.fit(texts)
        query_terms = tokenize(query)
        scores: list[float] = []
        for document in self._documents:
            term_counts = Counter(document)
            score = 0.0
            doc_length = len(document) or 1
            for term in query_terms:
                frequency = term_counts.get(term, 0)
                if not frequency:
                    continue
                document_frequency = self._document_frequency.get(term, 0)
                idf = math.log(1 + (self._document_count - document_frequency + 0.5) / (document_frequency + 0.5))
                numerator = frequency * (self.k1 + 1)
                denominator = frequency + self.k1 * (1 - self.b + self.b * doc_length / max(self._avg_doc_length, 1e-9))
                score += idf * numerator / denominator
            scores.append(score)
        return scores
