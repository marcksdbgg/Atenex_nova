import hashlib
import json
from dataclasses import replace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from atenex_nova.legal_evidence.domain.models import InstrumentVersion, LegalPassage
from atenex_nova.legal_evidence.infrastructure.file_generation_store import FileGenerationStore
from atenex_nova.legal_evidence.infrastructure.json_inventory import ARTIFACT, publish_inventory
from atenex_nova.presentation.api.routers.legal_sources import create_router


def client_for(store=None):
    app = FastAPI()
    app.include_router(create_router(store))
    return TestClient(app)


@pytest.fixture
def source(tmp_path):
    store = FileGenerationStore(tmp_path)
    text = "Regla: no procede. Ámbito peruano."
    p = LegalPassage("p1", "snapshot-1", "staging", InstrumentVersion("v1", "law1", "source-sha"),
                     "extraction1", 10, 10 + len(text), text, page_start=2, page_end=3)
    published = publish_inventory(store, snapshot_id=p.snapshot_id, passages=[p], relations=[])
    return store, p, published.reference.id, client_for(store)


def url(generation, passage="p1"):
    return f"/legal-sources/generations/{generation}/passages/{passage}"


def test_roundtrip_original_offsets_version_and_unknown_legal_status(source):
    _, passage, generation, client = source
    response = client.get(url(generation))
    assert response.status_code == 200
    body = response.json()
    assert body["passage"]["text"] == passage.text
    assert body["passage"]["start"] == 10
    assert body["passage"]["end"] == 10 + len(passage.text)
    assert body["passage"]["generation_id"] == generation
    assert body["passage"]["version"]["source_sha256"] == "source-sha"
    assert body["page_bounds_scope"] == "passage_only"
    assert body["legal_correctness"] == "not_evaluated"
    assert body["source_image_available"] is False
    assert response.headers["cache-control"] == "no-store"


def test_active_discovery_and_historical_link_survive_new_publication(source):
    store, passage, first, client = source
    other = "Nueva versión"
    second = publish_inventory(store, snapshot_id=passage.snapshot_id,
        passages=[replace(passage, text=other, end=passage.start + len(other))], relations=[])
    active = client.get("/legal-sources/active")
    assert active.json()["generation_id"] == second.reference.id
    assert active.json()["passage_count"] == 1
    assert active.headers["cache-control"] == "no-store"
    assert client.get(url(first)).json()["passage"]["text"] == passage.text
    assert client.get(url(second.reference.id)).json()["passage"]["text"] == other


def test_missing_configuration_is_explicit_without_reading_disk():
    client = client_for()
    assert client.get("/legal-sources/active").status_code == 503
    assert client.get(url("a" * 64)).status_code == 503


def test_absent_generation_or_passage_is_not_evidence_of_absent_law(source):
    _, _, generation, client = source
    assert client.get(url("a" * 64)).status_code == 404
    response = client.get(url(generation, "missing"))
    assert response.status_code == 404
    assert response.json()["detail"] == "Passage is absent from the requested generation"


@pytest.mark.parametrize("identity", ["invalid", "A" * 64, "f" * 65])
def test_invalid_generation_rejected_at_boundary(source, identity):
    assert source[-1].get(url(identity)).status_code == 422


def test_corrupt_source_never_returns_unverified_text_or_internal_path(source):
    store, _, generation, client = source
    (store.generations / generation / ARTIFACT).write_text("corrupt")
    for path in (url(generation), "/legal-sources/active"):
        response = client.get(path)
        assert response.status_code == 409
        assert str(store.root) not in response.text
        assert "corrupt" not in response.text


def test_external_symlink_rejected(source, tmp_path):
    store, _, generation, client = source
    target = store.generations / generation / ARTIFACT
    outside = tmp_path / "outside.json"
    outside.write_bytes(target.read_bytes())
    target.unlink()
    target.symlink_to(outside)
    assert client.get(url(generation)).status_code == 409


def test_source_text_is_json_data_not_rendered_html(source):
    store, passage, _, client = source
    text = '<script>alert("example")</script>'
    published = publish_inventory(store, snapshot_id=passage.snapshot_id,
        passages=[replace(passage, text=text, end=passage.start + len(text))], relations=[])
    response = client.get(url(published.reference.id))
    assert response.headers["content-type"] == "application/json"
    assert response.json()["passage"]["text"] == text


