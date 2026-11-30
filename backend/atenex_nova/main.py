"""Atenex Nova — FastAPI application factory."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from atenex_nova.application.passage_rerankers import RerankerSettings
from atenex_nova.infrastructure.db.session import create_all_tables, dispose_engine
from atenex_nova.infrastructure.llm.model_limits import check_evidence_budget_settings
from atenex_nova.presentation.api.routers import (
    answers,
    chats,
    collections,
    documents,
    evaluation,
    health,
    import_sessions,
    jobs,
    observability,
    queries,
)
from atenex_nova.shared.config.settings import get_settings
from atenex_nova.shared.logging.logger import setup_logging


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Startup / shutdown lifecycle."""
    settings = get_settings()
    setup_logging(settings.log_level)
    try:
        check_evidence_budget_settings(settings)
    except ValueError as exc:  # window mode without a usable context window: refuse to start
        raise RuntimeError(f"invalid evidence budget configuration: {exc}") from exc
    try:
        RerankerSettings.from_settings(settings)
    except ValueError as exc:  # e.g. two_stage without a second model
        raise RuntimeError(f"invalid passage reranker configuration: {exc}") from exc
    await create_all_tables()
    yield
    await dispose_engine()


def create_app() -> FastAPI:
    """Create and configure the corpus-generic FastAPI application.

    Research extensions compose on top of it (e.g. ``atenex_nova.legal_evidence.live_app`` adds the legal source
    router); nothing corpus-specific is imported here.
    """
    settings = get_settings()

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Plataforma local de memoria documental y RAG de nueva generación",
        lifespan=lifespan,
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Routers
    app.include_router(health.router)
    app.include_router(chats.router)
    app.include_router(collections.router)
    app.include_router(import_sessions.router)
    app.include_router(documents.router)
    app.include_router(jobs.router)
    app.include_router(answers.router)
    app.include_router(evaluation.router)
    app.include_router(observability.router)
    app.include_router(queries.router)

    return app


app = create_app()
