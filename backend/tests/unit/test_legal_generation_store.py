"""Publication failures must preserve the previous coherent generation."""

import fcntl
import hashlib
import json
import os

import pytest

from atenex_nova.legal_evidence.infrastructure import file_generation_store
from atenex_nova.legal_evidence.infrastructure.file_generation_store import (
    ActivationDurabilityError,
    FileGenerationStore,
)


def test_publish_read_resume_and_rollback(tmp_path):
    store = FileGenerationStore(tmp_path)
    first = store.publish("snapshot", {"passages.json": b'["a"]', "edges.json": b"[]"})
    assert store.publish("snapshot", {"edges.json": b"[]", "passages.json": b'["a"]'}) == first
    second = store.publish("snapshot", {"passages.json": b'["b"]', "edges.json": b"[]"})
    assert second.id != first.id
    assert store.active() == second
    assert store.read(first.id, "passages.json") == b'["a"]'
    assert store.activate(first.id) == store.active()


def test_crash_before_activation_preserves_active_and_can_resume(tmp_path, monkeypatch):
    store = FileGenerationStore(tmp_path)
    first = store.publish("s1", {"passages.json": b"old"})
    replace = os.replace

    def crash(source, target):
        if str(target).endswith("active.json"):
            raise OSError("simulated interruption")
        return replace(source, target)

    monkeypatch.setattr(os, "replace", crash)
    with pytest.raises(OSError, match="interruption"):
        store.publish("s2", {"passages.json": b"new"})
    assert store.active() == first
    monkeypatch.setattr(os, "replace", replace)
    second = store.publish("s2", {"passages.json": b"new"})
    assert store.active(expected_snapshot_id="s2") == second
    with pytest.raises(ValueError, match="snapshot"):
        store.active(expected_snapshot_id="s1")


def test_corruption_missing_artifact_and_traversal_fail_closed(tmp_path):
    store = FileGenerationStore(tmp_path)
    reference = store.publish("snapshot", {"passages.json": b"data"})
    for name in ("../escape", "/absolute", "manifest.json", "a/b"):
        with pytest.raises(ValueError):
            store.publish("snapshot", {name: b"bad"})
    with pytest.raises(ValueError):
        store.read("../escape", "passages.json")
    artifact = tmp_path / "generations" / reference.id / "passages.json"
    artifact.write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="hash"):
        store.active()
    artifact.unlink()
    with pytest.raises(ValueError, match="artifact is missing"):
        store.active()


def test_single_writer_and_symlink_escape(tmp_path):
    store = FileGenerationStore(tmp_path)
    with (tmp_path / ".writer.lock").open("wb") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(BlockingIOError):
            store.publish("snapshot", {"passages.json": b"data"})
    reference = store.publish("snapshot", {"passages.json": b"data"})
    artifact = tmp_path / "generations" / reference.id / "passages.json"
    artifact.unlink()
    artifact.symlink_to(tmp_path / "active.json")
    with pytest.raises(OSError):
        store.read(reference.id, "passages.json")


def test_sync_failure_after_replacement_reports_visible_generation_and_can_resume(tmp_path, monkeypatch):
    store = FileGenerationStore(tmp_path)
    first = store.publish("s1", {"passages.json": b"old"})
    sync = file_generation_store._sync_directory

    def fail_active_sync(path):
        if path == store.root:
            raise OSError("simulated root sync failure")
        sync(path)

    monkeypatch.setattr(file_generation_store, "_sync_directory", fail_active_sync)
    with pytest.raises(ActivationDurabilityError) as error:
        store.publish("s2", {"passages.json": b"new"})
    assert store.active() == error.value.reference
    assert store.active() != first
    monkeypatch.setattr(file_generation_store, "_sync_directory", sync)
    assert store.publish("s2", {"passages.json": b"new"}) == error.value.reference


@pytest.mark.parametrize("body", [[], None, 1,
    {"schema_version": True, "snapshot_id": "s", "artifacts": {"a.json": "a" * 64}},
    {"schema_version": 1, "snapshot_id": " ", "artifacts": {"a.json": "a" * 64}},
    {"schema_version": 1, "snapshot_id": "s"},
    {"schema_version": 1, "snapshot_id": "s", "artifacts": {"a.json": 3}},
])
def test_resealed_malformed_manifest_is_a_validation_failure(tmp_path, body):
    store = FileGenerationStore(tmp_path)
    raw = json.dumps(body).encode()
    identity = hashlib.sha256(raw).hexdigest()
    root = store.generations / identity
    root.mkdir()
    (root / "manifest.json").write_bytes(raw)
    with pytest.raises(ValueError):
        store.resolve(identity)


def test_absent_generation_differs_from_missing_committed_manifest(tmp_path):
    store = FileGenerationStore(tmp_path)
    with pytest.raises(FileNotFoundError):
        store.resolve("a" * 64)
    (store.generations / ("a" * 64)).mkdir()
    with pytest.raises(ValueError, match="manifest is missing"):
        store.resolve("a" * 64)


def test_pointer_to_absent_generation_is_corruption(tmp_path):
    store = FileGenerationStore(tmp_path)
    (tmp_path / "active.json").write_text(json.dumps({"generation_id": "a" * 64, "snapshot_id": "s"}))
    with pytest.raises(ValueError, match="absent generation"):
        store.active()


def test_artifact_removed_between_verification_and_read_is_corruption(tmp_path, monkeypatch):
    store = FileGenerationStore(tmp_path)
    reference = store.publish("s", {"a.json": b"contents"})
    original = store._verify

    def remove_after_verify(identity):
        verified = original(identity)
        (store.generations / identity / "a.json").unlink()
        return verified

    monkeypatch.setattr(store, "_verify", remove_after_verify)
    with pytest.raises(ValueError, match="disappeared during read"):
        store.read(reference.id, "a.json")
