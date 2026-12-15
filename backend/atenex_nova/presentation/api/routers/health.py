"""Health check router."""

from __future__ import annotations

import httpx
from fastapi import APIRouter

from atenex_nova.application.passage_rerankers import effective_reranker_model
from atenex_nova.infrastructure.embeddings.embedding_adapter import EmbeddingGemmaAdapter
from atenex_nova.infrastructure.embeddings.reranker_adapter import RerankerAdapter
from atenex_nova.presentation.api.dto.schemas import (
    DependencyHealthResponse,
    HealthResponse,
    RuntimeHealthResponse,
)
from atenex_nova.shared.config.settings import Settings, get_settings

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    return HealthResponse(status="ok", version="0.1.0")


async def _probe_ollama(settings: Settings) -> DependencyHealthResponse:
    endpoint = f"{settings.llm_url.rstrip('/')}/api/tags"
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.get(endpoint)
            response.raise_for_status()
            payload = response.json()

        models = payload.get("models", [])
        names: list[str] = []
        if isinstance(models, list):
            names = [
                str(item.get("name", "")).strip()
                for item in models
                if isinstance(item, dict)
            ]
        expected = settings.llm_model.strip()
        has_model = any(name == expected or name.startswith(f"{expected}:") for name in names)
        detail = None if has_model else f"Model '{expected}' not present in Ollama tags"
        return DependencyHealthResponse(name="llm", endpoint=endpoint, available=has_model, detail=detail)
    except Exception as exc:
        return DependencyHealthResponse(name="llm", endpoint=endpoint, available=False, detail=str(exc))


async def _probe_llamacpp(settings: Settings) -> DependencyHealthResponse:
    endpoint = f"{settings.llm_url.rstrip('/')}/health"
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.get(endpoint)
            response.raise_for_status()
        return DependencyHealthResponse(name="llm", endpoint=endpoint, available=True)
    except Exception as exc:
        return DependencyHealthResponse(name="llm", endpoint=endpoint, available=False, detail=str(exc))


async def _probe_anthropic(settings: Settings) -> DependencyHealthResponse:
    """No billed call: checks that a key is configured and that the model's context window is known."""
    import os

    from atenex_nova.infrastructure.llm.model_limits import KNOWN_CONTEXT_TOKENS

    has_key = bool(settings.llm_api_key) or bool(os.environ.get("ANTHROPIC_API_KEY"))
    window = settings.llm_context_tokens or KNOWN_CONTEXT_TOKENS.get(settings.llm_model)
    detail = None if has_key else "no API key in llm_api_key or ANTHROPIC_API_KEY"
    if has_key and window:
        detail = f"key configured; context window {window} tokens"
    return DependencyHealthResponse(name="llm", endpoint=f"anthropic:{settings.llm_model}", available=has_key, detail=detail)


async def _probe_openai_compatible(settings: Settings) -> DependencyHealthResponse:
    endpoint = f"{settings.llm_url.rstrip('/')}/models"
    headers = {"Authorization": f"Bearer {settings.llm_api_key.get_secret_value()}"} if settings.llm_api_key else {}
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.get(endpoint, headers=headers)
            response.raise_for_status()
        return DependencyHealthResponse(name="llm", endpoint=endpoint, available=True)
    except Exception as exc:
        return DependencyHealthResponse(name="llm", endpoint=endpoint, available=False, detail=str(exc))


_LLM_PROBES = {"ollama": "_probe_ollama", "anthropic": "_probe_anthropic", "openai_compatible": "_probe_openai_compatible"}


async def _probe_qdrant(settings: Settings) -> DependencyHealthResponse:
    endpoint = f"{settings.qdrant_url.rstrip('/')}/collections"
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.get(endpoint)
            response.raise_for_status()
        return DependencyHealthResponse(name="qdrant", endpoint=endpoint, available=True)
    except Exception as exc:
        return DependencyHealthResponse(name="qdrant", endpoint=endpoint, available=False, detail=str(exc))


async def _probe_embeddings(settings: Settings) -> DependencyHealthResponse:
    endpoint = settings.embedding_model
    try:
        adapter = EmbeddingGemmaAdapter(
            model_name=settings.embedding_model,
            dim=settings.embedding_dimensions,
            required=False,
        )
        vectors = await adapter.embed(["health probe embeddings"])
        has_vectors = bool(vectors and vectors[0])
        using_fallback = adapter.uses_fallback
        available = has_vectors and not using_fallback
        detail = None
        if using_fallback:
            detail = "Embedding model is using deterministic fallback vectors"
        elif not has_vectors:
            detail = "Embedding probe returned empty vectors"
        return DependencyHealthResponse(
            name="embeddings",
            endpoint=endpoint,
            available=available,
            detail=detail,
            fallback=using_fallback,
        )
    except Exception as exc:
        return DependencyHealthResponse(
            name="embeddings",
            endpoint=endpoint,
            available=False,
            detail=str(exc),
            fallback=None,
        )


async def _probe_reranker(settings: Settings) -> DependencyHealthResponse:
    endpoint = settings.reranker_path or "BAAI/bge-reranker-v2-m3"
    try:
        adapter = RerankerAdapter(required=False)
        if adapter.is_available:
            return DependencyHealthResponse(
                name="reranker",
                endpoint=adapter.model_name,
                available=True,
                fallback=False,
            )
        return DependencyHealthResponse(
            name="reranker",
            endpoint=endpoint,
            available=False,
            detail=adapter.failure_detail or "Neural reranker unavailable; heuristic ordering active",
            fallback=True,
        )
    except Exception as exc:
        return DependencyHealthResponse(
            name="reranker",
            endpoint=endpoint,
            available=False,
            detail=str(exc),
            fallback=True,
        )


