"""Bind serialized legal records to one verified immutable file generation.

The generation hash cannot occur inside the bytes that define that same hash.
Records therefore persist source identities; the reader binds snapshot/generation
only after verifying the store reference. This is not SQL/Qdrant publication.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, fields
from datetime import date
from typing import Any

from atenex_nova.legal_evidence.domain.generation_store import GenerationReference, GenerationStore
from atenex_nova.legal_evidence.domain.models import (
    InstrumentVersion,
    LegalPassage,
    LegalRelation,
    TimeWindow,
)

ARTIFACT = "legal-inventory.json"
KINDS = {"refers_to", "defines", "exception", "replaces", "implements", "conflict_candidate"}


@dataclass(frozen=True)
class OriginalSourceFile:
    """An optional original PDF in this same immutable generation."""

    source_sha256: str
    artifact_name: str
    media_type: str
    byte_length: int


@dataclass(frozen=True)
class PublishedLegalInventory:
    reference: GenerationReference
    passages: tuple[LegalPassage, ...]
    relations: tuple[LegalRelation, ...]
    original_files: tuple[OriginalSourceFile, ...] = ()


def _original_bytes(original: OriginalSourceFile, data: bytes) -> None:
    # This is an identity/signature check, not PDF parsing or source-text fidelity.
    if (not isinstance(data, bytes) or len(data) != original.byte_length
            or not data.startswith(b"%PDF-")
            or hashlib.sha256(data).hexdigest() != original.source_sha256):
        raise ValueError("Original PDF bytes differ from their descriptor")


def _original_files(
    value: object, passages: Sequence[LegalPassage], reference: GenerationReference,
) -> tuple[OriginalSourceFile, ...]:
    if not isinstance(value, list) or not value:
        raise ValueError("Schema 2 requires nonempty original PDF descriptors")
    sources = {passage.version.source_sha256 for passage in passages}
    seen: set[str] = set()
    originals = []
    for record in value:
        if not isinstance(record, dict) or set(record) != {f.name for f in fields(OriginalSourceFile)}:
            raise ValueError("Invalid original PDF descriptor fields")
        source = record["source_sha256"]
        if (not isinstance(source, str) or not re.fullmatch(r"[a-f0-9]{64}", source)
                or source not in sources or source in seen
                or record["artifact_name"] != "source-" + source + ".pdf"
                or record["media_type"] != "application/pdf"
                or type(record["byte_length"]) is not int or record["byte_length"] <= 0):
            raise ValueError("Invalid original PDF descriptor identity/type")
        if dict(reference.artifact_hashes).get(record["artifact_name"]) != source:
            raise ValueError("Original PDF differs from generation artifact reference")
        seen.add(source)
        originals.append(OriginalSourceFile(**record))
    if {name for name, _ in reference.artifact_hashes} != {ARTIFACT, *(o.artifact_name for o in originals)}:
        raise ValueError("Schema 2 artifacts differ from original PDF descriptors")
    return tuple(originals)


def _string(value: object, *, optional: bool = False, empty: bool = False) -> None:
    if optional and value is None:
        return
    if not isinstance(value, str) or (not empty and not value.strip()):
        raise ValueError("Invalid string field in legal inventory")


def _validate_window(window: TimeWindow) -> None:
    if not isinstance(window, TimeWindow):
        raise ValueError("Invalid temporal window type")
    for bound in (window.start, window.end):
        if bound is not None and type(bound) is not date:
            raise ValueError("Temporal bounds must be calendar dates")
    if not isinstance(window.provenance_ids, tuple):
        raise ValueError("Temporal provenance must be an immutable sequence")
    for identity in window.provenance_ids:
        _string(identity)
    if window.start is not None and window.end is not None and window.start >= window.end:
        raise ValueError("Temporal interval must be nonempty")


def _validate(passages: Sequence[LegalPassage], relations: Sequence[LegalRelation]) -> None:
    # Dataclass annotations do not enforce runtime types. Check before hashing,
    # sorting or serializing so malformed input cannot activate a new generation.
    for passage in passages:
        if not isinstance(passage, LegalPassage) or not isinstance(passage.version, InstrumentVersion):
            raise ValueError("Invalid legal passage/version type")
        version = passage.version
        for value in (passage.id, passage.snapshot_id, passage.generation_id, passage.extraction_id,
                      passage.text, version.id, version.instrument_id, version.source_sha256,
                      version.authority_role):
            _string(value)
        _string(passage.disposition_id, optional=True)
        _string(version.territory, optional=True)
        _validate_window(version.valid_time)
        _validate_window(version.recorded_time)
        if type(passage.start) is not int or type(passage.end) is not int:
            raise ValueError("Source offsets must be integers")
        for page in (passage.page_start, passage.page_end):
            if page is not None and type(page) is not int:
                raise ValueError("Page bounds must be integers")
        passage.__post_init__()
    for edge in relations:
        if not isinstance(edge, LegalRelation):
            raise ValueError("Invalid relation type")
        for value in (edge.id, edge.source_id, edge.kind, edge.evidence_id, edge.scope):
            _string(value)
        _string(edge.target_id, optional=True)
        _string(edge.target_literal, empty=True)
        _string(edge.evidence_quote, empty=True)
    inventory = {p.id: p for p in passages}
    if not inventory or len(inventory) != len(passages):
        raise ValueError("Inventory must have unique nonempty passage identities")
    if len({(p.snapshot_id, p.generation_id) for p in passages}) != 1:
        raise ValueError("Mixed source snapshot or generation")
    versions: dict[str, InstrumentVersion] = {}
    for passage in passages:
        if passage.version.id in versions and versions[passage.version.id] != passage.version:
            raise ValueError("Conflicting records for one instrument version identity")
        versions[passage.version.id] = passage.version
    if len({edge.id for edge in relations}) != len(relations):
        raise ValueError("Duplicate relation identities")
    for edge in relations:
        if not edge.id or edge.kind not in KINDS or type(edge.reviewed) is not bool:
            raise ValueError("Invalid relation contract")
        if edge.source_id not in inventory or edge.evidence_id not in inventory:
            raise ValueError("Relation source/provenance outside inventory")
        if edge.target_id is not None and edge.target_id not in inventory:
            raise ValueError("Resolved relation target outside inventory")
        if edge.target_id is None and not edge.target_literal.strip():
            raise ValueError("Unresolved relation requires literal target")
        if edge.reviewed and (not edge.evidence_quote.strip()
                              or edge.evidence_quote not in inventory[edge.evidence_id].text):
            raise ValueError("Reviewed relation quote does not resolve")


def publish_inventory(
    store: GenerationStore, *, snapshot_id: str,
    passages: Sequence[LegalPassage], relations: Sequence[LegalRelation],
    originals: Mapping[str, bytes] | None = None,
) -> PublishedLegalInventory:
    _validate(passages, relations)
    if any(p.snapshot_id != snapshot_id for p in passages):
        raise ValueError("Publication snapshot differs from supplied passages")
    records = []
    for passage in sorted(passages, key=lambda p: p.id):
        record = asdict(passage)
        del record["snapshot_id"]
        del record["generation_id"]
        records.append(record)
    if originals is not None and not isinstance(originals, Mapping):
        raise ValueError("Original PDFs must be a mapping of source SHA to bytes")
    supplied = dict(originals) if originals is not None else {}
    descriptors = []
    artifacts: dict[str, bytes] = {}
    for source, blob in supplied.items():
        if (not isinstance(source, str) or not re.fullmatch(r"[a-f0-9]{64}", source)
                or source not in {p.version.source_sha256 for p in passages} or not isinstance(blob, bytes)):
            raise ValueError("Original PDF must match a supplied passage source")
        original = OriginalSourceFile(source, "source-" + source + ".pdf", "application/pdf", len(blob))
        _original_bytes(original, blob)
        descriptors.append(asdict(original))
        artifacts[original.artifact_name] = blob
    body = {"schema_version": 1, "snapshot_id": snapshot_id, "passages": records,
            "relations": [asdict(r) for r in sorted(relations, key=lambda r: r.id)]}
    if descriptors:
        body["schema_version"] = 2
        body["original_files"] = sorted(descriptors, key=lambda record: record["source_sha256"])
    data = json.dumps(body,
                      ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
                      default=lambda value: value.isoformat()).encode()
    artifacts[ARTIFACT] = data
    # Decode before activation so malformed metadata cannot replace a usable inventory.
    pending = tuple(sorted((name, hashlib.sha256(blob).hexdigest()) for name, blob in artifacts.items()))
    _decode(data, GenerationReference("pending", snapshot_id, pending))
    reference = store.publish(snapshot_id, artifacts)
    return load_inventory(store, reference)


def _window(value: dict[str, Any]) -> TimeWindow:
    if (not isinstance(value, dict) or set(value) != {"start", "end", "provenance_ids"}
            or not isinstance(value["provenance_ids"], list)):
        raise ValueError("Invalid time window record")
    if not all(isinstance(v, str) and v.strip() for v in value["provenance_ids"]):
        raise ValueError("Invalid temporal provenance identity")
    for key in ("start", "end"):
        if value[key] is not None:
            _string(value[key])
    return TimeWindow(date.fromisoformat(value["start"]) if value["start"] is not None else None,
                      date.fromisoformat(value["end"]) if value["end"] is not None else None,
                      tuple(value["provenance_ids"]))


def _decode(data: bytes, reference: GenerationReference) -> PublishedLegalInventory:
    body = json.loads(data)
    if (not isinstance(body, dict) or type(body.get("schema_version")) is not int
            or body["schema_version"] not in (1, 2)):
        raise ValueError("Unsupported legal inventory schema")
    expected = {"schema_version", "snapshot_id", "passages", "relations"}
    if body["schema_version"] == 2:
        expected.add("original_files")
    if set(body) != expected:
        raise ValueError("Unsupported legal inventory schema")
    _string(body["snapshot_id"])
    if not isinstance(body["passages"], list) or not isinstance(body["relations"], list):
        raise ValueError("Inventory records must be arrays")
    if body["snapshot_id"] != reference.snapshot_id:
        raise ValueError("Inventory snapshot differs from store reference")
    passages = []
    for record in body["passages"]:
        if not isinstance(record, dict):
            raise ValueError("Invalid passage record")
        if "snapshot_id" in record or "generation_id" in record:
            raise ValueError("Stored records must not supply runtime generation bindings")
        if set(record) != {f.name for f in fields(LegalPassage)} - {"snapshot_id", "generation_id"}:
            raise ValueError("Invalid passage fields")
        if (not isinstance(record["version"], dict)
                or set(record["version"]) != {f.name for f in fields(InstrumentVersion)}):
            raise ValueError("Invalid version fields")
        version = dict(record["version"])
        version["valid_time"] = _window(version["valid_time"])
        version["recorded_time"] = _window(version["recorded_time"])
        try:
            passage = LegalPassage(**{**record, "version": InstrumentVersion(**version),
                                     "snapshot_id": reference.snapshot_id, "generation_id": reference.id})
        except TypeError as exc:
            raise ValueError("Invalid passage field types") from exc
        passages.append(passage)
    for record in body["relations"]:
        if not isinstance(record, dict) or set(record) != {f.name for f in fields(LegalRelation)}:
            raise ValueError("Invalid relation fields")
    relations = tuple(LegalRelation(**r) for r in body["relations"])
    _validate(passages, relations)
    originals = _original_files(body["original_files"], passages, reference) if body["schema_version"] == 2 else ()
    return PublishedLegalInventory(reference, tuple(passages), relations, originals)


def load_inventory(store: GenerationStore, reference: GenerationReference) -> PublishedLegalInventory:
    if store.resolve(reference.id) != reference:
        raise ValueError("Snapshot or artifacts differ from supplied generation reference")
    data = store.read(reference.id, ARTIFACT)
    if hashlib.sha256(data).hexdigest() != dict(reference.artifact_hashes).get(ARTIFACT):
        raise ValueError("Inventory artifact differs from supplied generation reference")
    result = _decode(data, reference)
    for original in result.original_files:
        _original_bytes(original, store.read(reference.id, original.artifact_name))
    return result


def load_active_inventory(
    store: GenerationStore, *, expected_snapshot_id: str | None = None,
) -> PublishedLegalInventory:
    # Resolve active exactly once. A concurrent activation cannot mix later reads.
    return load_inventory(store, store.active(expected_snapshot_id=expected_snapshot_id))
