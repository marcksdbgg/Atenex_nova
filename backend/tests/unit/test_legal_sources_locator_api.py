"""List-sources and citation-locator routes over a verified legal generation."""

import hashlib
from dataclasses import replace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from atenex_nova.legal_evidence.domain.models import InstrumentVersion, LegalPassage, LegalRelation
from atenex_nova.legal_evidence.infrastructure.file_generation_store import FileGenerationStore
from atenex_nova.legal_evidence.infrastructure.json_inventory import ARTIFACT, publish_inventory
from atenex_nova.presentation.api.routers.legal_sources import create_router

TEXT = "🙂 No\n procede. El plazo es de 15 días. Luego: No procede."


def client_for(store=None):
    app = FastAPI()
    app.include_router(create_router(store))
    return TestClient(app)


def pdf_bytes(marker=b"source"):
    return b"%PDF-1.4\n% " + marker + b"\n%%EOF\n"


def passage(identity, source, text, start, *, instrument="law-1", pages=(2, 3)):
    return LegalPassage(identity, "snapshot-1", "staging", InstrumentVersion("v-" + source[:6], instrument, source),
                        "extraction-" + source[:6], start, start + len(text), text,
                        page_start=pages[0], page_end=pages[1])


@pytest.fixture
def published(tmp_path):
    store = FileGenerationStore(tmp_path)
    pdf = pdf_bytes()
    with_original = hashlib.sha256(pdf).hexdigest()
    other = "b" * 64
    passages = [passage("p1", with_original, TEXT, 100, pages=(2, 3)),
                passage("p2", with_original, "Otra regla.", 400, pages=(5, 6)),
                passage("w 1", other, "Ventana documental.", 0, instrument="unknown", pages=(1, 1))]
    relations = [LegalRelation("r1", "p1", "p2", "refers_to", "p1", "No procede.", reviewed=False)]
    result = publish_inventory(store, snapshot_id="snapshot-1", passages=passages, relations=relations,
                               originals={with_original: pdf})
    return store, result.reference.id, with_original, other, pdf, client_for(store)


def locator(generation, passage_id="p1"):
    return f"/legal-sources/generations/{generation}/passages/{passage_id}/citation-locator"


def test_active_sources_lists_counts_pages_and_original_link_without_inventing_titles(published):
    _, generation, with_original, other, pdf, client = published
    response = client.get("/legal-sources/active/sources")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    body = response.json()
    assert (body["generation_id"], body["snapshot_id"]) == (generation, "snapshot-1")
    assert (body["source_count"], body["passage_count"], body["relation_count"]) == (2, 3, 1)
    assert body["page_bounds_scope"] == "union_of_passages"
    rows = {row["source_sha256"]: row for row in body["sources"]}
    assert [row["source_sha256"] for row in body["sources"]] == sorted(rows)
    first = rows[with_original]
    assert (first["passage_count"], first["relation_count"], first["page_start"], first["page_end"]) == (2, 1, 2, 6)
    assert first["document_id"] == "law-1" and first["instrument_ids"] == ["law-1"]
    assert first["version_ids"] == ["v-" + with_original[:6]] and first["first_passage_id"] == "p1"
    assert first["title"] is None and first["title_status"] == "not_recorded_in_inventory"
    assert first["original_file_available"] is True
    assert client.get(first["original_file_url"]).content == pdf
    window = rows[other]
    # An unidentified documentary window offers no document identity, title or original file.
    assert (window["document_id"], window["title"], window["passage_count"], window["relation_count"]) == (None, None, 1, 0)
    assert window["original_file_available"] is False and window["original_file_url"] is None
    assert window["first_passage_id"] == "w 1"


def test_generation_sources_keep_history_when_the_active_generation_changes(published):
    store, first, with_original, _, pdf, client = published
    second = publish_inventory(store, snapshot_id="snapshot-1", relations=[],
        passages=[passage("p9", with_original, "Texto nuevo.", 0)], originals={with_original: pdf})
    active = client.get("/legal-sources/active/sources").json()
    assert (active["generation_id"], active["source_count"], active["passage_count"]) == (second.reference.id, 1, 1)
    historical = client.get(f"/legal-sources/generations/{first}/sources").json()
    assert (historical["generation_id"], historical["source_count"], historical["passage_count"]) == (first, 2, 3)
    assert f"/generations/{first}/" in historical["sources"][0]["original_file_url"] or \
        f"/generations/{first}/" in historical["sources"][1]["original_file_url"]


def test_locator_returns_extraction_offsets_identity_page_bounds_and_original_link(published):
    store, generation, with_original, _, pdf, client = published
    response = client.post(locator(generation), json={"quote": "El plazo es de 15 días."})
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    body = response.json()
    local = TEXT.index("El plazo")
    assert body["anchor_status"] == "exact" and body["whitespace_equivalence_enabled"] is False
    assert body["locations"] == [{
        "passage_id": "p1", "snapshot_id": "snapshot-1", "generation_id": generation,
        "version_id": "v-" + with_original[:6], "source_sha256": with_original,
        "extraction_id": "extraction-" + with_original[:6], "start": 100 + local,
        "end": 100 + local + len("El plazo es de 15 días."), "original_quote": "El plazo es de 15 días.",
        "match_kind": "exact"}]
    assert (body["offset_unit"], body["offsets_relative_to"]) == ("unicode_code_point", "source_extraction")
    assert (body["passage_start"], body["passage_end"]) == (100, 100 + len(TEXT))
    assert (body["page_start"], body["page_end"], body["page_bounds_scope"]) == (2, 3, "passage_only")
    assert body["quote_page_geometry_available"] is False
    assert body["semantic_support"] == body["legal_correctness"] == "not_evaluated"
    assert body["original_file_available"] is True
    assert client.get(body["original_file_url"]).content == pdf
    assert store.active().id == generation  # locating never publishes or activates anything


