"""Read passages from a server-configured, authenticated legal generation.

Research extension: composed only by ``atenex_nova.legal_evidence.live_app``; the product app
(``atenex_nova.main.create_app``) does not expose ``/legal-sources``.
"""

import hashlib
from dataclasses import asdict
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Path, Response
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from atenex_nova.legal_evidence.application.verify_response_citations import (
    verify_response_citations,
)
from atenex_nova.legal_evidence.domain.generation_store import GenerationStore
from atenex_nova.legal_evidence.domain.models import LegalEvidenceBundle, LegalPassage
from atenex_nova.legal_evidence.domain.response import DraftCitation, ResponseClaim, ResponseDraft
from atenex_nova.legal_evidence.infrastructure.json_inventory import (
    PublishedLegalInventory,
    load_active_inventory,
    load_inventory,
)

GenerationId = Annotated[str, Path(pattern=r"^[a-f0-9]{64}$")]
_LOCATOR = "citation-locator"


class CitationLocatorRequest(BaseModel):
    """A literal quotation to locate inside one identified passage. Nothing is stored."""

    model_config = ConfigDict(extra="forbid")

    quote: str = Field(min_length=1, max_length=20000)
    allow_whitespace: StrictBool = False


def _original_url(generation_id: str, passage_id: str) -> str:
    return f"/legal-sources/generations/{generation_id}/passages/{quote(passage_id, safe='')}/original"


