# Backend Architecture

> Orientación actual: [Atenex como framework documental](vision-atenex.md) y
> [ADR-0008](decisions/0008-document-memory-framework.md). La especialización
> jurídica propuesta —versiones, remisiones, condiciones y evaluación por evidencia—
> está **Planned** en la [guía técnica](research/derecho/guia-tecnica.md); no se
> atribuye a los componentes existentes por el solo hecho de añadir documentación.

Estado: **Implemented** para Repo Context y para el RAG documental descrito abajo.
Repo Context fue **Verified** en la ejecución del 2026-07-31. Las correcciones del
flujo documental están **Verified** en pruebas focalizadas del checkout; un rebuild y
una revalidación de release con servicios vivos permanecen **Planned**.

This guide documents the current backend implementation of Atenex Nova as it exists
in the repository today. The product now has two explicitly separate bounded
contexts:

- the document-memory/RAG packages: the maintained implementation supporting the
  main Atenex framework direction.
- `repo_context`: a code-repository specialization with its own domain, application,
  infrastructure and presentation packages.

The implemented Repo Context architecture is documented in
[architecture-repo-context.md](architecture-repo-context.md). Its sidecar database
must not reuse the document RAG tables or entities.

### Legal evidence contracts — implementation in progress

`atenex_nova.legal_evidence` introduces immutable source/version/passage identities,
separate valid and recorded time intervals, reviewed relations and deterministic
bundles. Its application builder expands references with node/depth/token bounds,
reports missing or unreviewed targets and dependencies excluded by packing, and
preserves uncertain temporal scope. Calendar compatibility is not a legal
applicability decision. `TemporalReference` binds a named event, date and selection
basis IDs to each passage; valid-time checks never fall back to `fact_date` or
`known_at`. Different provisions can use different events. Missing bindings,
dates or selection basis remain unknown, and out-of-window evidence is retained.
The assessor uses the same binding, including for inventory passages omitted from
the pack. Basis IDs are upstream provenance, not independently validated legal
reasoning; transitory rules and favorability still require reviewed interpretation.
These contracts are **Implemented**, with focused unit
checks **Verified**. A separate local file store now publishes content-addressed
generations through staging, fsync and an atomic active pointer; hash verification,
single-writer locking, crash recovery and rollback have focused tests. It does not
commit the legacy SQL/Qdrant stores. API wiring and live SQL/Qdrant publication remain
**Planned**. The passage-token budget does not yet certify a complete generator
prompt's context limit; an adapter must measure the final serialized prompt.

`infrastructure.json_inventory` is **Implemented**. It serializes source records
without embedding the generation hash into the bytes defining that hash. After
store verification, the loader binds every passage to the same immutable reference.
Active lookup happens once, so a concurrent activation cannot mix subsequent reads.
Publication validates unique passage/relation identities, consistent definitions
for each version ID, resolved targets and reviewed relation quotes before activation.
Unknown literal targets remain unknown. Runtime types are checked before activation;
direct references are compared against a verified immutable manifest via `resolve`.
Thirty serialization/store/publication tests passed, including activation during
reading and rejection of malformed records without replacing active. This
validates local integrity, not original-source fidelity or legal applicability.
An independent audit additionally re-extracted all 976 real source spans and passed
nine adversarial rechecks after corrections. A directory-sync failure after pointer
replacement raises `ActivationDurabilityError` with the visible reference; persistence
across a crash remains uncertain. E0 writes its full output in staging, then exposes
the directory after readback and receipts succeed. Failed staging is preserved for
diagnosis and retry; power-loss durability of the final directory was not certified.

The E0 source adapter reads whole-source windows and an adjudicated documentary
subgraph without opening questions or reference answers. Flat windows keep unknown
instrument identity because a PDF may contain neighboring instruments or quoted
amendments. Reviewed anchors distinguish the modifying instrument from its quoted
CPP/DL1322 provisions. Their source-version identity remains an observed document
identity with unknown legal intervals. Local readback of 976 passages/15 relations
is **Verified**; this is not an API or SQL/Qdrant publication.

`domain.services.quote_anchor` resolves exact quotes and, when explicitly enabled,
whitespace-only rendering variants to original offsets. It returns all matches,
does not repair words/numbers/negations, and does not judge claim support. The
existing answer orchestrator has not yet been switched to this resolver. The
[dev28 experiment](research/derecho/experimento-dev28-2026-10-18.md) keeps frozen
raw-quote metrics and the later rendering diagnostic separately.

