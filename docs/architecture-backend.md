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

### Evidence pipeline in the chat path (2026-11-14)

Status: **Implemented** in the production chat path (`POST /queries/answer`, the path the frontend uses); every
switch below is **Verified** by unit, integration and API tests with fakes (no live LLM, reranker or Qdrant run).
Since 2026-11-14 the default is `pipeline_preset=recommended` (**Implemented**, plan Step 8); `legacy` remains
available and is pinned for the test suite by `backend/tests/conftest.py`. Live run **Verified** on 2026-11-14 with
`claude-sonnet-5-5` (UI query: 10/10 anchored claims; upload with `source_role` answered with 3/3 anchored claims).
Health: `_LLM_PROBES` dispatches `ollama`, `anthropic` (no billed call) and `openai_compatible`; others use llama.cpp.
The previous version of this section (2026-11-13) is archived in
[archive/architecture-backend-evidence-pipeline-2026-11-13.md](archive/architecture-backend-evidence-pipeline-2026-11-13.md).
Module map: [architecture/atenex-modulos.svg](architecture/atenex-modulos.svg).

One settings source (`shared/config/settings.py`). `ATENEX_PIPELINE_PRESET=recommended` fills only the fields that
were not set explicitly (constructor or environment; explicit values always win):

| Setting | `recommended` | `legacy` default |
|---|---|---|
| `answer_citation_contract` | `sentence_ids` | `markers` |
| `retrieval_generative_rewrite` | `true` (one extra LLM call per question) | `false` |
| `retrieval_near_duplicate_jaccard` | `0.9` | unset |
| `retrieval_demoted_source_roles` | unset: the evidence profile's own roles apply (none for `generic-es`) | unset |
| `retrieval_pool_size` | `100` | `100` (used only by the passage reranker and window mode) |
| `passage_reranker` | `cross_encoder` | `none` (legacy `RerankerAdapter`) |
| `passage_reranker_model` | `BAAI/bge-reranker-v2-m3` | same |
| `passage_reranker_max_length` | `1024` | `1024` |
| `passage_reranker_overflow` | `truncate` | `truncate` (experiments use `error`) |
| `evidence_budget_mode` | `window` | `route` |
| `evidence_max_tokens` | unset (the pool bounds the evidence) | unset |
| `answer_verification` | `report` | `off` |
| `evidence_profile` | `generic-es` (not validated; measure on the target corpus) | `generic-es` |

Window mode fails at startup (lifespan), not inside the first answer, when it cannot size the budget (a self-hosted
model without `ATENEX_LLM_CONTEXT_TOKENS`, unknown model, too small a window); so does an invalid passage reranker
configuration. With the recommended preset and the default Ollama backend, `ATENEX_LLM_CONTEXT_TOKENS` is required.

