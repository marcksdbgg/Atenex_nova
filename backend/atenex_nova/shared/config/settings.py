"""Atenex Nova — Shared configuration settings.

Uses pydantic-settings for environment variable loading and profile support.
"""

import hashlib
from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[4]
STORAGE_ROOT = PROJECT_ROOT / "backend" / "storage"
DEFAULT_SQLITE_DB_PATH = PROJECT_ROOT / "backend" / "atenex_nova.db"


class Profile(StrEnum):
    """Deployment profile."""

    DEV = "dev"
    TEST = "test"
    PROD = "prod"


class EmbeddingProfile(StrEnum):
    """Embedding dimension profile."""

    LITE = "lite"  # 256d
    STANDARD = "standard"  # 384d
    MAX = "max"  # 768d


class GenerationProfile(StrEnum):
    """LLM generation profile."""

    LITE = "lite"  # Gemma 4 E2B
    STANDARD = "standard"  # Gemma 4 12B
    ADVANCED = "advanced"  # Gemma 4 26B/31B


# ``pipeline_preset=recommended``: the documentary chat path with the five pieces validated on the legal corpus
# (rewrite + near-duplicates + role prior, passage reranker over a pool, window-sized evidence, sentence-id contract,
# verification report), with a generic reranker and the generic profile. Fields absent here keep their defaults:
# ``retrieval_demoted_source_roles`` stays empty so the evidence profile's own roles apply; ``evidence_max_tokens``
# stays unset because the pool bounds the evidence; ``retrieval_pool_size`` and ``passage_reranker_overflow`` already
# default to 100 and ``truncate``.
RECOMMENDED_PIPELINE_SETTINGS: dict[str, object] = {
    "answer_citation_contract": "sentence_ids",
    "retrieval_generative_rewrite": True,
    "retrieval_near_duplicate_jaccard": 0.9,
    "retrieval_pool_size": 100,
    "passage_reranker": "cross_encoder",
    "passage_reranker_model": "BAAI/bge-reranker-v2-m3",
    "passage_reranker_max_length": 1024,
    "passage_reranker_overflow": "truncate",
    "evidence_budget_mode": "window",
    "answer_verification": "report",
    "evidence_profile": "generic-es",
}


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="ATENEX_",
        case_sensitive=False,
    )

    # --- General ---
    app_name: str = "Atenex Nova"
    profile: Profile = Profile.DEV
    debug: bool = True
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    strict_mode: bool | None = None

    # --- API ---
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: list[str] = Field(
        default=[
            "http://localhost:5173",
            "http://localhost:5174",
            "http://127.0.0.1:5173",
            "http://127.0.0.1:5174",
        ]
    )

    # --- Database ---
    database_url: str = f"sqlite+aiosqlite:///{DEFAULT_SQLITE_DB_PATH.as_posix()}"

    # --- Qdrant ---
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str | None = None
    qdrant_dense_enabled: bool = True

    # --- LLM Runtime ---
    llm_backend: Literal["llamacpp", "ollama", "openai_compatible", "anthropic"] = "ollama"
    llm_url: str = "http://localhost:11434"
    llm_model: str = "gemma4:12b"
    llm_api_key: SecretStr | None = None
    llm_timeout_seconds: float = Field(default=120, gt=0, allow_inf_nan=False)
    llm_token_parameter: Literal["max_completion_tokens", "max_tokens"] = "max_completion_tokens"
    # Anthropic only (``llm_backend=anthropic``): reasoning depth per kind of call; sampling parameters and explicit
    # ``thinking`` configuration are never sent (thinking is adaptive, ``output_config.effort`` is its only control).
    # ``llm_effort``: the answer (E3: +2.4 to +2.8 pp with ``xhigh`` and evidence). ``retrieval_rewrite_effort``: the
    # generative retrieval rewrite and any call that does not state an effort. ``llm_draft_effort``: the closed-book
    # draft that proposes articles (``structural_article_evidence``).
    llm_effort: Literal["low", "medium", "high", "xhigh", "max"] = "xhigh"
    retrieval_rewrite_effort: Literal["low", "medium", "high", "xhigh", "max"] = "low"
    llm_draft_effort: Literal["low", "medium", "high", "xhigh", "max"] = "high"
    # Anthropic only: absolute output cap (``max_tokens``, thinking included) of the sentence-id answer and of the
    # closed-book draft; a truncated answer is an error, so the cap leaves room for ``xhigh``/``max`` thinking.
    llm_max_output_tokens: int = Field(default=32000, ge=1024)

    # --- Evidence pipeline (validated on the legal corpus; see docs/baseline.md) ---
    # ``sentence_ids``: the model cites numbered sentences and Atenex copies the literal quotes (answer-v2).
    # ``sentence_ids_v3``: same citations, evidence before the question, analysis and claims before the answer, and
    # each claim marked ``basis: passages | own_knowledge`` (own knowledge is allowed, labelled and never cited).
    answer_citation_contract: Literal["markers", "sentence_ids", "sentence_ids_v3"] = "markers"
    # Official article texts as labelled evidence ([aN]) of ``sentence_ids_v3`` answers: a closed-book draft and the
    # question are scanned for (norm, article) citations, resolved against the structural index of the collection.
    # ``profile``: on when the evidence profile carries a norm catalogue and a draft template (``legal-pe``);
    # ``off``: never. The index is a SQLite sidecar created on demand (never the product database).
    structural_article_evidence: Literal["profile", "off"] = "profile"
    structural_index_path: Path = STORAGE_ROOT / "structural_index.sqlite3"
    structural_article_limit: int = Field(default=12, ge=1)
    structural_article_max_chars: int = Field(default=5000, ge=200)
    # Corpus profile by name, validated against the registry (application/policies/evidence_profiles.py).
    evidence_profile: str = "generic-es"
    # Verification of sentence-id answers (domain/services/answer_verification.py): ``report`` attaches citation
    # anchors, strong numeric warnings, discrepancy candidates and the abstention decision to the evidence trace;
    # ``enforce`` also shows the abstention text or removes claims without an anchored citation. Off by default.
    answer_verification: Literal["off", "report", "enforce"] = "off"
    answer_verification_min_anchored_ratio: float = Field(default=0.5, ge=0, le=1)
    answer_verification_abstain_on_strong_numeric: bool = False
    # Q5 pieces for the documentary retrieval path; all off by default.
    retrieval_generative_rewrite: bool = False
    retrieval_near_duplicate_jaccard: float | None = Field(default=None, gt=0, le=1)
    retrieval_demoted_source_roles: list[str] = Field(default_factory=list)
    retrieval_role_shift: int = Field(default=5, ge=0)
    # Evidence budget. ``route``: fixed per route mode (2,400-6,000 tokens). ``window``: sized to the answering
    # model's context window (``llm_context_tokens``, else provider/model table) minus the reserved answer and the
    # prompt allowance; evidence takes the rest. ``llm_context_tokens`` is also sent to Ollama as ``num_ctx``.
    evidence_budget_mode: Literal["route", "window"] = "route"
    llm_context_tokens: int | None = Field(default=None, gt=0)
    evidence_max_tokens: int | None = Field(default=None, gt=0)
    evidence_prompt_allowance_tokens: int = Field(default=2500, ge=0)
    evidence_answer_reserve_tokens: int = Field(default=4096, gt=0)
    # Token counter of the window-mode packer: ``chars3`` estimates len(text)/3 (no model download); ``tokenizer``
    # counts with ``evidence_tokenizer`` (a local Hugging Face tokenizer path or id).
    evidence_token_counter: Literal["chars3", "tokenizer"] = "chars3"
    evidence_tokenizer: str | None = None

    # --- Pipeline preset ---
    # ``legacy`` keeps every default of this file. ``recommended`` fills the fields that were NOT set explicitly
    # (constructor or environment) with RECOMMENDED_PIPELINE_SETTINGS (the configuration validated on the legal
    # corpus, made generic); explicit values always win.
    pipeline_preset: Literal["legacy", "recommended"] = "recommended"

    # --- Passage reranker (generic ``PassageReranker`` port; ``none`` keeps the legacy RerankerAdapter path) ---
    # Same ``ATENEX_PASSAGE_RERANKER*`` names as ``application/passage_rerankers.RerankerSettings.from_environment``.
    passage_reranker: Literal["none", "cross_encoder", "two_stage"] = "none"
    passage_reranker_model: str = "BAAI/bge-reranker-v2-m3"
    passage_reranker_second_model: str | None = None
    passage_reranker_depth: int = Field(default=30, ge=1)
    passage_reranker_max_length: int = Field(default=1024, ge=1)
    passage_reranker_second_max_length: int = Field(default=1024, ge=1)
    passage_reranker_batch_size: int = Field(default=16, ge=1)
    passage_reranker_device: str = "cuda"
    # A (question, passage) pair longer than ``max_length`` tokens: ``truncate`` cuts the passage (product default,
    # counted in the audit), ``error`` rejects it (experiment behaviour).
    # ``windows`` scores an over-long passage as overlapping token windows (best window wins). No mode ever cuts
    # the question: when it leaves fewer than ``passage_reranker_min_passage_tokens`` for the passage, the pair limit
    # is raised for that request up to the model's own limit, and the request is rejected beyond it.
    passage_reranker_overflow: Literal["error", "truncate", "windows"] = "truncate"
    passage_reranker_window_overlap: int = Field(default=64, ge=0)
    passage_reranker_min_passage_tokens: int = Field(default=128, ge=1)
    # Reranker checkpoint per evidence profile (model id or local path of a fine-tuned cross-encoder); the entry of
    # the active ``evidence_profile`` replaces ``passage_reranker_model``. A local path must exist.
    # e.g. ATENEX_PASSAGE_RERANKER_PROFILE_MODELS='{"legal-pe": "/models/bge-ft/checkpoint-epoch-08"}'
    passage_reranker_profile_models: dict[str, str] = Field(default_factory=dict)
    # Candidates (validated, de-duplicated, best fused first) scored by the passage reranker.
    retrieval_pool_size: int = Field(default=100, ge=1)

    # --- First stage of the documentary chat path (application/policies/retrieval_profiles.py) ---
    # ``profile`` / unset / empty defer to the retrieval profile of ``evidence_profile`` (``generic-es`` keeps the
    # legacy first stage; ``legal-pe`` is factual route, no facets, equal-weight RRF and a chunk-only pool).
    retrieval_route_default: Literal["profile", "heuristic", "factual_local"] = "profile"
    retrieval_facets: Literal["profile", "on", "off"] = "profile"
    retrieval_facet_weight: float | None = Field(default=None, gt=0, le=1)
    # ``heuristic``: legacy 0.65/0.35 RRF plus lexical-overlap bonuses. ``rrf``: equal-weight RRF over every
    # (variant, channel) list, without the overlap heuristic or double counting.
    retrieval_fusion: Literal["profile", "heuristic", "rrf"] = "profile"
    retrieval_rrf_k: int | None = Field(default=None, ge=1)
    # Evidence types allowed in the ranked pool (chunk, proposition, summary, graph_edge, visual_page); empty = profile.
    retrieval_pool_source_types: list[str] = Field(default_factory=list)
    # Candidates asked from each index channel per query variant; unset = the retrieval profile's (``legal-pe``: 1,000),
    # else ``retrieval_pool_size`` with a passage reranker, else the legacy limits. Deeper lists approach whole-corpus RRF.
    retrieval_candidate_depth: int | None = Field(default=None, ge=1)

    # --- Sparse (lexical) channel ---
    # ``auto`` (legacy, existing collections): English SPLADE when cached locally, else a TF hash without IDF.
    # ``bm25``: Spanish BM25 for NEW collections (document TF saturation with length normalisation, binary query,
    # Qdrant ``Modifier.IDF``); keeps acronyms and 1-2 digit numbers, never truncates. ``splade``: English SPLADE,
    # required. ``lexical_hash``: the TF hash, never SPLADE. The encoder is part of the embedding contract: vectors of
    # another encoder are rejected at query time and a collection without/with the IDF modifier is rejected at indexing.
    sparse_encoder: Literal["auto", "bm25", "splade", "lexical_hash"] = "auto"
    sparse_bm25_k1: float = Field(default=1.5, gt=0)
    sparse_bm25_b: float = Field(default=0.75, ge=0, le=1)
    # Fixed average passage length (BM25 tokens) of the length normalisation; set it near the corpus chunk average.
    sparse_bm25_avg_doc_tokens: float = Field(default=256.0, gt=0)

    # --- Embeddings (offline-first: Ollama local, igual que el LLM) ---
    # backend "ollama" → usa el modelo embeddinggemma servido por Ollama (sin Hugging Face).
    # backend "sentence_transformers" → carga el modelo desde disco con SentenceTransformers.
    embedding_backend: Literal["ollama", "sentence_transformers"] = "ollama"
    embedding_url: str = "http://localhost:11434"
    # Transport only: it does not change model weights, prompts, or persisted vectors.
    # ``openai`` supports a dedicated llama.cpp embedding server while preserving the
    # same embedding compatibility contract as Ollama.
    embedding_api_format: Literal["ollama", "openai"] = "ollama"
    embedding_ollama_model: str = "embeddinggemma"
    embedding_model: str = "embeddinggemma"
    embedding_profile: EmbeddingProfile = EmbeddingProfile.STANDARD
    # Dense dimension for NEW collections (Matryoshka cut of the model output, up to 768); unset = the profile's
    # (256/384/768). It is part of the embedding contract; an existing collection of another size is rejected.
    embedding_dimension_override: int | None = Field(default=None, ge=32, le=768)
    # 256 is the measured throughput/memory sweet spot for the local RTX 4060;
    # callers can lower it for smaller GPUs without changing vector semantics.
    embedding_batch_size: int = Field(default=256, ge=1, le=2048)
    embedding_query_prefix: str = "task: search result | query: "
    embedding_document_prefix: str = "title: {title} | text: "
    embedding_default_document_title: str = "none"

    # --- Structural chunking ---
    chunk_min_tokens: int = 400
    chunk_max_tokens: int = 800
    chunk_overlap_tokens: int = 80
    # Normative corpora: start a new chunk rather than split an article ("Artículo N") that fits in one chunk, and
    # keep the article heading in the chunk text when the parser moved it to ``heading_path``. Part of the contract.
    chunk_article_units: bool = False

    # --- Reranker ---
    reranker_device: str = "cuda"
    reranker_fp16: bool = True
    reranker_batch_size: int = 32
    reranker_path: str | None = None

    # --- Storage ---
    blob_store_path: Path = STORAGE_ROOT / "uploads"
    visual_pages_path: Path = STORAGE_ROOT / "visual_pages"
    turbovec_path: Path = STORAGE_ROOT / "turbovec"

    # --- TurboVec / candidate index ---
    candidate_backend: Literal["auto", "purepy", "turbovec"] = "auto"
    turbovec_bit_width: int = 4
    purepy_max_vectors_per_layer: int = 100_000

    # --- Visual indexing ---
    visual_indexing_enabled: bool = True
    visual_index_text_documents: bool = False

    # --- Worker ---
    worker_poll_interval: float = 2.0
    worker_max_retries: int = 3

    # --- Strict retrieval/generation guards ---
    require_embeddings: bool | None = None
    require_llm: bool | None = None
    require_qdrant: bool | None = None
    require_visual: bool | None = None
    require_reranker: bool | None = None
    require_ocr: bool | None = None
    enable_reranker: bool | None = None
    store_prompts: bool = False
    min_evidence_items: int = 1
    min_grounding_score: float = 0.35
    grounding_floor: float = 0.0
    allow_fallback_embeddings: bool = False

    # --- Multi-document synthesis ---
    synthesis_max_map_calls: int = 6
    synthesis_map_max_tokens: int = 640
    synthesis_reduce_max_tokens: int = 1800
    synthesis_trace_preview_chars: int = 1200

    @property
    def sentence_id_contract_version(self) -> Literal["v2", "v3"] | None:
        """Version of the sentence-id answer contract in use (``None`` for the marker contract)."""
        if self.answer_citation_contract == "sentence_ids":
            return "v2"
        if self.answer_citation_contract == "sentence_ids_v3":
            return "v3"
        return None

    @property
    def uses_sentence_id_contract(self) -> bool:
        """Whether answers cite numbered sentences (v2 or v3); both size and render passages the same way."""
        return self.sentence_id_contract_version is not None

    @property
    def strict_mode_enabled(self) -> bool:
        """Strict mode defaults to true in production unless explicitly overridden."""
        if self.strict_mode is not None:
            return self.strict_mode
        return self.profile == Profile.PROD

    def _require_flag(self, configured: bool | None) -> bool:
        if configured is not None:
            return configured
        return self.strict_mode_enabled

    @property
    def embeddings_required(self) -> bool:
        return self._require_flag(self.require_embeddings)

    @property
    def llm_required(self) -> bool:
        return self._require_flag(self.require_llm)

    @property
    def qdrant_required(self) -> bool:
        return self._require_flag(self.require_qdrant)

    @property
    def visual_required(self) -> bool:
        return self._require_flag(self.require_visual)

    @property
    def reranker_required(self) -> bool:
        return self._require_flag(self.require_reranker)

    @property
    def ocr_required(self) -> bool:
        return self._require_flag(self.require_ocr)

    @property
    def reranker_enabled(self) -> bool:
        if self.enable_reranker is not None:
            return self.enable_reranker
        # Desactivado en perfil LITE (perfil bajo), activado en estándar y max (perfil medio/alto)
        return self.embedding_profile != EmbeddingProfile.LITE

    @property
    def embedding_dimensions(self) -> int:
        """Get embedding dimensions: the explicit override, else the profile's."""
        if self.embedding_dimension_override is not None:
            return int(self.embedding_dimension_override)
        dims = {
            EmbeddingProfile.LITE: 256,
            EmbeddingProfile.STANDARD: 384,
            EmbeddingProfile.MAX: 768,
        }
        return dims[self.embedding_profile]

    @property
    def embedding_contract_fingerprint(self) -> str:
        """Stable identity for every setting that makes persisted vectors compatible."""
        contract_fields = (
            "embedding-contract-v2",
            self.embedding_backend,
            self.embedding_model,
            self.embedding_ollama_model,
            str(self.embedding_dimensions),
            self.embedding_query_prefix,
            self.embedding_document_prefix,
            self.embedding_default_document_title,
            str(self.chunk_min_tokens),
            str(self.chunk_max_tokens),
            str(self.chunk_overlap_tokens),
            "stable-sparse-v1",
            *self._index_contract_extensions(),
        )
        digest = hashlib.sha256("\x1f".join(contract_fields).encode("utf-8")).hexdigest()
        return f"emb-v2-{digest[:16]}"

    def _index_contract_extensions(self) -> tuple[str, ...]:
        """Contract fields added after ``emb-v2``; empty for the legacy configuration, whose fingerprint is unchanged."""
        extensions: list[str] = []
        if self.sparse_encoder == "bm25":
            extensions.append(
                f"sparse-bm25-es-v1:{self.sparse_bm25_k1:g}:{self.sparse_bm25_b:g}:{self.sparse_bm25_avg_doc_tokens:g}"
            )
        elif self.sparse_encoder != "auto":
            extensions.append(f"sparse-{self.sparse_encoder}-v1")
        if self.chunk_article_units:
            extensions.append("chunk-article-units-v1")
        return tuple(extensions)

    @property
    def sparse_idf_modifier(self) -> bool:
        """Whether NEW Qdrant collections get ``Modifier.IDF`` on the sparse vector (BM25 encoder only)."""
        return self.sparse_encoder == "bm25"

    @field_validator("retrieval_pool_source_types")
    @classmethod
    def known_pool_source_types(cls, value: list[str]) -> list[str]:
        allowed = {"chunk", "proposition", "summary", "graph_edge", "visual_page"}
        cleaned = [item.strip() for item in value if item.strip()]
        unknown = sorted(set(cleaned) - allowed)
        if unknown:
            raise ValueError(f"unknown retrieval pool source types: {', '.join(unknown)}")
        return cleaned

    @field_validator("evidence_profile")
    @classmethod
    def known_evidence_profile(cls, value: str) -> str:
        from atenex_nova.application.policies.evidence_profiles import profile_names

        name = value.strip()
        if name not in profile_names():
            raise ValueError(f"unknown evidence profile {name!r}; registered: {', '.join(profile_names())}")
        return name

    @model_validator(mode="after")
    def apply_pipeline_preset(self) -> "Settings":
        """Fill the fields not set explicitly with the preset's values (explicit configuration always wins)."""
        if self.pipeline_preset == "recommended":
            for name, value in RECOMMENDED_PIPELINE_SETTINGS.items():
                if name not in self.model_fields_set:
                    # written directly so the field still reads as "not set explicitly"
                    self.__dict__[name] = list(value) if isinstance(value, list) else value
        return self

    @model_validator(mode="after")
    def adjust_defaults(self) -> "Settings":
        if self.chunk_min_tokens < 1:
            raise ValueError("chunk_min_tokens must be positive")
        if self.chunk_max_tokens < self.chunk_min_tokens:
            raise ValueError("chunk_max_tokens must be greater than or equal to chunk_min_tokens")
        if self.chunk_overlap_tokens < 0 or self.chunk_overlap_tokens >= self.chunk_max_tokens:
            raise ValueError("chunk_overlap_tokens must be non-negative and smaller than chunk_max_tokens")
        if self.evidence_token_counter == "tokenizer" and not self.evidence_tokenizer:
            raise ValueError("evidence_token_counter=tokenizer needs evidence_tokenizer")
        default_sqlite = f"sqlite+aiosqlite:///{DEFAULT_SQLITE_DB_PATH.as_posix()}"
        if self.database_url == default_sqlite and self.profile == Profile.PROD:
            self.database_url = "postgresql+asyncpg://atenex:atenex_dev_password@localhost:5432/atenex_nova"
        return self


def get_settings() -> Settings:
    """Get cached application settings."""
    return Settings()
