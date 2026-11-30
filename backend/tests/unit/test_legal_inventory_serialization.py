"""A published inventory remains coherent across activation and metadata failures."""

import hashlib
import json
from dataclasses import replace
from datetime import date

import pytest

from atenex_nova.legal_evidence.domain.generation_store import GenerationReference
from atenex_nova.legal_evidence.domain.models import (
    InstrumentVersion,
    LegalPassage,
    LegalRelation,
    TimeWindow,
)
from atenex_nova.legal_evidence.infrastructure.file_generation_store import FileGenerationStore
from atenex_nova.legal_evidence.infrastructure.json_inventory import (
    ARTIFACT,
    load_active_inventory,
    load_inventory,
    publish_inventory,
)


def passage(pid="p", text="Texto de regla", **kwargs):
    version = InstrumentVersion("v", "i", "source", valid_time=TimeWindow(date(2023, 11, 23), None, ("entry",)))
    return LegalPassage(pid, "s", "staging", version, "raw", 0, len(text), text, **kwargs)


def test_roundtrip_binds_hash_after_serialization_and_preserves_unknown_end(tmp_path):
    store = FileGenerationStore(tmp_path)
    p, q = passage(), passage("q", "Disposición destino")
    edge = LegalRelation("r", "p", "q", "refers_to", "p", p.text, True, "q", "documentary only")
    result = publish_inventory(store, snapshot_id="s", passages=[p, q], relations=[edge])
    raw = store.read(result.reference.id, ARTIFACT)
    assert result.reference.id.encode() not in raw
    assert all(x.generation_id == result.reference.id for x in result.passages)
    assert result.passages[0].version.valid_time.assess(date(2024, 1, 1)) == "unknown"
    assert load_active_inventory(store) == result
    assert publish_inventory(store, snapshot_id="s", passages=[q, p], relations=[edge]) == result


def test_reader_pins_generation_when_active_changes_between_reads(tmp_path, monkeypatch):
    store = FileGenerationStore(tmp_path)
    first = publish_inventory(store, snapshot_id="s", passages=[passage()], relations=[])
    second = publish_inventory(store, snapshot_id="s", passages=[passage(text="Otro texto")], relations=[])
    store.activate(first.reference.id)
    active = store.active

    def activate_during_read(**kwargs):
        reference = active(**kwargs)
        store.activate(second.reference.id)
        return reference

    monkeypatch.setattr(store, "active", activate_during_read)
    assert load_active_inventory(store) == first
    assert load_inventory(store, second.reference) == second


@pytest.mark.parametrize("fault", ["generation", "snapshot", "version", "duplicate", "quote", "target", "literal"])
def test_invalid_publication_cannot_replace_active(tmp_path, fault):
    store = FileGenerationStore(tmp_path)
    p, q = passage(), passage("q", "Destino")
    first = publish_inventory(store, snapshot_id="s", passages=[p], relations=[])
    edge = LegalRelation("r", "p", "q", "refers_to", "p", p.text, True)
    passages, relations = [p, q], [edge]
    if fault == "generation":
        passages[1] = replace(q, generation_id="other")
    elif fault == "snapshot":
        passages = [replace(p, snapshot_id="other")]
        relations = []
    elif fault == "version":
        passages[1] = replace(q, version=replace(q.version, source_sha256="another-source"))
    elif fault == "duplicate":
        passages = [p, p]
    elif fault == "quote":
        relations = [replace(edge, evidence_quote="Fabricated")]
    elif fault == "target":
        relations = [replace(edge, target_id="missing")]
    else:
        relations = [replace(edge, target_id=None, target_literal="")]
    with pytest.raises(ValueError):
        publish_inventory(store, snapshot_id="s", passages=passages, relations=relations)
    assert store.active() == first.reference


def test_unknown_reference_and_temporal_provenance_survive(tmp_path):
    store = FileGenerationStore(tmp_path)
    p = passage()
    edge = LegalRelation("r", "p", None, "refers_to", "p", p.text, True, "CPP274, versión desconocida")
    result = publish_inventory(store, snapshot_id="s", passages=[p], relations=[edge])
    assert result.relations[0].target_id is None
    assert result.relations[0].target_literal == edge.target_literal
    assert result.passages[0].version.valid_time.provenance_ids == ("entry",)


def test_injected_generation_and_forged_reference_fail_closed(tmp_path):
    store = FileGenerationStore(tmp_path)
    result = publish_inventory(store, snapshot_id="s", passages=[passage()], relations=[])
    forged = replace(result.reference, artifact_hashes=((ARTIFACT, "wrong"),))
    with pytest.raises(ValueError, match="supplied generation reference"):
        load_inventory(store, forged)
    body = json.loads(store.read(result.reference.id, ARTIFACT))
    body["passages"][0]["generation_id"] = result.reference.id
    data = json.dumps(body).encode()
    reference = store.publish("s", {ARTIFACT: data})
    assert reference.artifact_hashes == ((ARTIFACT, hashlib.sha256(data).hexdigest()),)
    with pytest.raises(ValueError, match="runtime generation"):
        load_inventory(store, reference)
    other_snapshot = GenerationReference(result.reference.id, "other", result.reference.artifact_hashes)
    with pytest.raises(ValueError, match=r"[Ss]napshot"):
        load_inventory(store, other_snapshot)


