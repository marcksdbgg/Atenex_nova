"""Local content-addressed generation store with atomic publication and rollback.

This adapter is separate from the existing SQL/Qdrant stores; it does not claim a
distributed commit across them. It publishes the exact supplied artifacts as one
generation. Failures before activation preserve the pointer; a sync failure after
replacement reports uncertain durability with the newly visible reference.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import shutil
import tempfile
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from atenex_nova.legal_evidence.domain.generation_store import GenerationReference


class ActivationDurabilityError(OSError):
    """The pointer was replaced, but persistence across a crash is not confirmed."""

    def __init__(self, reference: GenerationReference) -> None:
        super().__init__("Active pointer replaced; directory sync failed; durability is uncertain")
        self.reference = reference


def _bytes(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def _hash(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _safe_name(name: str) -> None:
    if (not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", name)
            or name == "manifest.json"):
        raise ValueError("Invalid artifact name")


def _sync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class FileGenerationStore:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.generations = self.root / "generations"
        if self.generations.is_symlink():
            raise ValueError("Generation directory cannot be a symlink")
        self.generations.mkdir(exist_ok=True)

    @contextmanager
    def _writer(self) -> Iterator[None]:
        fd = os.open(self.root / ".writer.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield
        finally:
            os.close(fd)

    def _directory(self, generation_id: str) -> Path:
        if not re.fullmatch(r"[a-f0-9]{64}", generation_id):
            raise ValueError("Invalid generation identity")
        directory = self.generations / generation_id
        if directory.is_symlink():
            raise ValueError("Generation cannot be a symlink")
        return directory

    @staticmethod
    def _read_regular(path: Path) -> bytes:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as stream:
            return stream.read()

    def _verify(self, generation_id: str) -> GenerationReference:
        directory = self._directory(generation_id)
        try:
            raw = self._read_regular(directory / "manifest.json")
        except FileNotFoundError as exc:
            if directory.exists():
                raise ValueError("Published generation manifest is missing") from exc
            raise
        if _hash(raw) != generation_id:
            raise ValueError("Generation manifest hash mismatch")
        manifest = json.loads(raw)
        if (not isinstance(manifest, dict) or set(manifest) != {"schema_version", "snapshot_id", "artifacts"}
                or type(manifest["schema_version"]) is not int or manifest["schema_version"] != 1
                or not isinstance(manifest["snapshot_id"], str) or not manifest["snapshot_id"].strip()):
            raise ValueError("Unsupported generation manifest")
        hashes = manifest["artifacts"]
        if not isinstance(hashes, dict) or not hashes:
            raise ValueError("Empty generation")
        for name, expected in hashes.items():
            _safe_name(name)
            if not isinstance(expected, str) or not re.fullmatch(r"[a-f0-9]{64}", expected):
                raise ValueError("Invalid artifact hash")
            try:
                data = self._read_regular(directory / name)
            except FileNotFoundError as exc:
                raise ValueError("Published generation artifact is missing: " + name) from exc
            if _hash(data) != expected:
                raise ValueError("Artifact hash mismatch: " + name)
        return GenerationReference(generation_id, manifest["snapshot_id"], tuple(sorted(hashes.items())))

    def _activate(self, reference: GenerationReference) -> None:
        fd, temp_name = tempfile.mkstemp(prefix=".active-", dir=self.root)
        temp = Path(temp_name)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(_bytes({"generation_id": reference.id, "snapshot_id": reference.snapshot_id}))
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, self.root / "active.json")
            try:
                _sync_directory(self.root)
            except OSError as exc:
                raise ActivationDurabilityError(reference) from exc
        finally:
            temp.unlink(missing_ok=True)

    def publish(self, snapshot_id: str, artifacts: Mapping[str, bytes]) -> GenerationReference:
        if not isinstance(snapshot_id, str) or not snapshot_id.strip() or not artifacts:
            raise ValueError("Snapshot and artifacts are required")
        for name in artifacts:
            _safe_name(name)
        content = dict(artifacts)
        manifest = _bytes({"schema_version": 1, "snapshot_id": snapshot_id,
                           "artifacts": {name: _hash(value) for name, value in sorted(content.items())}})
        generation_id = _hash(manifest)
        with self._writer():
            target = self._directory(generation_id)
            if not target.exists():
                staging = Path(tempfile.mkdtemp(prefix=".staging-", dir=self.generations))
                try:
                    for name, value in {**content, "manifest.json": manifest}.items():
                        with (staging / name).open("xb") as stream:
                            stream.write(value)
                            stream.flush()
                            os.fsync(stream.fileno())
                    _sync_directory(staging)
                    os.replace(staging, target)
                    _sync_directory(self.generations)
                finally:
                    if staging.exists():
                        shutil.rmtree(staging)
            reference = self._verify(generation_id)
            self._activate(reference)
        return reference

    def active(self, *, expected_snapshot_id: str | None = None) -> GenerationReference:
        pointer = json.loads(self._read_regular(self.root / "active.json"))
        if (not isinstance(pointer, dict) or set(pointer) != {"generation_id", "snapshot_id"}
                or not isinstance(pointer["generation_id"], str)
                or not isinstance(pointer["snapshot_id"], str) or not pointer["snapshot_id"].strip()):
            raise ValueError("Invalid active generation pointer")
        try:
            reference = self._verify(pointer["generation_id"])
        except FileNotFoundError as exc:
            raise ValueError("Active pointer references an absent generation") from exc
        if reference.snapshot_id != pointer["snapshot_id"]:
            raise ValueError("Active pointer snapshot mismatch")
        if expected_snapshot_id is not None and reference.snapshot_id != expected_snapshot_id:
            raise ValueError("Unexpected active snapshot")
        return reference

    def read(self, generation_id: str, name: str) -> bytes:
        _safe_name(name)
        reference = self._verify(generation_id)
        expected = dict(reference.artifact_hashes).get(name)
        if expected is None:
            raise KeyError(name)
        try:
            data = self._read_regular(self._directory(generation_id) / name)
        except FileNotFoundError as exc:
            raise ValueError("Published artifact disappeared during read") from exc
        if _hash(data) != expected:
            raise ValueError("Artifact changed during read")
        return data

    def resolve(self, generation_id: str) -> GenerationReference:
        """Verify an immutable generation without consulting or changing active."""
        return self._verify(generation_id)

    def activate(self, generation_id: str) -> GenerationReference:
        with self._writer():
            reference = self._verify(generation_id)
            self._activate(reference)
        return reference