`legal_evidence.application.verify_response_citations` is **Implemented**. Its typed
`ResponseDraft` binds the query and bundle hash; the result also binds the draft's
content hash. Lookup is restricted to supplied passages and returns all original
extraction offsets with snapshot, generation, version and source identity. Multiple
occurrences remain ambiguous. Whitespace equivalence is opt-in; no words, numbers
or negations are repaired. Empty claim lists produce an unknown anchor diagnostic,
and uncited claims cannot pass it. Anchor presence never certifies semantic support,
legal correctness or coverage of claims omitted from the prose's declared list.
Passage page ranges are not reused as precise quote page coordinates. The caller
must load an authenticated bundle. Seventy-six focused tests passed on isolated
copied sources; independent review is **Verified** with 29 additional probes.
API/orchestrator integration of the verifier remains **Planned**.

`legal_evidence.application.assess_evidence` is **Implemented**. It compares an
explicit reviewed `EvidencePlan` with the full generation inventory, retrieved IDs,
packed passages, known facts and source-quality flags. It checks every complete
alternative separately, distinguishes source absence from retrieval and packing
loss, and keeps candidate conflicts unresolved. Temporal checks are opt-in for
tracks that need them; they do not establish applicability. Cross-generation plans
and altered packed passages fail explicitly. Nine perturbation tests are **Verified**.
The `covered_by_plan` result is conditional on the supplied requirements being
complete and reviewed. Requirement discovery, semantic support and live pipeline
integration remain **Planned**. Gold plans may be used for evaluation only, never
injected into the retrieval being evaluated.

### Configurable Chat Completions generation

`OpenAICompatibleAdapter` is **Implemented** and selected only with
`ATENEX_LLM_BACKEND=openai_compatible`. Set `ATENEX_LLM_URL` to the API base
including `/v1`, and `ATENEX_LLM_MODEL` to the intended pinned model. The optional
`ATENEX_LLM_API_KEY` uses a masked `SecretStr`; no credential is loaded implicitly
from another provider. Existing local defaults remain unchanged.

The adapter sends one text request, bounds total elapsed time, propagates
cancellation, and reports HTTP/protocol errors without automatic retry or fallback.
It preserves source whitespace and reported token counts; absent counts stay null.
An incomplete/refused/tool-call response raises `IncompleteGenerationError`, which
retains partial text and usage for the caller's trace. It implements the existing
`LLMGateway`; the legacy orchestrator's downstream token heuristics and semantic
verification are not replaced by this transport.

`ATENEX_LLM_TIMEOUT_SECONDS` defaults to 120. The output-budget parameter defaults
to `max_completion_tokens`; choose `ATENEX_LLM_TOKEN_PARAMETER=max_tokens` only
for a compatible endpoint requiring that parameter. Temperature and stop sequences
must be supported by the selected endpoint/model; rejection is explicit. Text-only
non-streaming output is supported; tool execution and structured schema enforcement
are outside this adapter. Contract checked against the
[Chat Completions reference](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create).

Twenty-two adapter/orchestration tests passed using mocked HTTP from the repository
root, including malformed responses, missing usage, output limits, HTTP failures,
timeouts and cancellation. A test run from `backend/` encountered an existing
`.env` with backend/fields unsupported by this checkout; the file was preserved.
Ruff passed on the four touched files; strict mypy passed on adapter and settings.
The second-family replay runner is **Implemented**; Gemma passed its initial live
request and the full replay is running. Completed semantic comparison remains
**Planned**. The offline dev28 report now covers all 252 first-generator outputs
with automated double review and adjudication; this does not wire evidence bundles
into the live API.

## Scope

The legacy backend is a modular monolith built around FastAPI, SQLAlchemy, and
worker-driven background jobs. It follows the product contract in
[docs/baseline.md](baseline.md). Current documentary-RAG evidence is in
[auditoria-rag-respuestas-sota-2026-08-02.md](auditoria-rag-respuestas-sota-2026-08-02.md);
the earlier audit remains historical through
[auditoria-completa.md](auditoria-completa.md).

## Entry Points

- API app factory: [backend/atenex_nova/main.py](../backend/atenex_nova/main.py)
- Dependency wiring: [backend/atenex_nova/dependencies.py](../backend/atenex_nova/dependencies.py)
- Worker process: [backend/atenex_nova/workers/main.py](../backend/atenex_nova/workers/main.py)
- Job runner: [backend/atenex_nova/workers/runner.py](../backend/atenex_nova/workers/runner.py)