@pytest.mark.parametrize("field,value", [
    ("text", ["x"]), ("start", False), ("page_start", True), ("disposition_id", []),
    ("source_sha256", ["source"]), ("instrument_id", {"id": "i"}), ("territory", 1),
    ("authority_role", []),
])
def test_runtime_types_rejected_before_activation(tmp_path, field, value):
    store = FileGenerationStore(tmp_path)
    p = passage(text="x", page_start=1, page_end=1)
    first = publish_inventory(store, snapshot_id="s", passages=[p], relations=[])
    if field in {"source_sha256", "instrument_id", "territory", "authority_role"}:
        malformed = replace(p, version=replace(p.version, **{field: value}))
    else:
        malformed = replace(p, **{field: value})
    with pytest.raises(ValueError):
        publish_inventory(store, snapshot_id="s", passages=[malformed], relations=[])
    assert store.active() == first.reference


def test_direct_reader_binds_snapshot_to_verified_manifest(tmp_path):
    store = FileGenerationStore(tmp_path)
    valid = publish_inventory(store, snapshot_id="s", passages=[passage()], relations=[])
    data = store.read(valid.reference.id, ARTIFACT)
    inconsistent = store.publish("different-manifest-snapshot", {ARTIFACT: data})
    forged = replace(inconsistent, snapshot_id="s")
    with pytest.raises(ValueError, match="supplied generation reference"):
        load_inventory(store, forged)
    with pytest.raises(ValueError, match="snapshot"):
        load_inventory(store, inconsistent)


@pytest.mark.parametrize("mutation", ["text_number", "offset_object", "version_array", "relations_object"])
def test_malformed_stored_records_fail_closed(tmp_path, mutation):
    store = FileGenerationStore(tmp_path)
    valid = publish_inventory(store, snapshot_id="s", passages=[passage()], relations=[])
    body = json.loads(store.read(valid.reference.id, ARTIFACT))
    if mutation == "text_number":
        body["passages"][0]["text"] = 42
    elif mutation == "offset_object":
        body["passages"][0]["start"] = {}
    elif mutation == "version_array":
        body["passages"][0]["version"] = []
    else:
        body["relations"] = {}
    reference = store.publish("s", {ARTIFACT: json.dumps(body).encode()})
    with pytest.raises(ValueError):
        load_inventory(store, reference)


def original_pdf(marker=b"original"):
    """Small genuine one-page PDF; xref offsets are computed from actual bytes."""
    stream = b"q\n% " + marker + b"\nQ\n"
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>",
               b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 100 100] /Contents 4 0 R >>",
               b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"endstream"]
    data, offsets = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n", [0]
    for index, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data += str(index).encode() + b" 0 obj\n" + obj + b"\nendobj\n"
    xref = len(data)
    data += b"xref\n0 5\n0000000000 65535 f \n"
    data += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets[1:])
    return data + b"trailer\n<< /Size 5 /Root 1 0 R >>\nstartxref\n" + str(xref).encode() + b"\n%%EOF\n"


def source_passage(pdf, pid="p"):
    source = hashlib.sha256(pdf).hexdigest()
    p = passage(pid)
    return replace(p, version=replace(p.version, id="version-" + source, source_sha256=source))


def test_optional_originals_preserve_exact_schema_one_and_identity(tmp_path):
    store = FileGenerationStore(tmp_path)
    p = passage()
    legacy = publish_inventory(store, snapshot_id="s", passages=[p], relations=[])
    empty = publish_inventory(store, snapshot_id="s", passages=[p], relations=[], originals={})
    assert legacy == empty
    assert legacy.original_files == ()
    assert json.loads(store.read(legacy.reference.id, ARTIFACT))["schema_version"] == 1
    assert len(legacy.reference.artifact_hashes) == 1


def test_original_pdf_roundtrip_and_partial_source_subset(tmp_path):
    store = FileGenerationStore(tmp_path)
    pdf, other = original_pdf(), original_pdf(b"another")
    p, q = source_passage(pdf), source_passage(other, "q")
    result = publish_inventory(store, snapshot_id="s", passages=[p, q], relations=[],
                               originals={p.version.source_sha256: pdf})
    assert json.loads(store.read(result.reference.id, ARTIFACT))["schema_version"] == 2
    assert len(result.original_files) == 1  # A source without a PDF stays representable.
    descriptor = result.original_files[0]
    assert descriptor.source_sha256 == p.version.source_sha256
    assert descriptor.artifact_name == "source-" + descriptor.source_sha256 + ".pdf"
    assert descriptor.media_type == "application/pdf"
    assert descriptor.byte_length == len(pdf)
    assert dict(result.reference.artifact_hashes)[descriptor.artifact_name] == descriptor.source_sha256
    assert store.read(result.reference.id, descriptor.artifact_name) == pdf
    assert load_inventory(store, result.reference) == result
    assert result.reference.id.encode() not in store.read(result.reference.id, ARTIFACT)
    reversed_sources = publish_inventory(store, snapshot_id="s", passages=[q, p], relations=[],
                                         originals={p.version.source_sha256: pdf})
    assert reversed_sources == result