def test_locator_whitespace_equivalence_is_opt_in_and_keeps_the_original_text(published):
    _, generation, _, _, _, client = published
    strict = client.post(locator(generation), json={"quote": "🙂 No procede."}).json()
    assert strict["anchor_status"] == "invalid_quote" and strict["locations"] == []
    relaxed = client.post(locator(generation), json={"quote": "🙂 No procede.", "allow_whitespace": True}).json()
    assert relaxed["anchor_status"] == "whitespace_only" and relaxed["whitespace_equivalence_enabled"] is True
    location = relaxed["locations"][0]
    assert (location["start"], location["end"], location["original_quote"]) == (100, 114, "🙂 No\n procede.")


def test_locator_reports_every_occurrence_as_ambiguous_instead_of_choosing_one(published):
    _, generation, _, _, _, client = published
    body = client.post(locator(generation), json={"quote": "No procede.", "allow_whitespace": True}).json()
    assert body["anchor_status"] == "ambiguous"
    assert [(row["match_kind"], row["original_quote"]) for row in body["locations"]] == [
        ("whitespace_only", "No\n procede."), ("exact", "No procede.")]


@pytest.mark.parametrize("quote", ["Sí procede.", "El plazo es de 10 días.", "El plazo es de 15 dias.", "   "])
def test_locator_never_repairs_negation_numbers_accents_or_blank_quotes(published, quote):
    _, generation, _, _, _, client = published
    body = client.post(locator(generation), json={"quote": quote, "allow_whitespace": True}).json()
    assert body["anchor_status"] == "invalid_quote" and body["locations"] == []
    assert body["semantic_support"] == "not_evaluated"


def test_locator_handles_passage_ids_that_need_url_escaping(published):
    _, generation, _, _, _, client = published
    body = client.post(locator(generation, "w%201"), json={"quote": "Ventana"}).json()
    assert (body["passage_id"], body["anchor_status"]) == ("w 1", "exact")
    assert body["original_file_available"] is False and body["original_file_url"] is None
    # Documented limit shared with the passage route: an identity containing "/" is not routable.
    assert client.post(locator(generation, "w%2F1"), json={"quote": "Ventana"}).status_code == 404


def test_unconfigured_default_returns_503_for_the_new_routes():
    client = client_for()
    assert client.get("/legal-sources/active/sources").status_code == 503
    assert client.get("/legal-sources/generations/" + "a" * 64 + "/sources").status_code == 503
    assert client.post(locator("a" * 64), json={"quote": "x"}).status_code == 503


def test_unknown_generation_or_passage_is_404_not_evidence_of_absent_law(published):
    _, generation, _, _, _, client = published
    assert client.get("/legal-sources/generations/" + "a" * 64 + "/sources").status_code == 404
    assert client.post(locator("a" * 64), json={"quote": "x"}).status_code == 404
    response = client.post(locator(generation, "missing"), json={"quote": "x"})
    assert response.status_code == 404
    assert response.json()["detail"] == "Passage is absent from the requested generation"


@pytest.mark.parametrize("body", [
    {}, {"quote": ""}, {"quote": 7}, {"quote": "x", "allow_whitespace": "yes"}, {"quote": "x", "allow_whitespace": 1},
    {"quote": "x", "root": "/tmp"}, {"quote": "x" * 20001}, [],
])
def test_locator_rejects_malformed_requests_at_the_boundary(published, body):
    _, generation, _, _, _, client = published
    assert client.post(locator(generation), json=body).status_code == 422


@pytest.mark.parametrize("identity", ["invalid", "A" * 64, "f" * 65])
def test_invalid_generation_identity_is_rejected_for_the_new_routes(published, identity):
    client = published[-1]
    assert client.get(f"/legal-sources/generations/{identity}/sources").status_code == 422
    assert client.post(locator(identity), json={"quote": "x"}).status_code == 422


def test_corrupt_generation_never_lists_or_locates_unverified_text(published):
    store, generation, _, _, _, client = published
    (store.generations / generation / ARTIFACT).write_text("corrupt")
    for response in (client.get("/legal-sources/active/sources"),
                     client.get(f"/legal-sources/generations/{generation}/sources"),
                     client.post(locator(generation), json={"quote": "No procede."})):
        assert response.status_code == 409
        assert str(store.root) not in response.text and "corrupt" not in response.text


def test_locator_is_bound_to_the_requested_generation_not_the_active_one(published):
    store, first, with_original, _, pdf, client = published
    changed = "Texto distinto sin la cita."
    second = publish_inventory(store, snapshot_id="snapshot-1", relations=[],
        passages=[replace(passage("p1", with_original, changed, 100))], originals={with_original: pdf})
    assert client.post(locator(first), json={"quote": "El plazo es de 15 días."}).json()["anchor_status"] == "exact"
    current = client.post(locator(second.reference.id), json={"quote": "El plazo es de 15 días."}).json()
    assert current["anchor_status"] == "invalid_quote" and current["generation_id"] == second.reference.id
