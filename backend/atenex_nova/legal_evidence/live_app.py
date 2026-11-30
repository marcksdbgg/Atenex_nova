"""Server-side composition of the legal source API over a jointly published generation.

Use as an ASGI factory, for example::

    uvicorn --factory atenex_nova.legal_evidence.live_app:create_live_app

Configuration comes only from the server environment; requests cannot select roots:

- ``ATENEX_LEGAL_SOURCE_STORE``: existing file generation store (read only);
- ``ATENEX_LEGAL_JOINT_DATABASE``: SQLite file written by ``JointPublisher``;
- ``ATENEX_LEGAL_COLLECTION_PREFIX``: permitted ``atenex_legal_*`` collection prefix;
- ``ATENEX_LEGAL_QDRANT_URL``: optional, defaults to the local Qdrant.

Missing configuration fails at startup. The product app (``atenex_nova.main:app``) does not expose the legal
routes at all (404); ``create_legal_app(None)`` composes them unconfigured (503).
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path

from fastapi import FastAPI

from atenex_nova.legal_evidence.domain.generation_store import GenerationStore
from atenex_nova.legal_evidence.infrastructure.file_generation_store import FileGenerationStore
from atenex_nova.legal_evidence.infrastructure.joint_publication import (
    JointActiveGenerationStore,
    JointGenerationReader,
    QdrantRestIndex,
)


def build_store(environ: Mapping[str, str] | None = None) -> JointActiveGenerationStore:
    env = os.environ if environ is None else environ
    missing = [name for name in ("ATENEX_LEGAL_SOURCE_STORE", "ATENEX_LEGAL_JOINT_DATABASE",
                                 "ATENEX_LEGAL_COLLECTION_PREFIX") if not env.get(name, "").strip()]
    if missing:
        raise RuntimeError("Legal source API is not configured: " + ", ".join(missing))
    root = Path(env["ATENEX_LEGAL_SOURCE_STORE"])
    database = Path(env["ATENEX_LEGAL_JOINT_DATABASE"])
    # Never create either location: an absent path is a configuration error.
    if not (root / "generations").is_dir() or not database.is_file():
        raise RuntimeError("Legal source store or joint database is absent")
    index = QdrantRestIndex(env.get("ATENEX_LEGAL_QDRANT_URL", "http://127.0.0.1:6333"),
                            required_prefix=env["ATENEX_LEGAL_COLLECTION_PREFIX"])
    return JointActiveGenerationStore(FileGenerationStore(root),
                                      JointGenerationReader(database, index))


def create_legal_app(store: GenerationStore | None = None) -> FastAPI:
    """The product app plus the legal source router over ``store`` (``None``: legal routes answer 503)."""
    from atenex_nova.legal_evidence.presentation.legal_sources import create_router
    from atenex_nova.main import create_app

    app = create_app()
    app.include_router(create_router(store))
    return app


def create_live_app() -> FastAPI:
    return create_legal_app(build_store())
