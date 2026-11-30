# API Endpoints

Estado del contrato: **Implemented**. La evidencia anterior de release es
**Historical** hasta una revalidación completa.

This document catalogs the current public HTTP surface exposed by the document RAG
backend. It is separate from the Repo Context MCP contract in
[mcp-tools.md](mcp-tools.md); MCP tools are not exposed implicitly as HTTP endpoints.

## Notes

- The FastAPI app is created in [backend/atenex_nova/main.py](../backend/atenex_nova/main.py).
- Routers live under [backend/atenex_nova/presentation/api/routers](../backend/atenex_nova/presentation/api/routers).
- The endpoint set below is derived from the current FastAPI OpenAPI schema, not from the roadmap.
- Drift between this document and the generated OpenAPI route set is guarded by [backend/tests/unit/test_openapi_documentation_contract.py](../backend/tests/unit/test_openapi_documentation_contract.py).


## Health

| Method | Route | Purpose |
|---|---|---|
| GET | `/health` | Return basic service status |
| GET | `/health/dependencies` | Probe local runtime dependencies and expose fallbacks, including embeddings and neural reranker readiness (the `passage_reranker` entry replaces the legacy reranker when `ATENEX_PASSAGE_RERANKER` is on) |

## Collections

| Method | Route | Purpose |
|---|---|---|
| POST | `/collections` | Create a collection |
| GET | `/collections` | List collections |
| GET | `/collections/{collection_id}` | Fetch one collection |
| GET | `/collections/{collection_id}/pipeline-status` | Real pipeline/job counts for a collection |
| GET | `/collections/{collection_id}/import-sessions` | List durable import sessions for a collection |
| POST | `/collections/{collection_id}/import-sessions` | Start a durable import session (upload batch) |
| PATCH | `/collections/{collection_id}` | Update collection metadata and profiles |
| DELETE | `/collections/{collection_id}` | Delete a collection and cleanup derived artifacts |
| GET | `/collections/{collection_id}/documents` | List collection documents with pagination and optional status filter |
| POST | `/collections/{collection_id}/documents` | Upload a file into the collection |
| POST | `/collections/{collection_id}/documents/import` | Register a local file path as a document |
| POST | `/collections/{collection_id}/documents/import-folder` | Import a local folder into the collection |
| POST | `/collections/{collection_id}/rebuild` | Requeue the collection rebuild pipeline |
| POST | `/collections/{collection_id}/rebuild-memory` | Rebuild the bounded collection-level summary from current `READY` document summaries without reparsing files |
| POST | `/collections/{collection_id}/resume-ingestion` | Resume interrupted/failed document ingestion for a collection |

## Import Sessions

| Method | Route | Purpose |
|---|---|---|
| GET | `/import-sessions/{session_id}` | Fetch one import session summary |
| GET | `/import-sessions/{session_id}/items` | List items recorded for an import session |
| POST | `/import-sessions/{session_id}/finalize` | Mark an import session as completed |

## Chats

| Method | Route | Purpose |
|---|---|---|
| POST | `/chats` | Create a new chat session for a collection |
| GET | `/collections/{collection_id}/chats` | List all chats for a collection |
| GET | `/chats/{chat_id}/messages` | Get the message history of a chat |
| DELETE | `/chats/{chat_id}` | Delete a chat and all its messages |

## Documents

| Method | Route | Purpose |
|---|---|---|
| GET | `/documents/{document_id}` | Fetch one document |
| PATCH | `/documents/{document_id}` | Backfill or clear the document's `source_role` (`{"source_role": "manual"}`; `null` or `""` clears it); read by retrieval at query time, no re-ingestion |
| GET | `/documents/{document_id}/nodes` | List structural nodes for the document |
| GET | `/documents/{document_id}/structure` | Alias for the structural nodes endpoint used by the document inspector |
| GET | `/documents/{document_id}/chunks` | List persisted retrieval chunks for the document |
| GET | `/documents/{document_id}/propositions` | List persisted propositions extracted from the document |
| GET | `/documents/{document_id}/pages/{page_number}` | Fetch one visual page payload for the document |


## Legal source generations (research extension)

**Implemented** outside the product app. `atenex_nova.main.create_app()` is corpus-generic and does not expose
`/legal-sources/*` (404). The legal research extension composes the product app plus the legal source router in
`atenex_nova.legal_evidence.live_app` (`create_legal_app(store)`; `uvicorn --factory
atenex_nova.legal_evidence.live_app:create_live_app` reads `ATENEX_LEGAL_*` and returns 503 when unconfigured).
Its six read-only routes and their contract are archived, unchanged, in
[archive/api-endpoints-legal-sources-2026-11-14.md](archive/api-endpoints-legal-sources-2026-11-14.md).

## Queries

| Method | Route | Purpose |
|---|---|---|
| GET | `/queries/history` | Show recent queries and answer metadata for a collection |
| POST | `/queries/search` | Run retrieval only and return ranked hits |
| POST | `/queries/answer` | Run retrieval plus answer synthesis |

### Search Response

The search endpoint returns:

