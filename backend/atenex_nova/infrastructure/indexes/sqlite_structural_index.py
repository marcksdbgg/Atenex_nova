"""SQLite sidecar that stores the structural index ``(collection, norm, article) -> official article text``.

A file of its own (``Settings.structural_index_path``), never the product database: the index is derived data that
can be rebuilt from the documents, so it needs no migration of ``atenex_nova.db`` and works unchanged when the
product runs on PostgreSQL. The schema is created on demand by the first write; reading a file that does not exist
yet returns nothing and creates nothing. Each operation opens its own short-lived connection, so the adapter can be
used from any thread (``asyncio.to_thread``).
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

from atenex_nova.domain.value_objects.structural_index import IndexedArticle, NormSummary

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS structural_norms (
        collection_id TEXT NOT NULL, norm_key TEXT NOT NULL, name TEXT NOT NULL, document_id TEXT,
        n_articles INTEGER NOT NULL, max_article INTEGER NOT NULL, complete INTEGER NOT NULL, coverage REAL NOT NULL,
        tp_articles_json TEXT NOT NULL, suffix_mentions_json TEXT NOT NULL,
        PRIMARY KEY (collection_id, norm_key))""",
    """CREATE TABLE IF NOT EXISTS structural_articles (
        collection_id TEXT NOT NULL, norm_key TEXT NOT NULL, article TEXT NOT NULL, text TEXT NOT NULL,
        char_start INTEGER NOT NULL, char_end INTEGER NOT NULL, versions INTEGER NOT NULL,
        repealed_in_block INTEGER NOT NULL,
        PRIMARY KEY (collection_id, norm_key, article))""",
)


class SqliteStructuralIndex:
    """``StructuralIndexPort`` over one SQLite file."""

    def __init__(self, path: Path | str) -> None:
        self._path = Path(path)

    @contextmanager
    def _read(self) -> Iterator[sqlite3.Connection | None]:
        if not self._path.is_file():
            yield None
            return
        connection = sqlite3.connect(f"{self._path.resolve().as_uri()}?mode=ro", uri=True, timeout=30)
        try:
            yield connection
        finally:
            connection.close()

    @staticmethod
    def _has_schema(connection: sqlite3.Connection) -> bool:
        row = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'structural_norms'").fetchone()
        return row is not None

    def norm_keys(self, collection_id: str) -> tuple[str, ...]:
        with self._read() as connection:
            if connection is None or not self._has_schema(connection):
                return ()
            rows = connection.execute(
                "SELECT norm_key FROM structural_norms WHERE collection_id = ? ORDER BY norm_key",
                (collection_id,)).fetchall()
        return tuple(str(row[0]) for row in rows)

    def summary(self, collection_id: str, norm_key: str) -> NormSummary | None:
        with self._read() as connection:
            if connection is None or not self._has_schema(connection):
                return None
            row = connection.execute(
                "SELECT name, document_id, n_articles, max_article, complete, coverage, tp_articles_json, "
                "suffix_mentions_json FROM structural_norms WHERE collection_id = ? AND norm_key = ?",
                (collection_id, norm_key)).fetchone()
        if row is None:
            return None
        return NormSummary(norm_key=norm_key, name=str(row[0]), document_id=row[1], n_articles=int(row[2]),
                           max_article=int(row[3]), complete=bool(row[4]), coverage=float(row[5]),
                           tp_articles=tuple(json.loads(row[6])), suffix_mentions=frozenset(json.loads(row[7])))

    def article(self, collection_id: str, norm_key: str, article: str) -> IndexedArticle | None:
        with self._read() as connection:
            if connection is None or not self._has_schema(connection):
                return None
            row = connection.execute(
                "SELECT text, char_start, char_end, versions, repealed_in_block FROM structural_articles "
                "WHERE collection_id = ? AND norm_key = ? AND article = ?",
                (collection_id, norm_key, article)).fetchone()
        if row is None:
            return None
        return IndexedArticle(norm_key=norm_key, article=article, text=str(row[0]), char_start=int(row[1]),
                              char_end=int(row[2]), versions=int(row[3]), repealed_in_block=bool(row[4]))

    def replace_norm(self, collection_id: str, summary: NormSummary, articles: Sequence[IndexedArticle]) -> None:
        if any(article.norm_key != summary.norm_key for article in articles):
            raise ValueError("every article must belong to the norm being stored")
        self._path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self._path, timeout=30)
        try:
            with connection:  # one transaction: schema (first write only), then the norm replaced as a whole
                for statement in SCHEMA:
                    connection.execute(statement)
                key = (collection_id, summary.norm_key)
                connection.execute("DELETE FROM structural_articles WHERE collection_id = ? AND norm_key = ?", key)
                connection.execute("DELETE FROM structural_norms WHERE collection_id = ? AND norm_key = ?", key)
                connection.execute(
                    "INSERT INTO structural_norms VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (*key, summary.name, summary.document_id, summary.n_articles, summary.max_article,
                     int(summary.complete), summary.coverage, json.dumps(list(summary.tp_articles)),
                     json.dumps(sorted(summary.suffix_mentions))))
                connection.executemany(
                    "INSERT INTO structural_articles VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    [(*key, a.article, a.text, a.char_start, a.char_end, a.versions, int(a.repealed_in_block))
                     for a in articles])
        finally:
            connection.close()