| Stage | Module | Behaviour |
|---|---|---|
| First stage | `retrieval_orchestrator._score_chunks` | Hybrid dense + sparse per query variant, RRF across variants; generative rewrite as an extra variant (`retrieval_generative_rewrite`). With the passage reranker on, the chunk layer is searched and fused `retrieval_pool_size` deep instead of 40/20 |
| Passage reranker | `retrieval_orchestrator._passage_rank_hits`, `application/passage_rerankers.RerankerSettings.from_settings`, `infrastructure/rerankers/cross_encoder` | Pool = validated hits de-duplicated by source key, best fused score first, cut to `retrieval_pool_size`. Each candidate's whole text (`metadata.source_text`) is scored against the typed question (or its conversation-contextualized form) through `passage_reranker_from_settings`; order is `order_by_scores`, with no heuristic blend. `hit.score` becomes the sigmoid of the reranker score; raw and first-stage scores stay in the metadata. One scorer per configuration per process (`shared_cross_encoder_scorer`). Over-long pairs are cut (`truncation="only_second"`) and counted in the search audit (`passage_reranker.truncated_pairs`); a scorer failure keeps the first-stage order and is audited (raised when the reranker is required). The legacy `RerankerAdapter` is not loaded on this path. Injection point for tests: `RetrievalOrchestrator(passage_reranker=factory)` |
| Post-processing | `_post_process_hits` | Near-duplicate removal on whole passages (passage path) or excerpts (legacy), then the source-role prior with `retrieval_demoted_source_roles` or, when empty, the evidence profile's roles |
| Source roles | `Document.source_role`, `_validate_published_hits` | The document's role is copied to `metadata.source_role` of every validated hit (chunks, propositions, summaries, pages, edges) from the rows already loaded: no Qdrant backfill, no re-embedding, no fingerprint change |
| Evidence | `EvidenceItem.text`, `ContextPackingPolicy.build_window`, `infrastructure/llm/token_counters` | Window mode hands the whole ranked pool to packing. With the sentence-id contract the packer is `GreedyTokenPacker` semantics (rank order, skip what does not fit and continue) over the exact rendered v2 block of whole passages, with no per-route, per-document or per-type caps; `snippet` stays the display excerpt. Tokens: `evidence_token_counter=chars3` (ceil(len/3), default) or `tokenizer` (`evidence_tokenizer`). The marker contract keeps the route packer with lifted caps. The trace records `evidence_budget` (packing, budget, estimated tokens, utilisation, counter) |
| Answer contract v2 | `answer_orchestrator._generate_with_sentence_ids`, `sentence_citation.build_prompt(history=)` | Passages are whole texts in window mode (excerpts with route budgets), headed by the document title. Chat history is shown before the question and charged against the window (oldest turns dropped first). Providers constrain output to `RESPONSE_SCHEMAS[V2]` through the optional `json_schema` capability (Anthropic `output_config.format`, OpenAI-compatible `response_format`, Ollama `format`, llama.cpp `json_schema`); gateways without the keyword are called as before. Window mode uses one v2 call for every plan (no staged synthesis). `prompt_version = answer-v2-sentence-ids`. Output budget = `evidence_answer_reserve_tokens` in window mode |
| Citations | `_sentence_citations` | Built from the resolved sentence traces, not from `[n]` markers: `quote` (literal, copied by Atenex), `claim_index`, `sentence_ids`, `anchor`, `source_id`; `snippet = quote`; `char_start`/`char_end` are direct offsets into the chunk text in window mode, located in the source text otherwise. Persisted in `citations` (nullable columns added by the bootstrap `ALTER`s for SQLite and Postgres) |
| Verification | `answer_verification.assess_answer`, `_verification_from_assessment` | `report`/`enforce` decide the shown verdict: answer → `verified` (all claims anchored) or `partially_verified`; qualified → `partially_verified`; abstain → `unverified` + `insufficient_evidence`. Issue codes: `unanchored_claims`, `strong_numeric_mismatch`, `source_discrepancy`, `insufficiency_declared`. Grounding score = anchored-claim share. The marker-based LLM verification is not used for sentence-id answers. An enforced abstention has no citations and is not a strict-mode error. With verification `off`, the lexical `_verify` still runs without the LLM check |
| API | `presentation/api/mappers/answer_mapper.py` | One mapper for `POST /queries/answer` and `GET /answers/{id}`: citation fields above, plus `claims` and `verification` (mode, decision, anchored ratio, reasons, discrepancies, declared insufficiency) derived from `evidence_trace.sentence_citations`, so a reloaded answer keeps its quotes. Markdown/PDF exports print the quotes |
| Health | `GET /health/dependencies` | Reports `passage_reranker` (model, max length, overflow, device, pool; available only when the checkpoint is present offline) instead of the legacy reranker when the passage reranker is on |

Generation goes through one factory (`infrastructure/llm/gateway_factory.build_llm_gateway`); the answer orchestrator
no longer duplicates it.

Corpus profiles are a registry (`application/policies/evidence_profiles.py`: `register_profile`, `profile_names`,
`get_profile`); `evidence_profile` is a string validated against it. `legal-pe` texts are corpus data in
`application/policies/corpus_profiles/legal_pe.py`; `legal_evidence` re-exports the same objects (byte parity is
tested). Only `legal-pe` is validated (answer-v2, retrieval-lay-v1); `generic-es` must be measured on its corpus.