def create_router(store: GenerationStore | None = None) -> APIRouter:
    """Composition receives a trusted store; requests cannot select disk roots."""
    router = APIRouter(prefix="/legal-sources", tags=["legal-sources"])

    def inventory(generation_id: str | None = None) -> PublishedLegalInventory:
        if store is None:
            raise HTTPException(503, detail="Legal source store is not configured")
        try:
            if generation_id is None:
                return load_active_inventory(store)
            return load_inventory(store, store.resolve(generation_id))
        except FileNotFoundError as exc:
            raise HTTPException(404, detail="Legal generation is unavailable") from exc
        except (ValueError, KeyError, TypeError, OSError) as exc:
            # Never return an unverified passage or expose internal filesystem paths.
            raise HTTPException(409, detail="Legal generation could not be verified") from exc

    @router.get("/active")
    def active(response: Response) -> dict[str, Any]:
        published = inventory()
        response.headers["Cache-Control"] = "no-store"
        return {"snapshot_id": published.reference.snapshot_id,
                "generation_id": published.reference.id,
                "passage_count": len(published.passages),
                "relation_count": len(published.relations)}

    def sources(published: PublishedLegalInventory, response: Response) -> dict[str, Any]:
        """Group the verified inventory by original source file. Titles are not in the inventory."""
        originals = {o.source_sha256 for o in published.original_files}
        owner = {p.id: p.version.source_sha256 for p in published.passages}
        rows: dict[str, dict[str, Any]] = {}
        for item in sorted(published.passages, key=lambda p: (p.version.source_sha256, p.start, p.id)):
            source = item.version.source_sha256
            row = rows.setdefault(source, {
                "source_sha256": source, "document_id": None, "title": None,
                "title_status": "not_recorded_in_inventory", "instrument_ids": set(), "version_ids": set(),
                "extraction_ids": set(), "passage_count": 0, "relation_count": 0,
                "page_start": None, "page_end": None, "first_passage_id": item.id,
                "original_file_available": source in originals,
                "original_file_url": _original_url(published.reference.id, item.id) if source in originals else None})
            row["passage_count"] += 1
            row["instrument_ids"].add(item.version.instrument_id)
            row["version_ids"].add(item.version.id)
            row["extraction_ids"].add(item.extraction_id)
            if item.page_start is not None and item.page_end is not None:
                row["page_start"] = item.page_start if row["page_start"] is None else min(row["page_start"], item.page_start)
                row["page_end"] = item.page_end if row["page_end"] is None else max(row["page_end"], item.page_end)
        for relation in published.relations:
            rows[owner[relation.source_id]]["relation_count"] += 1
        for row in rows.values():
            for key in ("instrument_ids", "version_ids", "extraction_ids"):
                row[key] = sorted(row[key])
            # A documentary window without an identified instrument has no document identity to offer.
            if len(row["instrument_ids"]) == 1 and row["instrument_ids"][0] != "unknown":
                row["document_id"] = row["instrument_ids"][0]
        response.headers["Cache-Control"] = "no-store"
        return {"snapshot_id": published.reference.snapshot_id, "generation_id": published.reference.id,
                "source_count": len(rows), "passage_count": len(published.passages),
                "relation_count": len(published.relations), "page_bounds_scope": "union_of_passages",
                "sources": [rows[key] for key in sorted(rows)]}

    @router.get("/active/sources")
    def active_sources(response: Response) -> dict[str, Any]:
        return sources(inventory(), response)

    @router.get("/generations/{generation_id}/sources")
    def generation_sources(generation_id: GenerationId, response: Response) -> dict[str, Any]:
        return sources(inventory(generation_id), response)

    def select(generation_id: str, passage_id: str) -> tuple[PublishedLegalInventory, LegalPassage]:
        published = inventory(generation_id)
        selected = next((p for p in published.passages if p.id == passage_id), None)
        if selected is None:
            raise HTTPException(404, detail="Passage is absent from the requested generation")
        return published, selected

    @router.get("/generations/{generation_id}/passages/{passage_id}")
    def passage(generation_id: GenerationId, passage_id: str, response: Response) -> dict[str, Any]:
        published, selected = select(generation_id, passage_id)
        available = any(o.source_sha256 == selected.version.source_sha256 for o in published.original_files)
        response.headers["Cache-Control"] = "no-store"
        return {"passage": jsonable_encoder(asdict(selected)),
                "offset_unit": "unicode_code_point",
                "page_bounds_scope": "passage_only",
                "legal_correctness": "not_evaluated",
                "source_image_available": False,
                "original_file_available": available,
                "original_file_url": _original_url(generation_id, passage_id) if available else None}

    @router.post("/generations/{generation_id}/passages/{passage_id}/citation-locator")
    def locate(generation_id: GenerationId, passage_id: str, body: CitationLocatorRequest,
               response: Response) -> dict[str, Any]:
        """Locate a literal quote in one verified passage. Read-only; no claim is judged."""
        published, selected = select(generation_id, passage_id)
        # Reuse the audited verifier on a one-passage bundle so status rules cannot diverge.
        bundle = LegalEvidenceBundle(_LOCATOR, selected.snapshot_id, selected.generation_id, None, None,
                                     (selected,), (), (), "none", 1, 0)
        draft = ResponseDraft(_LOCATOR, bundle.content_hash, "", (
            ResponseClaim(_LOCATOR, _LOCATOR, (DraftCitation(selected.id, body.quote),)),))
        check = verify_response_citations(draft, bundle, allow_whitespace=body.allow_whitespace)
        citation = check.claims[0].citations[0]
        available = any(o.source_sha256 == selected.version.source_sha256 for o in published.original_files)
        response.headers["Cache-Control"] = "no-store"
        return {"snapshot_id": published.reference.snapshot_id, "generation_id": published.reference.id,
                "passage_id": selected.id, "anchor_status": citation.status,
                "whitespace_equivalence_enabled": check.whitespace_equivalence_enabled,
                "locations": [asdict(location) for location in citation.locations],
                "offset_unit": "unicode_code_point", "offsets_relative_to": "source_extraction",
                "passage_start": selected.start, "passage_end": selected.end,
                "page_start": selected.page_start, "page_end": selected.page_end,
                "page_bounds_scope": "passage_only", "quote_page_geometry_available": False,
                "semantic_support": "not_evaluated", "legal_correctness": check.legal_correctness,
                "original_file_available": available,
                "original_file_url": _original_url(generation_id, passage_id) if available else None}

    @router.get("/generations/{generation_id}/passages/{passage_id}/original")
    def original(generation_id: GenerationId, passage_id: str) -> Response:
        published, selected = select(generation_id, passage_id)
        descriptor = next((o for o in published.original_files
                           if o.source_sha256 == selected.version.source_sha256), None)
        if descriptor is None:
            raise HTTPException(404, detail="Original file is not published for this passage")
        if store is None:
            raise HTTPException(503, detail="Legal source store is not configured")
        try:
            data = store.read(published.reference.id, descriptor.artifact_name)
            if (not isinstance(data, bytes) or len(data) != descriptor.byte_length
                    or not data.startswith(b"%PDF-")
                    or hashlib.sha256(data).hexdigest() != descriptor.source_sha256):
                raise ValueError("Original file changed during read")
        except (ValueError, KeyError, TypeError, OSError) as exc:
            raise HTTPException(409, detail="Original file could not be verified") from exc
        return Response(data, media_type="application/pdf", headers={
            "Content-Disposition": f'inline; filename="{descriptor.artifact_name}"',
            "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox; default-src 'none'",
            "X-Content-SHA256": descriptor.source_sha256,
            "X-Legal-Source-SHA256": descriptor.source_sha256,
            "X-Legal-Generation-ID": published.reference.id,
        })

    return router