## Layer Map

```mermaid
flowchart TB
  presentation[Presentation / FastAPI routers]
  application[Application services / orchestrators / policies]
  domain[Domain entities / VOs / repositories]
  infrastructure[Infrastructure adapters / DB / files / embeddings / Qdrant / LLM]
  workers[Background workers and job handlers]
  evaluation[Evaluation and regression]

  presentation --> application
  application --> domain
  application --> infrastructure
  workers --> application
  workers --> infrastructure
  evaluation --> application
  evaluation --> domain
```

### Presentation

The API routers live under [backend/atenex_nova/presentation/api/routers](../backend/atenex_nova/presentation/api/routers). The current public surface is:

- `health`
- `collections`
- `documents`
- `queries`
- `answers`
- `jobs`
- `observability`
- `evaluation`

Routers should call application services or repositories via dependencies. They should not reach directly into unrelated infrastructure.

### Application

Application services coordinate use cases and job orchestration:

- collection management
- document registration, import, and rebuild
- query search and answer generation
- evaluation runs
- job lifecycle operations

The current code uses thin service classes rather than a large orchestration framework. That keeps the flow easy to trace, but the orchestration boundary still matters: presentation should remain a shell around use cases, not the owner of business logic.

### Domain

The domain layer models the repository as a memory system, not a generic CRUD app. Important primitives include:

- `Collection`
- `Document`
- `DocumentNode`
- `Chunk`
- `Proposition`
- `SummaryNode`
- `RelationEdge`
- `Query`
- `Answer`
- `Citation`
- `Job`

The state enums in [backend/atenex_nova/domain/value_objects/identifiers.py](../backend/atenex_nova/domain/value_objects/identifiers.py) define the lifecycle of documents, jobs, queries, answer plans, node types, proposition kinds, and relation types.

### Infrastructure

Current infrastructure adapters include:

- SQL repositories for documents, chunks, propositions, summaries, jobs, answers, citations, queries, pipeline audit, and relations
- blob storage in [backend/atenex_nova/infrastructure/files/blob_store.py](../backend/atenex_nova/infrastructure/files/blob_store.py)
- Docling parsing
- EmbeddingGemma embeddings
- Qdrant hybrid storage
- ColPali-style visual page indexing
- LLM gateway / runtime adapters

The answer-facing Ollama adapter requests `think=false`. Current Gemma 4 builds
otherwise spend the generation budget on hidden reasoning before emitting visible
answer text; retrieval evidence and answer verification remain the responsibility
of Atenex's application layer. `QueryRoutingPolicy` matches heuristic cues as whole
words or phrases before it selects a retrieval strategy. An explicit collection
language profile overrides query-language detection. Spanish lexical tokens fold
vowel accents for queries written without diacritics while preserving `ñ`.

The repository uses SQLAlchemy async sessions and a single DB session factory, with tables created on startup by the FastAPI lifespan hook.

### Workers

Workers run as a separate process and poll pending jobs. The worker process registers handlers for ingestion, memory building, memory enrichment, rebuild, and visual indexing jobs. See [docs/jobs-and-workers.md](jobs-and-workers.md) for the full lifecycle.

### Evaluation

The evaluation layer exists as a separate concern and is surfaced through `/evaluation` endpoints. It is intended for datasets, runs, and regression-oriented scoring rather than for live user traffic.

## Runtime Flow

### 1. API startup

On startup, [main.py](../backend/atenex_nova/main.py) configures logging, creates tables, and mounts CORS plus routers.

### 2. Collection and document registration

The `collections` router creates collections and handles document upload/import. Uploads are stored under `backend/storage/uploads/{collection_id}/{document_id}/{filename}` and document metadata is persisted through the document service.

Folder imports pass through a corpus policy before hashing or registration. The
policy uses a content-format allowlist, an explicit size bound and exclusions for
administrative metadata, VCS/build/dependency paths, database/index/archive artifacts
and symlinks that leave the selected root. Import sessions persist accepted and
skipped counts plus the reason for each exclusion.

### 3. Ingestion pipeline

Document ingestion is job-driven and currently follows this chain:

1. `PARSE_DOCUMENT`
2. `NORMALIZE_DOCUMENT`
3. `SEGMENT_DOCUMENT`
4. `EMBED_DOCUMENT`
5. enrichment jobs: propositions, summaries, graph, visual pages