Reranker checkpoints: the generic default is `BAAI/bge-reranker-v2-m3`. The fine-tuned legal BGE of the validated
runs is used only when configured: `atenex_nova/legal_evidence/settings_profile.py` documents
`/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/pilot240-neural-rank-ft-bge-seed419-v3/checkpoint-epoch-08`
(1,024-token pairs, batch 4) and `legal_pe_environment()`; the checkpoint is not copied into this repository.

Ingestion of source roles (**Implemented**): upload form field `source_role`, `source_role` on local import,
`source_roles` glob rules on folder import, and a sidecar manifest at the folder root (`atenex-sources.json` or
`.csv`, path → role; request rules first, exact paths before globs; the manifest is not ingested), plus
`PATCH /documents/{id}` for backfill (`application/policies/source_role_policy.py`). For the legal corpus,
`python -m atenex_nova.legal_evidence.application.source_role_manifest STORE CORPUS_DIR` writes the manifest from the
inventory's `authority_role`, matching files by SHA256. Writing the role into new Qdrant payloads for filtering is
**Planned**.

Legal research extension (**Implemented**): `atenex_nova.main.create_app()` is corpus-generic and no product module
imports `atenex_nova.legal_evidence` (boundary test `tests/unit/test_legal_extension_boundary.py`).
`legal_evidence/live_app.py` composes `create_app()` plus the legal source router
(`legal_evidence/presentation/legal_sources.py`; `presentation/api/routers/legal_sources.py` is a re-export shim for
old imports). `create_app(legal_evidence_store=...)` was removed; re-running
`aj04-closure-v1/code/run_api_probe.py` against HEAD now gets 404 instead of 503 on the default app (the frozen aj04
result is unaffected).

Experiment use case: `application/evidence_answer.py` (in-memory `EvidenceCorpus`) remains the offline evaluation
use case with its environment configuration (`from_environment`); `RerankerSettings.from_settings` is the product
counterpart.

Tests (**Verified**, 2026-11-14): `test_pipeline_preset.py`, `test_passage_reranking_orchestrator.py`,
`test_window_evidence.py`, `test_answer_contract_v2_production.py`, `test_sentence_citations_api.py`,
`test_source_roles.py`, `test_legal_extension_boundary.py`, extended `test_context_packing_policy.py`; integration
`test_multi_query_retrieval.py` (passage reranker, window packing, source roles),
`test_sentence_citations_roundtrip.py` (HTTP answer → history reload → Markdown export),
`test_database_bootstrap_migrations.py` (new nullable columns). Live answer quality, latency and GPU memory with a
real reranker and LLM are **Planned** (they need the local app, blocked by `backend/.env`).

### Reasoning, answer contract v3 and structural article evidence (P0, 2026-12-15)

**Implemented** with unit tests and fakes (no billed API, no Qdrant, no live database); product accuracy with these
pieces is **Planned**. Source: `docs/research/derecho/analisis-rag-2026-11-30/producto/auditoria-producto.md` §7.3 P0
and experiment E3.

- `infrastructure/llm/anthropic_adapter.py`: `effort` and `max_output_tokens` per call (`EFFORT_LEVELS` =
  low|medium|high|xhigh|max); no `thinking`, `budget_tokens` or sampling parameter is ever sent;
  `AnthropicResult.thinking_tokens` reads `usage.output_tokens_details.thinking_tokens`. `llm_gateway.py` adds
  `LLMGenerationResult.thinking_tokens` and the capability probes `supports_effort` / `supports_max_output_tokens`
  (named keyword only). `gateway_factory` builds the adapter with `retrieval_rewrite_effort` as its default, so the
  retrieval rewrite (which states no effort) runs at `low`; `AnswerOrchestrator._generate_with_limits` sends
  `llm_effort` (default `xhigh`) and `llm_max_output_tokens` (32,000) to gateways that accept them.
  `model_limits.settings_context_limits` reserves `max(answer reserve + 8,000, llm_max_output_tokens)` for Anthropic.
