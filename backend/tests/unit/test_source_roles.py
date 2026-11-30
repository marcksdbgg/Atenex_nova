"""Source roles: assigned at ingestion (upload, import, folder rules, sidecar manifest), backfilled with PATCH, read by
retrieval from the document row and demoted by the profile's or the configured roles."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlmodel import SQLModel

from atenex_nova.application.orchestrators.retrieval_orchestrator import (
    RetrievalOrchestrator,
    SearchHit,
)
from atenex_nova.application.policies.source_role_policy import (
    SourceRoleRule,
    glob_matches,
    normalize_role,
    parse_manifest,
    resolve_role,
)
from atenex_nova.application.services.document_service import DocumentService
from atenex_nova.application.services.import_session_service import ImportSessionService
from atenex_nova.domain.entities.collection import Collection
from atenex_nova.domain.value_objects.identifiers import new_id
from atenex_nova.infrastructure.db.models import tables as _tables  # noqa: F401
from atenex_nova.infrastructure.db.repositories.sql_collection_repo import SqlCollectionRepository
from atenex_nova.infrastructure.db.repositories.sql_document_repo import SqlDocumentRepository
from atenex_nova.infrastructure.db.repositories.sql_job_repo import SqlJobRepository

# --- policy ----------------------------------------------------------------------------------------------------------


def test_globs_match_relative_posix_paths():
    assert glob_matches("manuales/**", "manuales/a/b.pdf")
    assert glob_matches("**/*.pdf", "x.pdf") and glob_matches("**/*.pdf", "a/b/x.pdf")
    assert glob_matches("*.txt", "a.txt") and not glob_matches("*.txt", "dir/a.txt")
    assert glob_matches("normas/ley-?.pdf", "normas/ley-1.pdf")


def test_manifests_rules_and_precedence():
    json_manifest = parse_manifest("atenex-sources.json", '{"normas/ley.pdf": "primary", "guias/*": "manual"}')
    list_manifest = parse_manifest("atenex-sources.json", '[{"path": "a.pdf", "role": "primary"},'
                                                          ' {"glob": "b/**", "role": "manual"}]')
    csv_manifest = parse_manifest("atenex-sources.csv", "path,role\nnormas/ley.pdf, primary \nguias/*,manual\n")
    for manifest in (json_manifest, csv_manifest):
        assert manifest.role_for("normas/ley.pdf") == "primary"
        assert manifest.role_for("guias/x.pdf") == "manual"
        assert manifest.role_for("otros/x.pdf") is None
    assert list_manifest.role_for("b/c/d.pdf") == "manual"
    rules = [SourceRoleRule("normas/**", "tutorial")]
    assert resolve_role("normas/ley.pdf", rules=rules, manifest=json_manifest) == "tutorial"  # request rules first
    assert resolve_role("guias/x.pdf", rules=rules, manifest=json_manifest) == "manual"
    assert resolve_role("otros/x.pdf", rules=rules, manifest=json_manifest) == ""
    with pytest.raises(ValueError):
        parse_manifest("atenex-sources.csv", "solo-una-columna\n")


def test_roles_are_validated_labels():
    assert normalize_role("  manual ") == "manual" and normalize_role(None) == ""
    with pytest.raises(ValueError):
        normalize_role("x" * 81)
    with pytest.raises(ValueError):
        normalize_role("a\nb")


# --- ingestion ---------------------------------------------------------------------------------------------------------


@pytest.fixture
async def session_factory(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'roles.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    yield factory
    await engine.dispose()


@pytest.mark.asyncio
async def test_folder_import_assigns_roles_from_rules_and_manifest_and_skips_the_manifest(session_factory, tmp_path):
    folder = tmp_path / "corpus"
    (folder / "normas").mkdir(parents=True)
    (folder / "guias").mkdir()
    (folder / "normas" / "ley.txt").write_text("ley", encoding="utf-8")
    (folder / "guias" / "guia.txt").write_text("guia", encoding="utf-8")
    (folder / "otro.txt").write_text("otro", encoding="utf-8")
    (folder / "atenex-sources.json").write_text('{"normas/ley.txt": "primary", "guias/*": "manual"}',
                                                encoding="utf-8")
    async with session_factory() as session:
        collection_id = new_id()
        await SqlCollectionRepository(session).create(Collection(id=collection_id, name="Roles"))
        doc_service = DocumentService(SqlDocumentRepository(session), SqlJobRepository(session))
        import_service = ImportSessionService(session, doc_service)
        record, documents = await import_service.import_local_folder(
            collection_id=collection_id, source_folder=str(folder),
            source_roles=[SourceRoleRule("otro.txt", "tutorial")])
        await session.commit()
        roles = {document.collection_path: document.source_role for document in documents}
        assert roles == {"guias/guia.txt": "manual", "normas/ley.txt": "primary", "otro.txt": "tutorial"}
        items = await import_service.list_items(record.id, limit=10)
        manifest_item = next(item for item in items if item.relative_path == "atenex-sources.json")
        assert manifest_item.status == "skipped" and manifest_item.error == "source_role_manifest"
        stored = await SqlDocumentRepository(session).get_by_id(documents[0].id)
        assert stored is not None and stored.source_role == roles[stored.collection_path]

        # re-importing a ready document with a new role updates the role only
        first = await doc_service.register_local(collection_id=collection_id,
                                                 source_path=str(folder / "otro.txt"), source_role="manual")
        assert first.source_role == "manual"
        cleared = await doc_service.set_source_role(first.id, None)
        assert cleared.source_role == ""


@pytest.mark.asyncio
async def test_upload_import_and_patch_endpoints_carry_the_role(session_factory, tmp_path):
    from atenex_nova.dependencies import get_blob_store
    from atenex_nova.infrastructure.db.session import get_session
    from atenex_nova.infrastructure.files.blob_store import BlobStore
    from atenex_nova.main import create_app

    async def override_session():
        async with session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    async with session_factory() as session:
        collection_id = new_id()
        await SqlCollectionRepository(session).create(Collection(id=collection_id, name="API"))
        await session.commit()
    source = tmp_path / "norma.txt"
    source.write_text("texto de la norma", encoding="utf-8")
    app = create_app()
    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_blob_store] = lambda: BlobStore(tmp_path / "uploads")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        uploaded = await client.post(f"/collections/{collection_id}/documents",
                                     files={"file": ("guia.txt", b"una guia", "text/plain")},
                                     data={"source_role": "manual"})
        imported = await client.post(f"/collections/{collection_id}/documents/import",
                                     json={"source_path": str(source), "source_role": "primary"})
        patched = await client.patch(f"/documents/{imported.json()['id']}", json={"source_role": "derogated"})
        fetched = await client.get(f"/documents/{imported.json()['id']}")
        listed = await client.get(f"/collections/{collection_id}/documents")
        invalid = await client.patch(f"/documents/{imported.json()['id']}", json={"source_role": "a\nb"})
        missing = await client.patch("/documents/nope", json={"source_role": "x"})
    assert uploaded.status_code == 201 and uploaded.json()["source_role"] == "manual"
    assert imported.status_code == 201 and imported.json()["source_role"] == "primary"
    assert patched.status_code == 200 and patched.json()["source_role"] == "derogated"
    assert fetched.json()["source_role"] == "derogated"
    assert {d["source_role"] for d in listed.json()} == {"manual", "derogated"}
    assert invalid.status_code == 422 and missing.status_code == 404


# --- retrieval ---------------------------------------------------------------------------------------------------------


def _hit(i: int, document_id: str, role: str | None = None) -> SearchHit:
    return SearchHit(id=f"h{i}", source_type="chunk", source_id=f"c{i}", document_id=document_id, title="",
                     snippet=f"pasaje distinto número {i} con texto propio y suficiente", score=1.0 - i / 100,
                     rank=i, metadata={"source_role": role} if role else {})


def test_profile_roles_apply_when_no_roles_are_configured():
    orchestrator = RetrievalOrchestrator.__new__(RetrievalOrchestrator)
    orchestrator._settings = SimpleNamespace(retrieval_near_duplicate_jaccard=None, retrieval_demoted_source_roles=[],
                                             retrieval_role_shift=5, evidence_profile="legal-pe")
    from atenex_nova.application.policies.evidence_profiles import get_profile

    demoted = sorted(get_profile("legal-pe").demoted_roles)
    assert demoted and orchestrator._post_processing_enabled()
    hits = [_hit(1, "d1", demoted[0])] + [_hit(i, f"d{i}") for i in range(2, 9)]
    assert [h.source_id for h in orchestrator._post_process_hits(hits)].index("c1") == 5
    generic = RetrievalOrchestrator.__new__(RetrievalOrchestrator)
    generic._settings = SimpleNamespace(retrieval_near_duplicate_jaccard=None, retrieval_demoted_source_roles=[],
                                        retrieval_role_shift=5, evidence_profile="generic-es")
    assert not generic._post_processing_enabled()  # the generic profile demotes nothing


def test_legal_manifest_tool_maps_inventory_roles_to_files_by_sha256(tmp_path):
    import hashlib
    import json

    from atenex_nova.application.policies.source_role_policy import load_manifest
    from atenex_nova.legal_evidence.application.source_role_manifest import (
        manifest_for_folder,
        roles_by_source,
    )
    from atenex_nova.legal_evidence.domain.models import InstrumentVersion, LegalPassage

    folder = tmp_path / "corpus"
    (folder / "normas").mkdir(parents=True)
    (folder / "normas" / "ley.pdf").write_bytes(b"ley")
    (folder / "manual.pdf").write_bytes(b"manual")
    (folder / "sin-rol.pdf").write_bytes(b"otro")

    def passage(pid: str, data: bytes, role: str) -> LegalPassage:
        sha = hashlib.sha256(data).hexdigest()
        return LegalPassage(pid, "snap", "gen", InstrumentVersion(f"v-{pid}", "i", sha, authority_role=role),
                            "x", 0, 4, "abcd")

    roles = roles_by_source([passage("a", b"ley", "primary"), passage("b", b"manual", "secondary"),
                             passage("c", b"otro", "unknown")])
    manifest = manifest_for_folder(folder, roles)
    assert manifest == {"manual.pdf": "secondary", "normas/ley.pdf": "primary"}
    (folder / "atenex-sources.json").write_text(json.dumps(manifest), encoding="utf-8")
    loaded = load_manifest(folder)
    assert loaded is not None and loaded.role_for("normas/ley.pdf") == "primary"
    with pytest.raises(ValueError, match="conflicting"):
        roles_by_source([passage("a", b"ley", "primary"), passage("b", b"ley", "secondary")])
