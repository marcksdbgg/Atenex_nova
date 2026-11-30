"""Joint SQL/vector publication: readers never observe a half-published generation."""

from __future__ import annotations

import hashlib
import sqlite3
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import replace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from atenex_nova.legal_evidence.domain.models import InstrumentVersion, LegalPassage, LegalRelation
from atenex_nova.legal_evidence.infrastructure.file_generation_store import FileGenerationStore
from atenex_nova.legal_evidence.infrastructure.joint_publication import (
    MARKER,
    CollectionInfo,
    JointActiveGenerationStore,
    JointGenerationReader,
    JointPublicationError,
    JointPublisher,
    JointVerificationError,
    NoActiveJointGeneration,
    QdrantRestIndex,
    VectorPoint,
    collection_name,
    pack_vector,
)
from atenex_nova.legal_evidence.infrastructure.json_inventory import (
    PublishedLegalInventory,
    publish_inventory,
)
from atenex_nova.presentation.api.routers import legal_sources

PREFIX = "atenex_legal_test_"
SIZE = 4


class FakeIndex:
    """In-memory stand-in with the same create/upsert/read surface; no delete exists."""

    def __init__(self) -> None:
        self.collections: dict[str, dict[str, Any]] = {}

    def describe(self, collection: str) -> CollectionInfo | None:
        item = self.collections.get(collection)
        return None if item is None else CollectionInfo(item["size"], "Dot", dict(item["metadata"]))

    def create(self, collection: str, *, size: int, metadata: Mapping[str, Any]) -> None:
        if collection in self.collections:
            raise RuntimeError("already exists")
        self.collections[collection] = {"size": size, "metadata": dict(metadata), "points": {}}

    def set_metadata(self, collection: str, metadata: Mapping[str, Any]) -> None:
        self.collections[collection]["metadata"].update(metadata)

    def upsert(self, collection: str, points: Sequence[VectorPoint]) -> None:
        for point in points:
            self.collections[collection]["points"][point.id] = point

    def count(self, collection: str) -> int:
        return len(self.collections[collection]["points"])

    def scroll(self, collection: str) -> Iterator[VectorPoint]:
        yield from list(self.collections[collection]["points"].values())


class FakeEmbedder:
    identity: Mapping[str, str] = {"provider": "fake", "model": "hash", "model_digest": "0"}

    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        self.calls.append(tuple(texts))
        return [[float(b) + 1.0 for b in hashlib.sha256(t.encode()).digest()[:SIZE]] for t in texts]


class CrashError(RuntimeError):
    pass


def _inventory(tmp_path: Any, texts: Sequence[str], name: str = "files") -> tuple[
        FileGenerationStore, PublishedLegalInventory]:
    store = FileGenerationStore(tmp_path / name)
    version = InstrumentVersion("v1", "synthetic-law", "a" * 64)
    passages = [LegalPassage(f"p{i:02d}", "snap", "staging", version, "b" * 64, 10 * i,
                             10 * i + len(text), text, page_start=1, page_end=1)
                for i, text in enumerate(texts)]
    relations = [LegalRelation("r1", "p00", "p01", "refers_to", "p00", texts[0], reviewed=True)]
    return store, publish_inventory(store, snapshot_id="snap", passages=passages,
                                    relations=relations)


def _publisher(tmp_path: Any, index: FakeIndex, **options: Any) -> JointPublisher:
    return JointPublisher(tmp_path / "joint.sqlite3", index, FakeEmbedder(),
                          collection_prefix=PREFIX, vector_size=SIZE, batch_size=2, **options)


def _crash_at(stage: str, ordinal: int) -> Any:
    def checkpoint(current: str, number: int) -> None:
        if (current, number) == (stage, ordinal):
            raise CrashError(stage)
    return checkpoint


def _state(tmp_path: Any) -> dict[str, Any]:
    with sqlite3.connect(tmp_path / "joint.sqlite3") as connection:
        return {
            "generations": dict(connection.execute(
                "SELECT generation_id, state FROM legal_generation")),
            "journal": connection.execute("SELECT COUNT(*) FROM legal_vector_journal").fetchone()[0],
            "active": connection.execute("SELECT generation_id FROM legal_active").fetchall(),
        }