- query metadata
- route mode
- intent and language
- total hits
- ranked evidence items

Evidence metadata is compact by default: full `source_text`/`raw_text` is not copied
into each HTTP item; the response keeps navigation/provenance fields and the original
character count.

### Answer Response

The answer endpoint returns:

- answer text
- verdict
- grounding score
- verification issues and claim/citation audit trace
- citations
- supporting evidence items

Sentence-id contract (`ATENEX_ANSWER_CITATION_CONTRACT=sentence_ids`; **Implemented** 2026-11-14, same fields on
`GET /answers/{answer_id}` through one shared mapper):

- each citation adds `quote` (literal sentences copied by Atenex; `snippet` equals it), `claim_index`,
  `sentence_ids` (e.g. `["p2.s3"]`), `anchor` (`exact`, `whitespace_only`, `absent`, ...) and `source_id`
  (evidence unit, e.g. chunk id). `char_start`/`char_end` are offsets of the quote in that unit's text. Marker
  citations leave these fields `null`/empty;
- `claims`: `[{index, text, citation_count, anchored}]` as shown (after `enforce`), or `null` for marker answers;
- `verification` (when `ATENEX_ANSWER_VERIFICATION` is `report` or `enforce`): `{mode, decision
  (answer|qualified|abstain), anchored_claim_ratio, claims, anchored_claims, reasons, discrepancies, insufficiency}`.
  The decision also sets `verdict` and `verification_issues` (`insufficient_evidence`, `unanchored_claims`,
  `strong_numeric_mismatch`, `source_discrepancy`, `insufficiency_declared`); it is structural, not a correctness
  judgement;
- `prompt_version` is `answer-v2-sentence-ids`; `evidence_trace.evidence_budget` records packing, budget and
  utilisation.

## Answers

| Method | Route | Purpose |
|---|---|---|
| GET | `/answers/{answer_id}` | Fetch a stored answer with citations and evidence |
| GET | `/answers/{answer_id}/export/markdown` | Export an answer as Markdown |
| GET | `/answers/{answer_id}/export/pdf` | Export an answer as PDF |

## Jobs

| Method | Route | Purpose |
|---|---|---|
| GET | `/jobs` | List jobs with pagination |
| GET | `/jobs/{job_id}` | Fetch one job |

## Observability

| Method | Route | Purpose |
|---|---|---|
| GET | `/observability/audit` | List recent audit entries, or filter by entity or run id |
| GET | `/observability/documents/{document_id}/evidence` | Fetch a document-centered evidence bundle |

## Evaluation

| Method | Route | Purpose |
|---|---|---|
| GET | `/evaluation/datasets` | List available datasets |
| POST | `/evaluation/runs` | Run an evaluation against a collection and dataset |
| GET | `/evaluation/runs` | List evaluation runs |
| GET | `/evaluation/runs/{run_id}` | Fetch an evaluation run |
| GET | `/evaluation/reports/{run_id}` | Fetch the report for a run |

## Request Patterns

### Collection document listing

The backend supports `offset`, `limit`, and `status` parameters on the collection document listing endpoint. The frontend uses these parameters to fetch a full inventory when needed.

### Query history

The backend expects `collection_id` and accepts `limit` as query parameters on `/queries/history`.

### File uploads

Uploads use `multipart/form-data` with the file payload and optional `collection_path`, `display_title`,
`import_session_id` and `source_role` fields.

### Source roles

`source_role` (free label, at most 80 characters, e.g. `primary_norm`, `manual`) is corpus metadata that retrieval
copies to `metadata.source_role` of every hit of the document; secondary roles (evidence profile or
`ATENEX_RETRIEVAL_DEMOTED_SOURCE_ROLES`) are moved down. It is accepted by the upload form, by
`POST .../documents/import` (`"source_role"`), and by `POST .../documents/import-folder` as
`"source_roles": [{"glob": "manuales/**", "role": "manual"}]` (first match wins) plus, unless
`"use_source_manifest": false`, a root `atenex-sources.json` (`{"path": "role"}` or `[{"path"|"glob", "role"}]`) or
`atenex-sources.csv` (`path,role`). The manifest file is skipped, not ingested. `PATCH /documents/{document_id}`
backfills or clears it. `DocumentResponse` exposes `source_role` (`""` when none). **Implemented** 2026-11-14.

### Query modes

The request body accepts routing modes such as `auto`, `exact`, `factual_local`, `multi_hop`, `global`, `argumentative`, and `visual`.

### Collection publication safety

Search and answer fail with HTTP `409` before persisting a query or calling an
embedding model when the collection cannot expose a coherent ready subset. The
typed codes are `COLLECTION_REBUILD_ACTIVE`, `COLLECTION_EMPTY`,
`COLLECTION_INDEXING` and `COLLECTION_NO_READY_DOCUMENTS`. Terminal `FAILED`
documents do not poison the ready subset, but are omitted and reported as a corpus
gap in the retrieval audit.

## Related Docs

- [docs/architecture-backend.md](architecture-backend.md)
- [docs/jobs-and-workers.md](jobs-and-workers.md)