def test_resealed_nonobject_manifest_returns_integrity_error(source):
    store, _, _, client = source
    raw = b"[]"
    identity = hashlib.sha256(raw).hexdigest()
    folder = store.generations / identity
    folder.mkdir()
    (folder / "manifest.json").write_bytes(raw)
    response = client.get(url(identity))
    assert response.status_code == 409
    assert str(store.root) not in response.text


@pytest.mark.parametrize("name", [ARTIFACT, "manifest.json"])
def test_missing_committed_file_is_corruption_not_absent_generation(source, name):
    store, _, generation, client = source
    (store.generations / generation / name).unlink()
    assert client.get(url(generation)).status_code == 409
    assert client.get("/legal-sources/active").status_code == 409


def test_active_pointer_to_unknown_generation_is_integrity_error(source):
    store, _, _, client = source
    (store.root / "active.json").write_text(json.dumps({"generation_id": "a" * 64, "snapshot_id": "snapshot-1"}))
    assert client.get("/legal-sources/active").status_code == 409
    assert client.get(url("a" * 64)).status_code == 404


def pdf_bytes(marker=b"source"):
    stream = b"q\n% " + marker + b"\nQ\n"
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>",
               b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 100 100] /Contents 4 0 R >>",
               b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"endstream"]
    data, offsets = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n", []
    for index, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data += str(index).encode() + b" 0 obj\n" + obj + b"\nendobj\n"
    xref = len(data)
    data += b"xref\n0 5\n0000000000 65535 f \n"
    data += b"".join(f"{offset:010d} 00000 n \n".encode() for offset in offsets)
    return data + b"trailer\n<< /Size 5 /Root 1 0 R >>\nstartxref\n" + str(xref).encode() + b"\n%%EOF\n"


@pytest.fixture
def original_source(tmp_path):
    store = FileGenerationStore(tmp_path)
    pdf = pdf_bytes()
    source = hashlib.sha256(pdf).hexdigest()
    text = "Regla sintética."
    p = LegalPassage("p1", "Instantánea 😀", "staging", InstrumentVersion("v1", "law", source),
                     "raw", 0, len(text), text, page_start=1, page_end=1)
    published = publish_inventory(store, snapshot_id=p.snapshot_id, passages=[p], relations=[], originals={source: pdf})
    return store, p, published.reference.id, pdf, client_for(store)


def test_schema_one_original_absence_and_configuration_are_explicit(source):
    _, _, generation, client = source
    body = client.get(url(generation)).json()
    assert body["original_file_available"] is False
    assert body["original_file_url"] is None
    assert body["source_image_available"] is False
    assert client.get(url(generation) + "/original").status_code == 404
    assert client_for().get(url(generation) + "/original").status_code == 503


def test_original_pdf_exact_bytes_hash_headers_and_relative_link(original_source):
    _, passage, generation, pdf, client = original_source
    body = client.get(url(generation)).json()
    assert body["original_file_available"] is True
    assert body["source_image_available"] is False
    assert body["original_file_url"] == url(generation) + "/original"
    response = client.get(body["original_file_url"])
    assert response.status_code == 200
    assert response.content == pdf
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == f'inline; filename="source-{passage.version.source_sha256}.pdf"'
    assert response.headers["x-content-sha256"] == hashlib.sha256(pdf).hexdigest()
    assert response.headers["x-legal-source-sha256"] == passage.version.source_sha256
    assert response.headers["x-legal-generation-id"] == generation
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["content-security-policy"] == "sandbox; default-src 'none'"
    assert all(value.isascii() for value in response.headers.values())  # Unicode snapshot is not an HTTP header.


def test_original_links_keep_exact_generation_when_active_changes(original_source):
    store, passage, first, pdf, client = original_source
    second_pdf = pdf_bytes(b"second")
    second_source = hashlib.sha256(second_pdf).hexdigest()
    second = publish_inventory(store, snapshot_id=passage.snapshot_id,
        passages=[replace(passage, version=replace(passage.version, id="v2", source_sha256=second_source))],
        relations=[], originals={second_source: second_pdf})
    assert client.get("/legal-sources/active").json()["generation_id"] == second.reference.id
    assert client.get(url(first) + "/original").content == pdf
    assert client.get(url(second.reference.id) + "/original").content == second_pdf

    class SwitchDuringRead:
        def resolve(self, identity):
            return store.resolve(identity)

        def read(self, identity, name):
            store.activate(second.reference.id)
            return store.read(identity, name)

    response = client_for(SwitchDuringRead()).get(url(first) + "/original")
    assert response.status_code == 200
    assert response.content == pdf
    assert response.headers["x-legal-generation-id"] == first