def test_publish_marks_both_stores_with_one_generation_and_is_idempotent(tmp_path):
    _, inventory = _inventory(tmp_path, ["uno", "dos", "tres", "cuatro", "cinco"])
    index = FakeIndex()
    digest = _publisher(tmp_path, index).publish(inventory)
    reader = JointGenerationReader(tmp_path / "joint.sqlite3", index)
    active = reader.active()
    collection = collection_name(PREFIX, inventory.reference.id)
    assert (active.generation_id, active.collection) == (inventory.reference.id, collection)
    assert (active.passage_count, active.relation_count, active.vectors_digest) == (5, 1, digest)
    marker = index.collections[collection]["metadata"][MARKER]
    assert marker["generation_id"] == inventory.reference.id and marker["complete"] is True
    assert index.count(collection) == 5
    assert set(reader.passage_records(inventory.reference.id)) == {p.id for p in inventory.passages}
    again = _publisher(tmp_path, index)
    assert again.publish(inventory) == digest
    assert again._embedder.calls == []  # type: ignore[attr-defined]


@pytest.mark.parametrize(("stage", "ordinal"), [
    ("sql_staged", 0), ("collection_ready", 0), ("batch_upserted", 1),
    ("batch_journalled", 1), ("verified", 0),
])
def test_crash_before_activation_shows_no_generation_then_resumes_identically(
        tmp_path, stage, ordinal):
    _, inventory = _inventory(tmp_path, ["uno", "dos", "tres", "cuatro", "cinco"])
    (tmp_path / "reference").mkdir()
    reference_index = FakeIndex()
    expected = _publisher(tmp_path / "reference", reference_index).publish(inventory)
    index = FakeIndex()
    with pytest.raises(CrashError):
        _publisher(tmp_path, index, checkpoint=_crash_at(stage, ordinal)).publish(inventory)
    reader = JointGenerationReader(tmp_path / "joint.sqlite3", index)
    with pytest.raises(NoActiveJointGeneration):
        reader.active()
    with pytest.raises(NoActiveJointGeneration):
        reader.published(inventory.reference.id)
    assert _state(tmp_path)["active"] == []
    assert _publisher(tmp_path, index).publish(inventory) == expected
    assert reader.active().vectors_digest == expected
    name = collection_name(PREFIX, inventory.reference.id)
    assert ({k: (v.vector, v.payload) for k, v in index.collections[name]["points"].items()}
            == {k: (v.vector, v.payload)
                for k, v in reference_index.collections[name]["points"].items()})


def test_previous_generation_stays_visible_during_crash_and_rollback_is_verified(tmp_path):
    _, first = _inventory(tmp_path, ["uno", "dos", "tres"])
    _, second = _inventory(tmp_path, ["uno", "dos", "tres", "cuatro"])
    index = FakeIndex()
    _publisher(tmp_path, index).publish(first)
    reader = JointGenerationReader(tmp_path / "joint.sqlite3", index)
    with pytest.raises(CrashError):
        _publisher(tmp_path, index, checkpoint=_crash_at("batch_upserted", 0)).publish(second)
    assert reader.active().generation_id == first.reference.id
    partial = index.collections[collection_name(PREFIX, second.reference.id)]
    assert len(partial["points"]) == 2 and partial["metadata"][MARKER]["complete"] is False
    with pytest.raises(NoActiveJointGeneration):
        reader.published(second.reference.id)
    _publisher(tmp_path, index).publish(second)
    assert reader.active().generation_id == second.reference.id
    assert reader.published(first.reference.id).state == "retired"
    assert _state(tmp_path)["generations"] == {
        first.reference.id: "retired", second.reference.id: "active"}
    _publisher(tmp_path, index).activate(first)
    assert reader.active().generation_id == first.reference.id


def test_activation_is_refused_when_either_store_differs(tmp_path):
    _, inventory = _inventory(tmp_path, ["uno", "dos", "tres"])
    index = FakeIndex()
    publisher = _publisher(tmp_path, index)
    publisher.publish(inventory, activate=False)
    reader = JointGenerationReader(tmp_path / "joint.sqlite3", index)
    with pytest.raises(NoActiveJointGeneration):
        reader.active()
    points = index.collections[collection_name(PREFIX, inventory.reference.id)]["points"]
    key, lost = points.popitem()
    with pytest.raises(JointVerificationError, match="Vector count 2 differs from 3"):
        publisher.activate(inventory)
    points[key] = replace(lost, vector=tuple(reversed(lost.vector)))
    with pytest.raises(JointVerificationError, match="journal hash"):
        publisher.activate(inventory)
    points[key] = replace(lost, payload={**lost.payload, "generation_id": "f" * 64})
    with pytest.raises(JointVerificationError, match="payload differs"):
        publisher.activate(inventory)
    points[key] = lost
    with sqlite3.connect(tmp_path / "joint.sqlite3") as connection:
        connection.execute("UPDATE legal_passage SET text = 'otro' WHERE passage_id = 'p00'")
    with pytest.raises(JointVerificationError, match="SQL passage differs: p00"):
        publisher.activate(inventory)
    assert _state(tmp_path)["active"] == []


