"""Bootstrap migrations must also repair pre-existing development databases."""

from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from atenex_nova.infrastructure.db import session as db_session


@pytest.mark.asyncio
async def test_bootstrap_adds_summary_provenance_to_existing_sqlite_database(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'legacy.db'}")
    async with engine.begin() as connection:
        await connection.exec_driver_sql(
            """
            CREATE TABLE summary_nodes (
                id VARCHAR(36) PRIMARY KEY,
                scope_type VARCHAR(30) NOT NULL,
                scope_id VARCHAR(36) NOT NULL,
                text TEXT NOT NULL,
                embedding_ref VARCHAR(100) NULL
            )
            """
        )
        await connection.exec_driver_sql(
            "INSERT INTO summary_nodes (id, scope_type, scope_id, text) "
            "VALUES ('legacy', 'document', 'doc', 'legacy summary')"
        )

    monkeypatch.setattr(db_session, "_engine", engine)
    monkeypatch.setattr(db_session, "_session_factory", None)
    monkeypatch.setattr(db_session, "async_session_factory", None)

    await db_session.create_all_tables()
    await db_session.create_all_tables()

    async with engine.connect() as connection:
        columns = await connection.exec_driver_sql("PRAGMA table_info(summary_nodes)")
        names = {str(row[1]) for row in columns.fetchall()}
        assert "provenance_json" in names

        row = await connection.exec_driver_sql(
            "SELECT provenance_json FROM summary_nodes WHERE id = 'legacy'"
        )
        assert row.scalar_one() == "{}"

    await engine.dispose()


@pytest.mark.asyncio
async def test_bootstrap_adds_sentence_citation_columns_without_touching_existing_rows(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'citations.db'}")
    async with engine.begin() as connection:
        await connection.exec_driver_sql(
            """
            CREATE TABLE citations (
                id VARCHAR(36) PRIMARY KEY,
                answer_id VARCHAR(36) NOT NULL,
                document_id VARCHAR(36) NOT NULL,
                page_number INTEGER NULL,
                node_id VARCHAR(36) NULL,
                char_start INTEGER NULL,
                char_end INTEGER NULL,
                snippet TEXT NOT NULL
            )
            """
        )
        await connection.exec_driver_sql(
            "INSERT INTO citations (id, answer_id, document_id, snippet) "
            "VALUES ('legacy', 'answer', 'doc', 'legacy snippet')"
        )

    monkeypatch.setattr(db_session, "_engine", engine)
    monkeypatch.setattr(db_session, "_session_factory", None)
    monkeypatch.setattr(db_session, "async_session_factory", None)

    await db_session.create_all_tables()
    await db_session.create_all_tables()

    async with engine.connect() as connection:
        columns = await connection.exec_driver_sql("PRAGMA table_info(citations)")
        info = {str(row[1]): row for row in columns.fetchall()}
        for name in ("quote", "claim_index", "sentence_ids_json", "anchor", "source_id"):
            assert name in info
            assert info[name][3] == 0  # nullable: additive migration
        row = await connection.exec_driver_sql(
            "SELECT snippet, quote, claim_index, sentence_ids_json, anchor, source_id FROM citations "
            "WHERE id = 'legacy'"
        )
        assert tuple(row.one()) == ("legacy snippet", None, None, None, None, None)

    from atenex_nova.domain.entities.citation import Citation
    from atenex_nova.infrastructure.db.repositories.sql_citation_repo import SqlCitationRepository

    async with db_session.get_session_factory()() as session:
        repository = SqlCitationRepository(session)
        await repository.create_many([
            Citation(id="v2", answer_id="answer", document_id="doc", char_start=4, char_end=20,
                     snippet="cita literal", quote="cita literal", claim_index=1, sentence_ids=["p2.s3", "p2.s4"],
                     anchor="exact", source_id="chunk-9"),
        ])
        await session.commit()
        loaded = {citation.id: citation for citation in await repository.list_by_answer("answer")}
    assert loaded["legacy"].quote is None and loaded["legacy"].sentence_ids == []
    assert (loaded["v2"].quote, loaded["v2"].claim_index, loaded["v2"].sentence_ids, loaded["v2"].anchor,
            loaded["v2"].source_id) == ("cita literal", 1, ["p2.s3", "p2.s4"], "exact", "chunk-9")

    await engine.dispose()


@pytest.mark.asyncio
async def test_bootstrap_adds_a_nullable_document_source_role(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'documents.db'}")
    async with engine.begin() as connection:
        await connection.exec_driver_sql(
            """
            CREATE TABLE documents (
                id VARCHAR(36) PRIMARY KEY,
                collection_id VARCHAR(36) NOT NULL,
                title VARCHAR(500) NOT NULL,
                source_path VARCHAR(1000) NOT NULL,
                mime_type VARCHAR(100) NOT NULL,
                checksum VARCHAR(64) NOT NULL,
                status VARCHAR(20) NOT NULL,
                language VARCHAR(20) NOT NULL,
                version INTEGER NOT NULL,
                error_message TEXT NULL,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL
            )
            """
        )
        await connection.exec_driver_sql(
            "INSERT INTO documents VALUES ('legacy', 'c', 'T', '/tmp/t', 'text/plain', 'x', 'ready', 'es', 1, NULL, "
            "'2026-01-01 00:00:00', '2026-01-01 00:00:00')"
        )

    monkeypatch.setattr(db_session, "_engine", engine)
    monkeypatch.setattr(db_session, "_session_factory", None)
    monkeypatch.setattr(db_session, "async_session_factory", None)

    await db_session.create_all_tables()
    await db_session.create_all_tables()

    async with engine.connect() as connection:
        columns = await connection.exec_driver_sql("PRAGMA table_info(documents)")
        info = {str(row[1]): row for row in columns.fetchall()}
        assert "source_role" in info and info["source_role"][3] == 0
        row = await connection.exec_driver_sql("SELECT title, source_role FROM documents WHERE id = 'legacy'")
        assert tuple(row.one()) == ("T", None)

    from atenex_nova.infrastructure.db.repositories.sql_document_repo import SqlDocumentRepository

    async with db_session.get_session_factory()() as session:
        document = await SqlDocumentRepository(session).get_by_id("legacy")
    assert document is not None and document.source_role == ""

    await engine.dispose()
