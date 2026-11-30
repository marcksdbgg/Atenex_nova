"""Sentence-id answers through the HTTP API: literal quotes, claims and the verification decision survive a reload
from history (``GET /answers/{id}``) and reach the Markdown export. No live service: retrieval and generation are
replaced by fakes, persistence is a temporary SQLite database."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlmodel import SQLModel

from atenex_nova.application.orchestrators.answer_orchestrator import AnswerOrchestrator
from atenex_nova.application.orchestrators.retrieval_orchestrator import SearchResult
from atenex_nova.application.policies.context_packing_policy import EvidencePack
from atenex_nova.domain.entities.collection import Collection
from atenex_nova.domain.entities.evidence_item import EvidenceItem
from atenex_nova.domain.entities.query import Query
from atenex_nova.infrastructure.db.models import tables as _tables  # noqa: F401
from atenex_nova.infrastructure.db.repositories.sql_collection_repo import SqlCollectionRepository
from atenex_nova.infrastructure.db.repositories.sql_query_repo import SqlQueryRepository
from atenex_nova.infrastructure.db.session import get_session
from atenex_nova.main import create_app
from atenex_nova.shared.config.settings import Settings

CHUNK = ("Disposiciones generales del reglamento interno de la biblioteca.\n\n"
         "El préstamo a domicilio dura 15 días naturales y puede renovarse una vez. "
         "Las obras de referencia solo se consultan en sala.")
QUOTE = "El préstamo a domicilio dura 15 días naturales y puede renovarse una vez."


class _Gateway:
    async def generate(self, prompt, max_tokens=2048, temperature=0.3, stop=None, *, json_schema=None):
        assert json_schema is not None
        return json.dumps({"answer": "Quince días, renovable una vez.", "insufficiency": None, "claims": [
            {"text": "El préstamo dura 15 días y se renueva una vez.",
             "citations": [{"passage_id": "p1", "sentence_ids": ["p1.s2"]}]}]}, ensure_ascii=False)


@pytest.mark.asyncio
async def test_literal_quotes_and_decision_survive_the_history_reload(tmp_path: Path, monkeypatch) -> None:
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'answers.db'}")
    async with engine.begin() as connection:
        await connection.run_sync(SQLModel.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    collection = Collection(id="col-1", name="Biblioteca")
    query = Query(id="query-1", collection_id=collection.id, text="¿Cuánto dura el préstamo?",
                  normalized_text="cuanto dura el prestamo", language="es", intent="exact",
                  route_mode="factual_local")
    async with factory() as session:
        await SqlCollectionRepository(session).create(collection)
        await SqlQueryRepository(session).create(query)
        await session.commit()

    item = EvidenceItem(id="chunk-1", query_id=query.id, source_type="chunk", source_id="chunk-1", score=0.9, rank=1,
                        document_id="doc-1", page_number=2, title="Reglamento de la biblioteca", snippet=CHUNK[:60],
                        text=CHUNK, metadata={"source_text": CHUNK})
    search = SearchResult(query=query, hits=[], evidence_pack=EvidencePack(
        query_id=query.id, route_mode="factual_local", items=[item], selected_count=1, packing="window"),
        route_reason="test")

    class _QueryService:
        def __init__(self, session) -> None:
            del session

        async def search_only(self, **kwargs):
            return search

    settings = Settings(_env_file=None, answer_citation_contract="sentence_ids", answer_verification="report",
                        evidence_budget_mode="window", llm_backend="anthropic", llm_model="claude-opus-5-5",
                        strict_mode=False)
    monkeypatch.setattr("atenex_nova.application.services.answer_service.QueryService", _QueryService)
    monkeypatch.setattr("atenex_nova.application.orchestrators.answer_orchestrator.get_settings", lambda: settings)
    monkeypatch.setattr(AnswerOrchestrator, "_build_generator", lambda self, backend: _Gateway())

    async def override_session():
        async with factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app = create_app()
    app.dependency_overrides[get_session] = override_session
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            fresh = await client.post("/queries/answer", json={"collection_id": collection.id, "query": query.text})
            assert fresh.status_code == 200, fresh.text
            body = fresh.json()
            reloaded = await client.get(f"/answers/{body['answer_id']}")
            assert reloaded.status_code == 200
            markdown = await client.get(f"/answers/{body['answer_id']}/export/markdown")
    finally:
        await engine.dispose()

    for payload in (body, reloaded.json()):
        assert payload["prompt_version"] == "answer-v2-sentence-ids"
        assert payload["verdict"] == "verified"
        assert len(payload["citations"]) == 1
        citation = payload["citations"][0]
        assert citation["quote"] == QUOTE and citation["snippet"] == QUOTE
        assert CHUNK[citation["char_start"]:citation["char_end"]] == QUOTE
        assert (citation["claim_index"], citation["sentence_ids"], citation["anchor"], citation["source_id"]) == (
            0, ["p1.s2"], "exact", "chunk-1")
        assert payload["claims"] == [{"index": 0, "text": "El préstamo dura 15 días y se renueva una vez.",
                                      "citation_count": 1, "anchored": True}]
        assert payload["verification"]["decision"] == "answer"
        assert payload["verification"]["mode"] == "report"
        assert payload["verification"]["anchored_claim_ratio"] == 1.0
    assert QUOTE in markdown.text
