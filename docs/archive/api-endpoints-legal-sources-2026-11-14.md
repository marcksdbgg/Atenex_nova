# API Endpoints — legal source generations (Historical, archived 2026-11-14)

Estado: **Historical**. Sección retirada de [docs/api-endpoints.md](../api-endpoints.md) cuando el router legal salió
de la composición del producto (`atenex_nova.main.create_app`). Las rutas siguen existiendo como extensión de
investigación compuesta por `atenex_nova.legal_evidence.live_app` (`create_legal_app(store)`,
`create_live_app()`); la app de producto devuelve 404 en `/legal-sources/*`.

Texto original de la sección:

## Legal source generations

**Implemented** in the main app factory. The server supplies
`create_app(legal_evidence_store=store)`; the default unconfigured store returns
503. Requests cannot choose filesystem roots or activate generations.

| Method | Route | Purpose |
|---|---|---|
| GET | `/legal-sources/active` | Identify the verified active snapshot/generation and inventory counts |
| GET | `/legal-sources/generations/{generation_id}/passages/{passage_id}` | Read the identified version and original extraction offsets in the requested generation |
| GET | `/legal-sources/generations/{generation_id}/passages/{passage_id}/original` | Read the optional original PDF bytes published in that same generation |
| GET | `/legal-sources/active/sources` | List the original sources of the verified active generation with passage, relation and page counts |
| GET | `/legal-sources/generations/{generation_id}/sources` | List the sources of one requested generation (stable historical link) |
| POST | `/legal-sources/generations/{generation_id}/passages/{passage_id}/citation-locator` | Locate a literal quote inside one verified passage: anchor status, extraction offsets, passage page bounds and original link |

Unknown generations/passages and unpublished originals return 404; integrity
failures return a generic 409. Generation IDs are lowercase SHA256. Passage JSON
includes `original_file_available` and a relative `original_file_url` when present;
offsets use Unicode code points and page bounds describe the passage, without
quote geometry or rendered page images. PDF responses verify the final bytes and
use a safe hash filename, `no-store`, `nosniff` and sandbox CSP headers.

The source list groups the inventory by `source_sha256`. The inventory records no
titles, so `title` is null with `title_status: "not_recorded_in_inventory"`;
`document_id` is the instrument identity only when it is single and known. The
citation locator is read-only (`{"quote": str, "allow_whitespace": bool}`) and
reuses the citation verifier: `exact`, `whitespace_only`, `ambiguous` (every
occurrence returned) or `invalid_quote`. It never repairs words, numbers, accents
or negations, and reports `semantic_support` and `legal_correctness` as
`not_evaluated`. Page bounds remain those of the passage.

Schema 1 remains readable; schema 2 adds optional originals bound to source hashes
and generation artifacts. Reading a historical generation never follows a later
active pointer. Original byte identity does not certify PDF structure, extraction
fidelity, legal validity or claim support. Offline API readback of the four local
originals is **Verified**; live store configuration, browser viewer and integration
with generated legal answers remain **Planned**.