@pytest.mark.parametrize("fault", ["unknown_source", "wrong_hash", "html", "text_value", "bytearray", "mapping_false"])
def test_invalid_originals_rejected_before_activation(tmp_path, fault):
    store = FileGenerationStore(tmp_path)
    pdf = original_pdf()
    p = source_passage(pdf)
    first = publish_inventory(store, snapshot_id="s", passages=[p], relations=[])
    originals = {p.version.source_sha256: pdf}
    if fault == "unknown_source":
        originals = {hashlib.sha256(original_pdf(b"unknown")).hexdigest(): original_pdf(b"unknown")}
    elif fault == "wrong_hash":
        originals[p.version.source_sha256] = original_pdf(b"different bytes")
    elif fault == "html":
        blob = b"<!DOCTYPE html><script>alert(1)</script>"
        p = source_passage(blob)
        originals = {p.version.source_sha256: blob}
    elif fault == "text_value":
        originals[p.version.source_sha256] = "/etc/passwd"
    elif fault == "bytearray":
        originals[p.version.source_sha256] = bytearray(pdf)
    else:
        originals = False
    with pytest.raises(ValueError):
        publish_inventory(store, snapshot_id="s", passages=[p], relations=[], originals=originals)
    assert store.active() == first.reference


@pytest.mark.parametrize("fault", [
    "traversal", "absolute_name", "url_name", "unknown_source", "html_media", "boolean_length", "float_length",
    "zero_length", "wrong_length", "extra_field", "missing_field", "duplicate", "object_container", "missing_blob",
    "unlisted_artifact", "source_version_changed", "injected_runtime_generation",
])
def test_resealed_schema_two_descriptor_cannot_redirect_or_invent_original(tmp_path, fault):
    store = FileGenerationStore(tmp_path)
    pdf = original_pdf()
    p = source_passage(pdf)
    valid = publish_inventory(store, snapshot_id="s", passages=[p], relations=[],
                              originals={p.version.source_sha256: pdf})
    assert load_inventory(store, valid.reference) == valid  # Accepted baseline before mutation.
    body = json.loads(store.read(valid.reference.id, ARTIFACT))
    descriptor = body["original_files"][0]
    blobs = {descriptor["artifact_name"]: pdf}
    if fault in {"traversal", "absolute_name", "url_name"}:
        descriptor["artifact_name"] = {"traversal": "../other.pdf", "absolute_name": "/tmp/other.pdf",
                                       "url_name": "https://example.invalid/source.pdf"}[fault]
    elif fault == "unknown_source":
        descriptor["source_sha256"] = "f" * 64
    elif fault == "html_media":
        descriptor["media_type"] = "text/html"
    elif fault == "boolean_length":
        descriptor["byte_length"] = True
    elif fault == "float_length":
        descriptor["byte_length"] = float(len(pdf))
    elif fault == "zero_length":
        descriptor["byte_length"] = 0
    elif fault == "wrong_length":
        descriptor["byte_length"] = len(pdf) + 1
    elif fault == "extra_field":
        descriptor["path"] = "/etc/passwd"
    elif fault == "missing_field":
        del descriptor["media_type"]
    elif fault == "duplicate":
        body["original_files"].append(dict(descriptor))
    elif fault == "object_container":
        body["original_files"] = descriptor
    elif fault == "missing_blob":
        blobs = {}
    elif fault == "unlisted_artifact":
        blobs["another.pdf"] = original_pdf(b"unlisted")
    elif fault == "source_version_changed":
        body["passages"][0]["version"]["source_sha256"] = "f" * 64
    else:
        body["passages"][0]["generation_id"] = valid.reference.id
    # Rehashing a forged generation cannot make its descriptor semantically coherent.
    reference = store.publish("s", {ARTIFACT: json.dumps(body).encode(), **blobs})
    with pytest.raises(ValueError):
        load_inventory(store, reference)


def test_resealed_hash_coherent_non_pdf_is_not_original_pdf(tmp_path):
    store = FileGenerationStore(tmp_path)
    pdf = original_pdf()
    p = source_passage(pdf)
    valid = publish_inventory(store, snapshot_id="s", passages=[p], relations=[],
                              originals={p.version.source_sha256: pdf})
    body = json.loads(store.read(valid.reference.id, ARTIFACT))
    html = b"<html>Not a PDF</html>"
    source = hashlib.sha256(html).hexdigest()
    body["passages"][0]["version"]["source_sha256"] = source
    descriptor = body["original_files"][0]
    descriptor.update(source_sha256=source, artifact_name="source-" + source + ".pdf", byte_length=len(html))
    reference = store.publish("s", {ARTIFACT: json.dumps(body).encode(), descriptor["artifact_name"]: html})
    with pytest.raises(ValueError, match="Original PDF bytes"):
        load_inventory(store, reference)