The parse handler resolves both current and legacy relative source paths so older
records still work when the worker CWD changes. For transcript-like text, the parser
separates envelope metadata from transcript content, recognizes SRT/inline timestamps
and propagates source offsets, temporal bounds and structural role into nodes. These
fields travel as metadata and source spans; they do not dominate embedding text.

Segmentation uses complete structural units when they fit and subdivides an oversized
unit at semantic boundaries when necessary. The current contract is a hard maximum
of 800 estimated tokens with 80 tokens of overlap. Chunk metadata retains node IDs,
heading path, pages and source spans. Embedding inputs use distinct query and document
prefixes and are bound to the `emb-v2` compatibility fingerprint.

### 4. Query and answer flow

The query subsystem first classifies the request, then chooses a routing mode, then assembles evidence from multiple sources:

- chunks
- propositions
- summaries
- visual pages when relevant

Answer generation then selects a synthesis plan, builds a prompt, calls the local LLM adapter, binds citations, computes grounding, and persists the answer.

For the maintained documentary RAG path:

- a collection publication policy fails closed while a rebuild is active, while any
  document is transitional, when the collection is empty, or when no document is
  `READY`; terminal `FAILED` documents remain an explicit corpus gap;
- every external/index hit is checked against the ready SQL inventory and rehydrated
  from canonical chunk, proposition, summary, node and document rows. Unknown IDs,
  wrong ownership and incompatible embedding fingerprints are discarded;
- repositories page through the complete collection instead of imposing a hidden
  50-document discovery limit;
- an ambiguous follow-up may incorporate a bounded recent conversation into a
  transient retrieval query while the persisted user question remains unchanged;
- `multi_hop`, `argumentative` and `global` routes can produce up to three
  deterministic facet variants in addition to the original query. Conservative
  normalization includes the benchmarked `eutanacia` → `eutanasia` correction; RRF
  fuses variants and records their provenance;
- a question mark alone does not imply `multi_hop`, and local/exact routes retain a
  direct-answer plan even when a summary appears in the evidence pack;
- transcript envelopes are removed and long chunks expose a query-centered excerpt;
  if Qdrant sparse retrieval is empty, chunks retain a local BM25 signal;
- full `metadata.source_text` remains available for span binding but is excluded
  from prompt token estimation because only the compact snippet is formatted;
- graph edges are diversified and may explain traversal, but are not accepted as
  documentary citations;
- citation audit expands grouped markers, records invalid/non-citable/unresolved
  indices, and never appends synthetic markers after binding;
- complex plans group evidence by document into bounded map calls and reduce their
  memos into one answer while preserving the original global evidence indices;
- claim audit segments the answer, checks citation coverage and lexical support for
  every material claim, and records unsupported/weak claims in the trace;
- the LLM verifier may lower the deterministic verdict or grounding score, never
  raise it. A clearly English draft for an `es` query triggers one repair attempt;
  persistent failure returns a Spanish unverified fallback rather than a translated
  answer;
- public API DTOs remove full source text from evidence metadata and expose its
  character count instead; full prompts are persisted only when configured for
  audit.

### 5. Strict runtime mode

The backend now supports strict runtime guards through settings:

- strict mode defaults to enabled in `prod` profile unless explicitly overridden
- per-subsystem requirements are configurable for embeddings, LLM, Qdrant, and visual retrieval
- retrieval can enforce a minimum number of evidence items
- answering can enforce a minimum grounding score

In strict mode, missing evidence, empty LLM outputs, or unavailable required services are surfaced as typed errors and returned by the query endpoints as explicit `422` or `503` responses.

## Data Model Notes

- Document lifecycle is stateful: `registered -> parsed -> normalized -> segmented -> embedded -> indexed -> ready`. A readiness service now requires chunk, proposition and summary artifacts/embeddings, successful graph work and visual work when applicable; it demotes an incomplete `ready` document and schedules a bounded repair. This is a temporal barrier over jobs and artifacts. A shared `generation_id` plus atomic activation across every store remains **Planned**.
- Dense vectors are quantized via `VectorQuantizerPort` for compatibility/fallback,
  while named dense vectors in Qdrant are the primary online retrieval path when the
  service is available. Startup validates dense name/dimension and sparse schema;
  incompatible collections require a rebuild. The PurePy fallback skips legacy
  profiles whose fingerprint is not `emb-v2` and refuses exhaustive layers above its
  configured safe cardinality. TurboVec/sublinear local generation is not a
  **Verified** live claim (see [docs/turboquant-integration.md](turboquant-integration.md)).