@pytest.mark.parametrize("fault", ["corrupt", "missing", "external_symlink"])
def test_committed_original_integrity_never_becomes_unavailable_or_external(original_source, tmp_path, fault):
    store, passage, generation, pdf, client = original_source
    path = store.generations / generation / ("source-" + passage.version.source_sha256 + ".pdf")
    if fault == "corrupt":
        path.write_bytes(pdf + b" ")
    elif fault == "missing":
        path.unlink()
    else:
        outside = tmp_path / "external.pdf"
        outside.write_bytes(pdf)
        path.unlink()
        path.symlink_to(outside)
    for endpoint in [url(generation), url(generation) + "/original"]:
        response = client.get(endpoint)
        assert response.status_code == 409
        assert str(store.root) not in response.text
        assert pdf not in response.content


@pytest.mark.parametrize("fault", ["changed", "missing", "wrong_type"])
def test_original_final_read_checked_again_after_valid_inventory(original_source, monkeypatch, fault):
    store, _, generation, pdf, client = original_source
    endpoint = url(generation) + "/original"
    assert client.get(endpoint).content == pdf
    original_read = store.read
    reads = 0

    def mutate_final_read(identity, name):
        nonlocal reads
        if name.endswith(".pdf"):
            reads += 1
            if reads == 2:  # The first PDF read validates the inventory; this is the route's final read.
                if fault == "missing":
                    raise FileNotFoundError("synthetic final read loss")
                return bytearray(pdf) if fault == "wrong_type" else pdf + b" "
        return original_read(identity, name)

    monkeypatch.setattr(store, "read", mutate_final_read)
    assert client.get(endpoint).status_code == 409


def test_original_route_cannot_select_paths_sources_or_other_passages(original_source):
    _, _, generation, pdf, client = original_source
    endpoint = url(generation) + "/original"
    assert client.get(endpoint + "?path=/etc/passwd&source=https://example.invalid/x").content == pdf
    assert client.get(url(generation, "missing") + "/original").status_code == 404
    for identity in ["..%2F..%2Fetc%2Fpasswd", "%2Fetc%2Fpasswd"]:
        assert client.get(url(generation, identity) + "/original").status_code in (404, 422)
    assert client.get(url("f" * 64) + "/original").status_code == 404


def test_resealed_original_descriptor_path_rejected_before_read(original_source):
    store, passage, generation, pdf, client = original_source
    body = json.loads(store.read(generation, ARTIFACT))
    body["original_files"][0]["artifact_name"] = "../external.pdf"
    reference = store.publish(passage.snapshot_id, {
        ARTIFACT: json.dumps(body).encode(), "source-" + passage.version.source_sha256 + ".pdf": pdf,
    })
    assert client.get(url(reference.id) + "/original").status_code == 409


def test_other_source_without_pdf_does_not_inherit_original_availability(original_source):
    store, passage, _, pdf, client = original_source
    other_pdf = pdf_bytes(b"not-published")
    other = replace(passage, id="other", version=replace(passage.version, id="other-version",
        source_sha256=hashlib.sha256(other_pdf).hexdigest()))
    result = publish_inventory(store, snapshot_id=passage.snapshot_id, passages=[passage, other], relations=[],
                               originals={passage.version.source_sha256: pdf})
    body = client.get(url(result.reference.id, "other")).json()
    assert body["original_file_available"] is False
    assert body["original_file_url"] is None
    assert client.get(url(result.reference.id, "other") + "/original").status_code == 404
    assert client.get(url(result.reference.id) + "/original").content == pdf


def test_original_relative_url_escapes_id_without_becoming_query_or_fragment(original_source):
    store, passage, _, pdf, client = original_source
    changed = replace(passage, id="p ?#é")
    result = publish_inventory(store, snapshot_id=passage.snapshot_id, passages=[changed], relations=[],
                               originals={passage.version.source_sha256: pdf})
    path = url(result.reference.id, "p%20%3F%23%C3%A9")
    body = client.get(path).json()
    assert body["original_file_url"] == path + "/original"
    assert client.get(body["original_file_url"]).content == pdf