- `domain/services/sentence_citation.py`: `AnswerContract.V3`, `OfficialText` (`[aN]` blocks), evidence-first
  `build_prompt`, `build_response_v3` (keeps `analysis` and `basis`; own-knowledge claims lose any typed citation)
  and `RESPONSE_SCHEMAS[V3]` (`analysis`, `claims`, `answer`, `insufficiency`, in that order). Sentence ids accept
  `aN.sM`. Instructions: `INSTRUCTION_V3` (`legal-pe`) and `GENERIC_ES_V3`. Setting:
  `answer_citation_contract=sentence_ids_v3` (v2 stays the default everywhere).
  With `evidence_budget_mode=window`, `RetrievalOrchestrator._pack_evidence` packs whole passages for v2 and v3
  alike (`Settings.uses_sentence_id_contract`).
- `domain/services/answer_verification.py`: `assess_answer(..., own_knowledge_claims=)` skips declared
  own-knowledge claims (not counted, never removed, never an abstention; reasons `own_knowledge_claims` /
  `own_knowledge_only`). `AnswerOrchestrator._enforce_strict_answer(..., claim_basis=)`: with v3, an answer made only
  of own knowledge passes strict mode; otherwise at least one passage claim must be anchored and
  `grounding_score` is the anchored share of passage claims. An anchored `[aN]` quote counts although it is not a
  `Citation` row (official texts have no product document). The API adds `AnswerClaimResponse.basis`.
- Structural index: pure domain `article_segmentation.py`, `norm_citation_extraction.py`,
  `norm_citation_resolution.py` (ports of E4 `01_index.py`, `02_extract.py`, `04_resolve.py`) over a
  `NormCatalog` value object; the Peruvian catalogue is profile data
  (`application/policies/corpus_profiles/legal_pe_norms.py`, `EvidenceProfile.norm_catalog` and `draft_template`).
  Port `domain/ports/structural_index.py`; adapter `infrastructure/indexes/sqlite_structural_index.py` (separate
  SQLite file `structural_index_path`, schema created on the first write, reads never create it);
  `application/structural_index_builder.py` and `backend/scripts/build_structural_index.py` fill it from plain text.
  Ingestion does not build it yet (**Planned**).
- `application/article_evidence.py` (`DraftArticleEvidence`): closed-book draft of the same question at
  `llm_draft_effort`, citations of the question then of the draft, resolved articles as `OfficialText` (limit 12,
  5,000 characters each). It returns texts and a trace, never the draft (kept in the trace only with
  `store_prompts`). `AnswerOrchestrator` builds it only for v3 with a profile that has a catalogue and a draft
  template and `structural_article_evidence=profile`; when the prompt exceeds the window the lowest-ranked passages
  are dropped before any article. Draft or index failures leave the answer with its passages.
- **Verified** (2026-12-15): the port reproduces the E4 scripts exactly on their data (2,544 texts / 9,182
  citations, 56 norms / 10,689 articles with the same offsets and completeness, 3,332 resolutions). Tests:
  `test_llm_reasoning_controls.py`, `test_answer_contract_v3.py`, `test_structural_index.py`,
  `test_article_evidence_flow.py`.

### First stage per retrieval profile (P1, 2026-12-15)

Status: **Implemented**; unit tests **Verified** (`tests/unit/test_p1_router_facets.py`, `test_p1_fusion.py`,
`test_p1_lexical_dense.py`, `test_p1_reranker.py`, `test_p1_normative_chunking.py`). The `legal-pe` first stage is
**Verified** offline only (pool of 100 holds the full gold support for 60/60 control items, 27/38 errors;
[audit §10](research/derecho/analisis-rag-2026-11-30/producto/auditoria-producto.md)). A live collection indexed with
it is **Planned**.