def _passage_model_location(model: str) -> str | None:
    """Where a passage reranker checkpoint would load from without downloading it (None if not available offline)."""
    from pathlib import Path

    path = Path(model).expanduser()
    if path.is_dir():
        return str(path) if (path / "config.json").is_file() else None
    try:
        from huggingface_hub import try_to_load_from_cache

        cached = try_to_load_from_cache(model, "config.json")
    except Exception:
        return None
    return str(cached) if isinstance(cached, str) else None


async def _probe_passage_reranker(settings: Settings) -> DependencyHealthResponse | None:
    """The generic passage reranker of the chat path (``passage_reranker != none``); no model is loaded here."""
    if settings.passage_reranker == "none":
        return None
    try:  # the checkpoint of the active evidence profile, when one is configured
        first_model = effective_reranker_model(settings) or settings.passage_reranker_model
    except ValueError as exc:
        return DependencyHealthResponse(name="passage_reranker", endpoint=settings.passage_reranker_model,
                                        available=False, detail=str(exc), fallback=True)
    models = [first_model]
    if settings.passage_reranker == "two_stage" and settings.passage_reranker_second_model:
        models.append(settings.passage_reranker_second_model)
    endpoint = " -> ".join(models)
    summary = (f"{settings.passage_reranker}; max_length={settings.passage_reranker_max_length}; "
               f"overflow={settings.passage_reranker_overflow}; device={settings.passage_reranker_device}; "
               f"pool={settings.retrieval_pool_size}")
    try:
        import torch  # noqa: F401
        import transformers  # noqa: F401
    except Exception as exc:
        return DependencyHealthResponse(name="passage_reranker", endpoint=endpoint, available=False,
                                        detail=f"{summary}; runtime unavailable: {type(exc).__name__}", fallback=True)
    missing = [model for model in models if _passage_model_location(model) is None]
    if missing:
        return DependencyHealthResponse(name="passage_reranker", endpoint=endpoint, available=False,
                                        detail=f"{summary}; not available offline: {', '.join(missing)}",
                                        fallback=True)
    return DependencyHealthResponse(name="passage_reranker", endpoint=endpoint, available=True, detail=summary,
                                    fallback=False)


async def _probe_docling() -> DependencyHealthResponse:
    endpoint = "python:docling"
    try:
        from docling.document_converter import DocumentConverter  # type: ignore[import-not-found]

        _ = DocumentConverter
        return DependencyHealthResponse(name="docling", endpoint=endpoint, available=True)
    except Exception as exc:
        return DependencyHealthResponse(name="docling", endpoint=endpoint, available=False, detail=str(exc))


async def _probe_visual_runtime(settings: Settings) -> DependencyHealthResponse:
    endpoint = str(settings.visual_pages_path)
    try:
        settings.visual_pages_path.mkdir(parents=True, exist_ok=True)
        from PIL import Image  # type: ignore[import-not-found]

        _ = Image
        return DependencyHealthResponse(name="visual", endpoint=endpoint, available=True)
    except Exception as exc:
        return DependencyHealthResponse(name="visual", endpoint=endpoint, available=False, detail=str(exc))


async def _probe_turbovec(settings: Settings) -> DependencyHealthResponse:
    endpoint = str(settings.turbovec_path)
    try:
        import numpy as np
        from turbovec import IdMapIndex
        idx = IdMapIndex(dim=8, bit_width=settings.turbovec_bit_width)
        vecs = np.random.rand(2, 8).astype(np.float32)
        idx.add_with_ids(vecs, np.array([1, 2], dtype=np.uint64))
        return DependencyHealthResponse(name="turbovec", endpoint=endpoint, available=True)
    except Exception as exc:
        return DependencyHealthResponse(name="turbovec", endpoint=endpoint, available=False, detail=str(exc))


@router.get("/health/dependencies", response_model=RuntimeHealthResponse)
async def runtime_dependencies_health() -> RuntimeHealthResponse:
    settings = get_settings()
    llm_probe = await globals()[_LLM_PROBES.get(settings.llm_backend, "_probe_llamacpp")](settings)  # looked up at call time
    qdrant_probe = await _probe_qdrant(settings)
    embeddings_probe = await _probe_embeddings(settings)
    passage_reranker_probe = await _probe_passage_reranker(settings)
    reranker_probe = await _probe_reranker(settings) if passage_reranker_probe is None else None
    docling_probe = await _probe_docling()
    visual_probe = await _probe_visual_runtime(settings)
    turbovec_probe = await _probe_turbovec(settings)
    sqlite_probe = _probe_sqlite(settings)
    dependencies = [
        llm_probe,
        qdrant_probe,
        embeddings_probe,
        docling_probe,
        visual_probe,
        turbovec_probe,
    ]
    if reranker_probe is not None:  # the legacy adapter is not used when the passage reranker is on
        dependencies.insert(3, reranker_probe)
    if passage_reranker_probe is not None:
        dependencies.append(passage_reranker_probe)
    if sqlite_probe is not None:
        dependencies.append(sqlite_probe)
    status = "ok" if all(item.available for item in dependencies if item.name != "database") else "degraded"
    if sqlite_probe is not None and not sqlite_probe.available:
        status = "degraded"
    return RuntimeHealthResponse(status=status, version="0.1.0", dependencies=dependencies)


def _probe_sqlite(settings: Settings) -> DependencyHealthResponse | None:
    if not settings.database_url.startswith("sqlite"):
        return None
    return DependencyHealthResponse(
        name="database",
        endpoint=settings.database_url,
        available=True,
        detail="SQLite mode: use a single worker for bulk ingestion or switch to PostgreSQL",
    )
