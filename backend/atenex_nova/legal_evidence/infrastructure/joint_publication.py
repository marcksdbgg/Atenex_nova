"""Joint SQLite/Qdrant projection of one verified, immutable legal generation.

The file generation remains the content authority. This adapter stages a relational
projection and a vector projection carrying the same generation identity, verifies
both against the authenticated inventory and only then flips one SQLite pointer.

It is a single-commit-point protocol with a readiness check on the vector side, not
a distributed transaction: readers follow the SQLite pointer and additionally require
the vector collection to carry the same generation marker as complete, with the exact
point count and dimension. An interrupted publication leaves staging rows and a
staging-marked collection that no reader accepts; rerunning resumes it.

No method deletes or recreates a collection. Collection names must match
``atenex_legal_*`` and a collection whose marker differs is refused as foreign.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import math
import os
import re
import sqlite3
import struct
import uuid
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from atenex_nova.legal_evidence.domain.generation_store import GenerationReference, GenerationStore
from atenex_nova.legal_evidence.domain.models import LegalPassage, LegalRelation
from atenex_nova.legal_evidence.infrastructure.json_inventory import (
    ARTIFACT,
    PublishedLegalInventory,
)

SCHEMA_VERSION = 1
MARKER = "atenex_legal_generation"
DISTANCE = "Dot"
_COLLECTION = re.compile(r"atenex_legal_[a-z0-9_]{1,200}")
_GENERATION = re.compile(r"[a-f0-9]{64}")
_PUBLISHED_STATES = ("active", "retired")

_DDL = """
CREATE TABLE legal_joint_schema(version INTEGER NOT NULL);
CREATE TABLE legal_generation(
  generation_id TEXT PRIMARY KEY CHECK(length(generation_id) = 64),
  snapshot_id TEXT NOT NULL,
  state TEXT NOT NULL CHECK(state IN ('staging', 'verified', 'active', 'retired')),
  inventory_sha256 TEXT NOT NULL,
  passage_count INTEGER NOT NULL,
  relation_count INTEGER NOT NULL,
  passages_digest TEXT NOT NULL,
  relations_digest TEXT NOT NULL,
  qdrant_collection TEXT NOT NULL UNIQUE,
  vector_size INTEGER NOT NULL,
  embedding_identity TEXT NOT NULL,
  vectors_digest TEXT,
  created_at TEXT NOT NULL,
  verified_at TEXT,
  activated_at TEXT
);
CREATE TABLE legal_passage(
  generation_id TEXT NOT NULL REFERENCES legal_generation(generation_id),
  passage_id TEXT NOT NULL,
  ordinal INTEGER NOT NULL,
  point_id TEXT NOT NULL,
  version_id TEXT NOT NULL,
  instrument_id TEXT NOT NULL,
  source_sha256 TEXT NOT NULL,
  extraction_id TEXT NOT NULL,
  start_offset INTEGER NOT NULL,
  end_offset INTEGER NOT NULL,
  page_start INTEGER,
  page_end INTEGER,
  text TEXT NOT NULL,
  text_sha256 TEXT NOT NULL,
  record_json TEXT NOT NULL,
  record_sha256 TEXT NOT NULL,
  PRIMARY KEY(generation_id, passage_id),
  UNIQUE(generation_id, point_id)
) WITHOUT ROWID;
CREATE TABLE legal_relation(
  generation_id TEXT NOT NULL REFERENCES legal_generation(generation_id),
  relation_id TEXT NOT NULL,
  source_id TEXT NOT NULL,
  target_id TEXT,
  kind TEXT NOT NULL,
  record_json TEXT NOT NULL,
  record_sha256 TEXT NOT NULL,
  PRIMARY KEY(generation_id, relation_id)
) WITHOUT ROWID;
CREATE TABLE legal_vector_journal(
  generation_id TEXT NOT NULL,
  passage_id TEXT NOT NULL,
  point_id TEXT NOT NULL,
  vector_sha256 TEXT NOT NULL,
  batch INTEGER NOT NULL,
  PRIMARY KEY(generation_id, passage_id),
  FOREIGN KEY(generation_id, passage_id) REFERENCES legal_passage(generation_id, passage_id)
) WITHOUT ROWID;
CREATE TABLE legal_active(
  slot INTEGER PRIMARY KEY CHECK(slot = 1),
  generation_id TEXT NOT NULL REFERENCES legal_generation(generation_id),
  snapshot_id TEXT NOT NULL,
  qdrant_collection TEXT NOT NULL,
  activated_at TEXT NOT NULL
);
"""


class JointPublicationError(RuntimeError):
    """The two projections cannot be staged, verified or activated coherently."""


class JointVerificationError(JointPublicationError):
    def __init__(self, findings: Sequence[str]) -> None:
        super().__init__("Joint generation verification failed: " + "; ".join(findings[:8]))
        self.findings = tuple(findings)


class NoActiveJointGeneration(FileNotFoundError):  # noqa: N818 - absence, mapped to 404
    """No jointly published generation is visible to readers."""


@dataclass(frozen=True)
class VectorPoint:
    id: str
    vector: tuple[float, ...]
    payload: Mapping[str, Any]


@dataclass(frozen=True)
class CollectionInfo:
    size: int
    distance: str
    metadata: Mapping[str, Any]


class VectorIndex(Protocol):
    def describe(self, collection: str) -> CollectionInfo | None: ...

    def create(self, collection: str, *, size: int, metadata: Mapping[str, Any]) -> None: ...

    def set_metadata(self, collection: str, metadata: Mapping[str, Any]) -> None: ...

    def upsert(self, collection: str, points: Sequence[VectorPoint]) -> None: ...

    def count(self, collection: str) -> int: ...

    def scroll(self, collection: str) -> Iterator[VectorPoint]: ...


class Embedder(Protocol):
    @property
    def identity(self) -> Mapping[str, str]: ...

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False, default=lambda item: item.isoformat()).encode()


def _digest(lines: Sequence[tuple[str, ...]]) -> str:
    return _sha("".join("\t".join(line) + "\n" for line in sorted(lines)).encode())


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def passage_record(passage: LegalPassage) -> bytes:
    """Same generation-free record form as the inventory artifact."""
    record = asdict(passage)
    del record["snapshot_id"]
    del record["generation_id"]
    return _canonical(record)


def point_id(generation_id: str, passage_id: str) -> str:
    return str(uuid.UUID(_sha(f"{generation_id}\0{passage_id}".encode())[:32]))


def pack_vector(values: Sequence[float], size: int) -> bytes:
    """L2-normalize and encode as little-endian float32, the stored representation."""
    if len(values) != size:
        raise JointPublicationError(f"Embedding dimension {len(values)} differs from {size}")
    if not all(isinstance(v, float) and math.isfinite(v) for v in values):
        raise JointPublicationError("Embedding contains a non-finite or non-float value")
    norm = math.sqrt(math.fsum(v * v for v in values))
    if norm <= 0.0:
        raise JointPublicationError("Embedding has zero norm")
    return struct.pack(f"<{size}f", *(v / norm for v in values))


def _unpack(data: bytes) -> tuple[float, ...]:
    return struct.unpack(f"<{len(data) // 4}f", data)


def collection_name(prefix: str, generation_id: str) -> str:
    name = prefix + generation_id[:16]
    if not _GENERATION.fullmatch(generation_id) or not _COLLECTION.fullmatch(name):
        raise ValueError("Invalid legal generation identity or collection prefix")
    return name


class QdrantRestIndex:
    """Minimal REST adapter. It can create, upsert and read; it cannot delete."""

    def __init__(self, url: str, *, required_prefix: str, timeout: float = 30.0) -> None:
        if not _COLLECTION.fullmatch(required_prefix + "x"):
            raise ValueError("Collection prefix must start with atenex_legal_")
        self._url = url.rstrip("/")
        self._prefix = required_prefix
        self._timeout = timeout

    def _call(self, method: str, collection: str, suffix: str = "",
              body: object | None = None) -> Any:
        if not _COLLECTION.fullmatch(collection) or not collection.startswith(self._prefix):
            raise ValueError("Collection outside the permitted legal namespace")
        request = Request(
            f"{self._url}/collections/{quote(collection, safe='')}{suffix}", method=method,
            data=None if body is None else json.dumps(body, allow_nan=False).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urlopen(request, timeout=self._timeout) as response:
            return json.loads(response.read())["result"]

    def describe(self, collection: str) -> CollectionInfo | None:
        try:
            result = self._call("GET", collection)
        except HTTPError as exc:
            if exc.code == 404:
                return None
            raise
        vectors = result["config"]["params"]["vectors"]
        if not isinstance(vectors, dict) or "size" not in vectors:
            raise JointPublicationError("Collection does not have one unnamed dense vector")
        return CollectionInfo(int(vectors["size"]), str(vectors["distance"]),
                              dict(result["config"].get("metadata") or {}))

    def create(self, collection: str, *, size: int, metadata: Mapping[str, Any]) -> None:
        # Qdrant rejects PUT for an existing name, so this can never replace a collection.
        self._call("PUT", collection, body={
            "vectors": {"size": size, "distance": DISTANCE}, "metadata": dict(metadata)})

    def set_metadata(self, collection: str, metadata: Mapping[str, Any]) -> None:
        self._call("PATCH", collection, body={"metadata": dict(metadata)})

    def upsert(self, collection: str, points: Sequence[VectorPoint]) -> None:
        result = self._call("PUT", collection, "/points?wait=true", {"points": [
            {"id": p.id, "vector": list(p.vector), "payload": dict(p.payload)} for p in points]})
        if result.get("status") != "completed":
            raise JointPublicationError("Vector upsert was not confirmed as completed")

    def count(self, collection: str) -> int:
        return int(self._call("POST", collection, "/points/count", {"exact": True})["count"])

    def scroll(self, collection: str) -> Iterator[VectorPoint]:
        offset: Any = None
        while True:
            body: dict[str, Any] = {"limit": 128, "with_payload": True, "with_vector": True}
            if offset is not None:
                body["offset"] = offset
            result = self._call("POST", collection, "/points/scroll", body)
            for point in result["points"]:
                yield VectorPoint(str(point["id"]), tuple(point["vector"]), point["payload"] or {})
            offset = result.get("next_page_offset")
            if offset is None:
                return


class OllamaLegalEmbedder:
    """Local Ollama embeddings with explicit failure on truncation or unavailability."""

    def __init__(self, url: str, model: str, *, timeout: float = 120.0) -> None:
        self._url = url.rstrip("/")
        self._model = model
        self._timeout = timeout
        self._identity: dict[str, str] | None = None

    def _post(self, path: str, body: object | None) -> Any:
        request = Request(self._url + path, method="GET" if body is None else "POST",
                          data=None if body is None else json.dumps(body).encode(),
                          headers={"Content-Type": "application/json"})
        try:
            with urlopen(request, timeout=self._timeout) as response:
                return json.loads(response.read())
        except (OSError, URLError) as exc:
            raise JointPublicationError(f"Ollama embeddings unavailable: {exc}") from exc

    @property
    def identity(self) -> Mapping[str, str]:
        if self._identity is None:
            models = self._post("/api/tags", None).get("models", [])
            digest = next((m.get("digest") for m in models if m.get("name") == self._model), None)
            if not isinstance(digest, str) or not digest:
                raise JointPublicationError("Embedding model is not served by Ollama")
            self._identity = {"provider": "ollama", "model": self._model, "model_digest": digest}
        return self._identity

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        body = self._post("/api/embed", {"model": self._model, "input": list(texts),
                                         "truncate": False, "keep_alive": "2m"})
        vectors = body.get("embeddings")
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise JointPublicationError("Ollama returned an invalid embeddings response")
        return [[float(value) for value in vector] for vector in vectors]


@dataclass(frozen=True)
class _Plan:
    reference: GenerationReference
    collection: str
    passages: tuple[LegalPassage, ...]
    records: Mapping[str, bytes]
    relations: Mapping[str, bytes]
    relation_models: tuple[LegalRelation, ...]
    passages_digest: str
    relations_digest: str
    embedding_identity: str

    @property
    def generation_id(self) -> str:
        return self.reference.id


@dataclass(frozen=True)
class JointGeneration:
    """One generation whose SQL and vector projections were verified together."""

    generation_id: str
    snapshot_id: str
    state: str
    collection: str
    inventory_sha256: str
    passage_count: int
    relation_count: int
    vector_size: int
    passages_digest: str
    relations_digest: str
    vectors_digest: str


def _connect(database: Path, *, write: bool) -> sqlite3.Connection:
    if write:
        connection = sqlite3.connect(database, isolation_level=None)
    else:
        connection = sqlite3.connect(f"file:{quote(str(database))}?mode=ro", uri=True,
                                     isolation_level=None)
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def _marker(info: CollectionInfo | None) -> Mapping[str, Any]:
    marker = info.metadata.get(MARKER) if info is not None else None
    return marker if isinstance(marker, dict) else {}


class JointPublisher:
    """Single writer: stage SQL, project vectors resumably, verify both, then activate."""

    def __init__(
        self, database: Path, index: VectorIndex, embedder: Embedder, *,
        collection_prefix: str, vector_size: int, batch_size: int = 8,
        document_prefix: str = "title: none | text: ",
        checkpoint: Callable[[str, int], None] | None = None,
    ) -> None:
        if vector_size < 1 or batch_size < 1:
            raise ValueError("Vector size and batch size must be positive")
        self._database = Path(os.path.abspath(database))
        self._index = index
        self._embedder = embedder
        self._prefix = collection_prefix
        self._size = vector_size
        self._batch = batch_size
        self._document_prefix = document_prefix
        self._checkpoint = checkpoint or (lambda stage, ordinal: None)

    @contextmanager
    def _writer(self) -> Iterator[sqlite3.Connection]:
        lock = os.open(str(self._database) + ".writer.lock",
                       os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with closing(_connect(self._database, write=True)) as connection:
                connection.execute("PRAGMA synchronous = FULL")
                tables = {row[0] for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'")}
                if not tables:
                    connection.executescript(
                        "BEGIN IMMEDIATE;" + _DDL
                        + f"INSERT INTO legal_joint_schema VALUES ({SCHEMA_VERSION}); COMMIT;")
                elif "legal_joint_schema" not in tables or connection.execute(
                        "SELECT version FROM legal_joint_schema").fetchall() != [(SCHEMA_VERSION,)]:
                    raise JointPublicationError("Refusing a foreign or incompatible database")
                yield connection
        finally:
            os.close(lock)

    def _plan(self, inventory: PublishedLegalInventory) -> _Plan:
        reference = inventory.reference
        passages = tuple(sorted(inventory.passages, key=lambda p: p.id))
        if not passages or any(p.generation_id != reference.id
                               or p.snapshot_id != reference.snapshot_id for p in passages):
            raise JointPublicationError("Inventory is empty or not bound to its generation")
        records = {p.id: passage_record(p) for p in passages}
        relations = {r.id: _canonical(asdict(r)) for r in inventory.relations}
        identity = _canonical({
            **self._embedder.identity, "document_prefix": self._document_prefix,
            "vector_size": self._size, "normalization": "l2", "encoding": "float32-le",
            "distance": DISTANCE,
        }).decode()
        return _Plan(
            reference, collection_name(self._prefix, reference.id), passages, records, relations,
            tuple(sorted(inventory.relations, key=lambda r: r.id)),
            _digest([(key, _sha(value)) for key, value in records.items()]),
            _digest([(key, _sha(value)) for key, value in relations.items()]), identity,
        )

    def _stage_sql(self, connection: sqlite3.Connection, plan: _Plan) -> None:
        expected = (
            plan.reference.snapshot_id, dict(plan.reference.artifact_hashes)[ARTIFACT],
            len(plan.passages), len(plan.relations), plan.passages_digest, plan.relations_digest,
            plan.collection, self._size, plan.embedding_identity,
        )
        row = connection.execute(
            "SELECT snapshot_id, inventory_sha256, passage_count, relation_count, passages_digest,"
            " relations_digest, qdrant_collection, vector_size, embedding_identity"
            " FROM legal_generation WHERE generation_id = ?", (plan.generation_id,)).fetchone()
        if row is not None:
            if tuple(row) != expected:
                raise JointPublicationError(
                    "Staged generation differs from this inventory or embedding contract")
            return
        connection.execute("BEGIN IMMEDIATE")
        try:
            connection.execute(
                "INSERT INTO legal_generation(generation_id, snapshot_id, inventory_sha256,"
                " passage_count, relation_count, passages_digest, relations_digest,"
                " qdrant_collection, vector_size, embedding_identity, state, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'staging', ?)",
                (plan.generation_id, *expected, _now()))
            connection.executemany(
                "INSERT INTO legal_passage VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [(plan.generation_id, p.id, ordinal, point_id(plan.generation_id, p.id),
                  p.version.id, p.version.instrument_id, p.version.source_sha256, p.extraction_id,
                  p.start, p.end, p.page_start, p.page_end, p.text, _sha(p.text.encode()),
                  plan.records[p.id].decode(), _sha(plan.records[p.id]))
                 for ordinal, p in enumerate(plan.passages)])
            connection.executemany(
                "INSERT INTO legal_relation VALUES (?, ?, ?, ?, ?, ?, ?)",
                [(plan.generation_id, r.id, r.source_id, r.target_id, r.kind,
                  plan.relations[r.id].decode(), _sha(plan.relations[r.id]))
                 for r in plan.relation_models])
            connection.execute("COMMIT")
        except BaseException:
            connection.execute("ROLLBACK")
            raise

    def _marker_body(self, plan: _Plan, state: str, **extra: object) -> dict[str, Any]:
        return {MARKER: {
            "generation_id": plan.generation_id, "snapshot_id": plan.reference.snapshot_id,
            "state": state, "complete": state != "staging", "expected_points": len(plan.passages),
            "embedding_identity_sha256": _sha(plan.embedding_identity.encode()), **extra}}

    def _ensure_collection(self, plan: _Plan) -> None:
        info = self._index.describe(plan.collection)
        if info is None:
            self._index.create(plan.collection, size=self._size,
                               metadata=self._marker_body(plan, "staging"))
            info = self._index.describe(plan.collection)
        marker = _marker(info)
        if (info is None or marker.get("generation_id") != plan.generation_id
                or marker.get("snapshot_id") != plan.reference.snapshot_id
                or marker.get("embedding_identity_sha256")
                != _sha(plan.embedding_identity.encode())):
            raise JointPublicationError("Collection exists without this generation marker")
        if info.size != self._size or info.distance != DISTANCE:
            raise JointPublicationError("Collection vector size or distance differs")

    def _project_vectors(self, connection: sqlite3.Connection, plan: _Plan) -> None:
        done = {row[0] for row in connection.execute(
            "SELECT passage_id FROM legal_vector_journal WHERE generation_id = ?",
            (plan.generation_id,))}
        # Fixed slices of the ordered inventory: a resumed run embeds the same batches.
        for ordinal, begin in enumerate(range(0, len(plan.passages), self._batch)):
            batch = plan.passages[begin:begin + self._batch]
            if all(p.id in done for p in batch):
                continue
            vectors = [pack_vector(v, self._size) for v in self._embedder.embed(
                [self._document_prefix + p.text for p in batch])]
            if len(vectors) != len(batch):
                raise JointPublicationError("Embedder returned a different number of vectors")
            self._index.upsert(plan.collection, [VectorPoint(
                point_id(plan.generation_id, p.id), _unpack(data), {
                    "kind": "legal_passage", "generation_id": plan.generation_id,
                    "snapshot_id": plan.reference.snapshot_id, "passage_id": p.id,
                    "record_sha256": _sha(plan.records[p.id]),
                    "text_sha256": _sha(p.text.encode()),
                    "source_sha256": p.version.source_sha256,
                }) for p, data in zip(batch, vectors, strict=True)])
            self._checkpoint("batch_upserted", ordinal)
            connection.execute("BEGIN IMMEDIATE")
            connection.executemany(
                "INSERT OR REPLACE INTO legal_vector_journal VALUES (?, ?, ?, ?, ?)",
                [(plan.generation_id, p.id, point_id(plan.generation_id, p.id), _sha(data), ordinal)
                 for p, data in zip(batch, vectors, strict=True)])
            connection.execute("COMMIT")
            self._checkpoint("batch_journalled", ordinal)

    def _verify(self, connection: sqlite3.Connection, plan: _Plan) -> str:
        """Compare both projections with the inventory; return the vector digest."""
        findings: list[str] = []
        gid = plan.generation_id
        rows = connection.execute(
            "SELECT passage_id, point_id, text, text_sha256, record_json, record_sha256"
            " FROM legal_passage WHERE generation_id = ?", (gid,)).fetchall()
        if len(rows) != len(plan.passages) or {r[0] for r in rows} != set(plan.records):
            findings.append("SQL passage identities differ from the inventory")
        for pid, point, text, text_sha, record, record_sha in rows:
            expected = plan.records.get(pid, b"")
            if (record.encode() != expected or record_sha != _sha(expected)
                    or _sha(text.encode()) != text_sha or point != point_id(gid, pid)
                    or json.loads(expected or b"{}").get("text") != text):
                findings.append("SQL passage differs: " + pid)
        relations = dict(connection.execute(
            "SELECT relation_id, record_json FROM legal_relation WHERE generation_id = ?", (gid,)))
        if {k: v.encode() for k, v in relations.items()} != dict(plan.relations):
            findings.append("SQL relations differ from the inventory")
        journal = {row[0]: (row[1], row[2]) for row in connection.execute(
            "SELECT passage_id, point_id, vector_sha256 FROM legal_vector_journal"
            " WHERE generation_id = ?", (gid,))}
        if set(journal) != set(plan.records):
            findings.append(f"Vector journal covers {len(journal)} of {len(plan.records)} passages")
        info = self._index.describe(plan.collection)
        if info is None or _marker(info).get("generation_id") != gid:
            findings.append("Vector collection or its generation marker is absent")
        elif info.size != self._size or info.distance != DISTANCE:
            findings.append("Vector collection size or distance differs")
        else:
            count = self._index.count(plan.collection)
            if count != len(plan.passages):
                findings.append(f"Vector count {count} differs from {len(plan.passages)}")
            by_point = {point_id(gid, p.id): p for p in plan.passages}
            seen: set[str] = set()
            for point in self._index.scroll(plan.collection):
                passage = by_point.get(point.id)
                if passage is None or point.id in seen:
                    findings.append("Unexpected or duplicate vector point: " + point.id)
                    continue
                seen.add(point.id)
                payload = point.payload
                if (payload.get("kind") != "legal_passage" or payload.get("generation_id") != gid
                        or payload.get("snapshot_id") != plan.reference.snapshot_id
                        or payload.get("passage_id") != passage.id
                        or payload.get("record_sha256") != _sha(plan.records[passage.id])
                        or payload.get("text_sha256") != _sha(passage.text.encode())):
                    findings.append("Vector payload differs: " + passage.id)
                if (len(point.vector) != self._size
                        or _sha(struct.pack(f"<{len(point.vector)}f", *point.vector))
                        != journal.get(passage.id, ("", ""))[1]):
                    findings.append("Stored vector differs from its journal hash: " + passage.id)
            if seen != set(by_point):
                findings.append(f"Vector points cover {len(seen)} of {len(by_point)} passages")
        if findings:
            raise JointVerificationError(findings)
        return _digest([(pid, point, digest) for pid, (point, digest) in journal.items()])

    def _mark_verified(self, connection: sqlite3.Connection, plan: _Plan, digest: str) -> None:
        self._index.set_metadata(plan.collection, self._marker_body(
            plan, "verified", passages_digest=plan.passages_digest, vectors_digest=digest))
        connection.execute(
            "UPDATE legal_generation SET vectors_digest = ?, verified_at = COALESCE(verified_at, ?),"
            " state = CASE state WHEN 'staging' THEN 'verified' ELSE state END"
            " WHERE generation_id = ?", (digest, _now(), plan.generation_id))

    def _activate(self, connection: sqlite3.Connection, plan: _Plan) -> None:
        now = _now()
        connection.execute("BEGIN IMMEDIATE")
        try:
            state = connection.execute("SELECT state FROM legal_generation WHERE generation_id = ?",
                                       (plan.generation_id,)).fetchone()
            if state is None or state[0] == "staging":
                raise JointPublicationError("Only a verified generation can be activated")
            connection.execute("UPDATE legal_generation SET state = 'retired'"
                               " WHERE state = 'active' AND generation_id != ?",
                               (plan.generation_id,))
            connection.execute("UPDATE legal_generation SET state = 'active', activated_at = ?"
                               " WHERE generation_id = ?", (now, plan.generation_id))
            connection.execute("INSERT OR REPLACE INTO legal_active VALUES (1, ?, ?, ?, ?)",
                               (plan.generation_id, plan.reference.snapshot_id, plan.collection,
                                now))
            connection.execute("COMMIT")
        except BaseException:
            connection.execute("ROLLBACK")
            raise

    def publish(self, inventory: PublishedLegalInventory, *, activate: bool = True) -> str:
        """Stage or resume both projections; activate only after both verify.

        Returns the vector digest. Any failure before the final SQLite transaction
        leaves the previous pointer untouched; rerunning resumes from the journal.
        """
        plan = self._plan(inventory)
        with self._writer() as connection:
            self._stage_sql(connection, plan)
            self._checkpoint("sql_staged", 0)
            self._ensure_collection(plan)
            self._checkpoint("collection_ready", 0)
            self._project_vectors(connection, plan)
            digest = self._verify(connection, plan)
            self._mark_verified(connection, plan, digest)
            self._checkpoint("verified", 0)
            if activate:
                self._activate(connection, plan)
                self._checkpoint("sql_activated", 0)
        return digest

    def activate(self, inventory: PublishedLegalInventory) -> str:
        """Re-verify an already projected generation and move the pointer (also rollback)."""
        plan = self._plan(inventory)
        with self._writer() as connection:
            digest = self._verify(connection, plan)
            self._mark_verified(connection, plan, digest)
            self._activate(connection, plan)
        return digest


_COLUMNS = ("generation_id, snapshot_id, state, qdrant_collection, inventory_sha256,"
            " passage_count, relation_count, vector_size, passages_digest, relations_digest,"
            " vectors_digest")


class JointGenerationReader:
    """Read-only view: only generations activated in SQL with a complete vector marker."""

    def __init__(self, database: Path, index: VectorIndex) -> None:
        self._database = Path(os.path.abspath(database))
        self._index = index

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        if not self._database.is_file():
            raise NoActiveJointGeneration("Joint publication database is absent")
        with closing(_connect(self._database, write=False)) as connection:
            yield connection

    def _ready(self, row: tuple[Any, ...] | None) -> JointGeneration:
        if row is None or row[10] is None:
            raise NoActiveJointGeneration("No jointly published legal generation")
        generation = JointGeneration(*row)
        info = self._index.describe(generation.collection)
        marker = _marker(info)
        if (info is None or marker.get("generation_id") != generation.generation_id
                or marker.get("snapshot_id") != generation.snapshot_id
                or marker.get("complete") is not True
                or marker.get("state") not in ("verified", "active")
                or marker.get("vectors_digest") != generation.vectors_digest
                or info.size != generation.vector_size
                or self._index.count(generation.collection) != generation.passage_count):
            raise JointPublicationError("SQL pointer and vector collection are not one generation")
        return generation

    def active(self) -> JointGeneration:
        with self._connection() as connection:
            row = connection.execute(
                f"SELECT {_COLUMNS} FROM legal_generation WHERE state = 'active' AND generation_id"
                " = (SELECT generation_id FROM legal_active WHERE slot = 1)").fetchone()
        return self._ready(row)

    def published(self, generation_id: str) -> JointGeneration:
        """A generation that is or was active; staging and verified-only ones are invisible."""
        with self._connection() as connection:
            row = connection.execute(
                f"SELECT {_COLUMNS} FROM legal_generation WHERE generation_id = ?"
                " AND state IN (?, ?)", (generation_id, *_PUBLISHED_STATES)).fetchone()
        return self._ready(row)

    def passage_records(self, generation_id: str) -> dict[str, bytes]:
        generation = self.published(generation_id)
        with self._connection() as connection:
            return {pid: record.encode() for pid, record in connection.execute(
                "SELECT passage_id, record_json FROM legal_passage WHERE generation_id = ?",
                (generation.generation_id,))}


class JointActiveGenerationStore:
    """Read-only GenerationStore for the HTTP router, gated by joint publication.

    Bytes still come from the authenticated file generation. ``active`` follows the
    joint SQLite pointer, and historical reads require a jointly published generation.
    """

    def __init__(self, files: GenerationStore, reader: JointGenerationReader) -> None:
        self._files = files
        self._reader = reader

    def _bound(self, joint: JointGeneration) -> GenerationReference:
        reference = self._files.resolve(joint.generation_id)
        if (reference.snapshot_id != joint.snapshot_id
                or dict(reference.artifact_hashes).get(ARTIFACT) != joint.inventory_sha256):
            raise ValueError("Joint projection differs from the file generation")
        return reference

    def _joint(self, generation_id: str | None) -> JointGeneration:
        try:
            if generation_id is None:
                return self._reader.active()
            return self._reader.published(generation_id)
        except JointPublicationError as exc:
            # The router reports integrity failures as a generic 409, never a 500.
            raise ValueError("Joint legal generation could not be verified") from exc

    def active(self, *, expected_snapshot_id: str | None = None) -> GenerationReference:
        reference = self._bound(self._joint(None))
        if expected_snapshot_id is not None and reference.snapshot_id != expected_snapshot_id:
            raise ValueError("Unexpected active snapshot")
        return reference

    def resolve(self, generation_id: str) -> GenerationReference:
        if not _GENERATION.fullmatch(generation_id):
            raise ValueError("Invalid generation identity")
        return self._bound(self._joint(generation_id))

    def read(self, generation_id: str, name: str) -> bytes:
        return self._files.read(self.resolve(generation_id).id, name)

    def publish(self, snapshot_id: str, artifacts: Mapping[str, bytes]) -> GenerationReference:
        raise PermissionError("The live legal source store is read-only")

    def activate(self, generation_id: str) -> GenerationReference:
        raise PermissionError("The live legal source store is read-only")