| Concern | Module | Behaviour |
|---|---|---|
| Profile | `application/policies/retrieval_profiles.py` | `RetrievalProfile` per evidence profile (`route_default`, `facets_enabled`, `facet_weight`, `fusion`, `rrf_k`, `pool_source_types`, `candidate_depth`); `resolve_retrieval_profile(settings)` applies the `retrieval_*` overrides. Recorded in the search audit (`retrieval_profile`) |
| Routing | `QueryRoutingPolicy.choose_mode(route_default=)` | Contextual cues for «según», «considera», «contra», «general», «figura»; `factual_local` default for `legal-pe` |
| Facets | `MultiQueryRetrievalPolicy.build(enabled=, facet_weight=)` | Template headers and answer-format instructions stripped; `RetrievalQueryVariant.weight` used by `_fuse_query_variant_hits` |
| Fusion | `RetrievalOrchestrator._fuse_hits_rrf`, `evidence_ranking.fuse_ranked_lists` | `rrf`: equal-weight RRF over every (variant, channel) list, whole union kept per variant, no overlap/heading/route terms, one contribution per list; pool filter by source type in `_rank_hits`; excluded layers are not retrieved. `heuristic` keeps the legacy score |
| Sparse | `bm25_encoder.LexicalBM25Encoder`, `select_sparse_encoder`, `QdrantAdapter.init_collection(sparse_idf=)` | `sparse_encoder` = `auto` (legacy) / `bm25` / `splade` (required) / `lexical_hash`; same selection at indexing and query time; IDF modifier only on new collections, mismatch rejected |
| Dense | `Settings.embedding_dimension_override`, `EmbeddingDimensionError` | Up to 768 for new collections; a model shorter than the configured size fails instead of falling back |
| Reranker | `passage_rerankers.effective_reranker_model`, `CrossEncoderScorer.score_detailed` | Checkpoint per profile; `overflow=windows`; question never truncated (pair limit raised up to the model limit, else rejected); length-sorted batches; audit `windowed_pairs`, `pair_limit` |
| Chunking / prompt | `mem_builder_job.build_document_chunks(article_units=)`, `domain/services/normative_units.py`, `context_packing_policy.passage_locator` | Whole articles when they fit, heading written back into the text, `metadata.articles`; prompt header `fuente=<title> · Artículo N` |
| Graph markers | `domain/services/discourse_markers.py` | Whole-word Spanish/English contrast, definition and support markers for graph edges and the contradiction bonus |

Index options (`sparse_encoder` other than `auto`, `embedding_dimension_override`, `chunk_article_units`) extend
`embedding_contract_fingerprint`; with the defaults the fingerprint is byte-identical to `emb-v2`.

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

On startup, [main.py](../backend/atenex_nova/main.py) configures logging, validates the evidence budget (window mode
needs a known context window) and the passage reranker configuration, creates tables, and mounts CORS plus the
corpus-generic routers (no legal routes; see the legal research extension above).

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
Live store configuration, source images and UI navigation remain **Planned**; this route does not implement a generation endpoint.
Source listing (`/legal-sources/active/sources`, `/legal-sources/generations/{generation_id}/sources`) and the read-only
citation locator (`POST .../passages/{passage_id}/citation-locator`) are **Implemented** (2026-11-11, 25 router tests): the
locator delegates to `verify_response_citations` on a one-passage bundle and judges no claim; titles are not in the inventory.


Original PDF publication is **Implemented** with independent audit **Verified**.
`publish_inventory` accepts an optional SHA-to-bytes mapping. No originals retains
schema 1 and its previous generation identity; a nonempty subset produces schema 2
with exact descriptors and manifest-bound PDF bytes. Passage reads expose a
generation-specific relative original URL when published. The `/original` route
rechecks the final bytes and returns inline PDF with safe hash filenames, no-store,
nosniff and a sandbox CSP. The requested generation remains fixed across active
pointer changes. Tests: 139 unit, the existing full-app test and 14 independent
probes. Signature/hash checks do not parse PDFs or establish text fidelity/legal
validity. Republishing four real originals is **Verified** in a fresh copied store; connecting
the UI and configuring the live server remain **Planned**.


The offline publisher preserves the previous publication and every historical
generation. It authenticates the source freeze, copies only verified store members
to staging, adds originals through the typed serializer, performs readback and
uses Linux renameat2 no-replace for final exposure. 44 tests and 11 independent
probes passed; final-rename power-loss durability remains unverified. The real
publication contains four originals (5,165,974 bytes), 976 unchanged passages and
15 unchanged relations. 25 offline ASGI checks and independent artifact review
verified its identities and headers. This does not activate legacy SQL/Qdrant or
rebind previously evaluated evidence bundles to the new generation.