- Job lifecycle is stateful: `pending -> running -> succeeded / failed / cancelled`
- Query mode and answer plan are persisted so the UI can show the actual route taken
- The code defines Qdrant namespaces for chunks, propositions, summaries, collection
  memory and visual pages. Schema guards prove compatibility, not layer completeness;
  a clean live rebuild and cross-store generation reconciler remain **Planned**.
- Reparse and rebuild cleanup captures derived IDs before relational deletion and
  removes the corresponding candidate vectors, quantized rows, Qdrant points,
  incoming/outgoing edges and visual assets. This cleanup is idempotent, but it is
  not a substitute for staged `generation_id` activation.

## Current Implementation Notes

- The graph builder currently creates relation edges with simple heuristic rules over neighboring propositions and keyword matches inside one document; a real corpus-wide concept graph remains **Planned**.
- Summary generation is extractive but idempotent: one section summary per chunk and
  one document summary carry explicit child provenance. `BUILD_COLLECTION_MEMORY` is
  an explicit ordered hierarchical reduction over ready document summaries and
  produces exactly one collection summary plus its embedding. Topic clusters,
  abstractive claim summaries and contradiction modeling remain **Planned**.
- `hierarchical_synthesis`, `global_synthesis` and argument synthesis execute bounded
  map-reduce. Iterative retrieval after measuring missing facets remains **Planned**.
- Context budgets now vary by route and the pack applies relevance, coverage,
  per-document caps and citability. Conversation context and deterministic facet
  expansion are implemented; generative rewrite and a calibrated neural reranker
  remain **Planned**.
- The visual indexing path groups nodes by page and sends a page payload to the ColPali adapter.
- The worker runner uses polling and status updates in the database; there is no external queue service in the current repo.
- Pipeline audit records are used throughout ingestion and enrichment to keep the processing trail visible.

## Related Docs

- [docs/baseline.md](baseline.md)
- [docs/auditoria-completa.md](auditoria-completa.md)
- [docs/turboquant-integration.md](turboquant-integration.md)
- [docs/jobs-and-workers.md](jobs-and-workers.md)
- [docs/api-endpoints.md](api-endpoints.md)
- [docs/auditoria-rag-respuestas-sota-2026-08-02.md](auditoria-rag-respuestas-sota-2026-08-02.md)
- [docs/plan-rag-sintesis-corpus.md](plan-rag-sintesis-corpus.md)


The `legal_sources` router is **Implemented**. `create_app` accepts an optional
server-supplied `GenerationStore`; the default unconfigured router returns 503.
Active inventory discovery and generation-specific passage reads authenticate the
store reference and inventory bytes. Historical links resolve the requested
generation even after activation changes. Responses retain source/version IDs,
extraction code-point offsets, and passage-only page bounds. Missing generations
or passages return 404; verification failures return a generic 409 without local
paths. No endpoint accepts a filesystem root or modifies publication state.
The V2 snapshot passed 100 focused tests and 99 independent checks. Manifest shape
and missing declared artifacts now produce integrity errors rather than a 500 or
an ambiguous 404. Full application startup is **Verified** on temporary owned
SQLite paths and two TestClient lifespans: 25 test checks plus 26 independent
probe checks. The network guard blocked urllib3’s IPv6 bind attempt before the
syscall; urllib3 continued with IPv6 disabled. This is not a zero-attempt claim.
Live store configuration, source images and UI navigation remain **Planned**; this route does not implement a generation or citation-verification endpoint.


Original PDF publication is **Implemented** with independent audit **Verified**.
`publish_inventory` accepts an optional SHA-to-bytes mapping. No originals retains
schema 1 and its previous generation identity; a nonempty subset produces schema 2
with exact descriptors and manifest-bound PDF bytes. Passage reads expose a
generation-specific relative original URL when published. The `/original` route
rechecks the final bytes and returns inline PDF with safe hash filenames, no-store,
nosniff and a sandbox CSP. The requested generation remains fixed across active
pointer changes. Tests: 139 unit, the existing full-app test and 14 independent
probes. Signature/hash checks do not parse PDFs or establish text fidelity/legal
validity. Republishing real originals and connecting the UI remain **Planned**.
