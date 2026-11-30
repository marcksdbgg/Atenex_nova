"""Port for publishing one coherent, immutable evidence generation."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class GenerationReference:
    id: str
    snapshot_id: str
    artifact_hashes: tuple[tuple[str, str], ...]


class GenerationStore(Protocol):
    def publish(self, snapshot_id: str, artifacts: Mapping[str, bytes]) -> GenerationReference: ...

    def active(self, *, expected_snapshot_id: str | None = None) -> GenerationReference: ...

    def resolve(self, generation_id: str) -> GenerationReference: ...

    def read(self, generation_id: str, name: str) -> bytes: ...

    def activate(self, generation_id: str) -> GenerationReference: ...