def test_reader_rejects_pointer_whose_vector_side_is_not_the_same_generation(tmp_path):
    _, inventory = _inventory(tmp_path, ["uno", "dos", "tres"])
    index = FakeIndex()
    _publisher(tmp_path, index).publish(inventory)
    reader = JointGenerationReader(tmp_path / "joint.sqlite3", index)
    item = index.collections[collection_name(PREFIX, inventory.reference.id)]
    key, lost = item["points"].popitem()
    with pytest.raises(JointPublicationError, match="not one generation"):
        reader.active()
    item["points"][key] = lost
    item["metadata"][MARKER] = {**item["metadata"][MARKER], "complete": False}
    with pytest.raises(JointPublicationError, match="not one generation"):
        reader.active()


def test_foreign_collection_database_and_embedding_contract_are_refused(tmp_path):
    _, inventory = _inventory(tmp_path, ["uno", "dos"])
    index = FakeIndex()
    name = collection_name(PREFIX, inventory.reference.id)
    index.create(name, size=SIZE, metadata={})
    with pytest.raises(JointPublicationError, match="without this generation marker"):
        _publisher(tmp_path, index).publish(inventory)
    assert index.collections[name]["points"] == {}
    foreign = tmp_path / "foreign.sqlite3"
    with sqlite3.connect(foreign) as connection:
        connection.execute("CREATE TABLE documents(id TEXT)")
    with pytest.raises(JointPublicationError, match="foreign"):
        JointPublisher(foreign, FakeIndex(), FakeEmbedder(), collection_prefix=PREFIX,
                       vector_size=SIZE).publish(inventory)
    other = tmp_path / "other"
    other.mkdir()
    fresh = FakeIndex()
    _publisher(other, fresh).publish(inventory, activate=False)
    with pytest.raises(JointPublicationError, match="embedding contract"):
        _publisher(other, fresh, document_prefix="otro: ").publish(inventory)


def test_vector_encoding_and_namespace_guards():
    data = pack_vector([3.0, 4.0, 0.0, 0.0], SIZE)
    assert len(data) == 16 and pack_vector([6.0, 8.0, 0.0, 0.0], SIZE) == data
    for bad in ([1.0, 2.0], [0.0] * SIZE, [float("nan"), 1.0, 1.0, 1.0]):
        with pytest.raises(JointPublicationError):
            pack_vector(bad, SIZE)
    with pytest.raises(ValueError, match="atenex_legal_"):
        QdrantRestIndex("http://127.0.0.1:1", required_prefix="atenex_repo_")
    rest = QdrantRestIndex("http://127.0.0.1:1", required_prefix="atenex_legal_aj04_")
    for name in ("atenex_repo_05ca58eb3b73935a_g1", "atenex_legal_other_x", "atenex_legal_aj04_/x"):
        with pytest.raises(ValueError, match="namespace"):
            rest.count(name)
    assert not hasattr(rest, "delete")
    with pytest.raises(ValueError):
        collection_name("atenex_repo_", "a" * 64)


def test_http_router_serves_only_the_jointly_active_generation(tmp_path):
    files, first = _inventory(tmp_path, ["uno", "dos", "tres"])
    _, second = _inventory(tmp_path, ["uno", "dos", "tres", "cuatro"])
    assert files.active().id == second.reference.id  # the file pointer already advanced
    index = FakeIndex()
    reader = JointGenerationReader(tmp_path / "joint.sqlite3", index)
    app = FastAPI()
    app.include_router(legal_sources.create_router(JointActiveGenerationStore(files, reader)))
    client = TestClient(app)
    assert client.get("/legal-sources/active").status_code == 404
    _publisher(tmp_path, index).publish(first)
    with pytest.raises(CrashError):
        _publisher(tmp_path, index, checkpoint=_crash_at("batch_journalled", 0)).publish(second)
    body = client.get("/legal-sources/active").json()
    assert (body["generation_id"], body["passage_count"]) == (first.reference.id, 3)
    staged = f"/legal-sources/generations/{second.reference.id}/passages/p00"
    assert client.get(staged).status_code == 404
    _publisher(tmp_path, index).publish(second)
    assert client.get("/legal-sources/active").json()["generation_id"] == second.reference.id
    assert client.get(staged).json()["passage"]["text"] == "uno"
    old = client.get(f"/legal-sources/generations/{first.reference.id}/passages/p02")
    assert old.status_code == 200 and old.json()["passage"]["generation_id"] == first.reference.id
    index.collections[collection_name(PREFIX, second.reference.id)]["points"].popitem()
    assert client.get("/legal-sources/active").status_code == 409
    store = JointActiveGenerationStore(files, reader)
    with pytest.raises(PermissionError):
        store.activate(first.reference.id)
